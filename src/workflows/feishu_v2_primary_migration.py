"""FEISHU-004 Phase D4C1 Primary Text display migration workflow.

The workflow is intentionally separate from ``sync-feishu-v2``.  It first
reads and classifies every canonical table, provisions only the normal
``technical_key`` field when necessary, rereads the complete state, and only
then performs Record-ID-targeted title/key updates.  No record create or
delete operation is present in this module.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from math import isfinite
from pathlib import Path
from typing import Any, Final, Literal, NoReturn, cast

import httpx

from ..config import AppConfig
from ..feishu.business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
)
from ..feishu.business_projection import FeishuV2BusinessProjection
from ..feishu.business_reconciliation import (
    FeishuV2ExistingTableSnapshot,
    FeishuV2PrimaryTextSnapshot,
)
from ..feishu.business_schema import (
    FeishuV2TableSchemaPlan,
    build_feishu_v2_schema_plan,
)
from ..feishu.client import FeishuClient
from ..feishu.errors import (
    FeishuError,
    FeishuFieldIntegrityError,
    FeishuRequestError,
    FeishuSchemaIntegrityError,
    FeishuSourceValidationError,
)
from ..feishu.primary_migration import (
    FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION,
    FEISHU_V2_TECHNICAL_KEY_FIELD_NAME,
    FeishuV2PhysicalTableSchemaInspection,
    FeishuV2PrimaryMigrationPlan,
    build_feishu_v2_primary_migration_plan,
    build_feishu_v2_technical_key_field,
    compute_feishu_v2_primary_migration_fingerprint,
    inspect_feishu_v2_physical_table_schema,
    validate_feishu_v2_primary_migration_plan,
)
from ..storage import CURRENT_SCHEMA_VERSION
from .errors import WorkflowError
from .feishu_v2_projection import (
    FeishuV2StoredProjectionRequest,
    FeishuV2StoredProjectionResult,
    FeishuV2StoredProjectionWorkflowError,
    RepositoryFactory,
    run_feishu_v2_stored_projection_workflow,
)
from .feishu_v2_readonly_preflight import (
    build_feishu_v2_client_config,
    build_feishu_v2_table_bindings,
)

_CANONICAL_TABLE_KEYS: Final[tuple[str, ...]] = tuple(
    table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
_CANONICAL_TABLE_KEY_SET: Final[frozenset[str]] = frozenset(_CANONICAL_TABLE_KEYS)
DEFAULT_FEISHU_PRIMARY_MIGRATION_RECORD_WRITE_DELAY_SECONDS: Final[float] = 0.5
_MINIMUM_EXPECTED_ARGUMENTS: Final[tuple[str, ...]] = (
    "expected_plan_fingerprint",
    "expected_missing_technical_key_field_count",
    "expected_legacy_managed_count",
    "expected_migrated_managed_count",
    "expected_planned_record_update_count",
    "expected_unchanged_count",
    "expected_unmanaged_blank_count",
    "expected_unmanaged_nonblank_count",
)
_OPTIONAL_EXPECTED_ARGUMENTS: Final[tuple[str, ...]] = (
    "expected_desired_record_count",
    "expected_current_record_count",
    "expected_compatible_technical_key_field_count",
    "expected_incompatible_technical_key_field_count",
    "expected_technical_key_copied_title_pending_count",
    "expected_title_drift_count",
    "expected_invalid_count",
    "expected_conflict_count",
    "expected_duplicate_managed_key_count",
    "expected_planned_field_create_count",
)
_ALL_EXPECTED_ARGUMENTS: Final[tuple[str, ...]] = (
    *_MINIMUM_EXPECTED_ARGUMENTS,
    *_OPTIONAL_EXPECTED_ARGUMENTS,
)
_PLAN_COUNT_FIELDS: Final[tuple[str, ...]] = (
    "desired_record_count",
    "current_record_count",
    "primary_text_field_count",
    "compatible_technical_key_field_count",
    "missing_technical_key_field_count",
    "incompatible_technical_key_field_count",
    "legacy_managed_count",
    "technical_key_copied_title_pending_count",
    "migrated_managed_count",
    "title_drift_count",
    "unmanaged_blank_count",
    "unmanaged_nonblank_count",
    "invalid_count",
    "conflict_count",
    "duplicate_managed_key_count",
    "planned_field_create_count",
    "planned_record_update_count",
    "unchanged_count",
    "blocked_table_count",
)


class FeishuV2PrimaryMigrationError(FeishuError):
    """Base class for sanitized D4C1 workflow failures."""


class FeishuV2PrimaryMigrationRequestError(FeishuV2PrimaryMigrationError):
    """Raised before configuration, storage, authentication, or network access."""


class FeishuV2PrimaryMigrationSchemaError(FeishuV2PrimaryMigrationError):
    """Raised when the complete five-table schema gate is unsafe."""

    def __init__(self, *, checked_table_count: object, blocked_table_count: object) -> None:
        self.checked_table_count = _safe_count(checked_table_count)
        self.blocked_table_count = _safe_count(blocked_table_count)
        super().__init__(
            "FEISHU-004 D4C1 schema preflight blocked migration; "
            f"checked_table_count={self.checked_table_count}; "
            f"blocked_table_count={self.blocked_table_count}"
        )


class FeishuV2PrimaryMigrationBlockedError(FeishuV2PrimaryMigrationError):
    """Raised when record or schema blockers prevent a safe Apply."""

    def __init__(self, plan: FeishuV2PrimaryMigrationPlan) -> None:
        self.blocked_table_count = plan.blocked_table_count
        self.blocker_codes = plan.blocker_codes
        super().__init__(
            "FEISHU-004 D4C1 migration is blocked; "
            f"blocked_table_count={plan.blocked_table_count}; "
            f"blocker_codes={','.join(plan.blocker_codes) or 'none'}; "
            "rerun Dry-run before Apply"
        )


class FeishuV2PrimaryMigrationExpectedStateMismatchError(FeishuV2PrimaryMigrationError):
    """Raised when approved aggregate state no longer matches live state."""

    def __init__(self, mismatches: tuple[tuple[str, int, int], ...]) -> None:
        self.mismatches = tuple(
            (label, expected, observed)
            for label, expected, observed in mismatches
            if label in _ALL_EXPECTED_ARGUMENTS
            and _is_non_negative_integer(expected)
            and _is_non_negative_integer(observed)
        )
        labels = ",".join(label for label, _expected, _observed in self.mismatches)
        super().__init__(
            "FEISHU-004 D4C1 expected state mismatch; "
            f"fields={labels or 'invalid'}; rerun Dry-run before Apply"
        )


class FeishuV2PrimaryMigrationFingerprintMismatchError(FeishuV2PrimaryMigrationError):
    """Raised when the live private migration plan changed."""

    def __init__(self) -> None:
        super().__init__(
            "FEISHU-004 D4C1 plan fingerprint mismatch; rerun Dry-run before Apply"
        )


class FeishuV2PrimaryMigrationPartialError(FeishuV2PrimaryMigrationError):
    """Raised after one or more D4C1 mutation requests succeeded."""

    _ALLOWED_STAGES = frozenset({"field_create", "record_update", "final_schema"})

    def __init__(
        self,
        *,
        successful_field_create_request_count: object,
        created_field_count: object,
        successful_record_write_request_count: object,
        successful_record_count: object,
        completed_table_count: object,
        current_table_key: object,
        operation_stage: object,
        final_reread_started: object,
    ) -> None:
        self.successful_field_create_request_count = _safe_count(
            successful_field_create_request_count
        )
        self.created_field_count = _safe_count(created_field_count)
        self.successful_record_write_request_count = _safe_count(
            successful_record_write_request_count
        )
        self.successful_record_count = _safe_count(successful_record_count)
        self.completed_table_count = _safe_count(completed_table_count, maximum=5)
        self.current_table_key = (
            current_table_key
            if isinstance(current_table_key, str) and current_table_key in _CANONICAL_TABLE_KEY_SET
            else "<invalid>"
        )
        self.operation_stage = (
            operation_stage
            if isinstance(operation_stage, str) and operation_stage in self._ALLOWED_STAGES
            else "<invalid>"
        )
        self.final_reread_started = (
            final_reread_started if isinstance(final_reread_started, bool) else "<invalid>"
        )
        super().__init__(
            "FEISHU-004 D4C1 migration stopped after partial writes; "
            "rerun migration Dry-run before any later Apply; "
            f"successful_field_create_request_count={self.successful_field_create_request_count}; "
            f"created_field_count={self.created_field_count}; "
            "successful_record_write_request_count="
            f"{self.successful_record_write_request_count}; "
            f"successful_record_count={self.successful_record_count}; "
            f"completed_table_count={self.completed_table_count}; "
            f"current_table_key={self.current_table_key}; "
            f"operation_stage={self.operation_stage}; "
            f"final_reread_started={str(self.final_reread_started).lower()}"
        )


def _partial_accounting(
    *,
    successful_field_create_request_count: int,
    created_field_count: int,
    successful_record_write_request_count: int,
    successful_record_count: int,
    completed_table_count: int,
    current_table_key: str,
    operation_stage: Literal["field_create", "record_update", "final_schema"],
    final_reread_started: bool,
) -> FeishuV2PrimaryMigrationPartialError:
    """Capture only safe mutation accounting for a later error boundary."""

    return FeishuV2PrimaryMigrationPartialError(
        successful_field_create_request_count=successful_field_create_request_count,
        created_field_count=created_field_count,
        successful_record_write_request_count=successful_record_write_request_count,
        successful_record_count=successful_record_count,
        completed_table_count=completed_table_count,
        current_table_key=current_table_key,
        operation_stage=operation_stage,
        final_reread_started=final_reread_started,
    )


def _copy_safe_accounting(
    target: object,
    accounting: FeishuV2PrimaryMigrationPartialError | None,
    *,
    operation_stage: str,
) -> None:
    """Attach sanitized write accounting while keeping final error classes distinct."""

    safe_target = cast(Any, target)
    values = accounting
    safe_target.successful_field_create_request_count = _safe_count(
        values.successful_field_create_request_count if values else 0
    )
    safe_target.created_field_count = _safe_count(values.created_field_count if values else 0)
    safe_target.successful_record_write_request_count = _safe_count(
        values.successful_record_write_request_count if values else 0
    )
    safe_target.successful_record_count = _safe_count(
        values.successful_record_count if values else 0
    )
    safe_target.completed_table_count = _safe_count(
        values.completed_table_count if values else 0, maximum=5
    )
    current_table_key = values.current_table_key if values else "<not_started>"
    safe_target.current_table_key = (
        current_table_key if isinstance(current_table_key, str) else "<invalid>"
    )
    safe_target.operation_stage = operation_stage
    safe_target.final_reread_started = True


class FeishuV2PrimaryMigrationFinalSchemaRereadError(FeishuV2PrimaryMigrationError):
    """Raised when the post-mutation complete schema reread fails."""

    def __init__(
        self,
        *,
        accounting: FeishuV2PrimaryMigrationPartialError | None = None,
    ) -> None:
        _copy_safe_accounting(self, accounting, operation_stage="final_schema")
        super().__init__(
            "FEISHU-004 D4C1 final schema reread failed; "
            "rerun migration Dry-run before any later Apply"
        )


class FeishuV2PrimaryMigrationFinalRecordRereadError(FeishuV2PrimaryMigrationError):
    """Raised when the post-mutation complete record reread fails."""

    def __init__(
        self,
        *,
        accounting: FeishuV2PrimaryMigrationPartialError | None = None,
    ) -> None:
        _copy_safe_accounting(self, accounting, operation_stage="final_record")
        super().__init__(
            "FEISHU-004 D4C1 final record reread failed; "
            "rerun migration Dry-run before any later Apply"
        )


class FeishuV2PrimaryMigrationConvergenceError(FeishuV2PrimaryMigrationError):
    """Raised when the final five-table state does not converge."""

    def __init__(
        self,
        *,
        accounting: FeishuV2PrimaryMigrationPartialError | None = None,
    ) -> None:
        _copy_safe_accounting(self, accounting, operation_stage="final_convergence")
        super().__init__(
            "FEISHU-004 D4C1 final convergence verification failed; "
            "rerun migration Dry-run before any later Apply"
        )


def _is_non_negative_integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def validate_feishu_v2_primary_migration_pacing(
    sleep: object,
    record_write_delay_seconds: object,
) -> tuple[Callable[[float], None], float]:
    """Validate and normalize D4C1 pacing before any runtime boundary."""

    if not callable(sleep):
        raise FeishuV2PrimaryMigrationRequestError(
            "FEISHU-004 D4C1 pacing sleep is not callable"
        )
    if isinstance(record_write_delay_seconds, bool) or not isinstance(
        record_write_delay_seconds,
        (int, float),
    ):
        raise FeishuV2PrimaryMigrationRequestError(
            "FEISHU-004 D4C1 pacing delay must be an int or float"
        )
    try:
        delay = float(record_write_delay_seconds)
    except (OverflowError, TypeError, ValueError):
        raise FeishuV2PrimaryMigrationRequestError(
            "FEISHU-004 D4C1 pacing delay is invalid"
        ) from None
    if not isfinite(delay) or delay < 0:
        raise FeishuV2PrimaryMigrationRequestError(
            "FEISHU-004 D4C1 pacing delay must be finite and non-negative"
        )
    return cast(Callable[[float], None], sleep), delay


def _safe_count(value: object, *, maximum: int | None = None) -> int | str:
    if _is_non_negative_integer(value):
        numeric_value = cast(int, value)
        if maximum is None or numeric_value <= maximum:
            return numeric_value
    return "<invalid>"


def _normalized_local_path(path: Path) -> str:
    try:
        return os.path.normcase(str(path.expanduser().resolve(strict=False)))
    except (OSError, RuntimeError, ValueError):
        return "<invalid>"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryMigrationRequest:
    """Explicit D4C1 mode and expected-state request."""

    projection_request: FeishuV2StoredProjectionRequest
    dry_run: bool = False
    apply: bool = False
    expected_plan_fingerprint: str | None = None
    expected_missing_technical_key_field_count: int | None = None
    expected_legacy_managed_count: int | None = None
    expected_migrated_managed_count: int | None = None
    expected_planned_record_update_count: int | None = None
    expected_unchanged_count: int | None = None
    expected_unmanaged_blank_count: int | None = None
    expected_unmanaged_nonblank_count: int | None = None
    expected_desired_record_count: int | None = None
    expected_current_record_count: int | None = None
    expected_compatible_technical_key_field_count: int | None = None
    expected_incompatible_technical_key_field_count: int | None = None
    expected_technical_key_copied_title_pending_count: int | None = None
    expected_title_drift_count: int | None = None
    expected_invalid_count: int | None = None
    expected_conflict_count: int | None = None
    expected_duplicate_managed_key_count: int | None = None
    expected_planned_field_create_count: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.projection_request, FeishuV2StoredProjectionRequest):
            raise FeishuV2PrimaryMigrationRequestError(
                "FEISHU-004 D4C1 projection request is invalid"
            )
        if self.projection_request.plan_only:
            raise FeishuV2PrimaryMigrationRequestError(
                "FEISHU-004 D4C1 requires a stored projection read"
            )
        if (self.dry_run is True) == (self.apply is True):
            raise FeishuV2PrimaryMigrationRequestError(
                "FEISHU-004 D4C1 requires exactly one explicit mode"
            )
        if not isinstance(self.dry_run, bool) or not isinstance(self.apply, bool):
            raise FeishuV2PrimaryMigrationRequestError(
                "FEISHU-004 D4C1 mode flags are invalid"
            )
        for field_name in _ALL_EXPECTED_ARGUMENTS:
            value = getattr(self, field_name)
            if field_name == "expected_plan_fingerprint":
                if value is not None and (
                    not isinstance(value, str)
                    or len(value) != 64
                    or any(character not in "0123456789abcdef" for character in value)
                ):
                    raise FeishuV2PrimaryMigrationRequestError(
                        "FEISHU-004 D4C1 plan fingerprint is invalid"
                    )
            elif value is not None and not _is_non_negative_integer(value):
                raise FeishuV2PrimaryMigrationRequestError(
                    "FEISHU-004 D4C1 expected counts are invalid"
                )
        supplied = tuple(
            field_name
            for field_name in _ALL_EXPECTED_ARGUMENTS
            if getattr(self, field_name) is not None
        )
        if self.dry_run and supplied:
            raise FeishuV2PrimaryMigrationRequestError(
                "FEISHU-004 D4C1 Apply-only expected-state arguments are invalid with Dry-run"
            )
        if self.apply:
            missing = tuple(
                field_name
                for field_name in _MINIMUM_EXPECTED_ARGUMENTS
                if getattr(self, field_name) is None
            )
            if missing:
                raise FeishuV2PrimaryMigrationRequestError(
                    "FEISHU-004 D4C1 Apply requires all minimum expected-state arguments"
                )

    def __repr__(self) -> str:
        return (
            "FeishuV2PrimaryMigrationRequest("
            f"scope_configured={bool(self.projection_request.scope_name.strip())!r}, "
            f"dry_run={self.dry_run!r}, apply={self.apply!r}, "
            f"expected_state_configured={self.apply!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryMigrationTableSummary:
    """Sanitized count summary for one canonical table."""

    table_key: str
    desired_record_count: int
    current_record_count: int
    primary_text_field_count: int
    compatible_technical_key_field_count: int
    missing_technical_key_field_count: int
    incompatible_technical_key_field_count: int
    legacy_managed_count: int
    technical_key_copied_title_pending_count: int
    migrated_managed_count: int
    title_drift_count: int
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    invalid_count: int
    conflict_count: int
    duplicate_managed_key_count: int
    planned_field_create_count: int
    planned_record_update_count: int
    unchanged_count: int
    blocker_codes: tuple[str, ...]
    safety_gate: Literal["passed", "blocked"]


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryMigrationSummary:
    """Count-only D4C1 result; private live state remains on ``plan``."""

    mode: Literal["dry_run", "apply"]
    contract_version: str
    migration_version: str
    source_schema_version: int
    table_count: int
    primary_text_field_count: int
    compatible_technical_key_field_count: int
    missing_technical_key_field_count: int
    incompatible_technical_key_field_count: int
    desired_record_count: int
    current_record_count: int
    legacy_managed_count: int
    technical_key_copied_title_pending_count: int
    migrated_managed_count: int
    title_drift_count: int
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    invalid_count: int
    conflict_count: int
    duplicate_managed_key_count: int
    planned_field_create_count: int
    planned_record_update_count: int
    unchanged_count: int
    blocked_table_count: int
    blocker_codes: tuple[str, ...]
    safety_gate: Literal["passed", "blocked"]
    plan_fingerprint: str
    authenticated: bool
    network_accessed: bool
    field_write_operations: int
    record_write_operations: int
    delete_operations: int
    tables: tuple[FeishuV2PrimaryMigrationTableSummary, ...]
    plan: FeishuV2PrimaryMigrationPlan = field(repr=False)


def validate_feishu_v2_primary_migration_request(
    request: object,
) -> FeishuV2PrimaryMigrationRequest:
    if not isinstance(request, FeishuV2PrimaryMigrationRequest):
        raise FeishuV2PrimaryMigrationRequestError("FEISHU-004 D4C1 request is invalid")
    return request


def validate_feishu_v2_primary_migration_summary(
    summary: object,
) -> FeishuV2PrimaryMigrationSummary:
    if not isinstance(summary, FeishuV2PrimaryMigrationSummary):
        raise WorkflowError("FEISHU-004 D4C1 summary is invalid")
    if summary.mode not in ("dry_run", "apply"):
        raise WorkflowError("FEISHU-004 D4C1 summary mode is invalid")
    if summary.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        raise WorkflowError("FEISHU-004 D4C1 summary contract version is invalid")
    if summary.migration_version != FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION:
        raise WorkflowError("FEISHU-004 D4C1 summary migration version is invalid")
    if summary.source_schema_version != CURRENT_SCHEMA_VERSION:
        raise WorkflowError("FEISHU-004 D4C1 summary source schema version is invalid")
    if (
        summary.table_count != 5
        or not isinstance(summary.tables, tuple)
        or len(summary.tables) != 5
        or any(
            not isinstance(table, FeishuV2PrimaryMigrationTableSummary)
            for table in summary.tables
        )
        or tuple(table.table_key for table in summary.tables) != _CANONICAL_TABLE_KEYS
    ):
        raise WorkflowError("FEISHU-004 D4C1 summary table order is invalid")
    if (
        not isinstance(summary.plan_fingerprint, str)
        or not summary.plan_fingerprint
        or len(summary.plan_fingerprint) != 64
        or any(
            character not in "0123456789abcdef"
            for character in summary.plan_fingerprint
        )
    ):
        raise WorkflowError("FEISHU-004 D4C1 summary fingerprint is invalid")
    if not isinstance(summary.plan, FeishuV2PrimaryMigrationPlan):
        raise WorkflowError("FEISHU-004 D4C1 summary plan is invalid")
    try:
        validate_feishu_v2_primary_migration_plan(summary.plan)
    except FeishuSourceValidationError:
        raise WorkflowError("FEISHU-004 D4C1 summary plan is invalid") from None
    if summary.plan_fingerprint != compute_feishu_v2_primary_migration_fingerprint(summary.plan):
        raise WorkflowError("FEISHU-004 D4C1 summary fingerprint is inconsistent")
    summary_count_fields = (
        "primary_text_field_count",
        "compatible_technical_key_field_count",
        "missing_technical_key_field_count",
        "incompatible_technical_key_field_count",
        "desired_record_count",
        "current_record_count",
        "legacy_managed_count",
        "technical_key_copied_title_pending_count",
        "migrated_managed_count",
        "title_drift_count",
        "unmanaged_blank_count",
        "unmanaged_nonblank_count",
        "invalid_count",
        "conflict_count",
        "duplicate_managed_key_count",
        "planned_field_create_count",
        "planned_record_update_count",
        "unchanged_count",
        "blocked_table_count",
    )
    if any(
        not _is_non_negative_integer(getattr(summary, field_name))
        for field_name in summary_count_fields
    ):
        raise WorkflowError("FEISHU-004 D4C1 summary counts are invalid")
    for field_name in summary_count_fields:
        if getattr(summary, field_name) != getattr(summary.plan, field_name):
            raise WorkflowError("FEISHU-004 D4C1 summary counts are inconsistent")
    if not isinstance(summary.blocker_codes, tuple) or (
        summary.blocker_codes != summary.plan.blocker_codes
    ):
        raise WorkflowError("FEISHU-004 D4C1 summary blockers are inconsistent")
    if summary.safety_gate != summary.plan.safety_gate:
        raise WorkflowError("FEISHU-004 D4C1 summary safety gate is inconsistent")
    if not isinstance(summary.authenticated, bool) or not isinstance(
        summary.network_accessed, bool
    ):
        raise WorkflowError("FEISHU-004 D4C1 summary access state is invalid")
    if not summary.authenticated or not summary.network_accessed:
        raise WorkflowError("FEISHU-004 D4C1 summary access state is incomplete")
    if (
        not _is_non_negative_integer(summary.field_write_operations)
        or not _is_non_negative_integer(summary.record_write_operations)
        or type(summary.delete_operations) is not int
        or summary.delete_operations != 0
    ):
        raise WorkflowError("FEISHU-004 D4C1 summary write counts are invalid")
    if summary.mode == "dry_run" and (
        summary.field_write_operations != 0
        or summary.record_write_operations != 0
        or summary.delete_operations != 0
    ):
        raise WorkflowError("FEISHU-004 D4C1 Dry-run write counts are invalid")
    for summary_table, plan_table in zip(summary.tables, summary.plan.table_plans, strict=True):
        if not isinstance(summary_table, FeishuV2PrimaryMigrationTableSummary):
            raise WorkflowError("FEISHU-004 D4C1 table summary is invalid")
        for field_name in summary_count_fields[:-1]:
            if getattr(summary_table, field_name) != getattr(plan_table, field_name):
                raise WorkflowError("FEISHU-004 D4C1 table summary counts are inconsistent")
        if summary_table.blocker_codes != plan_table.blocker_codes:
            raise WorkflowError("FEISHU-004 D4C1 table summary blockers are inconsistent")
        expected_table_gate = "passed" if not plan_table.blocker_codes else "blocked"
        if summary_table.safety_gate != expected_table_gate:
            raise WorkflowError("FEISHU-004 D4C1 table summary safety gate is invalid")
    return summary


def _validate_projection_source(
    config: AppConfig,
    projection_request: FeishuV2StoredProjectionRequest,
) -> None:
    if projection_request.scope_name != config.sensor_tower_scope_name:
        raise WorkflowError("FEISHU-004 D4C1 projection source does not match configured source")
    if projection_request.database_path is None or _normalized_local_path(
        projection_request.database_path
    ) != _normalized_local_path(config.database_path):
        raise WorkflowError("FEISHU-004 D4C1 projection database does not match configured source")


def _require_projection_result(
    result: FeishuV2StoredProjectionResult,
) -> tuple[FeishuV2BusinessProjection, int]:
    if not isinstance(result, FeishuV2StoredProjectionResult):
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D4C1 stored projection result is invalid"
        )
    if result.plan_only or result.projection is None or result.schema_version is None:
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D4C1 requires a verified stored projection"
        )
    if (
        isinstance(result.schema_version, bool)
        or not isinstance(result.schema_version, int)
        or result.schema_version != CURRENT_SCHEMA_VERSION
    ):
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D4C1 stored projection schema version is invalid"
        )
    return result.projection, result.schema_version


def _inspect_all_schemas(
    client: FeishuClient,
    *,
    app_token: str,
    table_bindings: tuple[tuple[FeishuV2TableSchemaPlan, str], ...],
) -> tuple[FeishuV2PhysicalTableSchemaInspection, ...]:
    inspections: list[FeishuV2PhysicalTableSchemaInspection] = []
    blocked_count = 0
    for table_plan, table_id in table_bindings:
        try:
            fields = client.list_fields(
                app_token=app_token,
                table_id=table_id,
                view_id=None,
            )
            inspections.append(
                inspect_feishu_v2_physical_table_schema(fields, table_plan=table_plan)
            )
        except (
            FeishuRequestError,
            FeishuFieldIntegrityError,
            FeishuSchemaIntegrityError,
            FeishuError,
        ):
            blocked_count += 1
    if blocked_count or len(inspections) != len(_CANONICAL_TABLE_KEYS):
        raise FeishuV2PrimaryMigrationSchemaError(
            checked_table_count=len(table_bindings),
            blocked_table_count=(
                blocked_count or len(_CANONICAL_TABLE_KEYS) - len(inspections)
            ),
        )
    return tuple(inspections)


def _read_all_snapshots(
    client: FeishuClient,
    *,
    app_token: str,
    table_bindings: tuple[tuple[FeishuV2TableSchemaPlan, str], ...],
    inspections: Sequence[FeishuV2PhysicalTableSchemaInspection],
) -> tuple[FeishuV2ExistingTableSnapshot, ...]:
    snapshots: list[FeishuV2ExistingTableSnapshot] = []
    for inspection, (_table_plan, table_id) in zip(inspections, table_bindings, strict=True):
        records = client.list_business_records(
            app_token=app_token,
            table_id=table_id,
            primary_field_name=inspection.primary_field_name,
        )
        snapshots.append(
            FeishuV2ExistingTableSnapshot(
                table_key=inspection.table_key,
                primary_text_snapshot=FeishuV2PrimaryTextSnapshot(
                    table_key=inspection.table_key,
                    primary_field_name=inspection.primary_field_name,
                ),
                records=records.records,
            )
        )
    return tuple(snapshots)


def _build_summary(
    plan: FeishuV2PrimaryMigrationPlan,
    *,
    source_schema_version: int,
    mode: Literal["dry_run", "apply"],
    field_write_operations: int,
    record_write_operations: int,
) -> FeishuV2PrimaryMigrationSummary:
    table_summaries = tuple(
        FeishuV2PrimaryMigrationTableSummary(
            table_key=table.table_key,
            desired_record_count=table.desired_record_count,
            current_record_count=table.current_record_count,
            primary_text_field_count=table.primary_text_field_count,
            compatible_technical_key_field_count=table.compatible_technical_key_field_count,
            missing_technical_key_field_count=table.missing_technical_key_field_count,
            incompatible_technical_key_field_count=table.incompatible_technical_key_field_count,
            legacy_managed_count=table.legacy_managed_count,
            technical_key_copied_title_pending_count=table.technical_key_copied_title_pending_count,
            migrated_managed_count=table.migrated_managed_count,
            title_drift_count=table.title_drift_count,
            unmanaged_blank_count=table.unmanaged_blank_count,
            unmanaged_nonblank_count=table.unmanaged_nonblank_count,
            invalid_count=table.invalid_count,
            conflict_count=table.conflict_count,
            duplicate_managed_key_count=table.duplicate_managed_key_count,
            planned_field_create_count=table.planned_field_create_count,
            planned_record_update_count=table.planned_record_update_count,
            unchanged_count=table.unchanged_count,
            blocker_codes=table.blocker_codes,
            safety_gate="passed" if not table.blocker_codes else "blocked",
        )
        for table in plan.table_plans
    )
    return FeishuV2PrimaryMigrationSummary(
        mode=mode,
        contract_version=plan.contract_version,
        migration_version=plan.migration_version,
        source_schema_version=source_schema_version,
        table_count=plan.table_count,
        primary_text_field_count=plan.primary_text_field_count,
        compatible_technical_key_field_count=plan.compatible_technical_key_field_count,
        missing_technical_key_field_count=plan.missing_technical_key_field_count,
        incompatible_technical_key_field_count=plan.incompatible_technical_key_field_count,
        desired_record_count=plan.desired_record_count,
        current_record_count=plan.current_record_count,
        legacy_managed_count=plan.legacy_managed_count,
        technical_key_copied_title_pending_count=plan.technical_key_copied_title_pending_count,
        migrated_managed_count=plan.migrated_managed_count,
        title_drift_count=plan.title_drift_count,
        unmanaged_blank_count=plan.unmanaged_blank_count,
        unmanaged_nonblank_count=plan.unmanaged_nonblank_count,
        invalid_count=plan.invalid_count,
        conflict_count=plan.conflict_count,
        duplicate_managed_key_count=plan.duplicate_managed_key_count,
        planned_field_create_count=plan.planned_field_create_count,
        planned_record_update_count=plan.planned_record_update_count,
        unchanged_count=plan.unchanged_count,
        blocked_table_count=plan.blocked_table_count,
        blocker_codes=plan.blocker_codes,
        safety_gate=plan.safety_gate,
        plan_fingerprint=compute_feishu_v2_primary_migration_fingerprint(plan),
        authenticated=True,
        network_accessed=True,
        field_write_operations=field_write_operations,
        record_write_operations=record_write_operations,
        delete_operations=0,
        tables=table_summaries,
        plan=plan,
    )


def _expected_values(plan: FeishuV2PrimaryMigrationPlan) -> Mapping[str, int]:
    return {field_name: getattr(plan, field_name) for field_name in _PLAN_COUNT_FIELDS}


def _validate_expected_state(
    request: FeishuV2PrimaryMigrationRequest,
    plan: FeishuV2PrimaryMigrationPlan,
) -> None:
    observed = _expected_values(plan)
    mismatches: list[tuple[str, int, int]] = []
    for field_name in _ALL_EXPECTED_ARGUMENTS:
        expected = getattr(request, field_name)
        if field_name == "expected_plan_fingerprint":
            continue
        if expected is None:
            continue
        observed_name = field_name.removeprefix("expected_")
        actual = observed.get(observed_name)
        if actual is None or expected != actual:
            mismatches.append((field_name, expected, actual if actual is not None else -1))
    if mismatches:
        raise FeishuV2PrimaryMigrationExpectedStateMismatchError(tuple(mismatches))
    if (
        request.expected_plan_fingerprint
        != compute_feishu_v2_primary_migration_fingerprint(plan)
    ):
        raise FeishuV2PrimaryMigrationFingerprintMismatchError()


def _record_subplan_signature(plan: FeishuV2PrimaryMigrationPlan) -> tuple[object, ...]:
    """Return private live-state evidence used across field provisioning."""

    return tuple(
        (
            table.table_key,
            tuple(
                sorted(
                    (
                        item.record_id,
                        item.state.value,
                        item.primary_value,
                        item.technical_key_value,
                        item.managed_key,
                        item.expected_record.record_name if item.expected_record else None,
                    )
                    for item in table.records
                )
            ),
            tuple(
                (
                    item.record_id,
                    item.current_state.value,
                    item.expected_record.managed_key,
                    item.expected_record.record_name,
                )
                for item in table.planned_updates
            ),
        )
        for table in plan.table_plans
    )


def _pace(
    sleep: Callable[[float], None],
    delay_seconds: float,
    *,
    accounting: FeishuV2PrimaryMigrationPartialError | None = None,
) -> None:
    try:
        sleep(delay_seconds)
    except BaseException:
        if accounting is None:
            raise
        raise accounting from None


def _raise_mutation_boundary_error(
    *,
    error: BaseException,
    successful_field_requests: int,
    created_field_count: int,
    successful_record_requests: int,
    successful_record_count: int,
    completed_table_count: int,
    current_table_key: str,
    operation_stage: Literal["field_create", "record_update"],
) -> NoReturn:
    """Convert an exception at a mutation boundary without exposing it."""

    del error
    if successful_field_requests or successful_record_requests:
        raise FeishuV2PrimaryMigrationPartialError(
            successful_field_create_request_count=successful_field_requests,
            created_field_count=created_field_count,
            successful_record_write_request_count=successful_record_requests,
            successful_record_count=successful_record_count,
            completed_table_count=completed_table_count,
            current_table_key=current_table_key,
            operation_stage=operation_stage,
            final_reread_started=False,
        ) from None
    raise FeishuV2PrimaryMigrationError(
        "FEISHU-004 D4C1 migration mutation failed before any successful write"
    ) from None


def _require_safe_plan(plan: FeishuV2PrimaryMigrationPlan) -> None:
    validate_feishu_v2_primary_migration_plan(plan)
    if plan.safety_gate != "passed":
        raise FeishuV2PrimaryMigrationBlockedError(plan)


def _require_post_field_layout(plan: FeishuV2PrimaryMigrationPlan) -> None:
    """Require a compatible normal technical-key field before record writes."""

    if (
        plan.missing_technical_key_field_count
        or plan.incompatible_technical_key_field_count
    ):
        blocked_table_count = sum(
            bool(
                table.missing_technical_key_field_count
                or table.incompatible_technical_key_field_count
            )
            for table in plan.table_plans
        )
        raise FeishuV2PrimaryMigrationSchemaError(
            checked_table_count=plan.table_count,
            blocked_table_count=blocked_table_count,
        )


def _converged(
    plan: FeishuV2PrimaryMigrationPlan,
    *,
    before_unmanaged_blank_count: int,
    before_unmanaged_nonblank_count: int,
) -> bool:
    return (
        plan.safety_gate == "passed"
        and plan.missing_technical_key_field_count == 0
        and plan.incompatible_technical_key_field_count == 0
        and plan.legacy_managed_count == 0
        and plan.technical_key_copied_title_pending_count == 0
        and plan.title_drift_count == 0
        and plan.migrated_managed_count == plan.desired_record_count
        and plan.planned_field_create_count == 0
        and plan.planned_record_update_count == 0
        and plan.unchanged_count == plan.desired_record_count
        and plan.unmanaged_blank_count == before_unmanaged_blank_count
        and plan.unmanaged_nonblank_count == before_unmanaged_nonblank_count
        and plan.invalid_count == 0
        and plan.conflict_count == 0
        and plan.duplicate_managed_key_count == 0
        and plan.blocked_table_count == 0
    )


def run_feishu_v2_primary_migration(
    config: AppConfig,
    request: FeishuV2PrimaryMigrationRequest,
    *,
    current_utc: datetime | date | None = None,
    transport: httpx.BaseTransport | None = None,
    repository: object | None = None,
    repository_factory: RepositoryFactory | None = None,
    sleep: Callable[[float], None] = time.sleep,
    record_write_delay_seconds: float = DEFAULT_FEISHU_PRIMARY_MIGRATION_RECORD_WRITE_DELAY_SECONDS,
) -> FeishuV2PrimaryMigrationSummary:
    """Run one explicit D4C1 Dry-run or gated Apply operation."""

    validated_sleep, validated_record_write_delay_seconds = (
        validate_feishu_v2_primary_migration_pacing(
            sleep,
            record_write_delay_seconds,
        )
    )
    validate_feishu_v2_primary_migration_request(request)
    if not isinstance(config, AppConfig):
        raise WorkflowError("FEISHU-004 D4C1 requires a validated AppConfig")
    _validate_projection_source(config, request.projection_request)

    try:
        delivery_config = config.build_feishu_v2_delivery_config()
        schema_plan = build_feishu_v2_schema_plan()
        table_bindings = build_feishu_v2_table_bindings(schema_plan, delivery_config)
        client_config = build_feishu_v2_client_config(delivery_config, table_bindings[0][1])
    except (WorkflowError, FeishuError):
        raise
    except Exception:
        raise FeishuV2PrimaryMigrationError("FEISHU-004 D4C1 local configuration failed") from None

    projection_result = run_feishu_v2_stored_projection_workflow(
        request.projection_request,
        current_utc=current_utc,
        repository=repository,  # type: ignore[arg-type]
        repository_factory=repository_factory,
    )
    projection, source_schema_version = _require_projection_result(projection_result)
    app_token = delivery_config.bitable_app_token.get_secret_value()

    try:
        with FeishuClient.from_config(client_config, transport=transport) as client:
            client.get_tenant_access_token()
            schema_inspections = _inspect_all_schemas(
                client,
                app_token=app_token,
                table_bindings=table_bindings,
            )
            snapshots = _read_all_snapshots(
                client,
                app_token=app_token,
                table_bindings=table_bindings,
                inspections=schema_inspections,
            )
            plan = build_feishu_v2_primary_migration_plan(
                projection,
                schema_inspections,
                snapshots,
            )
            validate_feishu_v2_primary_migration_plan(plan)
            if request.dry_run:
                return validate_feishu_v2_primary_migration_summary(
                    _build_summary(
                        plan,
                        source_schema_version=source_schema_version,
                        mode="dry_run",
                        field_write_operations=0,
                        record_write_operations=0,
                    )
                )
            _validate_expected_state(request, plan)
            _require_safe_plan(plan)

            successful_field_requests = 0
            created_field_count = 0
            successful_record_requests = 0
            successful_record_count = 0
            completed_table_count = 0
            current_table_key: str = _CANONICAL_TABLE_KEYS[0]
            total_field_creates = plan.planned_field_create_count

            for table_plan, (_binding_plan, table_id), _inspection in zip(
                plan.table_plans,
                table_bindings,
                schema_inspections,
                strict=True,
            ):
                if not table_plan.planned_field_create_count:
                    continue
                current_table_key = table_plan.table_key
                try:
                    created_field = client.create_field(
                        app_token=app_token,
                        table_id=table_id,
                        field=build_feishu_v2_technical_key_field(),
                    )
                    if created_field.field_name != FEISHU_V2_TECHNICAL_KEY_FIELD_NAME:
                        raise FeishuSchemaIntegrityError("D4C1 created field name was invalid")
                    if created_field.type != 1 or created_field.is_primary is True:
                        raise FeishuSchemaIntegrityError("D4C1 created field type was invalid")
                except BaseException as error:
                    _raise_mutation_boundary_error(
                        error=error,
                        successful_field_requests=successful_field_requests,
                        created_field_count=created_field_count,
                        successful_record_requests=successful_record_requests,
                        successful_record_count=successful_record_count,
                        completed_table_count=completed_table_count,
                        current_table_key=current_table_key,
                        operation_stage="field_create",
                    )
                successful_field_requests += 1
                created_field_count += 1
                if successful_field_requests < total_field_creates:
                    _pace(
                        validated_sleep,
                        validated_record_write_delay_seconds,
                        accounting=FeishuV2PrimaryMigrationPartialError(
                            successful_field_create_request_count=successful_field_requests,
                            created_field_count=created_field_count,
                            successful_record_write_request_count=successful_record_requests,
                            successful_record_count=successful_record_count,
                            completed_table_count=completed_table_count,
                            current_table_key=current_table_key,
                            operation_stage="field_create",
                            final_reread_started=False,
                        ),
                    )

            try:
                post_field_schema_inspections = _inspect_all_schemas(
                    client,
                    app_token=app_token,
                    table_bindings=table_bindings,
                )
            except Exception:
                raise FeishuV2PrimaryMigrationFinalSchemaRereadError(
                    accounting=_partial_accounting(
                        successful_field_create_request_count=successful_field_requests,
                        created_field_count=created_field_count,
                        successful_record_write_request_count=successful_record_requests,
                        successful_record_count=successful_record_count,
                        completed_table_count=completed_table_count,
                        current_table_key=current_table_key,
                        operation_stage="final_schema",
                        final_reread_started=True,
                    )
                ) from None

            try:
                post_field_snapshots = _read_all_snapshots(
                    client,
                    app_token=app_token,
                    table_bindings=table_bindings,
                    inspections=post_field_schema_inspections,
                )
                post_field_plan = build_feishu_v2_primary_migration_plan(
                    projection,
                    post_field_schema_inspections,
                    post_field_snapshots,
                )
                validate_feishu_v2_primary_migration_plan(post_field_plan)
            except Exception:
                raise FeishuV2PrimaryMigrationFinalRecordRereadError(
                    accounting=_partial_accounting(
                        successful_field_create_request_count=successful_field_requests,
                        created_field_count=created_field_count,
                        successful_record_write_request_count=successful_record_requests,
                        successful_record_count=successful_record_count,
                        completed_table_count=completed_table_count,
                        current_table_key=current_table_key,
                        operation_stage="record_update",
                        final_reread_started=True,
                    )
                ) from None

            try:
                _require_post_field_layout(post_field_plan)
                _require_safe_plan(post_field_plan)
            except (
                FeishuV2PrimaryMigrationBlockedError,
                FeishuV2PrimaryMigrationSchemaError,
            ):
                if successful_field_requests or successful_record_requests:
                    raise FeishuV2PrimaryMigrationPartialError(
                        successful_field_create_request_count=successful_field_requests,
                        created_field_count=created_field_count,
                        successful_record_write_request_count=successful_record_requests,
                        successful_record_count=successful_record_count,
                        completed_table_count=completed_table_count,
                        current_table_key=current_table_key,
                        operation_stage="final_schema",
                        final_reread_started=False,
                    ) from None
                raise

            if _record_subplan_signature(post_field_plan) != _record_subplan_signature(plan):
                if successful_field_requests or successful_record_requests:
                    raise FeishuV2PrimaryMigrationPartialError(
                        successful_field_create_request_count=successful_field_requests,
                        created_field_count=created_field_count,
                        successful_record_write_request_count=successful_record_requests,
                        successful_record_count=successful_record_count,
                        completed_table_count=completed_table_count,
                        current_table_key=current_table_key,
                        operation_stage="final_schema",
                        final_reread_started=False,
                    ) from None
                raise FeishuV2PrimaryMigrationFingerprintMismatchError()

            total_updates = post_field_plan.planned_record_update_count
            update_index = 0
            for table_plan, inspection, (_binding_plan, table_id) in zip(
                post_field_plan.table_plans,
                post_field_schema_inspections,
                table_bindings,
                strict=True,
            ):
                current_table_key = table_plan.table_key
                updates = table_plan.planned_updates
                batch_size = delivery_config.write_batch_size
                for offset in range(0, len(updates), batch_size):
                    batch = updates[offset : offset + batch_size]
                    payloads = tuple(
                        action.payload(inspection.primary_field_name) for action in batch
                    )
                    try:
                        result = client.batch_update_records(
                            app_token=app_token,
                            table_id=table_id,
                            records=payloads,
                        )
                        if result.record_count != len(payloads):
                            raise FeishuRequestError(
                                "D4C1 record update response count was invalid"
                            )
                    except BaseException as error:
                        _raise_mutation_boundary_error(
                            error=error,
                            successful_field_requests=successful_field_requests,
                            created_field_count=created_field_count,
                            successful_record_requests=successful_record_requests,
                            successful_record_count=successful_record_count,
                            completed_table_count=completed_table_count,
                            current_table_key=current_table_key,
                            operation_stage="record_update",
                        )
                    successful_record_requests += 1
                    successful_record_count += len(payloads)
                    update_index += len(payloads)
                    if update_index < total_updates:
                        _pace(
                            validated_sleep,
                            validated_record_write_delay_seconds,
                            accounting=FeishuV2PrimaryMigrationPartialError(
                                successful_field_create_request_count=successful_field_requests,
                                created_field_count=created_field_count,
                                successful_record_write_request_count=successful_record_requests,
                                successful_record_count=successful_record_count,
                                completed_table_count=completed_table_count,
                                current_table_key=current_table_key,
                                operation_stage="record_update",
                                final_reread_started=False,
                            ),
                        )
                completed_table_count += 1

            try:
                final_schema_inspections = _inspect_all_schemas(
                    client,
                    app_token=app_token,
                    table_bindings=table_bindings,
                )
            except Exception:
                raise FeishuV2PrimaryMigrationFinalSchemaRereadError(
                    accounting=_partial_accounting(
                        successful_field_create_request_count=successful_field_requests,
                        created_field_count=created_field_count,
                        successful_record_write_request_count=successful_record_requests,
                        successful_record_count=successful_record_count,
                        completed_table_count=completed_table_count,
                        current_table_key=current_table_key,
                        operation_stage="final_schema",
                        final_reread_started=True,
                    )
                ) from None
            try:
                final_snapshots = _read_all_snapshots(
                    client,
                    app_token=app_token,
                    table_bindings=table_bindings,
                    inspections=final_schema_inspections,
                )
            except Exception:
                raise FeishuV2PrimaryMigrationFinalRecordRereadError(
                    accounting=_partial_accounting(
                        successful_field_create_request_count=successful_field_requests,
                        created_field_count=created_field_count,
                        successful_record_write_request_count=successful_record_requests,
                        successful_record_count=successful_record_count,
                        completed_table_count=completed_table_count,
                        current_table_key=current_table_key,
                        operation_stage="record_update",
                        final_reread_started=True,
                    )
                ) from None
            try:
                final_plan = build_feishu_v2_primary_migration_plan(
                    projection,
                    final_schema_inspections,
                    final_snapshots,
                )
                validate_feishu_v2_primary_migration_plan(final_plan)
                if not _converged(
                    final_plan,
                    before_unmanaged_blank_count=plan.unmanaged_blank_count,
                    before_unmanaged_nonblank_count=plan.unmanaged_nonblank_count,
                ):
                    raise FeishuV2PrimaryMigrationConvergenceError(
                        accounting=_partial_accounting(
                            successful_field_create_request_count=successful_field_requests,
                            created_field_count=created_field_count,
                            successful_record_write_request_count=successful_record_requests,
                            successful_record_count=successful_record_count,
                            completed_table_count=completed_table_count,
                            current_table_key=current_table_key,
                            operation_stage="record_update",
                            final_reread_started=True,
                        )
                    )
            except FeishuV2PrimaryMigrationConvergenceError:
                raise
            except Exception:
                raise FeishuV2PrimaryMigrationConvergenceError(
                    accounting=_partial_accounting(
                        successful_field_create_request_count=successful_field_requests,
                        created_field_count=created_field_count,
                        successful_record_write_request_count=successful_record_requests,
                        successful_record_count=successful_record_count,
                        completed_table_count=completed_table_count,
                        current_table_key=current_table_key,
                        operation_stage="record_update",
                        final_reread_started=True,
                    )
                ) from None
            return validate_feishu_v2_primary_migration_summary(
                _build_summary(
                    final_plan,
                    source_schema_version=source_schema_version,
                    mode="apply",
                    field_write_operations=successful_field_requests,
                    record_write_operations=successful_record_requests,
                )
            )
    except (
        FeishuV2PrimaryMigrationError,
        FeishuRequestError,
        FeishuFieldIntegrityError,
        FeishuSchemaIntegrityError,
        FeishuSourceValidationError,
    ):
        raise
    except Exception:
        raise FeishuV2PrimaryMigrationError(
            "FEISHU-004 D4C1 migration operation failed"
        ) from None


def format_feishu_v2_primary_migration_summary(
    summary: FeishuV2PrimaryMigrationSummary,
) -> str:
    """Format only safe counts, canonical keys, and operation states."""

    validate_feishu_v2_primary_migration_summary(summary)
    lines = [
        "FEISHU-004 D4C1 Primary Text migration complete:",
        f"mode={summary.mode}",
        f"contract_version={summary.contract_version}",
        f"migration_version={summary.migration_version}",
        f"source_schema_version={summary.source_schema_version}",
        f"table_count={summary.table_count}",
        f"primary_text_field_count={summary.primary_text_field_count}",
        f"compatible_technical_key_field_count={summary.compatible_technical_key_field_count}",
        f"missing_technical_key_field_count={summary.missing_technical_key_field_count}",
        f"incompatible_technical_key_field_count={summary.incompatible_technical_key_field_count}",
        f"desired_record_count={summary.desired_record_count}",
        f"current_record_count={summary.current_record_count}",
        f"legacy_managed_count={summary.legacy_managed_count}",
        "technical_key_copied_title_pending_count="
        f"{summary.technical_key_copied_title_pending_count}",
        f"migrated_managed_count={summary.migrated_managed_count}",
        f"title_drift_count={summary.title_drift_count}",
        f"unmanaged_blank_count={summary.unmanaged_blank_count}",
        f"unmanaged_nonblank_count={summary.unmanaged_nonblank_count}",
        f"invalid_count={summary.invalid_count}",
        f"conflict_count={summary.conflict_count}",
        f"duplicate_managed_key_count={summary.duplicate_managed_key_count}",
        f"planned_field_create_count={summary.planned_field_create_count}",
        f"planned_record_update_count={summary.planned_record_update_count}",
        f"unchanged_count={summary.unchanged_count}",
        f"blocked_table_count={summary.blocked_table_count}",
        f"blocker_codes={','.join(summary.blocker_codes) or 'none'}",
        f"safety_gate={summary.safety_gate}",
        f"plan_fingerprint={summary.plan_fingerprint}",
        f"authenticated={str(summary.authenticated).lower()}",
        f"network_accessed={str(summary.network_accessed).lower()}",
        f"field_write_operations={summary.field_write_operations}",
        f"record_write_operations={summary.record_write_operations}",
        f"delete_operations={summary.delete_operations}",
        "",
    ]
    for table in summary.tables:
        lines.extend(
            (
                f"table_key={table.table_key}",
                f"desired_record_count={table.desired_record_count}",
                f"current_record_count={table.current_record_count}",
                f"primary_text_field_count={table.primary_text_field_count}",
                "compatible_technical_key_field_count="
                f"{table.compatible_technical_key_field_count}",
                "missing_technical_key_field_count="
                f"{table.missing_technical_key_field_count}",
                "incompatible_technical_key_field_count="
                f"{table.incompatible_technical_key_field_count}",
                f"legacy_managed_count={table.legacy_managed_count}",
                "technical_key_copied_title_pending_count="
                f"{table.technical_key_copied_title_pending_count}",
                f"migrated_managed_count={table.migrated_managed_count}",
                f"title_drift_count={table.title_drift_count}",
                f"unmanaged_blank_count={table.unmanaged_blank_count}",
                f"unmanaged_nonblank_count={table.unmanaged_nonblank_count}",
                f"invalid_count={table.invalid_count}",
                f"conflict_count={table.conflict_count}",
                f"duplicate_managed_key_count={table.duplicate_managed_key_count}",
                f"planned_field_create_count={table.planned_field_create_count}",
                f"planned_record_update_count={table.planned_record_update_count}",
                f"unchanged_count={table.unchanged_count}",
                f"blocker_codes={','.join(table.blocker_codes) or 'none'}",
                f"safety_gate={table.safety_gate}",
                "",
            )
        )
    return "\n".join(lines).rstrip()


__all__ = [
    "DEFAULT_FEISHU_PRIMARY_MIGRATION_RECORD_WRITE_DELAY_SECONDS",
    "FeishuV2PrimaryMigrationBlockedError",
    "FeishuV2PrimaryMigrationConvergenceError",
    "FeishuV2PrimaryMigrationError",
    "FeishuV2PrimaryMigrationExpectedStateMismatchError",
    "FeishuV2PrimaryMigrationFinalRecordRereadError",
    "FeishuV2PrimaryMigrationFinalSchemaRereadError",
    "FeishuV2PrimaryMigrationFingerprintMismatchError",
    "FeishuV2PrimaryMigrationPartialError",
    "FeishuV2PrimaryMigrationRequest",
    "FeishuV2PrimaryMigrationRequestError",
    "FeishuV2PrimaryMigrationSchemaError",
    "FeishuV2PrimaryMigrationSummary",
    "FeishuV2PrimaryMigrationTableSummary",
    "compute_feishu_v2_primary_migration_fingerprint",
    "format_feishu_v2_primary_migration_summary",
    "run_feishu_v2_primary_migration",
    "validate_feishu_v2_primary_migration_request",
    "validate_feishu_v2_primary_migration_pacing",
    "validate_feishu_v2_primary_migration_summary",
]

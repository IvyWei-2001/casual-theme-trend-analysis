"""FEISHU-004 Phase D3B2 gated five-table business-record Apply.

The Apply boundary is deliberately separate from the accepted D3B1 read-only
workflow.  It reuses the D1 stored projection, D2A schema inspection, C2 pure
reconciliation, and the already verified Feishu record batch endpoints.  No
delete operation is modeled or exposed.  Private identifiers and cell values
remain inside the workflow and fingerprint construction; public results keep
only the approved aggregate counts and the final SHA-256 fingerprint.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
from typing import Final, Literal, NoReturn

import httpx

from ..config import AppConfig
from ..feishu.business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
)
from ..feishu.business_projection import (
    FeishuV2BusinessProjection,
    FeishuV2ProjectedRecord,
    is_valid_feishu_v2_managed_key,
)
from ..feishu.business_reconciliation import (
    FeishuV2BusinessReconciliationPlan,
    FeishuV2ExistingTableSnapshot,
    FeishuV2PlannedCreate,
    FeishuV2PlannedUpdate,
    FeishuV2PrimaryTextSnapshot,
    FeishuV2TableReconciliationPlan,
    build_feishu_v2_primary_display_reconciliation_plan,
    normalize_feishu_v2_existing_record,
    require_feishu_v2_reconciliation_safe_to_apply,
    validate_feishu_v2_business_reconciliation_plan,
    validate_feishu_v2_planned_create,
    validate_feishu_v2_planned_update,
)
from ..feishu.business_schema import FeishuV2TableSchemaPlan, build_feishu_v2_schema_plan
from ..feishu.client import FeishuClient
from ..feishu.errors import (
    FeishuConfigurationError,
    FeishuError,
    FeishuFieldIntegrityError,
    FeishuRequestError,
    FeishuSchemaIntegrityError,
    FeishuSyncIntegrityError,
)
from ..feishu.primary_migration import (
    FeishuV2PhysicalTableSchemaInspection,
    inspect_feishu_v2_physical_table_schema,
)
from ..storage import CURRENT_SCHEMA_VERSION
from .feishu_v2_projection import (
    FeishuV2StoredProjectionRequest,
    FeishuV2StoredProjectionResult,
    FeishuV2StoredProjectionWorkflowError,
    run_feishu_v2_stored_projection_workflow,
)
from .feishu_v2_readonly_preflight import (
    FeishuV2ReadOnlyPreflightError,
    build_feishu_v2_client_config,
    build_feishu_v2_table_bindings,
)

_CANONICAL_TABLE_KEYS: Final[tuple[str, ...]] = tuple(
    table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
_CANONICAL_TABLE_KEY_SET: Final[frozenset[str]] = frozenset(_CANONICAL_TABLE_KEYS)
_RECONCILIATION_BLOCKER_CODES: Final[tuple[str, ...]] = (
    "duplicate_managed_keys",
    "stale_managed_records",
)
DEFAULT_FEISHU_V2_RECORD_WRITE_DELAY_SECONDS: Final[float] = 0.5
_PLAN_FINGERPRINT_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}$")
_PLAN_COUNT_FIELDS: Final[tuple[str, ...]] = (
    "desired_record_count",
    "current_record_count",
    "managed_record_count",
    "unmanaged_blank_count",
    "unmanaged_nonblank_count",
    "duplicate_managed_key_group_count",
    "stale_managed_record_count",
    "create_count",
    "update_count",
    "unchanged_count",
    "changed_field_count",
    "blocked_table_count",
)
ApplyOperationKind = Literal["update", "create"]
ApplyOperationStage = Literal["record_update", "record_create"]
ApplySafetyGateResult = Literal["passed"]


class FeishuV2RecordApplyError(FeishuError):
    """Base class for sanitized D3B2 Apply failures."""


class FeishuV2RecordApplyRequestError(FeishuV2RecordApplyError):
    """Raised when the explicit D3B2 request or expected state is invalid."""


class FeishuV2RecordApplySchemaError(
    FeishuV2RecordApplyError,
    FeishuSchemaIntegrityError,
):
    """Raised after the complete five-table schema gate finds a blocker."""

    def __init__(self, *, checked_table_count: int, blocked_table_count: int) -> None:
        safe_checked = _safe_non_negative_count(checked_table_count)
        safe_blocked = _safe_non_negative_count(blocked_table_count)
        self.checked_table_count = safe_checked
        self.blocked_table_count = safe_blocked
        super().__init__(
            "FEISHU-004 D3B2 schema preflight blocked business-record Apply; "
            f"checked_table_count={safe_checked}; blocked_table_count={safe_blocked}"
        )


class FeishuV2RecordApplyExpectedStateMismatchError(FeishuV2RecordApplyError):
    """Raised when an operator-supplied aggregate count does not match the plan."""

    def __init__(self, mismatches: tuple[tuple[str, int, int], ...]) -> None:
        safe_mismatches = tuple(
            (label, expected, observed)
            for label, expected, observed in mismatches
            if label in _EXPECTED_COUNT_LABELS
            and _is_non_negative_integer(expected)
            and _is_non_negative_integer(observed)
        )
        self.mismatches = safe_mismatches
        labels = ",".join(label for label, _expected, _observed in safe_mismatches)
        super().__init__(
            "FEISHU-004 D3B2 expected state mismatch; "
            f"fields={labels or 'invalid'}; rerun dry-run before Apply"
        )


class FeishuV2RecordApplyFingerprintMismatchError(FeishuV2RecordApplyError):
    """Raised when the live plan differs from the explicitly approved plan."""

    def __init__(self) -> None:
        super().__init__(
            "FEISHU-004 D3B2 plan fingerprint mismatch; "
            "rerun Dry-run before Apply"
        )


class FeishuV2RecordApplyPartialError(FeishuV2RecordApplyError):
    """Raised after one or more mutation requests succeed and a later one fails."""

    _ALLOWED_TABLE_KEYS = frozenset(_CANONICAL_TABLE_KEYS)
    _ALLOWED_STAGES = frozenset({"record_update", "record_create"})

    def __init__(
        self,
        *,
        successful_write_request_count: object,
        successful_record_count: object,
        completed_table_count: object,
        current_table_key: object,
        operation_stage: object,
        final_reread_started: object = False,
    ) -> None:
        safe_request_count = _safe_non_negative_count(successful_write_request_count)
        safe_record_count = _safe_non_negative_count(successful_record_count)
        safe_completed_table_count = _safe_non_negative_count(
            completed_table_count,
            maximum=len(_CANONICAL_TABLE_KEYS),
        )
        safe_table_key = (
            current_table_key
            if type(current_table_key) is str and current_table_key in self._ALLOWED_TABLE_KEYS
            else "<invalid>"
        )
        safe_stage = (
            operation_stage
            if type(operation_stage) is str and operation_stage in self._ALLOWED_STAGES
            else "<invalid>"
        )
        safe_final_reread = (
            final_reread_started if type(final_reread_started) is bool else "<invalid>"
        )
        self.successful_write_request_count = safe_request_count
        self.successful_record_count = safe_record_count
        self.completed_table_count = safe_completed_table_count
        self.current_table_key = safe_table_key
        self.operation_stage = safe_stage
        self.final_reread_started = safe_final_reread
        super().__init__(
            "FEISHU-004 D3B2 Apply stopped after partial writes; "
            "rerun Dry-run before any later Apply; "
            f"successful_write_request_count={safe_request_count}; "
            f"successful_record_count={safe_record_count}; "
            f"completed_table_count={safe_completed_table_count}; "
            f"current_table_key={safe_table_key}; operation_stage={safe_stage}; "
            f"final_reread_started={str(safe_final_reread).lower()}"
        )


class FeishuV2RecordApplyFinalRereadError(FeishuV2RecordApplyError):
    """Raised when the complete post-write table reread cannot finish."""

    def __init__(self) -> None:
        super().__init__(
            "FEISHU-004 D3B2 final record reread failed; "
            "rerun Dry-run before any later Apply"
        )


class FeishuV2RecordApplyConvergenceError(FeishuV2RecordApplyError):
    """Raised when the final reread does not converge to the desired plan."""

    def __init__(self) -> None:
        super().__init__(
            "FEISHU-004 D3B2 final convergence verification failed; "
            "rerun Dry-run before any later Apply"
        )


_EXPECTED_COUNT_LABELS: Final[frozenset[str]] = frozenset(
    {
        "desired_record_count",
        "current_record_count",
        "create_count",
        "update_count",
        "unchanged_count",
    }
)


def _is_non_negative_integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _safe_non_negative_count(value: object, *, maximum: int | None = None) -> int | str:
    if (
        _is_non_negative_integer(value)
        and (maximum is None or value <= maximum)  # type: ignore[operator]
    ):
        return value  # type: ignore[return-value]
    return "<invalid>"


def is_valid_feishu_v2_plan_fingerprint(value: object) -> bool:
    """Return whether a value is the public lowercase SHA-256 form."""

    return isinstance(value, str) and _PLAN_FINGERPRINT_PATTERN.fullmatch(value) is not None


def _fingerprint_value(value: object) -> object:
    """Encode private supported values with explicit types for stable hashing."""

    if value is None:
        return {"type": "null", "value": None}
    if isinstance(value, bool):
        return {"type": "boolean", "value": value}
    if isinstance(value, str):
        return {"type": "string", "value": value}
    if type(value) is date:
        return {"type": "date", "value": value.isoformat()}
    if isinstance(value, datetime):
        return {"type": "datetime", "value": value.isoformat()}
    if isinstance(value, int):
        return {"type": "integer", "value": value}
    if isinstance(value, float):
        if not math.isfinite(value):
            raise FeishuSyncIntegrityError("FEISHU-004 D3B2 fingerprint value is not finite")
        return {"type": "float", "value": value.hex()}
    if isinstance(value, Mapping):
        return {
            "type": "mapping",
            "items": [
                [_fingerprint_value(key), _fingerprint_value(item)]
                for key, item in value.items()
            ],
        }
    if isinstance(value, tuple):
        return {"type": "tuple", "items": [_fingerprint_value(item) for item in value]}
    if isinstance(value, list):
        return {"type": "list", "items": [_fingerprint_value(item) for item in value]}
    raise FeishuSyncIntegrityError("FEISHU-004 D3B2 fingerprint value is unsupported")


def _fingerprint_record(record: FeishuV2ProjectedRecord) -> dict[str, object]:
    return {
        "table_key": record.table_key,
        "record_type": _fingerprint_value(record.record_type),
        "source_identity": _fingerprint_value(record.source_identity),
        "managed_key": record.managed_key,
        "record_name": record.record_name,
        "fields": _fingerprint_value(record.fields),
    }


def _fingerprint_create(action: FeishuV2PlannedCreate) -> dict[str, object]:
    return {
        "kind": "create",
        "desired_record": _fingerprint_record(action.desired_record),
    }


def _fingerprint_update(action: FeishuV2PlannedUpdate) -> dict[str, object]:
    return {
        "kind": "update",
        "record_id": action.record_id,
        "desired_record": _fingerprint_record(action.desired_record),
        "changed_fields": _fingerprint_value(action.changed_fields),
        "record_name_value": _fingerprint_value(action.record_name_value),
    }


def _fingerprint_table_plan(
    plan: FeishuV2TableReconciliationPlan,
) -> dict[str, object]:
    table_plan = plan
    return {
        "table_key": table_plan.table_key,
        "counts": {
            field_name: getattr(table_plan, field_name)
            for field_name in _PLAN_COUNT_FIELDS[:-1]
        },
        "blocker_codes": list(table_plan.blocker_codes),
        "stale_record_policy": table_plan.stale_record_policy,
        "is_safe_to_apply": table_plan.is_safe_to_apply,
        "actions": [
            *(_fingerprint_update(action) for action in table_plan.planned_updates),
            *(_fingerprint_create(action) for action in table_plan.planned_creates),
        ],
    }


def compute_feishu_v2_plan_fingerprint(
    plan: FeishuV2BusinessReconciliationPlan,
) -> str:
    """Hash the complete private canonical reconciliation plan.

    The returned digest is the only value from this private document that may
    be printed.  Action lists intentionally preserve update-before-create
    order and include private managed keys, update targets, fields, and values.
    """

    validated_plan = validate_feishu_v2_business_reconciliation_plan(plan)
    document = {
        "contract_version": validated_plan.contract_version,
        "managed_key_version": validated_plan.managed_key_version,
        "storage_layout": validated_plan.storage_layout,
        "aggregate_counts": {
            field_name: getattr(validated_plan, field_name)
            for field_name in _PLAN_COUNT_FIELDS
        },
        "blocker_codes": list(validated_plan.blocker_codes),
        "is_safe_to_apply": validated_plan.is_safe_to_apply,
        "table_plans": [
            _fingerprint_table_plan(table_plan)
            for table_plan in validated_plan.table_plans
        ],
    }
    try:
        encoded = json.dumps(
            document,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise FeishuSyncIntegrityError(
            "FEISHU-004 D3B2 reconciliation fingerprint construction failed"
        ) from None
    return sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2RecordApplyRequest:
    """Explicit Apply request with all required expected-state gates."""

    projection_request: FeishuV2StoredProjectionRequest
    expected_plan_fingerprint: str
    expected_desired_record_count: int
    expected_current_record_count: int
    expected_create_count: int
    expected_update_count: int
    expected_unchanged_count: int

    def __post_init__(self) -> None:
        validate_feishu_v2_record_apply_request(self)

    def __repr__(self) -> str:
        return (
            "FeishuV2RecordApplyRequest("
            "expected_plan_fingerprint_configured="
            f"{is_valid_feishu_v2_plan_fingerprint(self.expected_plan_fingerprint)!r}, "
            f"expected_desired_record_count={self.expected_desired_record_count!r}, "
            f"expected_current_record_count={self.expected_current_record_count!r}, "
            f"expected_create_count={self.expected_create_count!r}, "
            f"expected_update_count={self.expected_update_count!r}, "
            f"expected_unchanged_count={self.expected_unchanged_count!r})"
        )


def validate_feishu_v2_record_apply_request(
    value: object,
) -> FeishuV2RecordApplyRequest:
    """Validate Apply mode before any configuration, database, or network work."""

    if type(value) is not FeishuV2RecordApplyRequest:
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 Apply request is invalid"
        )
    request = value
    if not isinstance(request.projection_request, FeishuV2StoredProjectionRequest):
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 Apply projection request is invalid"
        )
    if request.projection_request.plan_only:
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 Apply requires a stored projection read"
        )
    if not is_valid_feishu_v2_plan_fingerprint(request.expected_plan_fingerprint):
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 expected plan fingerprint is invalid"
        )
    if any(
        not _is_non_negative_integer(getattr(request, field_name))
        for field_name in (
            "expected_desired_record_count",
            "expected_current_record_count",
            "expected_create_count",
            "expected_update_count",
            "expected_unchanged_count",
        )
    ):
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 expected record counts are invalid"
        )
    return request


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableRecordApplySummary:
    """Sanitized final counts for one canonical table."""

    table_key: str
    desired_record_count: int
    current_record_count: int
    managed_record_count: int
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    invalid_key_count: int
    create_count: int
    update_count: int
    unchanged_count: int
    stale_managed_record_count: int
    duplicate_managed_key_count: int
    blocker_codes: tuple[str, ...]
    safety_gate_result: ApplySafetyGateResult
    created_count: int
    updated_count: int

    def __post_init__(self) -> None:
        validate_feishu_v2_table_record_apply_summary(self)

    def __repr__(self) -> str:
        return (
            "FeishuV2TableRecordApplySummary("
            f"table_key={self.table_key!r}, "
            f"desired_record_count={self.desired_record_count!r}, "
            f"current_record_count={self.current_record_count!r}, "
            f"create_count={self.create_count!r}, update_count={self.update_count!r}, "
            f"unchanged_count={self.unchanged_count!r}, "
            f"created_count={self.created_count!r}, updated_count={self.updated_count!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2RecordApplySummary:
    """Sanitized successful D3B2 result with private plans retained for tests."""

    mode: Literal["apply"]
    contract_version: str
    source_schema_version: int
    table_count: int
    plan_fingerprint: str
    desired_record_count: int
    current_record_count: int
    managed_record_count: int
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    invalid_key_count: int
    create_count: int
    update_count: int
    unchanged_count: int
    stale_managed_record_count: int
    duplicate_managed_key_count: int
    blocked_table_count: int
    blocker_codes: tuple[str, ...]
    safety_gate_result: ApplySafetyGateResult
    authenticated: bool
    network_accessed: bool
    field_write_operations: int
    record_write_operations: int
    written_record_count: int
    delete_operations: int
    planned_create_count: int
    planned_update_count: int
    planned_unchanged_count: int
    created_count: int
    updated_count: int
    tables: tuple[FeishuV2TableRecordApplySummary, ...]
    reconciliation_plan: FeishuV2BusinessReconciliationPlan = field(repr=False)
    final_reconciliation_plan: FeishuV2BusinessReconciliationPlan = field(repr=False)

    def __post_init__(self) -> None:
        validate_feishu_v2_record_apply_summary(self)

    @property
    def table_summaries(self) -> tuple[FeishuV2TableRecordApplySummary, ...]:
        return self.tables

    def __repr__(self) -> str:
        return (
            "FeishuV2RecordApplySummary("
            f"mode={self.mode!r}, plan_fingerprint=<sha256>, "
            f"table_count={self.table_count!r}, "
            f"planned_create_count={self.planned_create_count!r}, "
            f"planned_update_count={self.planned_update_count!r}, "
            f"created_count={self.created_count!r}, updated_count={self.updated_count!r}, "
            f"written_record_count={self.written_record_count!r})"
        )


def validate_feishu_v2_table_record_apply_summary(
    value: object,
) -> FeishuV2TableRecordApplySummary:
    if type(value) is not FeishuV2TableRecordApplySummary:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table result is invalid")
    table = value
    if table.table_key not in _CANONICAL_TABLE_KEY_SET:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table result is invalid")
    count_fields = (
        "desired_record_count",
        "current_record_count",
        "managed_record_count",
        "unmanaged_blank_count",
        "unmanaged_nonblank_count",
        "invalid_key_count",
        "create_count",
        "update_count",
        "unchanged_count",
        "stale_managed_record_count",
        "duplicate_managed_key_count",
        "created_count",
        "updated_count",
    )
    if any(not _is_non_negative_integer(getattr(table, field_name)) for field_name in count_fields):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table result counts are invalid")
    if table.current_record_count != (
        table.managed_record_count
        + table.unmanaged_blank_count
        + table.unmanaged_nonblank_count
    ):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table result accounting is invalid")
    if table.invalid_key_count != 0 or table.stale_managed_record_count != 0:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table result did not converge")
    if table.duplicate_managed_key_count != 0 or table.blocker_codes:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table result did not converge")
    if table.safety_gate_result != "passed":
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table safety state is invalid")
    if table.desired_record_count != table.unchanged_count:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table unchanged count is invalid")
    return table


def validate_feishu_v2_record_apply_summary(
    value: object,
) -> FeishuV2RecordApplySummary:
    if type(value) is not FeishuV2RecordApplySummary:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result is invalid")
    summary = value
    if summary.mode != "apply" or summary.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result contract is invalid")
    if summary.source_schema_version != CURRENT_SCHEMA_VERSION or summary.table_count != 5:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result schema is invalid")
    if not is_valid_feishu_v2_plan_fingerprint(summary.plan_fingerprint):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result fingerprint is invalid")
    if not isinstance(summary.tables, tuple) or tuple(
        table.table_key for table in summary.tables
    ) != _CANONICAL_TABLE_KEYS:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result table order is invalid")
    for table in summary.tables:
        validate_feishu_v2_table_record_apply_summary(table)
    count_fields = (
        "desired_record_count",
        "current_record_count",
        "managed_record_count",
        "unmanaged_blank_count",
        "unmanaged_nonblank_count",
        "invalid_key_count",
        "create_count",
        "update_count",
        "unchanged_count",
        "stale_managed_record_count",
        "duplicate_managed_key_count",
        "blocked_table_count",
        "field_write_operations",
        "record_write_operations",
        "written_record_count",
        "delete_operations",
        "planned_create_count",
        "planned_update_count",
        "planned_unchanged_count",
        "created_count",
        "updated_count",
    )
    if any(
        not _is_non_negative_integer(getattr(summary, field_name))
        for field_name in count_fields
    ):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result counts are invalid")
    if (
        summary.invalid_key_count != 0
        or summary.stale_managed_record_count != 0
        or summary.duplicate_managed_key_count != 0
        or summary.blocked_table_count != 0
        or summary.blocker_codes
        or summary.safety_gate_result != "passed"
        or summary.field_write_operations != 0
        or summary.delete_operations != 0
    ):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result did not converge")
    if summary.authenticated is not True or summary.network_accessed is not True:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result access state is invalid")
    if summary.current_record_count != (
        summary.managed_record_count
        + summary.unmanaged_blank_count
        + summary.unmanaged_nonblank_count
    ):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result accounting is invalid")
    if summary.desired_record_count != summary.unchanged_count:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result unchanged count is invalid")
    if summary.created_count != sum(table.created_count for table in summary.tables):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result create accounting is invalid")
    if summary.updated_count != sum(table.updated_count for table in summary.tables):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result update accounting is invalid")
    if summary.planned_create_count != summary.reconciliation_plan.create_count:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result plan accounting is invalid")
    if summary.planned_update_count != summary.reconciliation_plan.update_count:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result plan accounting is invalid")
    if summary.planned_unchanged_count != summary.reconciliation_plan.unchanged_count:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result plan accounting is invalid")
    validate_feishu_v2_business_reconciliation_plan(summary.reconciliation_plan)
    validate_feishu_v2_business_reconciliation_plan(summary.final_reconciliation_plan)
    if compute_feishu_v2_plan_fingerprint(summary.reconciliation_plan) != summary.plan_fingerprint:
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 result fingerprint is inconsistent")
    return summary


def _normalized_local_path(path: Path) -> str:
    return os.path.normcase(str(path.expanduser().resolve(strict=False)))


def _validate_projection_source(
    config: AppConfig,
    projection_request: FeishuV2StoredProjectionRequest,
) -> None:
    if projection_request.scope_name != config.sensor_tower_scope_name:
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 projection source does not match configured source"
        )
    if projection_request.database_path is None:
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 projection database does not match configured source"
        )
    try:
        request_path = _normalized_local_path(projection_request.database_path)
        configured_path = _normalized_local_path(config.database_path)
    except (OSError, RuntimeError, ValueError):
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 projection database does not match configured source"
        ) from None
    if request_path != configured_path:
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 projection database does not match configured source"
        )


def _require_projection_result(
    result: FeishuV2StoredProjectionResult,
) -> FeishuV2BusinessProjection:
    if not isinstance(result, FeishuV2StoredProjectionResult):
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D3B2 stored projection result is invalid"
        )
    if result.plan_only or result.projection is None:
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D3B2 requires a verified stored projection"
        )
    if result.schema_version != CURRENT_SCHEMA_VERSION:
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D3B2 stored projection schema version is invalid"
        )
    return result.projection


def _run_complete_schema_preflight(
    client: FeishuClient,
    *,
    app_token: str,
    table_bindings: tuple[tuple[FeishuV2TableSchemaPlan, str], ...],
) -> tuple[FeishuV2PhysicalTableSchemaInspection, ...]:
    inspections: list[FeishuV2PhysicalTableSchemaInspection] = []
    blocked_count = 0
    request_failure_count = 0
    for table_plan, table_id in table_bindings:
        try:
            fields = client.list_fields(
                app_token=app_token,
                table_id=table_id,
                view_id=None,
            )
            inspection = inspect_feishu_v2_physical_table_schema(
                fields,
                table_plan=table_plan,
            )
        except (
            FeishuSchemaIntegrityError,
            FeishuFieldIntegrityError,
            FeishuV2ReadOnlyPreflightError,
        ):
            blocked_count += 1
            continue
        except FeishuRequestError:
            request_failure_count += 1
            continue
        except FeishuError:
            request_failure_count += 1
            continue
        if not inspection.schema_complete_and_compatible:
            blocked_count += 1
        inspections.append(inspection)
    if request_failure_count:
        raise FeishuV2RecordApplyError(
            "FEISHU-004 D3B2 schema preflight request failed"
        )
    if blocked_count or len(inspections) != len(_CANONICAL_TABLE_KEYS):
        raise FeishuV2RecordApplySchemaError(
            checked_table_count=len(table_bindings),
            blocked_table_count=blocked_count,
        )
    return tuple(inspections)


def _read_existing_table(
    client: FeishuClient,
    *,
    app_token: str,
    table_id: str,
    schema_inspection: FeishuV2PhysicalTableSchemaInspection,
) -> FeishuV2ExistingTableSnapshot:
    records = client.list_business_records(
        app_token=app_token,
        table_id=table_id,
        primary_field_name=schema_inspection.primary_field_name,
    )
    return FeishuV2ExistingTableSnapshot(
        table_key=schema_inspection.table_plan.key,
        primary_text_snapshot=FeishuV2PrimaryTextSnapshot(
            table_key=schema_inspection.table_plan.key,
            primary_field_name=schema_inspection.primary_field_name,
        ),
        records=records.records,
    )


def _read_all_tables(
    client: FeishuClient,
    *,
    app_token: str,
    table_bindings: tuple[tuple[FeishuV2TableSchemaPlan, str], ...],
    schema_inspections: tuple[FeishuV2PhysicalTableSchemaInspection, ...],
) -> tuple[FeishuV2ExistingTableSnapshot, ...]:
    if len(table_bindings) != len(_CANONICAL_TABLE_KEYS) or len(schema_inspections) != len(
        _CANONICAL_TABLE_KEYS
    ):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 table read set is invalid")
    return tuple(
        _read_existing_table(
            client,
            app_token=app_token,
            table_id=table_id,
            schema_inspection=schema_inspection,
        )
        for schema_inspection, (_table_plan, table_id) in zip(
            schema_inspections,
            table_bindings,
            strict=True,
        )
    )


def _revalidate_plan_actions(plan: FeishuV2BusinessReconciliationPlan) -> None:
    validate_feishu_v2_business_reconciliation_plan(plan)
    for table_plan in plan.table_plans:
        for update_action in table_plan.planned_updates:
            validate_feishu_v2_planned_update(update_action)
            if not is_valid_feishu_v2_managed_key(
                update_action.desired_record.managed_key,
                expected_table_key=table_plan.table_key,
            ):
                raise FeishuV2RecordApplyError(
                    "FEISHU-004 D3B2 planned update managed key is invalid"
                )
        for create_action in table_plan.planned_creates:
            validate_feishu_v2_planned_create(create_action)
            if not is_valid_feishu_v2_managed_key(
                create_action.desired_record.managed_key,
                expected_table_key=table_plan.table_key,
            ):
                raise FeishuV2RecordApplyError(
                    "FEISHU-004 D3B2 planned create managed key is invalid"
                )


def _create_payload(
    action: FeishuV2PlannedCreate,
    *,
    primary_field_name: str,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> dict[str, object]:
    primary_value = (
        action.desired_record.record_name
        if storage_layout == "primary_display"
        else action.desired_record.managed_key
    )
    fields: dict[str, object] = {primary_field_name: primary_value}
    if storage_layout == "primary_display":
        fields["technical_key"] = action.desired_record.managed_key
    fields.update(
        {
            field_name: value
            for field_name, value in action.desired_record.fields.items()
            if value is not None
        }
    )
    return {"fields": fields}


def _update_payload(
    action: FeishuV2PlannedUpdate,
    *,
    primary_field_name: str | None = None,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> dict[str, object]:
    fields = dict(action.changed_fields)
    if storage_layout == "primary_display" and action.record_name_value is not None:
        if primary_field_name is None:
            raise FeishuV2RecordApplyError(
                "FEISHU-004 D3B2 migrated update primary field is invalid"
            )
        fields = {primary_field_name: action.record_name_value, **fields}
    return {
        "record_id": action.record_id,
        "fields": fields,
    }


def _chunks(
    values: Sequence[dict[str, object]],
    batch_size: int,
) -> tuple[tuple[dict[str, object], ...], ...]:
    if not _is_non_negative_integer(batch_size) or batch_size <= 0:
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 configured record batch size is invalid"
        )
    return tuple(
        tuple(values[index : index + batch_size])
        for index in range(0, len(values), batch_size)
    )


def _validate_record_write_pacing(
    sleep: object,
    write_delay_seconds: object,
) -> float:
    if not callable(sleep):
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 record write sleep is not callable"
        )
    if isinstance(write_delay_seconds, bool) or not isinstance(
        write_delay_seconds, (int, float)
    ):
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 record write delay must be an int or float"
        )
    try:
        delay = float(write_delay_seconds)
    except (OverflowError, TypeError, ValueError):
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 record write delay is invalid"
        ) from None
    if not math.isfinite(delay) or delay < 0:
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 record write delay must be finite and non-negative"
        )
    return delay


@dataclass(frozen=True, slots=True, repr=False)
class _WriteOperation:
    table_key: str
    table_id: str = field(repr=False)
    operation: ApplyOperationKind
    primary_field_name: str = field(repr=False)
    records: tuple[dict[str, object], ...] = field(repr=False)

    @property
    def stage(self) -> ApplyOperationStage:
        return "record_update" if self.operation == "update" else "record_create"


def _build_write_operations(
    plan: FeishuV2BusinessReconciliationPlan,
    *,
    table_bindings: tuple[tuple[FeishuV2TableSchemaPlan, str], ...],
    schema_inspections: tuple[FeishuV2PhysicalTableSchemaInspection, ...],
    batch_size: int,
) -> tuple[_WriteOperation, ...]:
    table_targets = {
        table_plan.key: (table_id, inspection.primary_field_name)
        for inspection, (table_plan, table_id) in zip(
            schema_inspections,
            table_bindings,
            strict=True,
        )
    }
    operations: list[_WriteOperation] = []
    # The accepted contract is global update-before-create, with canonical
    # table order preserved inside each operation family.
    for operation_kind in ("update", "create"):
        for table_plan in plan.table_plans:
            table_id, primary_field_name = table_targets[table_plan.table_key]
            if operation_kind == "update":
                payloads = tuple(
                    _update_payload(
                        action,
                        primary_field_name=primary_field_name,
                        storage_layout=plan.storage_layout,
                    )
                    for action in table_plan.planned_updates
                )
            else:
                payloads = tuple(
                    _create_payload(
                        action,
                        primary_field_name=primary_field_name,
                        storage_layout=plan.storage_layout,
                    )
                    for action in table_plan.planned_creates
                )
            for batch in _chunks(payloads, batch_size):
                operations.append(
                    _WriteOperation(
                        table_key=table_plan.table_key,
                        table_id=table_id,
                        operation=operation_kind,
                        primary_field_name=primary_field_name,
                        records=batch,
                    )
                )
    return tuple(operations)


@dataclass(frozen=True, slots=True)
class _WriteAccounting:
    successful_write_request_count: int
    successful_record_count: int
    created_count: int
    updated_count: int


def _raise_partial_write_error(
    *,
    operation: _WriteOperation,
    error: BaseException,
    accounting: _WriteAccounting,
    completed_table_count: int,
) -> NoReturn:
    if accounting.successful_write_request_count == 0:
        if isinstance(error, FeishuError):
            raise error
        raise FeishuV2RecordApplyError(
            "FEISHU-004 D3B2 record write failed before any mutation completed"
        ) from None
    raise FeishuV2RecordApplyPartialError(
        successful_write_request_count=accounting.successful_write_request_count,
        successful_record_count=accounting.successful_record_count,
        completed_table_count=completed_table_count,
        current_table_key=operation.table_key,
        operation_stage=operation.stage,
        final_reread_started=False,
    ) from None


def _execute_write_operations(
    client: FeishuClient,
    operations: tuple[_WriteOperation, ...],
    *,
    app_token: str,
    sleep: Callable[[float], None],
    write_delay_seconds: float,
) -> _WriteAccounting:
    if not operations:
        return _WriteAccounting(0, 0, 0, 0)
    total_operations_by_table: dict[str, int] = {
        table_key: sum(operation.table_key == table_key for operation in operations)
        for table_key in _CANONICAL_TABLE_KEYS
    }
    completed_operations_by_table = dict.fromkeys(_CANONICAL_TABLE_KEYS, 0)
    successful_request_count = 0
    successful_record_count = 0
    created_count = 0
    updated_count = 0
    for index, operation in enumerate(operations):
        accounting = _WriteAccounting(
            successful_write_request_count=successful_request_count,
            successful_record_count=successful_record_count,
            created_count=created_count,
            updated_count=updated_count,
        )
        try:
            if operation.operation == "update":
                result = client.batch_update_records(
                    app_token=app_token,
                    table_id=operation.table_id,
                    records=operation.records,
                )
            else:
                result = client.batch_create_records(
                    app_token=app_token,
                    table_id=operation.table_id,
                    records=operation.records,
                )
            if result.record_count != len(operation.records):
                raise FeishuV2RecordApplyError(
                    "FEISHU-004 D3B2 record write response count is invalid"
                )
        except BaseException as error:
            completed_table_count = sum(
                completed_operations_by_table[table_key] == total_operations_by_table[table_key]
                for table_key in _CANONICAL_TABLE_KEYS
            )
            _raise_partial_write_error(
                operation=operation,
                error=error,
                accounting=accounting,
                completed_table_count=completed_table_count,
            )
        successful_request_count += 1
        successful_record_count += result.record_count
        if operation.operation == "create":
            created_count += result.record_count
        else:
            updated_count += result.record_count
        completed_operations_by_table[operation.table_key] += 1
        accounting = _WriteAccounting(
            successful_write_request_count=successful_request_count,
            successful_record_count=successful_record_count,
            created_count=created_count,
            updated_count=updated_count,
        )
        if index < len(operations) - 1:
            try:
                sleep(write_delay_seconds)
            except BaseException as error:
                completed_table_count = sum(
                    completed_operations_by_table[table_key] == total_operations_by_table[table_key]
                    for table_key in _CANONICAL_TABLE_KEYS
                )
                _raise_partial_write_error(
                    operation=operations[index + 1],
                    error=error,
                    accounting=accounting,
                    completed_table_count=completed_table_count,
                )
    return _WriteAccounting(
        successful_write_request_count=successful_request_count,
        successful_record_count=successful_record_count,
        created_count=created_count,
        updated_count=updated_count,
    )


def _private_unmanaged_signature(
    snapshot: FeishuV2ExistingTableSnapshot,
    *,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> tuple[str, ...]:
    signatures: list[str] = []
    for record in snapshot.records:
        if storage_layout == "legacy_primary_key":
            normalized = normalize_feishu_v2_existing_record(record, snapshot)
            if not (normalized.unmanaged_blank or normalized.unmanaged_nonblank):
                continue
        else:
            from ..feishu.synchronization import normalize_primary_field_value

            primary_value = normalize_primary_field_value(record.primary_value)
            technical_key_value = normalize_primary_field_value(
                record.fields.get("technical_key")
            )
            if technical_key_value is not None or (
                primary_value is not None
                and is_valid_feishu_v2_managed_key(
                    primary_value,
                    expected_table_key=snapshot.table_key,
                )
            ):
                continue
        document = {
            "record_id": record.record_id,
            "primary_value": _fingerprint_value(record.primary_value),
            "fields": _fingerprint_value(record.fields),
        }
        signatures.append(
            json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        )
    return tuple(sorted(signatures))


def _validate_final_plan(
    final_plan: FeishuV2BusinessReconciliationPlan,
    *,
    before_snapshots: tuple[FeishuV2ExistingTableSnapshot, ...],
    final_snapshots: tuple[FeishuV2ExistingTableSnapshot, ...],
) -> None:
    try:
        validate_feishu_v2_business_reconciliation_plan(final_plan)
        _revalidate_plan_actions(final_plan)
        if (
            final_plan.create_count != 0
            or final_plan.update_count != 0
            or final_plan.unchanged_count != final_plan.desired_record_count
            or final_plan.stale_managed_record_count != 0
            or final_plan.duplicate_managed_key_group_count != 0
            or final_plan.blocked_table_count != 0
            or final_plan.blocker_codes
            or final_plan.is_safe_to_apply is not True
            or final_plan.managed_record_count != final_plan.desired_record_count
        ):
            raise FeishuV2RecordApplyConvergenceError()
        if tuple(snapshot.table_key for snapshot in before_snapshots) != _CANONICAL_TABLE_KEYS:
            raise FeishuV2RecordApplyConvergenceError()
        if tuple(snapshot.table_key for snapshot in final_snapshots) != _CANONICAL_TABLE_KEYS:
            raise FeishuV2RecordApplyConvergenceError()
        for before, after in zip(before_snapshots, final_snapshots, strict=True):
            if _private_unmanaged_signature(
                before,
                storage_layout=final_plan.storage_layout,
            ) != _private_unmanaged_signature(
                after,
                storage_layout=final_plan.storage_layout,
            ):
                raise FeishuV2RecordApplyConvergenceError()
    except FeishuV2RecordApplyConvergenceError:
        raise
    except Exception:
        raise FeishuV2RecordApplyConvergenceError() from None


def _compare_expected_state(
    request: FeishuV2RecordApplyRequest,
    plan: FeishuV2BusinessReconciliationPlan,
    fingerprint: str,
) -> None:
    if fingerprint != request.expected_plan_fingerprint:
        raise FeishuV2RecordApplyFingerprintMismatchError()
    observed = {
        "desired_record_count": plan.desired_record_count,
        "current_record_count": plan.current_record_count,
        "create_count": plan.create_count,
        "update_count": plan.update_count,
        "unchanged_count": plan.unchanged_count,
    }
    expected = {
        "desired_record_count": request.expected_desired_record_count,
        "current_record_count": request.expected_current_record_count,
        "create_count": request.expected_create_count,
        "update_count": request.expected_update_count,
        "unchanged_count": request.expected_unchanged_count,
    }
    mismatches = tuple(
        (field_name, expected[field_name], observed[field_name])
        for field_name in expected
        if expected[field_name] != observed[field_name]
    )
    if mismatches:
        raise FeishuV2RecordApplyExpectedStateMismatchError(mismatches)


def _table_write_counts(
    operations: tuple[_WriteOperation, ...],
) -> Mapping[str, tuple[int, int]]:
    counts: dict[str, list[int]] = {
        table_key: [0, 0] for table_key in _CANONICAL_TABLE_KEYS
    }
    for operation in operations:
        if operation.operation == "create":
            counts[operation.table_key][0] += len(operation.records)
        else:
            counts[operation.table_key][1] += len(operation.records)
    return {
        table_key: (counts[table_key][0], counts[table_key][1])
        for table_key in _CANONICAL_TABLE_KEYS
    }


def _build_apply_summary_with_table_counts(
    projection_result: FeishuV2StoredProjectionResult,
    initial_plan: FeishuV2BusinessReconciliationPlan,
    final_plan: FeishuV2BusinessReconciliationPlan,
    *,
    plan_fingerprint: str,
    accounting: _WriteAccounting,
    operations: tuple[_WriteOperation, ...],
) -> FeishuV2RecordApplySummary:
    table_write_counts = _table_write_counts(operations)
    schema_version = projection_result.schema_version
    if isinstance(schema_version, bool) or not isinstance(schema_version, int):
        raise FeishuV2RecordApplyError("FEISHU-004 D3B2 source schema version is invalid")
    table_summaries = tuple(
        FeishuV2TableRecordApplySummary(
            table_key=table_plan.table_key,
            desired_record_count=table_plan.desired_record_count,
            current_record_count=table_plan.current_record_count,
            managed_record_count=table_plan.managed_record_count,
            unmanaged_blank_count=table_plan.unmanaged_blank_count,
            unmanaged_nonblank_count=table_plan.unmanaged_nonblank_count,
            invalid_key_count=0,
            create_count=table_plan.create_count,
            update_count=table_plan.update_count,
            unchanged_count=table_plan.unchanged_count,
            stale_managed_record_count=table_plan.stale_managed_record_count,
            duplicate_managed_key_count=table_plan.duplicate_managed_key_group_count,
            blocker_codes=table_plan.blocker_codes,
            safety_gate_result="passed",
            created_count=table_write_counts[table_plan.table_key][0],
            updated_count=table_write_counts[table_plan.table_key][1],
        )
        for table_plan in final_plan.table_plans
    )
    return validate_feishu_v2_record_apply_summary(
        FeishuV2RecordApplySummary(
            mode="apply",
            contract_version=projection_result.contract_version,
            source_schema_version=schema_version,
            table_count=len(final_plan.table_plans),
            plan_fingerprint=plan_fingerprint,
            desired_record_count=final_plan.desired_record_count,
            current_record_count=final_plan.current_record_count,
            managed_record_count=final_plan.managed_record_count,
            unmanaged_blank_count=final_plan.unmanaged_blank_count,
            unmanaged_nonblank_count=final_plan.unmanaged_nonblank_count,
            invalid_key_count=0,
            create_count=final_plan.create_count,
            update_count=final_plan.update_count,
            unchanged_count=final_plan.unchanged_count,
            stale_managed_record_count=final_plan.stale_managed_record_count,
            duplicate_managed_key_count=final_plan.duplicate_managed_key_group_count,
            blocked_table_count=final_plan.blocked_table_count,
            blocker_codes=final_plan.blocker_codes,
            safety_gate_result="passed",
            authenticated=True,
            network_accessed=True,
            field_write_operations=0,
            record_write_operations=accounting.successful_write_request_count,
            written_record_count=accounting.successful_record_count,
            delete_operations=0,
            planned_create_count=initial_plan.create_count,
            planned_update_count=initial_plan.update_count,
            planned_unchanged_count=initial_plan.unchanged_count,
            created_count=accounting.created_count,
            updated_count=accounting.updated_count,
            tables=table_summaries,
            reconciliation_plan=initial_plan,
            final_reconciliation_plan=final_plan,
        )
    )


def run_feishu_v2_record_apply(
    config: AppConfig,
    request: FeishuV2RecordApplyRequest,
    *,
    current_utc: datetime | date | None = None,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    write_delay_seconds: float = DEFAULT_FEISHU_V2_RECORD_WRITE_DELAY_SECONDS,
) -> FeishuV2RecordApplySummary:
    """Execute the fully gated D3B2 Apply workflow."""

    validated_write_delay_seconds = _validate_record_write_pacing(
        sleep,
        write_delay_seconds,
    )
    if not isinstance(config, AppConfig):
        raise FeishuV2RecordApplyRequestError(
            "FEISHU-004 D3B2 requires a validated AppConfig"
        )
    validate_feishu_v2_record_apply_request(request)
    _validate_projection_source(config, request.projection_request)

    try:
        delivery_config = config.build_feishu_v2_delivery_config()
        schema_plan = build_feishu_v2_schema_plan()
        table_bindings = build_feishu_v2_table_bindings(schema_plan, delivery_config)
        client_config = build_feishu_v2_client_config(delivery_config, table_bindings[0][1])
    except (FeishuV2RecordApplyError, FeishuConfigurationError):
        raise
    except FeishuError:
        raise
    except Exception:
        raise FeishuV2RecordApplyError(
            "FEISHU-004 D3B2 local configuration or schema planning failed"
        ) from None

    projection_result = run_feishu_v2_stored_projection_workflow(
        request.projection_request,
        current_utc=current_utc,
    )
    projection = _require_projection_result(projection_result)
    app_token = delivery_config.bitable_app_token.get_secret_value()

    with FeishuClient.from_config(client_config, transport=transport) as client:
        client.get_tenant_access_token()
        schema_inspections = _run_complete_schema_preflight(
            client,
            app_token=app_token,
            table_bindings=table_bindings,
        )
        snapshots = _read_all_tables(
            client,
            app_token=app_token,
            table_bindings=table_bindings,
            schema_inspections=schema_inspections,
        )
        try:
            reconciliation_plan = build_feishu_v2_primary_display_reconciliation_plan(
                projection,
                snapshots,
            )
            _revalidate_plan_actions(reconciliation_plan)
            require_feishu_v2_reconciliation_safe_to_apply(reconciliation_plan)
        except FeishuV2RecordApplyError:
            raise
        except FeishuSyncIntegrityError:
            raise
        except Exception:
            raise FeishuV2RecordApplyError(
                "FEISHU-004 D3B2 reconciliation planning failed"
            ) from None

        plan_fingerprint = compute_feishu_v2_plan_fingerprint(reconciliation_plan)
        _compare_expected_state(request, reconciliation_plan, plan_fingerprint)
        operations = _build_write_operations(
            reconciliation_plan,
            table_bindings=table_bindings,
            schema_inspections=schema_inspections,
            batch_size=delivery_config.write_batch_size,
        )
        accounting = _execute_write_operations(
            client,
            operations,
            app_token=app_token,
            sleep=sleep,
            write_delay_seconds=validated_write_delay_seconds,
        )

        try:
            final_snapshots = _read_all_tables(
                client,
                app_token=app_token,
                table_bindings=table_bindings,
                schema_inspections=schema_inspections,
            )
        except Exception:
            raise FeishuV2RecordApplyFinalRereadError() from None

        try:
            final_plan = build_feishu_v2_primary_display_reconciliation_plan(
                projection,
                final_snapshots,
            )
            _validate_final_plan(
                final_plan,
                before_snapshots=snapshots,
                final_snapshots=final_snapshots,
            )
        except FeishuV2RecordApplyConvergenceError:
            raise
        except Exception:
            raise FeishuV2RecordApplyConvergenceError() from None

        return _build_apply_summary_with_table_counts(
            projection_result,
            reconciliation_plan,
            final_plan,
            plan_fingerprint=plan_fingerprint,
            accounting=accounting,
            operations=operations,
        )


def format_feishu_v2_record_apply_summary(
    summary: FeishuV2RecordApplySummary,
) -> str:
    """Format only aggregate counts, canonical table keys, and the fingerprint."""

    validate_feishu_v2_record_apply_summary(summary)
    lines = [
        "FEISHU-004 D3B2 record synchronization Apply complete:",
        "mode=apply",
        f"contract_version={summary.contract_version}",
        f"source_schema_version={summary.source_schema_version}",
        f"table_count={summary.table_count}",
        f"plan_fingerprint={summary.plan_fingerprint}",
        f"planned_create_count={summary.planned_create_count}",
        f"planned_update_count={summary.planned_update_count}",
        f"planned_unchanged_count={summary.planned_unchanged_count}",
        f"created_count={summary.created_count}",
        f"updated_count={summary.updated_count}",
        f"written_record_count={summary.written_record_count}",
        f"desired_record_count={summary.desired_record_count}",
        f"current_record_count={summary.current_record_count}",
        f"managed_record_count={summary.managed_record_count}",
        f"unmanaged_blank_count={summary.unmanaged_blank_count}",
        f"unmanaged_nonblank_count={summary.unmanaged_nonblank_count}",
        f"invalid_key_count={summary.invalid_key_count}",
        f"create_count={summary.create_count}",
        f"update_count={summary.update_count}",
        f"unchanged_count={summary.unchanged_count}",
        f"stale_managed_record_count={summary.stale_managed_record_count}",
        f"duplicate_managed_key_count={summary.duplicate_managed_key_count}",
        f"blocked_table_count={summary.blocked_table_count}",
        f"blocker_codes={','.join(summary.blocker_codes) if summary.blocker_codes else 'none'}",
        f"safety_gate={summary.safety_gate_result}",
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
                f"created_count={table.created_count}",
                f"updated_count={table.updated_count}",
                f"desired_record_count={table.desired_record_count}",
                f"current_record_count={table.current_record_count}",
                f"managed_record_count={table.managed_record_count}",
                f"unmanaged_blank_count={table.unmanaged_blank_count}",
                f"unmanaged_nonblank_count={table.unmanaged_nonblank_count}",
                f"invalid_key_count={table.invalid_key_count}",
                f"create_count={table.create_count}",
                f"update_count={table.update_count}",
                f"unchanged_count={table.unchanged_count}",
                f"stale_managed_record_count={table.stale_managed_record_count}",
                f"duplicate_managed_key_count={table.duplicate_managed_key_count}",
                f"blocker_codes={','.join(table.blocker_codes) if table.blocker_codes else 'none'}",
                f"safety_gate={table.safety_gate_result}",
                "",
            )
        )
    return "\n".join(lines).rstrip()


__all__ = [
    "DEFAULT_FEISHU_V2_RECORD_WRITE_DELAY_SECONDS",
    "FeishuV2RecordApplyConvergenceError",
    "FeishuV2RecordApplyError",
    "FeishuV2RecordApplyExpectedStateMismatchError",
    "FeishuV2RecordApplyFinalRereadError",
    "FeishuV2RecordApplyFingerprintMismatchError",
    "FeishuV2RecordApplyPartialError",
    "FeishuV2RecordApplyRequest",
    "FeishuV2RecordApplyRequestError",
    "FeishuV2RecordApplySchemaError",
    "FeishuV2RecordApplySummary",
    "FeishuV2TableRecordApplySummary",
    "compute_feishu_v2_plan_fingerprint",
    "format_feishu_v2_record_apply_summary",
    "is_valid_feishu_v2_plan_fingerprint",
    "run_feishu_v2_record_apply",
    "validate_feishu_v2_record_apply_request",
    "validate_feishu_v2_record_apply_summary",
    "validate_feishu_v2_table_record_apply_summary",
]

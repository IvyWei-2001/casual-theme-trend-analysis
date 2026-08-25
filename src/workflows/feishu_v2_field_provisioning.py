"""FEISHU-004 Phase D3A1 five-table field provisioning.

The workflow is deliberately limited to the field-schema boundary.  It uses
the already verified Feishu client and field contract, performs one complete
five-table preflight, and only then performs an explicitly gated sequence of
missing-field creates.  Public models retain counts and canonical keys only in
their representations and formatted output; field names remain private
implementation state needed to build the verified create payloads.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from math import isfinite
from typing import Final, Literal, NoReturn

import httpx

from ..config import AppConfig
from ..feishu.business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
)
from ..feishu.business_schema import (
    FeishuV2SchemaPlan,
    FeishuV2TableSchemaPlan,
    build_feishu_v2_schema_plan,
)
from ..feishu.client import FeishuClient
from ..feishu.config import FeishuV2DeliveryConfig
from ..feishu.errors import (
    FeishuConfigurationError,
    FeishuError,
    FeishuFieldIntegrityError,
    FeishuPartialProvisioningError,
    FeishuRequestError,
    FeishuV2FieldProvisioningVerificationError,
    FeishuV2PartialFieldProvisioningError,
)
from ..feishu.field_schema import (
    FeishuDesiredField,
    FeishuSchemaPlan,
    compare_field_compatibility,
)
from ..feishu.models import FeishuBitableField, FeishuClientConfig
from ..feishu.provisioning import (
    DEFAULT_FEISHU_FIELD_CREATE_DELAY_SECONDS,
    build_feishu_schema_plan,
)

FeishuV2ProvisioningMode = Literal["dry_run", "apply"]

_TABLE_TARGET_FIELDS: Final[tuple[tuple[str, str], ...]] = (
    ("theme_decision_overview", "decision_table_id"),
    ("theme_monthly_history", "monthly_history_table_id"),
    ("theme_subgenre_fit", "subgenre_fit_table_id"),
    ("representative_game_evidence", "representative_game_table_id"),
    ("metric_definitions_data_quality", "metric_data_quality_table_id"),
)
_CANONICAL_TABLE_KEYS: Final[tuple[str, ...]] = tuple(
    table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
_CANONICAL_TABLE_KEY_SET: Final[frozenset[str]] = frozenset(_CANONICAL_TABLE_KEYS)
_INCOMPATIBLE_BLOCKER_CODE: Final[str] = "incompatible_existing_fields"
_REQUEST_ERROR_MESSAGE: Final[str] = "FEISHU-004 D3A1 provisioning request is invalid"
_PLANNING_ERROR_MESSAGE: Final[str] = "FEISHU-004 D3A1 field provisioning planning failed"
_INTEGRITY_ERROR_MESSAGE: Final[str] = (
    "FEISHU-004 D3A1 live field schema integrity check failed"
)
_CLIENT_ERROR_MESSAGE: Final[str] = "FEISHU-004 D3A1 Feishu client setup failed"


class FeishuV2FieldProvisioningError(FeishuError):
    """Base class for sanitized D3A1 workflow failures."""


class FeishuV2FieldProvisioningRequestError(FeishuV2FieldProvisioningError):
    """Raised when the exact dry-run/apply request contract is invalid."""


class FeishuV2FieldProvisioningIntegrityError(
    FeishuV2FieldProvisioningError,
    FeishuFieldIntegrityError,
):
    """Raised when a five-table field preflight cannot be trusted."""


class FeishuV2FieldProvisioningBlockedError(FeishuV2FieldProvisioningError):
    """Raised when a complete preflight contains an incompatible schema blocker."""

    def __init__(self, blocker_codes: tuple[str, ...]) -> None:
        self.blocker_codes = tuple(
            code for code in blocker_codes if code == _INCOMPATIBLE_BLOCKER_CODE
        )
        super().__init__(
            "FEISHU-004 D3A1 provisioning blocked; "
            "blocker_codes="
            f"{','.join(self.blocker_codes) if self.blocker_codes else 'none'}"
        )


class FeishuV2ExpectedMissingFieldCountMismatchError(
    FeishuV2FieldProvisioningError,
):
    """Raised when the operator count does not match the complete preflight."""

    def __init__(self, *, expected_count: int, observed_count: int) -> None:
        self.expected_count = expected_count
        self.observed_count = observed_count
        super().__init__(
            "FEISHU-004 D3A1 expected_missing_field_count_mismatch; "
            f"expected={expected_count}; observed={observed_count}"
        )


def _is_non_negative_integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _safe_count(value: object) -> int | str:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return "<invalid>"


def _safe_table_key(value: object) -> str:
    return (
        value
        if isinstance(value, str) and value in _CANONICAL_TABLE_KEY_SET
        else "<invalid>"
    )


def _request_invalid() -> NoReturn:
    raise FeishuV2FieldProvisioningRequestError(_REQUEST_ERROR_MESSAGE)


def _table_plan_invalid() -> NoReturn:
    raise FeishuV2FieldProvisioningError(
        "FEISHU-004 D3A1 public table plan is invalid"
    )


def _plan_invalid() -> NoReturn:
    raise FeishuV2FieldProvisioningError(
        "FEISHU-004 D3A1 public aggregate plan is invalid"
    )


def _table_result_invalid() -> NoReturn:
    raise FeishuV2FieldProvisioningError(
        "FEISHU-004 D3A1 public table result is invalid"
    )


def _result_invalid() -> NoReturn:
    raise FeishuV2FieldProvisioningError(
        "FEISHU-004 D3A1 public aggregate result is invalid"
    )


def validate_feishu_v2_field_provisioning_request(
    value: object,
) -> FeishuV2FieldProvisioningRequest:
    """Validate the exact two-mode D3A1 request without value interpolation."""

    if type(value) is not FeishuV2FieldProvisioningRequest:
        _request_invalid()
    request = value
    if type(request.dry_run) is not bool or type(request.apply) is not bool:
        _request_invalid()
    if (request.dry_run is True) == (request.apply is True):
        _request_invalid()
    expected_count = request.expected_missing_field_count
    if request.dry_run:
        if expected_count is not None:
            _request_invalid()
    elif not _is_non_negative_integer(expected_count):
        _request_invalid()
    return request


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2FieldProvisioningRequest:
    """One explicitly selected D3A1 dry-run or apply request."""

    dry_run: bool = False
    apply: bool = False
    expected_missing_field_count: int | None = None

    def __post_init__(self) -> None:
        validate_feishu_v2_field_provisioning_request(self)

    @property
    def mode(self) -> FeishuV2ProvisioningMode:
        """Return the validated execution mode."""

        return "dry_run" if self.dry_run else "apply"

    @property
    def apply_requested(self) -> bool:
        """Return the explicit apply flag; no truthy inference is used."""

        return self.apply is True

    def __repr__(self) -> str:
        try:
            validate_feishu_v2_field_provisioning_request(self)
        except FeishuV2FieldProvisioningError:
            return "FeishuV2FieldProvisioningRequest(<invalid>)"
        expected = (
            "not-configured"
            if self.expected_missing_field_count is None
            else repr(self.expected_missing_field_count)
        )
        return (
            "FeishuV2FieldProvisioningRequest("
            f"mode={self.mode!r}, expected_missing_field_count={expected})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableFieldProvisioningPlan:
    """Sanitized preflight counts for one canonical table."""

    table_key: str
    live_field_count: int
    desired_non_primary_field_count: int
    compatible_existing_count: int
    missing_field_count: int
    incompatible_field_count: int
    primary_text_binding_valid: bool
    provisioning_required: bool
    safe_for_provisioning: bool
    _desired_fields: tuple[FeishuDesiredField, ...] = field(
        default=(), repr=False, compare=False
    )
    _missing_fields: tuple[FeishuDesiredField, ...] = field(
        default=(), repr=False, compare=False
    )

    def __post_init__(self) -> None:
        validate_feishu_v2_table_field_provisioning_plan(self)

    @property
    def table_key_name(self) -> str:
        """Compatibility alias for callers using the D2A naming convention."""

        return self.table_key

    @property
    def schema_complete_and_compatible(self) -> bool:
        """Return whether no field create is required and no blocker exists."""

        return (
            self.primary_text_binding_valid is True
            and self.missing_field_count == 0
            and self.incompatible_field_count == 0
        )

    @property
    def planned_create_operations(self) -> int:
        """Return the number of missing field creates in this plan."""

        return self.missing_field_count

    @property
    def blocker_codes(self) -> tuple[str, ...]:
        """Return stable blockers without exposing field names."""

        if self.incompatible_field_count:
            return (_INCOMPATIBLE_BLOCKER_CODE,)
        return ()

    @property
    def has_blockers(self) -> bool:
        return bool(self.blocker_codes)

    def __repr__(self) -> str:
        try:
            validate_feishu_v2_table_field_provisioning_plan(self)
        except FeishuV2FieldProvisioningError:
            return "FeishuV2TableFieldProvisioningPlan(<invalid>)"
        return (
            "FeishuV2TableFieldProvisioningPlan("
            f"table_key={_safe_table_key(self.table_key)!r}, "
            f"live_field_count={_safe_count(self.live_field_count)!r}, "
            "desired_non_primary_field_count="
            f"{_safe_count(self.desired_non_primary_field_count)!r}, "
            f"compatible_existing_count={_safe_count(self.compatible_existing_count)!r}, "
            f"missing_field_count={_safe_count(self.missing_field_count)!r}, "
            f"incompatible_field_count={_safe_count(self.incompatible_field_count)!r})"
        )


def validate_feishu_v2_table_field_provisioning_plan(
    value: object,
) -> FeishuV2TableFieldProvisioningPlan:
    """Validate one public D3A1 table plan and its accounting invariants."""

    if type(value) is not FeishuV2TableFieldProvisioningPlan:
        _table_plan_invalid()
    table = value
    if not isinstance(table.table_key, str) or table.table_key not in _CANONICAL_TABLE_KEY_SET:
        _table_plan_invalid()
    count_fields = (
        "live_field_count",
        "desired_non_primary_field_count",
        "compatible_existing_count",
        "missing_field_count",
        "incompatible_field_count",
    )
    if not all(_is_non_negative_integer(getattr(table, name)) for name in count_fields):
        _table_plan_invalid()
    if table.live_field_count < (
        1 + table.compatible_existing_count + table.incompatible_field_count
    ):
        _table_plan_invalid()
    if (
        table.compatible_existing_count
        + table.missing_field_count
        + table.incompatible_field_count
        != table.desired_non_primary_field_count
    ):
        _table_plan_invalid()
    if type(table.primary_text_binding_valid) is not bool:
        _table_plan_invalid()
    if table.primary_text_binding_valid is not True:
        _table_plan_invalid()
    if type(table.provisioning_required) is not bool:
        _table_plan_invalid()
    if type(table.safe_for_provisioning) is not bool:
        _table_plan_invalid()
    if table.provisioning_required is not (table.missing_field_count > 0):
        _table_plan_invalid()
    if table.safe_for_provisioning is not (table.incompatible_field_count == 0):
        _table_plan_invalid()
    return table


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2FieldProvisioningPlan:
    """Complete sanitized five-table dry-run plan."""

    contract_version: str
    mode: FeishuV2ProvisioningMode
    table_count: int
    total_live_field_count: int
    total_desired_non_primary_field_count: int
    total_compatible_count: int
    total_missing_count: int
    total_incompatible_count: int
    provisioning_required_table_count: int
    tables: tuple[FeishuV2TableFieldProvisioningPlan, ...]
    authenticated: bool
    network_accessed: bool
    create_operations: int
    record_operations: int = 0
    expected_missing_field_count: int | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        validate_feishu_v2_field_provisioning_plan(self)

    @property
    def table_plans(self) -> tuple[FeishuV2TableFieldProvisioningPlan, ...]:
        return self.tables

    @property
    def blocked_table_count(self) -> int:
        return sum(table.has_blockers for table in self.tables)

    @property
    def blocker_codes(self) -> tuple[str, ...]:
        codes: list[str] = []
        for table in self.tables:
            for code in table.blocker_codes:
                if code not in codes:
                    codes.append(code)
        return tuple(codes)

    @property
    def has_blockers(self) -> bool:
        return bool(self.blocker_codes)

    @property
    def safe_for_provisioning(self) -> bool:
        return all(table.safe_for_provisioning for table in self.tables)

    @property
    def write_operations(self) -> int:
        return self.create_operations

    @property
    def total_planned_create_operations(self) -> int:
        return self.total_missing_count

    @property
    def schema_ready_table_count(self) -> int:
        return sum(table.schema_complete_and_compatible for table in self.tables)

    def __repr__(self) -> str:
        try:
            validate_feishu_v2_field_provisioning_plan(self)
        except FeishuV2FieldProvisioningError:
            return "FeishuV2FieldProvisioningPlan(<invalid>)"
        return (
            "FeishuV2FieldProvisioningPlan("
            f"contract_version={self.contract_version!r}, mode={self.mode!r}, "
            f"table_count={_safe_count(self.table_count)!r}, "
            f"total_live_field_count={_safe_count(self.total_live_field_count)!r}, "
            f"total_missing_count={_safe_count(self.total_missing_count)!r}, "
            f"total_incompatible_count={_safe_count(self.total_incompatible_count)!r}, "
            f"create_operations={_safe_count(self.create_operations)!r})"
        )


def validate_feishu_v2_field_provisioning_plan(
    value: object,
) -> FeishuV2FieldProvisioningPlan:
    """Validate the complete public D3A1 plan and aggregate accounting."""

    if type(value) is not FeishuV2FieldProvisioningPlan:
        _plan_invalid()
    plan = value
    if plan.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        _plan_invalid()
    if plan.mode not in {"dry_run", "apply"}:
        _plan_invalid()
    if not isinstance(plan.tables, tuple) or len(plan.tables) != 5:
        _plan_invalid()
    for table in plan.tables:
        validate_feishu_v2_table_field_provisioning_plan(table)
    if tuple(table.table_key for table in plan.tables) != _CANONICAL_TABLE_KEYS:
        _plan_invalid()
    count_fields = (
        "table_count",
        "total_live_field_count",
        "total_desired_non_primary_field_count",
        "total_compatible_count",
        "total_missing_count",
        "total_incompatible_count",
        "provisioning_required_table_count",
        "create_operations",
        "record_operations",
    )
    if not all(_is_non_negative_integer(getattr(plan, name)) for name in count_fields):
        _plan_invalid()
    if plan.table_count != 5 or plan.create_operations != 0 or plan.record_operations != 0:
        _plan_invalid()
    if type(plan.authenticated) is not bool or plan.authenticated is not True:
        _plan_invalid()
    if type(plan.network_accessed) is not bool or plan.network_accessed is not True:
        _plan_invalid()
    if plan.total_live_field_count != sum(table.live_field_count for table in plan.tables):
        _plan_invalid()
    if plan.total_desired_non_primary_field_count != sum(
        table.desired_non_primary_field_count for table in plan.tables
    ):
        _plan_invalid()
    if plan.total_compatible_count != sum(
        table.compatible_existing_count for table in plan.tables
    ):
        _plan_invalid()
    if plan.total_missing_count != sum(table.missing_field_count for table in plan.tables):
        _plan_invalid()
    if plan.total_incompatible_count != sum(
        table.incompatible_field_count for table in plan.tables
    ):
        _plan_invalid()
    if plan.provisioning_required_table_count != sum(
        table.provisioning_required for table in plan.tables
    ):
        _plan_invalid()
    if plan.safe_for_provisioning is not all(
        table.safe_for_provisioning for table in plan.tables
    ):
        _plan_invalid()
    if plan.expected_missing_field_count is not None and not _is_non_negative_integer(
        plan.expected_missing_field_count
    ):
        _plan_invalid()
    if plan.mode == "dry_run" and plan.expected_missing_field_count is not None:
        _plan_invalid()
    if plan.mode == "apply" and plan.expected_missing_field_count is None:
        _plan_invalid()
    return plan


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableFieldProvisioningResult:
    """Sanitized before/create/final counts for one applied table."""

    table_key: str
    before_live_field_count: int
    desired_non_primary_field_count: int
    planned_compatible_existing_count: int
    planned_missing_field_count: int
    planned_incompatible_field_count: int
    created_field_count: int
    final_live_field_count: int
    final_compatible_existing_count: int
    final_missing_field_count: int
    final_incompatible_field_count: int
    primary_text_binding_valid: bool

    def __post_init__(self) -> None:
        validate_feishu_v2_table_field_provisioning_result(self)

    @property
    def before_field_count(self) -> int:
        return self.before_live_field_count

    @property
    def planned_missing_count(self) -> int:
        return self.planned_missing_field_count

    @property
    def final_compatible_count(self) -> int:
        return self.final_compatible_existing_count

    @property
    def final_missing_count(self) -> int:
        return self.final_missing_field_count

    @property
    def final_incompatible_count(self) -> int:
        return self.final_incompatible_field_count

    @property
    def live_field_count(self) -> int:
        return self.final_live_field_count

    @property
    def compatible_existing_count(self) -> int:
        return self.final_compatible_existing_count

    @property
    def missing_field_count(self) -> int:
        return self.final_missing_field_count

    @property
    def incompatible_field_count(self) -> int:
        return self.final_incompatible_field_count

    @property
    def provisioning_required(self) -> bool:
        return False

    @property
    def safe_for_provisioning(self) -> bool:
        return self.schema_complete_and_compatible

    @property
    def blocker_codes(self) -> tuple[str, ...]:
        return ()

    @property
    def has_blockers(self) -> bool:
        return False

    @property
    def schema_complete_and_compatible(self) -> bool:
        return (
            self.primary_text_binding_valid is True
            and self.final_missing_field_count == 0
            and self.final_incompatible_field_count == 0
        )

    def __repr__(self) -> str:
        try:
            validate_feishu_v2_table_field_provisioning_result(self)
        except FeishuV2FieldProvisioningError:
            return "FeishuV2TableFieldProvisioningResult(<invalid>)"
        return (
            "FeishuV2TableFieldProvisioningResult("
            f"table_key={_safe_table_key(self.table_key)!r}, "
            f"before_live_field_count={_safe_count(self.before_live_field_count)!r}, "
            f"planned_missing_field_count={_safe_count(self.planned_missing_field_count)!r}, "
            f"created_field_count={_safe_count(self.created_field_count)!r}, "
            f"final_live_field_count={_safe_count(self.final_live_field_count)!r})"
        )


def validate_feishu_v2_table_field_provisioning_result(
    value: object,
) -> FeishuV2TableFieldProvisioningResult:
    """Validate one successful D3A1 table result."""

    if type(value) is not FeishuV2TableFieldProvisioningResult:
        _table_result_invalid()
    result = value
    if not isinstance(result.table_key, str) or result.table_key not in _CANONICAL_TABLE_KEY_SET:
        _table_result_invalid()
    count_fields = (
        "before_live_field_count",
        "desired_non_primary_field_count",
        "planned_compatible_existing_count",
        "planned_missing_field_count",
        "planned_incompatible_field_count",
        "created_field_count",
        "final_live_field_count",
        "final_compatible_existing_count",
        "final_missing_field_count",
        "final_incompatible_field_count",
    )
    if not all(_is_non_negative_integer(getattr(result, name)) for name in count_fields):
        _table_result_invalid()
    if (
        result.planned_compatible_existing_count
        + result.planned_missing_field_count
        + result.planned_incompatible_field_count
        != result.desired_non_primary_field_count
    ):
        _table_result_invalid()
    if result.created_field_count > result.planned_missing_field_count:
        _table_result_invalid()
    if (
        result.final_compatible_existing_count
        + result.final_missing_field_count
        + result.final_incompatible_field_count
        != result.desired_non_primary_field_count
    ):
        _table_result_invalid()
    if result.before_live_field_count < (
        1
        + result.planned_compatible_existing_count
        + result.planned_incompatible_field_count
    ):
        _table_result_invalid()
    if result.final_live_field_count < (
        1
        + result.final_compatible_existing_count
        + result.final_incompatible_field_count
    ):
        _table_result_invalid()
    if type(result.primary_text_binding_valid) is not bool:
        _table_result_invalid()
    if result.primary_text_binding_valid is not True:
        _table_result_invalid()
    if result.final_missing_field_count != 0 or result.final_incompatible_field_count != 0:
        _table_result_invalid()
    return result


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2FieldProvisioningResult:
    """Complete sanitized result of one successful five-table apply."""

    contract_version: str
    mode: Literal["apply"]
    table_count: int
    total_before_live_field_count: int
    total_desired_non_primary_field_count: int
    total_planned_compatible_count: int
    total_planned_missing_count: int
    total_planned_incompatible_count: int
    total_created_field_count: int
    total_final_live_field_count: int
    total_final_compatible_count: int
    total_final_missing_count: int
    total_final_incompatible_count: int
    tables: tuple[FeishuV2TableFieldProvisioningResult, ...]
    authenticated: bool
    network_accessed: bool
    write_operations: int
    record_operations: int = 0
    final_verification_passed: bool = True

    def __post_init__(self) -> None:
        validate_feishu_v2_field_provisioning_result(self)

    @property
    def table_results(self) -> tuple[FeishuV2TableFieldProvisioningResult, ...]:
        return self.tables

    @property
    def created_field_count(self) -> int:
        return self.total_created_field_count

    @property
    def total_compatible_count(self) -> int:
        return self.total_final_compatible_count

    @property
    def total_missing_count(self) -> int:
        return self.total_final_missing_count

    @property
    def total_incompatible_count(self) -> int:
        return self.total_final_incompatible_count

    @property
    def schema_ready_table_count(self) -> int:
        return sum(table.schema_complete_and_compatible for table in self.tables)

    @property
    def blocked_table_count(self) -> int:
        return 0

    @property
    def safe_for_provisioning(self) -> bool:
        return self.final_verification_passed and self.schema_ready_table_count == 5

    def __repr__(self) -> str:
        try:
            validate_feishu_v2_field_provisioning_result(self)
        except FeishuV2FieldProvisioningError:
            return "FeishuV2FieldProvisioningResult(<invalid>)"
        return (
            "FeishuV2FieldProvisioningResult("
            f"contract_version={self.contract_version!r}, mode={self.mode!r}, "
            f"table_count={_safe_count(self.table_count)!r}, "
            f"total_created_field_count={_safe_count(self.total_created_field_count)!r}, "
            f"total_final_live_field_count={_safe_count(self.total_final_live_field_count)!r}, "
            f"write_operations={_safe_count(self.write_operations)!r})"
        )


def validate_feishu_v2_field_provisioning_result(
    value: object,
) -> FeishuV2FieldProvisioningResult:
    """Validate the complete successful D3A1 apply result."""

    if type(value) is not FeishuV2FieldProvisioningResult:
        _result_invalid()
    result = value
    if result.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        _result_invalid()
    if result.mode != "apply":
        _result_invalid()
    if not isinstance(result.tables, tuple) or len(result.tables) != 5:
        _result_invalid()
    for table in result.tables:
        validate_feishu_v2_table_field_provisioning_result(table)
    if tuple(table.table_key for table in result.tables) != _CANONICAL_TABLE_KEYS:
        _result_invalid()
    count_fields = (
        "table_count",
        "total_before_live_field_count",
        "total_desired_non_primary_field_count",
        "total_planned_compatible_count",
        "total_planned_missing_count",
        "total_planned_incompatible_count",
        "total_created_field_count",
        "total_final_live_field_count",
        "total_final_compatible_count",
        "total_final_missing_count",
        "total_final_incompatible_count",
        "write_operations",
        "record_operations",
    )
    if not all(_is_non_negative_integer(getattr(result, name)) for name in count_fields):
        _result_invalid()
    if result.table_count != 5 or result.record_operations != 0:
        _result_invalid()
    if type(result.authenticated) is not bool or result.authenticated is not True:
        _result_invalid()
    if type(result.network_accessed) is not bool or result.network_accessed is not True:
        _result_invalid()
    if type(result.final_verification_passed) is not bool or not result.final_verification_passed:
        _result_invalid()
    if result.write_operations != result.total_created_field_count:
        _result_invalid()
    if result.total_before_live_field_count != sum(
        table.before_live_field_count for table in result.tables
    ):
        _result_invalid()
    if result.total_desired_non_primary_field_count != sum(
        table.desired_non_primary_field_count for table in result.tables
    ):
        _result_invalid()
    if result.total_planned_compatible_count != sum(
        table.planned_compatible_existing_count for table in result.tables
    ):
        _result_invalid()
    if result.total_planned_missing_count != sum(
        table.planned_missing_field_count for table in result.tables
    ):
        _result_invalid()
    if result.total_planned_incompatible_count != sum(
        table.planned_incompatible_field_count for table in result.tables
    ):
        _result_invalid()
    if result.total_created_field_count != sum(
        table.created_field_count for table in result.tables
    ):
        _result_invalid()
    if result.total_final_live_field_count != sum(
        table.final_live_field_count for table in result.tables
    ):
        _result_invalid()
    if result.total_final_compatible_count != sum(
        table.final_compatible_existing_count for table in result.tables
    ):
        _result_invalid()
    if result.total_final_missing_count != 0 or result.total_final_incompatible_count != 0:
        _result_invalid()
    if result.total_final_missing_count != sum(
        table.final_missing_field_count for table in result.tables
    ):
        _result_invalid()
    if result.total_final_incompatible_count != sum(
        table.final_incompatible_field_count for table in result.tables
    ):
        _result_invalid()
    return result


@dataclass(frozen=True, slots=True, repr=False)
class _PreparedProvisioning:
    delivery_config: FeishuV2DeliveryConfig
    schema_plan: FeishuV2SchemaPlan
    table_bindings: tuple[tuple[FeishuV2TableSchemaPlan, str], ...]
    client_config: FeishuClientConfig
    app_token: str


@dataclass(frozen=True, slots=True, repr=False)
class _TableInspection:
    table_plan: FeishuV2TableSchemaPlan
    table_id: str
    primary_text_binding_valid: bool
    schema_plan: FeishuSchemaPlan
    desired_fields: tuple[FeishuDesiredField, ...]
    missing_fields: tuple[FeishuDesiredField, ...]


def _build_desired_fields(
    table_plan: FeishuV2TableSchemaPlan,
) -> tuple[FeishuDesiredField, ...]:
    return tuple(
        FeishuDesiredField(
            field_name=field_spec.name,
            logical_type=field_spec.logical_type,
            verified_api_type=field_spec.verified_api_type,
            ui_type=field_spec.ui_type,
            property=field_spec.property,
            display_order=display_order,
        )
        for display_order, field_spec in enumerate(table_plan.non_primary_fields, start=1)
    )


def _prepare_provisioning(config: AppConfig) -> _PreparedProvisioning:
    if not isinstance(config, AppConfig):
        raise FeishuConfigurationError("FEISHU-004 D3A1 requires a validated AppConfig")
    try:
        delivery_config = config.build_feishu_v2_delivery_config()
    except FeishuConfigurationError:
        raise
    except Exception:
        raise FeishuConfigurationError("Feishu V2 delivery configuration is invalid") from None

    try:
        schema_plan = build_feishu_v2_schema_plan()
        if tuple(table.key for table in schema_plan.tables) != _CANONICAL_TABLE_KEYS:
            raise FeishuV2FieldProvisioningError(_PLANNING_ERROR_MESSAGE)
        target_ids: list[str] = []
        bindings: list[tuple[FeishuV2TableSchemaPlan, str]] = []
        for table_plan, (table_key, target_field) in zip(
            schema_plan.tables,
            _TABLE_TARGET_FIELDS,
            strict=True,
        ):
            if table_plan.key != table_key:
                raise FeishuV2FieldProvisioningError(_PLANNING_ERROR_MESSAGE)
            table_id = getattr(delivery_config.table_targets, target_field, None)
            if not isinstance(table_id, str) or not table_id.strip():
                raise FeishuV2FieldProvisioningError(_PLANNING_ERROR_MESSAGE)
            target_ids.append(table_id)
            bindings.append((table_plan, table_id))
        if len(target_ids) != 5 or len(set(target_ids)) != 5:
            raise FeishuV2FieldProvisioningError(_PLANNING_ERROR_MESSAGE)
        compatibility_table_id = target_ids[0]
        client_config = FeishuClientConfig(
            base_url=delivery_config.api_base_url,
            app_id=delivery_config.app_id,
            app_secret=delivery_config.app_secret,
            bitable_app_token=delivery_config.bitable_app_token,
            bitable_table_id=compatibility_table_id,
            bitable_view_id=None,
            timeout_seconds=delivery_config.timeout_seconds,
        )
        app_token = delivery_config.bitable_app_token.get_secret_value()
    except FeishuConfigurationError:
        raise
    except FeishuError:
        raise FeishuV2FieldProvisioningError(_PLANNING_ERROR_MESSAGE) from None
    except Exception:
        raise FeishuV2FieldProvisioningError(_CLIENT_ERROR_MESSAGE) from None
    return _PreparedProvisioning(
        delivery_config=delivery_config,
        schema_plan=schema_plan,
        table_bindings=tuple(bindings),
        client_config=client_config,
        app_token=app_token,
    )


def _validated_primary_field(fields: list[FeishuBitableField]) -> FeishuBitableField:
    primary_fields = tuple(field for field in fields if field.is_primary is True)
    if len(primary_fields) != 1:
        raise FeishuV2FieldProvisioningIntegrityError(_INTEGRITY_ERROR_MESSAGE)
    primary_field = primary_fields[0]
    if primary_field.type != 1 or not primary_field.field_name.strip():
        raise FeishuV2FieldProvisioningIntegrityError(_INTEGRITY_ERROR_MESSAGE)
    return primary_field


def _build_live_schema_plan(
    fields: list[FeishuBitableField],
    *,
    table_plan: FeishuV2TableSchemaPlan,
) -> _TableInspection:
    primary_field = _validated_primary_field(fields)
    desired_fields = _build_desired_fields(table_plan)
    try:
        schema_plan = build_feishu_schema_plan(
            fields,
            apply_requested=False,
            desired_fields=desired_fields,
        )
    except FeishuError:
        raise FeishuV2FieldProvisioningIntegrityError(_INTEGRITY_ERROR_MESSAGE) from None
    except Exception:
        raise FeishuV2FieldProvisioningError(_PLANNING_ERROR_MESSAGE) from None
    if schema_plan.existing_primary_field_name != primary_field.field_name:
        raise FeishuV2FieldProvisioningIntegrityError(_INTEGRITY_ERROR_MESSAGE)
    desired_by_name = {field.field_name: field for field in desired_fields}
    missing_fields = tuple(
        desired_by_name[field_name] for field_name in schema_plan.missing_field_names
    )
    return _TableInspection(
        table_plan=table_plan,
        table_id="<private>",
        primary_text_binding_valid=True,
        schema_plan=schema_plan,
        desired_fields=desired_fields,
        missing_fields=missing_fields,
    )


def _inspect_tables(
    client: FeishuClient,
    prepared: _PreparedProvisioning,
) -> tuple[_TableInspection, ...]:
    inspections: list[_TableInspection] = []
    for table_plan, table_id in prepared.table_bindings:
        try:
            fields = client.list_fields(
                app_token=prepared.app_token,
                table_id=table_id,
                view_id=None,
            )
        except FeishuError:
            raise
        except Exception:
            raise FeishuV2FieldProvisioningError(
                "FEISHU-004 D3A1 field inspection failed"
            ) from None
        inspection = _build_live_schema_plan(fields, table_plan=table_plan)
        inspections.append(
            _TableInspection(
                table_plan=inspection.table_plan,
                table_id=table_id,
                primary_text_binding_valid=inspection.primary_text_binding_valid,
                schema_plan=inspection.schema_plan,
                desired_fields=inspection.desired_fields,
                missing_fields=inspection.missing_fields,
            )
        )
    return tuple(inspections)


def _public_table_plan(inspection: _TableInspection) -> FeishuV2TableFieldProvisioningPlan:
    schema_plan = inspection.schema_plan
    return FeishuV2TableFieldProvisioningPlan(
        table_key=inspection.table_plan.key,
        live_field_count=schema_plan.current_field_count,
        desired_non_primary_field_count=schema_plan.desired_field_count,
        compatible_existing_count=schema_plan.compatible_field_count,
        missing_field_count=len(schema_plan.missing_field_names),
        incompatible_field_count=len(schema_plan.incompatible_fields),
        primary_text_binding_valid=inspection.primary_text_binding_valid,
        provisioning_required=bool(schema_plan.missing_field_names),
        safe_for_provisioning=not schema_plan.incompatible_fields,
        _desired_fields=inspection.desired_fields,
        _missing_fields=inspection.missing_fields,
    )


def _public_plan(
    prepared: _PreparedProvisioning,
    inspections: tuple[_TableInspection, ...],
    request: FeishuV2FieldProvisioningRequest,
) -> FeishuV2FieldProvisioningPlan:
    table_plans = tuple(_public_table_plan(inspection) for inspection in inspections)
    if tuple(table.table_key for table in table_plans) != _CANONICAL_TABLE_KEYS:
        raise FeishuV2FieldProvisioningError(_PLANNING_ERROR_MESSAGE)
    plan = FeishuV2FieldProvisioningPlan(
        contract_version=prepared.schema_plan.contract_version,
        mode=request.mode,
        table_count=len(table_plans),
        total_live_field_count=sum(table.live_field_count for table in table_plans),
        total_desired_non_primary_field_count=sum(
            table.desired_non_primary_field_count for table in table_plans
        ),
        total_compatible_count=sum(table.compatible_existing_count for table in table_plans),
        total_missing_count=sum(table.missing_field_count for table in table_plans),
        total_incompatible_count=sum(
            table.incompatible_field_count for table in table_plans
        ),
        provisioning_required_table_count=sum(
            table.provisioning_required for table in table_plans
        ),
        tables=table_plans,
        authenticated=True,
        network_accessed=True,
        create_operations=0,
        record_operations=0,
        expected_missing_field_count=request.expected_missing_field_count,
    )
    return validate_feishu_v2_field_provisioning_plan(plan)


def _run_inspection(
    config: AppConfig,
    request: FeishuV2FieldProvisioningRequest,
    *,
    transport: httpx.BaseTransport | None,
) -> tuple[_PreparedProvisioning, tuple[_TableInspection, ...], FeishuV2FieldProvisioningPlan]:
    prepared = _prepare_provisioning(config)
    try:
        with FeishuClient.from_config(prepared.client_config, transport=transport) as client:
            client.get_tenant_access_token()
            inspections = _inspect_tables(client, prepared)
    except FeishuV2FieldProvisioningError:
        raise
    except FeishuError:
        raise
    except Exception:
        raise FeishuV2FieldProvisioningError(
            "FEISHU-004 D3A1 field inspection failed"
        ) from None
    return prepared, inspections, _public_plan(prepared, inspections, request)


def plan_feishu_v2_field_provisioning(
    config: AppConfig,
    request: FeishuV2FieldProvisioningRequest | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
) -> FeishuV2FieldProvisioningPlan:
    """Authenticate once and calculate a sanitized five-table field plan."""

    active_request = (
        FeishuV2FieldProvisioningRequest(dry_run=True) if request is None else request
    )
    validate_feishu_v2_field_provisioning_request(active_request)
    _prepared, _inspections, plan = _run_inspection(
        config,
        active_request,
        transport=transport,
    )
    return validate_feishu_v2_field_provisioning_plan(plan)


def _raise_partial_if_needed(
    error: BaseException,
    *,
    successful_create_request_count: int,
    completed_table_count: int,
    current_table_key: str,
    post_write_verification_started: bool = False,
) -> None:
    if successful_create_request_count <= 0:
        return
    if isinstance(error, FeishuV2PartialFieldProvisioningError):
        raise error
    raise FeishuV2PartialFieldProvisioningError(
        successful_create_request_count=successful_create_request_count,
        completed_table_count=completed_table_count,
        current_table_key=current_table_key,
        post_write_verification_started=post_write_verification_started,
    ) from None


def _completed_table_count_after_create(
    *,
    table_index: int,
    inspection: _TableInspection,
    created_count: int,
) -> int:
    if created_count == len(inspection.missing_fields):
        return table_index + 1
    return table_index


def _validate_create_delay(create_delay_seconds: float) -> None:
    if (
        isinstance(create_delay_seconds, bool)
        or not isinstance(create_delay_seconds, (int, float))
        or not isfinite(create_delay_seconds)
        or create_delay_seconds < 0
    ):
        raise ValueError("Feishu V2 field create delay must be non-negative and finite")


def _build_apply_result(
    prepared: _PreparedProvisioning,
    before_inspections: tuple[_TableInspection, ...],
    final_inspections: tuple[_TableInspection, ...],
    created_counts: tuple[int, ...],
) -> FeishuV2FieldProvisioningResult:
    if len(before_inspections) != 5 or len(final_inspections) != 5:
        raise FeishuV2FieldProvisioningVerificationError(stage="final_reread")
    table_results = tuple(
        FeishuV2TableFieldProvisioningResult(
            table_key=before.table_plan.key,
            before_live_field_count=before.schema_plan.current_field_count,
            desired_non_primary_field_count=before.schema_plan.desired_field_count,
            planned_compatible_existing_count=before.schema_plan.compatible_field_count,
            planned_missing_field_count=len(before.schema_plan.missing_field_names),
            planned_incompatible_field_count=len(before.schema_plan.incompatible_fields),
            created_field_count=created_counts[index],
            final_live_field_count=final.schema_plan.current_field_count,
            final_compatible_existing_count=final.schema_plan.compatible_field_count,
            final_missing_field_count=len(final.schema_plan.missing_field_names),
            final_incompatible_field_count=len(final.schema_plan.incompatible_fields),
            primary_text_binding_valid=final.primary_text_binding_valid,
        )
        for index, (before, final) in enumerate(
            zip(before_inspections, final_inspections, strict=True)
        )
    )
    result = FeishuV2FieldProvisioningResult(
        contract_version=prepared.schema_plan.contract_version,
        mode="apply",
        table_count=len(table_results),
        total_before_live_field_count=sum(
            table.before_live_field_count for table in table_results
        ),
        total_desired_non_primary_field_count=sum(
            table.desired_non_primary_field_count for table in table_results
        ),
        total_planned_compatible_count=sum(
            table.planned_compatible_existing_count for table in table_results
        ),
        total_planned_missing_count=sum(
            table.planned_missing_field_count for table in table_results
        ),
        total_planned_incompatible_count=sum(
            table.planned_incompatible_field_count for table in table_results
        ),
        total_created_field_count=sum(table.created_field_count for table in table_results),
        total_final_live_field_count=sum(
            table.final_live_field_count for table in table_results
        ),
        total_final_compatible_count=sum(
            table.final_compatible_existing_count for table in table_results
        ),
        total_final_missing_count=sum(table.final_missing_field_count for table in table_results),
        total_final_incompatible_count=sum(
            table.final_incompatible_field_count for table in table_results
        ),
        tables=table_results,
        authenticated=True,
        network_accessed=True,
        write_operations=sum(created_counts),
        record_operations=0,
        final_verification_passed=True,
    )
    return validate_feishu_v2_field_provisioning_result(result)


def provision_feishu_v2_fields(
    config: AppConfig,
    request: FeishuV2FieldProvisioningRequest,
    *,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    create_delay_seconds: float = DEFAULT_FEISHU_FIELD_CREATE_DELAY_SECONDS,
) -> FeishuV2FieldProvisioningResult:
    """Apply only the complete, explicitly gated five-table field plan."""

    validate_feishu_v2_field_provisioning_request(request)
    if request.apply is not True:
        raise FeishuV2FieldProvisioningRequestError(_REQUEST_ERROR_MESSAGE)
    _validate_create_delay(create_delay_seconds)
    prepared = _prepare_provisioning(config)
    successful_create_request_count = 0
    created_counts = [0] * len(prepared.table_bindings)
    try:
        with FeishuClient.from_config(prepared.client_config, transport=transport) as client:
            client.get_tenant_access_token()
            before_inspections = _inspect_tables(client, prepared)
            before_plan = _public_plan(prepared, before_inspections, request)
            if before_plan.has_blockers:
                raise FeishuV2FieldProvisioningBlockedError(before_plan.blocker_codes)
            expected_count = request.expected_missing_field_count
            if expected_count is None:
                raise FeishuV2FieldProvisioningRequestError(_REQUEST_ERROR_MESSAGE)
            if expected_count != before_plan.total_missing_count:
                raise FeishuV2ExpectedMissingFieldCountMismatchError(
                    expected_count=expected_count,
                    observed_count=before_plan.total_missing_count,
                )

            for table_index, inspection in enumerate(before_inspections):
                for desired_field in inspection.missing_fields:
                    try:
                        created_field = client.create_field(
                            app_token=prepared.app_token,
                            table_id=inspection.table_id,
                            field=desired_field,
                        )
                    except FeishuError as error:
                        _raise_partial_if_needed(
                            error,
                            successful_create_request_count=successful_create_request_count,
                            completed_table_count=table_index,
                            current_table_key=inspection.table_plan.key,
                        )
                        raise
                    except Exception:
                        if successful_create_request_count:
                            raise FeishuV2PartialFieldProvisioningError(
                                successful_create_request_count=successful_create_request_count,
                                completed_table_count=table_index,
                                current_table_key=inspection.table_plan.key,
                                post_write_verification_started=False,
                            ) from None
                        raise FeishuV2FieldProvisioningError(
                            "FEISHU-004 D3A1 field creation failed"
                        ) from None

                    successful_create_request_count += 1
                    created_counts[table_index] += 1
                    try:
                        incompatible_response = compare_field_compatibility(
                            created_field,
                            desired_field,
                        )
                    except Exception:
                        raise FeishuV2PartialFieldProvisioningError(
                            successful_create_request_count=successful_create_request_count,
                            completed_table_count=table_index,
                            current_table_key=inspection.table_plan.key,
                            post_write_verification_started=False,
                        ) from None
                    if incompatible_response is not None:
                        raise FeishuV2PartialFieldProvisioningError(
                            successful_create_request_count=successful_create_request_count,
                            completed_table_count=table_index,
                            current_table_key=inspection.table_plan.key,
                            post_write_verification_started=False,
                        ) from None
                    if successful_create_request_count < before_plan.total_missing_count:
                        try:
                            sleep(create_delay_seconds)
                        except Exception:
                            if successful_create_request_count:
                                raise FeishuV2PartialFieldProvisioningError(
                                    successful_create_request_count=successful_create_request_count,
                                    completed_table_count=_completed_table_count_after_create(
                                        table_index=table_index,
                                        inspection=inspection,
                                        created_count=created_counts[table_index],
                                    ),
                                    current_table_key=inspection.table_plan.key,
                                    post_write_verification_started=False,
                                ) from None
                            raise

            try:
                final_inspections = _inspect_tables(client, prepared)
            except FeishuV2FieldProvisioningVerificationError:
                raise
            except FeishuError:
                raise FeishuV2FieldProvisioningVerificationError(stage="final_reread") from None
            except Exception:
                raise FeishuV2FieldProvisioningVerificationError(stage="final_reread") from None

            final_plan = _public_plan(prepared, final_inspections, request)
            if (
                final_plan.total_missing_count != 0
                or final_plan.total_incompatible_count != 0
                or not all(table.primary_text_binding_valid for table in final_plan.tables)
                or final_plan.total_compatible_count
                != final_plan.total_desired_non_primary_field_count
            ):
                raise FeishuV2FieldProvisioningVerificationError(
                    stage="final_schema",
                    final_missing_field_count=final_plan.total_missing_count,
                    final_incompatible_field_count=final_plan.total_incompatible_count,
                )
    except FeishuV2PartialFieldProvisioningError:
        raise
    except FeishuV2FieldProvisioningVerificationError:
        raise
    except FeishuV2FieldProvisioningError:
        raise
    except FeishuPartialProvisioningError:
        raise FeishuV2FieldProvisioningError(
            "FEISHU-004 D3A1 field creation failed"
        ) from None
    except FeishuRequestError:
        raise
    except FeishuError:
        raise
    except Exception:
        raise FeishuV2FieldProvisioningError(
            "FEISHU-004 D3A1 field provisioning failed"
        ) from None

    return _build_apply_result(
        prepared,
        before_inspections,
        final_inspections,
        tuple(created_counts),
    )


def _display_bool(value: bool) -> str:
    return "true" if value else "false"


def _format_blocker_codes(codes: tuple[str, ...]) -> str:
    return ",".join(codes) if codes else "none"


def format_feishu_v2_field_provisioning_plan(
    plan: FeishuV2FieldProvisioningPlan,
    *,
    elapsed_seconds: float | None = None,
) -> str:
    """Format only canonical keys, counts, and sanitized operation state."""

    validate_feishu_v2_field_provisioning_plan(plan)
    if elapsed_seconds is not None and (
        isinstance(elapsed_seconds, bool)
        or not isinstance(elapsed_seconds, (int, float))
        or not isfinite(elapsed_seconds)
        or elapsed_seconds < 0
    ):
        raise FeishuV2FieldProvisioningError("FEISHU-004 D3A1 elapsed time is invalid")
    lines = [
        "FEISHU-004 D3A1 field provisioning plan:",
        f"mode={plan.mode}",
        f"contract_version={plan.contract_version}",
        f"table_count={plan.table_count}",
        f"total_live_field_count={plan.total_live_field_count}",
        "total_desired_non_primary_field_count="
        f"{plan.total_desired_non_primary_field_count}",
        f"total_compatible_count={plan.total_compatible_count}",
        f"total_missing_count={plan.total_missing_count}",
        f"total_incompatible_count={plan.total_incompatible_count}",
        f"provisioning_required_table_count={plan.provisioning_required_table_count}",
        f"schema_ready_table_count={plan.schema_ready_table_count}",
        f"blocked_table_count={plan.blocked_table_count}",
        f"blocker_codes={_format_blocker_codes(plan.blocker_codes)}",
        f"safe_for_provisioning={_display_bool(plan.safe_for_provisioning)}",
        f"authenticated={_display_bool(plan.authenticated)}",
        f"network_accessed={_display_bool(plan.network_accessed)}",
        f"create_operations={plan.create_operations}",
        f"record_operations={plan.record_operations}",
        "",
    ]
    for table in plan.tables:
        lines.extend(
            (
                f"table_key={table.table_key}",
                f"live_field_count={table.live_field_count}",
                "desired_non_primary_field_count="
                f"{table.desired_non_primary_field_count}",
                f"compatible_existing_count={table.compatible_existing_count}",
                f"missing_field_count={table.missing_field_count}",
                f"incompatible_field_count={table.incompatible_field_count}",
                "primary_text_binding_valid="
                f"{_display_bool(table.primary_text_binding_valid)}",
                f"provisioning_required={_display_bool(table.provisioning_required)}",
                f"safe_for_provisioning={_display_bool(table.safe_for_provisioning)}",
                f"blocker_codes={_format_blocker_codes(table.blocker_codes)}",
                "",
            )
        )
    if elapsed_seconds is not None:
        lines.append(f"elapsed_seconds={elapsed_seconds:.3f}")
    return "\n".join(lines).rstrip()


def format_feishu_v2_field_provisioning_result(
    result: FeishuV2FieldProvisioningResult,
    *,
    elapsed_seconds: float | None = None,
) -> str:
    """Format a successful apply with no field or target identifiers."""

    validate_feishu_v2_field_provisioning_result(result)
    if elapsed_seconds is not None and (
        isinstance(elapsed_seconds, bool)
        or not isinstance(elapsed_seconds, (int, float))
        or not isfinite(elapsed_seconds)
        or elapsed_seconds < 0
    ):
        raise FeishuV2FieldProvisioningError("FEISHU-004 D3A1 elapsed time is invalid")
    lines = [
        "FEISHU-004 D3A1 field provisioning complete:",
        "mode=apply",
        f"contract_version={result.contract_version}",
        f"table_count={result.table_count}",
        f"total_before_live_field_count={result.total_before_live_field_count}",
        "total_desired_non_primary_field_count="
        f"{result.total_desired_non_primary_field_count}",
        f"total_planned_compatible_count={result.total_planned_compatible_count}",
        f"total_planned_missing_count={result.total_planned_missing_count}",
        f"total_planned_incompatible_count={result.total_planned_incompatible_count}",
        f"total_created_field_count={result.total_created_field_count}",
        f"total_final_live_field_count={result.total_final_live_field_count}",
        f"total_final_compatible_count={result.total_final_compatible_count}",
        f"total_final_missing_count={result.total_final_missing_count}",
        f"total_final_incompatible_count={result.total_final_incompatible_count}",
        f"schema_ready_table_count={result.schema_ready_table_count}",
        f"blocked_table_count={result.blocked_table_count}",
        f"authenticated={_display_bool(result.authenticated)}",
        f"network_accessed={_display_bool(result.network_accessed)}",
        f"safe_for_provisioning={_display_bool(result.safe_for_provisioning)}",
        f"write_operations={result.write_operations}",
        f"record_operations={result.record_operations}",
        "",
    ]
    for table in result.tables:
        lines.extend(
            (
                f"table_key={table.table_key}",
                f"before_live_field_count={table.before_live_field_count}",
                "desired_non_primary_field_count="
                f"{table.desired_non_primary_field_count}",
                f"planned_compatible_existing_count={table.planned_compatible_existing_count}",
                f"planned_missing_field_count={table.planned_missing_field_count}",
                f"planned_incompatible_field_count={table.planned_incompatible_field_count}",
                f"created_field_count={table.created_field_count}",
                f"final_live_field_count={table.final_live_field_count}",
                f"final_compatible_existing_count={table.final_compatible_existing_count}",
                f"final_missing_field_count={table.final_missing_field_count}",
                f"final_incompatible_field_count={table.final_incompatible_field_count}",
                "primary_text_binding_valid="
                f"{_display_bool(table.primary_text_binding_valid)}",
                "",
            )
        )
    if elapsed_seconds is not None:
        lines.append(f"elapsed_seconds={elapsed_seconds:.3f}")
    return "\n".join(lines).rstrip()


__all__ = [
    "DEFAULT_FEISHU_FIELD_CREATE_DELAY_SECONDS",
    "FeishuV2ExpectedMissingFieldCountMismatchError",
    "FeishuV2FieldProvisioningBlockedError",
    "FeishuV2FieldProvisioningError",
    "FeishuV2FieldProvisioningIntegrityError",
    "FeishuV2FieldProvisioningPlan",
    "FeishuV2FieldProvisioningRequest",
    "FeishuV2FieldProvisioningRequestError",
    "FeishuV2FieldProvisioningResult",
    "FeishuV2PartialFieldProvisioningError",
    "FeishuV2TableFieldProvisioningPlan",
    "FeishuV2TableFieldProvisioningResult",
    "FeishuV2FieldProvisioningVerificationError",
    "format_feishu_v2_field_provisioning_plan",
    "format_feishu_v2_field_provisioning_result",
    "plan_feishu_v2_field_provisioning",
    "provision_feishu_v2_fields",
    "validate_feishu_v2_field_provisioning_plan",
    "validate_feishu_v2_field_provisioning_request",
    "validate_feishu_v2_field_provisioning_result",
    "validate_feishu_v2_table_field_provisioning_plan",
    "validate_feishu_v2_table_field_provisioning_result",
]

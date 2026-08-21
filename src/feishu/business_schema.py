"""Pure, immutable FEISHU-004 V2 business-schema planning."""

from __future__ import annotations

import builtins
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from .business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
    FeishuBusinessDeliveryContract,
    FeishuBusinessFieldSpec,
    FeishuBusinessTableSpec,
    FeishuLogicalType,
    FeishuRecordIdentitySpec,
    build_feishu_business_delivery_contract,
    validate_feishu_business_delivery_contract,
)
from .business_contract import (
    FEISHU_DASHBOARD_SETUP_STATUS as FEISHU_PHASE_A_DASHBOARD_SETUP_STATUS,
)
from .business_contract import (
    FEISHU_NOTIFICATION_CARD_STATUS as FEISHU_PHASE_A_NOTIFICATION_CARD_STATUS,
)
from .errors import FeishuSchemaValidationError
from .field_schema import FeishuDesiredField, validate_desired_schema

FeishuV2CapabilityStatus = Literal[
    "manual_or_deferred",
    "reference_only",
    "reference_observed_not_accepted",
    "deferred",
]

FEISHU_V2_MANUAL_VIEW_STATUS: Final[str] = "manual_or_deferred_until_verified_contract"
FEISHU_V2_MANUAL_DASHBOARD_STATUS: Final[str] = FEISHU_PHASE_A_DASHBOARD_SETUP_STATUS
FEISHU_V2_NOTIFICATION_CARD_STATUS: Final[str] = FEISHU_PHASE_A_NOTIFICATION_CARD_STATUS
FEISHU_V2_PRIMARY_TEXT_API_TYPE: Final[int] = 1

_VERIFIED_API_TYPES: Final[Mapping[FeishuLogicalType, int]] = MappingProxyType(
    {
        "text": 1,
        "number": 2,
        "date": 5,
        "date-time": 5,
        "checkbox": 7,
    }
)


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryTextBinding:
    """The required existing Bitable primary Text binding for one table."""

    logical_field_name: str = "technical_key"
    logical_type: Literal["text"] = "text"
    verified_api_type: int = FEISHU_V2_PRIMARY_TEXT_API_TYPE
    required_existing_primary_count: int = 1
    create_payload: None = None

    @property
    def is_existing_primary(self) -> bool:
        return True

    def __repr__(self) -> str:
        return (
            "FeishuV2PrimaryTextBinding(logical_field_name='technical_key', existing_primary=True)"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2DesiredField:
    """One non-primary logical field and its verified API metadata."""

    name: str
    display_order: int
    logical_type: FeishuLogicalType
    verified_api_type: int
    property: Mapping[str, str | bool] | None
    ui_type: None = None

    @builtins.property
    def field_name(self) -> str:
        """Return the canonical business field name."""

        return self.name

    @builtins.property
    def api_type(self) -> int:
        """Return the verified Feishu API type integer."""

        return self.verified_api_type

    @builtins.property
    def formatter(self) -> str | None:
        if self.property is None:
            return None
        value = self.property.get("formatter")
        if isinstance(value, str):
            return value
        value = self.property.get("date_formatter")
        return value if isinstance(value, str) else None

    @builtins.property
    def auto_fill(self) -> bool | None:
        if self.property is None:
            return None
        value = self.property.get("auto_fill")
        return value if isinstance(value, bool) else None

    def __repr__(self) -> str:
        return (
            "FeishuV2DesiredField("
            f"name={self.name!r}, display_order={self.display_order!r}, "
            f"logical_type={self.logical_type!r}, api_type={self.verified_api_type!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2UnsupportedCapability:
    """One stable capability boundary deferred to a later verified phase."""

    code: str
    status: FeishuV2CapabilityStatus
    reason: str
    owning_later_phase: str
    covered_api_support_entries: tuple[tuple[str, str], ...] = ()

    @property
    def capability_code(self) -> str:
        return self.code

    @property
    def owner(self) -> str:
        return self.owning_later_phase

    @property
    def owning_phase(self) -> str:
        return self.owning_later_phase

    @property
    def covered_matrix_entries(self) -> tuple[tuple[str, str], ...]:
        return self.covered_api_support_entries

    @property
    def phase_a_api_support_entries(self) -> tuple[tuple[str, str], ...]:
        return self.covered_api_support_entries

    def __repr__(self) -> str:
        return f"FeishuV2UnsupportedCapability(code={self.code!r}, status={self.status!r})"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableSchemaPlan:
    """Sanitized metadata plan for one canonical business table."""

    key: str
    name: str
    record_identity: str
    technical_key_strategy: str
    identity_specs: tuple[FeishuRecordIdentitySpec, ...]
    primary_text_binding: FeishuV2PrimaryTextBinding
    non_primary_fields: tuple[FeishuV2DesiredField, ...]
    total_field_count: int
    non_primary_field_count: int
    supported_field_count: int
    unsupported_field_count: int
    unsupported_reasons: tuple[str, ...]
    stale_record_policy: str
    manual_view_status: str
    manual_dashboard_status: str

    @property
    def primary_binding(self) -> FeishuV2PrimaryTextBinding:
        return self.primary_text_binding

    @property
    def desired_fields(self) -> tuple[FeishuV2DesiredField, ...]:
        return self.non_primary_fields

    @property
    def field_count(self) -> int:
        return self.total_field_count

    @property
    def logical_field_count(self) -> int:
        return self.total_field_count

    @property
    def supported_non_primary_field_count(self) -> int:
        return self.supported_field_count

    @property
    def unsupported_schema_field_count(self) -> int:
        return self.unsupported_field_count

    @property
    def technical_primary_key_contract(self) -> str:
        return self.technical_key_strategy

    @property
    def record_identity_specs(self) -> tuple[FeishuRecordIdentitySpec, ...]:
        return self.identity_specs

    @property
    def required_primary_binding_count(self) -> int:
        return self.primary_text_binding.required_existing_primary_count

    def __repr__(self) -> str:
        return (
            "FeishuV2TableSchemaPlan("
            f"key={self.key!r}, total_field_count={self.total_field_count!r}, "
            f"non_primary_field_count={self.non_primary_field_count!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2SchemaPlan:
    """Complete credential-free, deterministic FEISHU-004 schema plan."""

    contract_version: str
    tables: tuple[FeishuV2TableSchemaPlan, ...]
    total_logical_field_count: int
    total_required_primary_binding_count: int
    total_non_primary_field_count: int
    total_supported_non_primary_field_count: int
    total_unsupported_schema_field_count: int
    unsupported_capabilities: tuple[FeishuV2UnsupportedCapability, ...]
    stale_record_policy_summary: tuple[tuple[str, str], ...]
    manual_view_status: str
    manual_dashboard_status: str
    notification_card_status: str
    config_accessed: bool
    credentials_accessed: bool
    network_accessed: bool
    database_accessed: bool
    file_writes: bool
    runtime_target_identifiers_present: bool

    @property
    def table_count(self) -> int:
        return len(self.tables)

    @property
    def table_plans(self) -> tuple[FeishuV2TableSchemaPlan, ...]:
        return self.tables

    @property
    def logical_field_count(self) -> int:
        return self.total_logical_field_count

    @property
    def non_primary_field_count(self) -> int:
        return self.total_non_primary_field_count

    @property
    def supported_non_primary_field_count(self) -> int:
        return self.total_supported_non_primary_field_count

    @property
    def required_primary_binding_count(self) -> int:
        return self.total_required_primary_binding_count

    @property
    def configuration_accessed(self) -> bool:
        return self.config_accessed

    @property
    def runtime_identifiers_present(self) -> bool:
        return self.runtime_target_identifiers_present

    @property
    def unsupported_schema_field_count(self) -> int:
        return self.total_unsupported_schema_field_count

    @property
    def unsupported_capability_count(self) -> int:
        return len(self.unsupported_capabilities)

    @property
    def unsupported_capability_codes(self) -> tuple[str, ...]:
        return tuple(capability.code for capability in self.unsupported_capabilities)

    @property
    def dashboard_setup_status(self) -> str:
        return self.manual_dashboard_status

    @property
    def notification_card_implementation_status(self) -> str:
        return self.notification_card_status

    @property
    def total_supported_field_count(self) -> int:
        return self.total_supported_non_primary_field_count

    def __repr__(self) -> str:
        return (
            "FeishuV2SchemaPlan("
            f"contract_version={self.contract_version!r}, table_count={self.table_count!r}, "
            f"total_logical_field_count={self.total_logical_field_count!r})"
        )


def _property_for_field(field: FeishuBusinessFieldSpec) -> Mapping[str, str | bool] | None:
    if field.logical_type == "number":
        if field.formatter is None:
            raise FeishuSchemaValidationError(f"number field {field.name} has no formatter")
        return MappingProxyType({"formatter": field.formatter})
    if field.logical_type in {"date", "date-time"}:
        if field.formatter is None:
            raise FeishuSchemaValidationError(f"date field {field.name} has no formatter")
        return MappingProxyType({"date_formatter": field.formatter, "auto_fill": False})
    return None


def _build_desired_field(field: FeishuBusinessFieldSpec) -> FeishuV2DesiredField:
    if field.is_primary_technical_key:
        raise FeishuSchemaValidationError(
            "technical_key must be represented by the existing primary binding"
        )
    if field.logical_type not in _VERIFIED_API_TYPES:
        raise FeishuSchemaValidationError(f"unsupported FEISHU-004 logical type for {field.name}")
    property_value = _property_for_field(field)
    verified_field = FeishuDesiredField(
        field_name=field.name,
        logical_type=field.logical_type,
        verified_api_type=_VERIFIED_API_TYPES[field.logical_type],
        ui_type=None,
        property=property_value,
        display_order=1,
    )
    # This is the existing FEISHU-002 validator and formatter registry.  The
    # V2 plan does not create or expose its API payload.
    validate_desired_schema((verified_field,))
    return FeishuV2DesiredField(
        name=field.name,
        display_order=field.display_order,
        logical_type=field.logical_type,
        verified_api_type=verified_field.verified_api_type,
        property=verified_field.property,
        ui_type=None,
    )


def _build_table_plan(
    table: FeishuBusinessTableSpec,
    *,
    dashboard_status: str,
) -> FeishuV2TableSchemaPlan:
    primary_fields = tuple(field for field in table.fields if field.is_primary_technical_key)
    if len(primary_fields) != 1 or primary_fields[0].name != "technical_key":
        raise FeishuSchemaValidationError(
            f"{table.key} must have exactly one technical_key primary binding"
        )
    non_primary_fields = tuple(
        _build_desired_field(field) for field in table.fields if not field.is_primary_technical_key
    )
    expected_non_primary_count = len(table.fields) - 1
    if len(non_primary_fields) != expected_non_primary_count:
        raise FeishuSchemaValidationError(f"{table.key} non-primary field count is inconsistent")
    return FeishuV2TableSchemaPlan(
        key=table.key,
        name=table.name,
        record_identity=table.record_identity,
        technical_key_strategy=table.technical_key_strategy,
        identity_specs=table.identity_specs,
        primary_text_binding=FeishuV2PrimaryTextBinding(),
        non_primary_fields=non_primary_fields,
        total_field_count=len(table.fields),
        non_primary_field_count=len(non_primary_fields),
        supported_field_count=len(non_primary_fields),
        unsupported_field_count=0,
        unsupported_reasons=(),
        stale_record_policy=table.stale_record_policy,
        manual_view_status=FEISHU_V2_MANUAL_VIEW_STATUS,
        manual_dashboard_status=dashboard_status,
    )


FEISHU_V2_CAPABILITY_API_COVERAGE: Final[
    Mapping[str, tuple[tuple[str, str], ...]]
] = MappingProxyType(
    {
        "role_views": (
            ("manual_or_deferred_until_verified_contract", "view creation"),
        ),
        "dashboards": (
            ("manual_or_deferred_until_verified_contract", "dashboard creation"),
            ("manual_or_deferred_until_verified_contract", "dashboard component creation"),
        ),
        "interactive_cards": (
            ("reference_observed_not_yet_accepted", "interactive message sending"),
            ("reference_observed_not_yet_accepted", "multiple chat recipients"),
        ),
        "field_option_colors": (
            ("reference_observed_not_yet_accepted", "field-option color updates"),
            ("manual_or_deferred_until_verified_contract", "automated color updates"),
        ),
        "multi_select_values": (
            ("reference_observed_not_yet_accepted", "multi-select record values"),
        ),
        "hyperlink_values": (
            ("reference_observed_not_yet_accepted", "hyperlink record values"),
        ),
        "record_deletion": (
            ("manual_or_deferred_until_verified_contract", "record deletion"),
        ),
        "stale_record_deletion": (
            ("manual_or_deferred_until_verified_contract", "stale-record deletion"),
        ),
    }
)

_CAPABILITY_METADATA: Final[
    Mapping[str, tuple[FeishuV2CapabilityStatus, str, str]]
] = MappingProxyType(
    {
        "role_views": (
            "manual_or_deferred",
            (
                "Role-view IDs are optional configuration, and view creation or updates "
                "are not verified."
            ),
            "FEISHU-004 later verified view phase",
        ),
        "dashboards": (
            "manual_or_deferred",
            "Dashboard and component APIs are not verified or planned as request payloads.",
            "FEISHU-004 later verified dashboard phase",
        ),
        "interactive_cards": (
            "reference_only",
            "The notification card remains a frozen reference contract without message requests.",
            "FEISHU-004 later notification phase",
        ),
        "field_option_colors": (
            "reference_observed_not_accepted",
            (
                "Observed option colors are reference evidence and have no accepted "
                "field-update contract."
            ),
            "FEISHU-004 later verified field-options phase",
        ),
        "multi_select_values": (
            "reference_observed_not_accepted",
            (
                "List-valued presentation evidence remains deterministic text until "
                "multi-select support is verified."
            ),
            "FEISHU-004 later verified value-types phase",
        ),
        "hyperlink_values": (
            "reference_observed_not_accepted",
            (
                "Hyperlink values remain reference-observed and have no accepted "
                "record-value contract."
            ),
            "FEISHU-004 later verified value-types phase",
        ),
        "record_deletion": (
            "deferred",
            "Record deletion is outside the schema-planning boundary.",
            "FEISHU-004 later synchronization phase",
        ),
        "stale_record_deletion": (
            "deferred",
            "Stale-record deletion remains deferred; each table keeps fail_before_write.",
            "FEISHU-004 later synchronization phase",
        ),
    }
)


def _validate_capability_coverage(
    contract: FeishuBusinessDeliveryContract,
) -> tuple[tuple[str, str], ...]:
    matrix = contract.api_support_matrix
    if not isinstance(matrix, Mapping):
        raise FeishuSchemaValidationError("Phase A API-support matrix is invalid")

    expected_statuses = {
        "already_verified_current_repository",
        "reference_observed_not_yet_accepted",
        "manual_or_deferred_until_verified_contract",
    }
    if set(matrix) != expected_statuses:
        raise FeishuSchemaValidationError("Phase A API-support matrix categories changed")

    matrix_entries: list[tuple[str, str]] = []
    for status, entries in matrix.items():
        if not isinstance(entries, tuple) or any(not isinstance(entry, str) for entry in entries):
            raise FeishuSchemaValidationError("Phase A API-support matrix entries are invalid")
        if status != "already_verified_current_repository":
            matrix_entries.extend((status, entry) for entry in entries)

    if len(matrix_entries) != len(set(matrix_entries)):
        raise FeishuSchemaValidationError("Phase A API-support matrix entries are duplicated")

    covered_entries = tuple(
        entry
        for code in FEISHU_V2_CAPABILITY_API_COVERAGE
        for entry in FEISHU_V2_CAPABILITY_API_COVERAGE[code]
    )
    if len(covered_entries) != len(set(covered_entries)):
        raise FeishuSchemaValidationError("Phase B capability coverage is duplicated")
    if set(covered_entries) != set(matrix_entries):
        raise FeishuSchemaValidationError("Phase B capability coverage does not match Phase A")
    return tuple(matrix_entries)


def _phase_a_dashboard_status(contract: FeishuBusinessDeliveryContract) -> str:
    statuses = tuple(dashboard.setup_status for dashboard in contract.dashboards)
    if not statuses or len(set(statuses)) != 1:
        raise FeishuSchemaValidationError("Phase A dashboard statuses are inconsistent")
    return statuses[0]


def _unsupported_capabilities(
    contract: FeishuBusinessDeliveryContract,
) -> tuple[FeishuV2UnsupportedCapability, ...]:
    _validate_capability_coverage(contract)
    capabilities: list[FeishuV2UnsupportedCapability] = []
    for code, entries in FEISHU_V2_CAPABILITY_API_COVERAGE.items():
        status, reason, owning_phase = _CAPABILITY_METADATA[code]
        capabilities.append(
            FeishuV2UnsupportedCapability(
                code=code,
                status=status,
                reason=reason,
                owning_later_phase=owning_phase,
                covered_api_support_entries=entries,
            )
        )
    return tuple(capabilities)


def _validated_phase_a_contract(
    contract: FeishuBusinessDeliveryContract,
) -> FeishuBusinessDeliveryContract:
    try:
        return validate_feishu_business_delivery_contract(contract)
    except ValueError:
        raise FeishuSchemaValidationError("Phase A contract validation failed") from None


def build_feishu_v2_schema_plan(
    *,
    contract: FeishuBusinessDeliveryContract | None = None,
) -> FeishuV2SchemaPlan:
    """Build the V2 schema metadata plan from the Phase A contract only."""

    if contract is None:
        contract = build_feishu_business_delivery_contract()
    contract = _validated_phase_a_contract(contract)
    dashboard_status = _phase_a_dashboard_status(contract)
    tables = tuple(
        _build_table_plan(table, dashboard_status=dashboard_status) for table in contract.tables
    )
    unsupported_capabilities = _unsupported_capabilities(contract)
    plan = FeishuV2SchemaPlan(
        contract_version=contract.contract_version,
        tables=tables,
        total_logical_field_count=sum(table.total_field_count for table in tables),
        total_required_primary_binding_count=sum(
            table.required_primary_binding_count for table in tables
        ),
        total_non_primary_field_count=sum(table.non_primary_field_count for table in tables),
        total_supported_non_primary_field_count=sum(
            table.supported_field_count for table in tables
        ),
        total_unsupported_schema_field_count=sum(table.unsupported_field_count for table in tables),
        unsupported_capabilities=unsupported_capabilities,
        stale_record_policy_summary=tuple(
            (table.key, table.stale_record_policy) for table in tables
        ),
        manual_view_status=FEISHU_V2_MANUAL_VIEW_STATUS,
        manual_dashboard_status=dashboard_status,
        notification_card_status=contract.notification_card.implementation_status,
        config_accessed=False,
        credentials_accessed=False,
        network_accessed=False,
        database_accessed=False,
        file_writes=False,
        runtime_target_identifiers_present=False,
    )
    return validate_feishu_v2_schema_plan(plan, contract=contract)


def validate_feishu_v2_schema_plan(
    plan: FeishuV2SchemaPlan,
    *,
    contract: FeishuBusinessDeliveryContract | None = None,
) -> FeishuV2SchemaPlan:
    """Validate the immutable V2 plan against the frozen Phase A contract."""

    if not isinstance(plan, FeishuV2SchemaPlan):
        raise FeishuSchemaValidationError("plan must be a FeishuV2SchemaPlan")
    if contract is None:
        contract = build_feishu_business_delivery_contract()
    contract = _validated_phase_a_contract(contract)
    phase_a_dashboard_status = _phase_a_dashboard_status(contract)
    if plan.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        raise FeishuSchemaValidationError("V2 schema plan contract version changed")
    if not isinstance(plan.tables, tuple):
        raise FeishuSchemaValidationError("V2 schema tables must be immutable")
    if not isinstance(plan.unsupported_capabilities, tuple):
        raise FeishuSchemaValidationError("V2 capability metadata must be immutable")
    if not isinstance(plan.stale_record_policy_summary, tuple):
        raise FeishuSchemaValidationError("stale-record policy metadata must be immutable")
    if len(plan.tables) != len(CANONICAL_BUSINESS_TABLES):
        raise FeishuSchemaValidationError("V2 schema plan must contain five tables")
    if tuple((table.key, table.name) for table in plan.tables) != CANONICAL_BUSINESS_TABLES:
        raise FeishuSchemaValidationError("V2 schema plan table order changed")

    for expected_table, planned_table in zip(contract.tables, plan.tables, strict=True):
        if (
            planned_table.record_identity != expected_table.record_identity
            or planned_table.technical_key_strategy != expected_table.technical_key_strategy
        ):
            raise FeishuSchemaValidationError(
                f"primary-key contract changed for {planned_table.key}"
            )
        if planned_table.identity_specs != expected_table.identity_specs:
            raise FeishuSchemaValidationError(
                f"identity specifications changed for {planned_table.key}"
            )
        if planned_table.stale_record_policy != expected_table.stale_record_policy:
            raise FeishuSchemaValidationError(
                f"stale-record policy changed for {planned_table.key}"
            )
        if planned_table.primary_text_binding != FeishuV2PrimaryTextBinding():
            raise FeishuSchemaValidationError(
                f"primary Text binding changed for {planned_table.key}"
            )
        expected_fields = tuple(
            _build_desired_field(field)
            for field in expected_table.fields
            if not field.is_primary_technical_key
        )
        if planned_table.non_primary_fields != expected_fields:
            raise FeishuSchemaValidationError(
                f"non-primary field contract changed for {planned_table.key}"
            )
        if planned_table.total_field_count != len(expected_table.fields):
            raise FeishuSchemaValidationError(f"total field count changed for {planned_table.key}")
        if planned_table.non_primary_field_count != len(expected_fields):
            raise FeishuSchemaValidationError(
                f"non-primary field count changed for {planned_table.key}"
            )
        if planned_table.supported_field_count != len(expected_fields):
            raise FeishuSchemaValidationError(
                f"supported field count changed for {planned_table.key}"
            )
        if planned_table.unsupported_field_count != 0 or planned_table.unsupported_reasons:
            raise FeishuSchemaValidationError(
                f"unsupported schema fields appeared in {planned_table.key}"
            )
        if (
            planned_table.manual_view_status != FEISHU_V2_MANUAL_VIEW_STATUS
            or planned_table.manual_dashboard_status != phase_a_dashboard_status
        ):
            raise FeishuSchemaValidationError(
                f"manual presentation status changed for {planned_table.key}"
            )
        if not isinstance(planned_table.non_primary_fields, tuple):
            raise FeishuSchemaValidationError("V2 non-primary fields must be immutable")
        for field in planned_table.non_primary_fields:
            if field.property is not None and not isinstance(field.property, MappingProxyType):
                raise FeishuSchemaValidationError(
                    f"field property must be immutable for {planned_table.key}"
                )
            if field.ui_type is not None:
                raise FeishuSchemaValidationError(f"ui_type must be omitted for {field.name}")

    expected_capabilities = _unsupported_capabilities(contract)
    if plan.unsupported_capabilities != expected_capabilities:
        raise FeishuSchemaValidationError("unsupported capability contract changed")
    if plan.stale_record_policy_summary != tuple(
        (table.key, table.stale_record_policy) for table in plan.tables
    ):
        raise FeishuSchemaValidationError("stale-record policy summary is inconsistent")
    if plan.manual_view_status != FEISHU_V2_MANUAL_VIEW_STATUS:
        raise FeishuSchemaValidationError("manual view status changed")
    if plan.manual_dashboard_status != phase_a_dashboard_status:
        raise FeishuSchemaValidationError("manual dashboard status changed")
    if phase_a_dashboard_status != FEISHU_V2_MANUAL_DASHBOARD_STATUS:
        raise FeishuSchemaValidationError("dashboard status is not Phase A")
    if plan.notification_card_status != contract.notification_card.implementation_status:
        raise FeishuSchemaValidationError("notification card status changed")
    if plan.notification_card_status != FEISHU_V2_NOTIFICATION_CARD_STATUS:
        raise FeishuSchemaValidationError("notification card status is not Phase A")

    expected_logical_count = sum(table.total_field_count for table in plan.tables)
    expected_primary_count = sum(table.required_primary_binding_count for table in plan.tables)
    expected_non_primary_count = sum(table.non_primary_field_count for table in plan.tables)
    expected_supported_count = sum(table.supported_field_count for table in plan.tables)
    if (
        plan.total_logical_field_count != expected_logical_count
        or plan.total_required_primary_binding_count != expected_primary_count
        or plan.total_non_primary_field_count != expected_non_primary_count
        or plan.total_supported_non_primary_field_count != expected_supported_count
        or plan.total_unsupported_schema_field_count != 0
    ):
        raise FeishuSchemaValidationError("V2 schema plan aggregate counts are inconsistent")
    if any(
        flag is not False
        for flag in (
            plan.config_accessed,
            plan.credentials_accessed,
            plan.network_accessed,
            plan.database_accessed,
            plan.file_writes,
            plan.runtime_target_identifiers_present,
        )
    ):
        raise FeishuSchemaValidationError("V2 schema plan crossed a disabled boundary")
    return plan


def format_feishu_v2_schema_plan_only(plan: FeishuV2SchemaPlan | None = None) -> str:
    """Format only deterministic aggregates, canonical keys, and capability codes."""

    resolved_plan = (
        build_feishu_v2_schema_plan() if plan is None else validate_feishu_v2_schema_plan(plan)
    )
    return "\n".join(
        (
            "FEISHU-004 V2 schema plan:",
            "mode=plan-only",
            f"contract_version={resolved_plan.contract_version}",
            f"table_count={resolved_plan.table_count}",
            f"total_logical_field_count={resolved_plan.total_logical_field_count}",
            f"total_required_primary_binding_count={resolved_plan.total_required_primary_binding_count}",
            f"total_non_primary_field_count={resolved_plan.total_non_primary_field_count}",
            f"total_supported_non_primary_field_count={resolved_plan.total_supported_non_primary_field_count}",
            f"total_unsupported_schema_field_count={resolved_plan.total_unsupported_schema_field_count}",
            f"unsupported_capability_count={resolved_plan.unsupported_capability_count}",
            "config_accessed=false",
            "credentials_accessed=false",
            "network_accessed=false",
            "database_accessed=false",
            "file_writes=false",
            "runtime_target_identifiers_present=false",
            "canonical_table_keys=" + ",".join(table.key for table in resolved_plan.tables),
            "unsupported_capability_codes=" + ",".join(resolved_plan.unsupported_capability_codes),
            *(
                line
                for table in resolved_plan.tables
                for line in (
                    f"table_{table.key}_logical_field_count={table.total_field_count}",
                    f"table_{table.key}_non_primary_field_count={table.non_primary_field_count}",
                )
            ),
            "stale_record_policy_summary="
            + ",".join(
                f"{table_key}:{policy}"
                for table_key, policy in resolved_plan.stale_record_policy_summary
            ),
            f"manual_view_status={resolved_plan.manual_view_status}",
            f"dashboard_setup_status={resolved_plan.dashboard_setup_status}",
            f"notification_card_implementation_status={resolved_plan.notification_card_implementation_status}",
        )
    )


__all__ = [
    "FEISHU_V2_MANUAL_DASHBOARD_STATUS",
    "FEISHU_V2_MANUAL_VIEW_STATUS",
    "FEISHU_V2_NOTIFICATION_CARD_STATUS",
    "FEISHU_V2_CAPABILITY_API_COVERAGE",
    "FeishuV2DesiredField",
    "FeishuV2PrimaryTextBinding",
    "FeishuV2SchemaPlan",
    "FeishuV2TableSchemaPlan",
    "FeishuV2UnsupportedCapability",
    "build_feishu_v2_schema_plan",
    "format_feishu_v2_schema_plan_only",
    "validate_feishu_v2_schema_plan",
]

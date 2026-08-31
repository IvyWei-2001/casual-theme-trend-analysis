"""FEISHU-004 Phase D2A live read-only field and record-count preflight.

This workflow consumes only the validated V2 delivery configuration, performs
one tenant-token authentication, and inspects the five canonical Bitable
tables with GET-only field and count-safe record reads.  It never creates or
updates fields or records and never retains live cell values in its result.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Final, NoReturn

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
    FeishuSchemaIntegrityError,
)
from ..feishu.field_schema import FeishuDesiredField, FeishuSchemaPlan
from ..feishu.models import FeishuBitableField, FeishuClientConfig
from ..feishu.provisioning import build_feishu_schema_plan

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
_INCOMPATIBLE_SCHEMA_BLOCKER_CODE: Final[str] = "incompatible_existing_fields"
_TABLE_COUNT_FIELDS: Final[tuple[str, ...]] = (
    "live_field_count",
    "desired_non_primary_field_count",
    "compatible_existing_count",
    "missing_field_count",
    "incompatible_field_count",
    "record_page_count",
    "record_count",
    "records_with_primary_value",
    "records_without_primary_value",
    "observed_field_name_count",
)
_RESULT_COUNT_FIELDS: Final[tuple[str, ...]] = (
    "table_count",
    "total_live_field_count",
    "total_desired_non_primary_field_count",
    "total_compatible_count",
    "total_missing_count",
    "total_incompatible_count",
    "total_record_count",
    "total_records_with_primary_values",
    "total_records_without_primary_values",
    "primary_invalid_table_count",
    "provisioning_required_table_count",
    "schema_ready_table_count",
    "write_operations",
)


class FeishuV2ReadOnlyPreflightError(FeishuError):
    """Raised when D2A cannot complete a sanitized read-only preflight."""


def _raise_invalid_request() -> NoReturn:
    raise FeishuV2ReadOnlyPreflightError(
        "FEISHU-004 D2A public request model is invalid"
    )


def _raise_invalid_table_result() -> NoReturn:
    raise FeishuV2ReadOnlyPreflightError(
        "FEISHU-004 D2A public table result is invalid"
    )


def _raise_invalid_result() -> NoReturn:
    raise FeishuV2ReadOnlyPreflightError(
        "FEISHU-004 D2A public aggregate result is invalid"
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


def validate_feishu_v2_readonly_preflight_request(
    value: object,
) -> FeishuV2ReadOnlyPreflightRequest:
    """Validate the exact read-only request without exposing submitted values."""

    if type(value) is not FeishuV2ReadOnlyPreflightRequest:
        _raise_invalid_request()
    request = value
    if request.read_only is not True:
        _raise_invalid_request()
    return request


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2ReadOnlyPreflightRequest:
    """The one permitted D2A execution mode."""

    read_only: bool = True

    def __post_init__(self) -> None:
        validate_feishu_v2_readonly_preflight_request(self)

    def __repr__(self) -> str:
        if self.read_only is True:
            return "FeishuV2ReadOnlyPreflightRequest(read_only=True)"
        return "FeishuV2ReadOnlyPreflightRequest(<invalid>)"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableReadOnlyPreflight:
    """Sanitized field and record-count state for one canonical table."""

    table_key: str
    live_field_count: int
    desired_non_primary_field_count: int
    compatible_existing_count: int
    missing_field_count: int
    incompatible_field_count: int
    primary_text_binding_valid: bool
    provisioning_required: bool
    schema_complete_and_compatible: bool
    record_page_count: int
    record_count: int
    records_with_primary_value: int
    records_without_primary_value: int
    observed_field_name_count: int

    def __post_init__(self) -> None:
        validate_feishu_v2_table_readonly_preflight(self)

    @property
    def blocker_codes(self) -> tuple[str, ...]:
        """Return stable machine-readable blockers for this table."""

        if self.incompatible_field_count > 0:
            return (_INCOMPATIBLE_SCHEMA_BLOCKER_CODE,)
        return ()

    @property
    def has_blockers(self) -> bool:
        """Return whether this table blocks the next delivery phase."""

        return bool(self.blocker_codes)

    @property
    def safe_for_provisioning(self) -> bool:
        """Return whether later field provisioning is structurally safe."""

        return (
            self.primary_text_binding_valid is True
            and self.incompatible_field_count == 0
        )

    @property
    def schema_ready(self) -> bool:
        """Return whether this table is complete and safe for a later phase."""

        return self.schema_complete_and_compatible

    def __repr__(self) -> str:
        try:
            validate_feishu_v2_table_readonly_preflight(self)
        except Exception:
            return "FeishuV2TableReadOnlyPreflight(<invalid>)"
        return (
            "FeishuV2TableReadOnlyPreflight("
            f"table_key={_safe_table_key(self.table_key)!r}, "
            f"live_field_count={_safe_count(self.live_field_count)!r}, "
            "desired_non_primary_field_count="
            f"{_safe_count(self.desired_non_primary_field_count)!r}, "
            f"compatible_existing_count={_safe_count(self.compatible_existing_count)!r}, "
            f"missing_field_count={_safe_count(self.missing_field_count)!r}, "
            f"incompatible_field_count={_safe_count(self.incompatible_field_count)!r}, "
            f"record_count={_safe_count(self.record_count)!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2ReadOnlyPreflightResult:
    """Complete sanitized D2A result without runtime identifiers or cells."""

    contract_version: str
    table_count: int
    total_live_field_count: int
    total_desired_non_primary_field_count: int
    total_compatible_count: int
    total_missing_count: int
    total_incompatible_count: int
    total_record_count: int
    total_records_with_primary_values: int
    total_records_without_primary_values: int
    primary_invalid_table_count: int
    provisioning_required_table_count: int
    schema_ready_table_count: int
    tables: tuple[FeishuV2TableReadOnlyPreflight, ...]
    authenticated: bool
    network_accessed: bool
    write_operations: int

    def __post_init__(self) -> None:
        validate_feishu_v2_readonly_preflight_result(self)

    @property
    def table_results(self) -> tuple[FeishuV2TableReadOnlyPreflight, ...]:
        """Return the canonical table result tuple."""

        return self.tables

    @property
    def blocked_table_count(self) -> int:
        """Return the number of tables with an incompatible-schema blocker."""

        return sum(table.has_blockers for table in self.tables)

    @property
    def blocker_codes(self) -> tuple[str, ...]:
        """Return the stable union of table blockers in canonical order."""

        codes: list[str] = []
        for table in self.tables:
            for code in table.blocker_codes:
                if code not in codes:
                    codes.append(code)
        return tuple(codes)

    @property
    def has_blockers(self) -> bool:
        """Return whether any table blocks the next delivery phase."""

        return bool(self.blocker_codes)

    @property
    def safe_for_provisioning(self) -> bool:
        """Return whether every table is safe for later field provisioning."""

        return all(table.safe_for_provisioning for table in self.tables)

    def __repr__(self) -> str:
        try:
            validate_feishu_v2_readonly_preflight_result(self)
        except Exception:
            return "FeishuV2ReadOnlyPreflightResult(<invalid>)"
        return (
            "FeishuV2ReadOnlyPreflightResult("
            f"contract_version={self.contract_version!r}, "
            f"table_count={_safe_count(self.table_count)!r}, "
            f"total_live_field_count={_safe_count(self.total_live_field_count)!r}, "
            "total_desired_non_primary_field_count="
            f"{_safe_count(self.total_desired_non_primary_field_count)!r}, "
            f"total_compatible_count={_safe_count(self.total_compatible_count)!r}, "
            f"total_missing_count={_safe_count(self.total_missing_count)!r}, "
            f"total_incompatible_count={_safe_count(self.total_incompatible_count)!r}, "
            f"total_record_count={_safe_count(self.total_record_count)!r}, "
            f"schema_ready_table_count={_safe_count(self.schema_ready_table_count)!r}, "
            f"authenticated={self.authenticated!r}, "
            f"network_accessed={self.network_accessed!r}, "
            f"write_operations={_safe_count(self.write_operations)!r})"
        )


def validate_feishu_v2_table_readonly_preflight(
    value: object,
) -> FeishuV2TableReadOnlyPreflight:
    """Validate one sanitized table result without exposing submitted values."""

    if type(value) is not FeishuV2TableReadOnlyPreflight:
        _raise_invalid_table_result()
    table = value
    if (
        not isinstance(table.table_key, str)
        or table.table_key not in _CANONICAL_TABLE_KEY_SET
    ):
        _raise_invalid_table_result()
    if not all(
        _is_non_negative_integer(getattr(table, field_name))
        for field_name in _TABLE_COUNT_FIELDS
    ):
        _raise_invalid_table_result()
    if table.record_page_count <= 0:
        _raise_invalid_table_result()
    if not isinstance(table.primary_text_binding_valid, bool):
        _raise_invalid_table_result()
    if table.primary_text_binding_valid is not True:
        _raise_invalid_table_result()
    if not isinstance(table.provisioning_required, bool):
        _raise_invalid_table_result()
    if not isinstance(table.schema_complete_and_compatible, bool):
        _raise_invalid_table_result()
    if (
        table.compatible_existing_count
        + table.missing_field_count
        + table.incompatible_field_count
        != table.desired_non_primary_field_count
    ):
        _raise_invalid_table_result()
    if table.live_field_count < (
        1 + table.compatible_existing_count + table.incompatible_field_count
    ):
        _raise_invalid_table_result()
    if (
        table.records_with_primary_value + table.records_without_primary_value
        != table.record_count
    ):
        _raise_invalid_table_result()
    if table.provisioning_required is not (table.missing_field_count > 0):
        _raise_invalid_table_result()
    if table.schema_complete_and_compatible is not (
        table.primary_text_binding_valid is True
        and table.missing_field_count == 0
        and table.incompatible_field_count == 0
    ):
        _raise_invalid_table_result()
    return table


def validate_feishu_v2_readonly_preflight_result(
    value: object,
) -> FeishuV2ReadOnlyPreflightResult:
    """Validate the complete sanitized result and all aggregate invariants."""

    if type(value) is not FeishuV2ReadOnlyPreflightResult:
        _raise_invalid_result()
    result = value
    if result.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        _raise_invalid_result()
    if not isinstance(result.tables, tuple) or len(result.tables) != 5:
        _raise_invalid_result()
    for table in result.tables:
        validate_feishu_v2_table_readonly_preflight(table)
    if tuple(table.table_key for table in result.tables) != _CANONICAL_TABLE_KEYS:
        _raise_invalid_result()
    if len({table.table_key for table in result.tables}) != 5:
        _raise_invalid_result()
    if not all(
        _is_non_negative_integer(getattr(result, field_name))
        for field_name in _RESULT_COUNT_FIELDS
    ):
        _raise_invalid_result()
    if result.table_count != 5:
        _raise_invalid_result()
    if result.primary_invalid_table_count != 0:
        _raise_invalid_result()
    if not isinstance(result.authenticated, bool) or result.authenticated is not True:
        _raise_invalid_result()
    if not isinstance(result.network_accessed, bool) or result.network_accessed is not True:
        _raise_invalid_result()
    if result.write_operations != 0:
        _raise_invalid_result()

    if result.total_live_field_count != sum(
        table.live_field_count for table in result.tables
    ):
        _raise_invalid_result()
    if result.total_desired_non_primary_field_count != sum(
        table.desired_non_primary_field_count for table in result.tables
    ):
        _raise_invalid_result()
    if result.total_compatible_count != sum(
        table.compatible_existing_count for table in result.tables
    ):
        _raise_invalid_result()
    if result.total_missing_count != sum(table.missing_field_count for table in result.tables):
        _raise_invalid_result()
    if result.total_incompatible_count != sum(
        table.incompatible_field_count for table in result.tables
    ):
        _raise_invalid_result()
    if result.total_record_count != sum(table.record_count for table in result.tables):
        _raise_invalid_result()
    if result.total_records_with_primary_values != sum(
        table.records_with_primary_value for table in result.tables
    ):
        _raise_invalid_result()
    if result.total_records_without_primary_values != sum(
        table.records_without_primary_value for table in result.tables
    ):
        _raise_invalid_result()
    if result.provisioning_required_table_count != sum(
        table.provisioning_required for table in result.tables
    ):
        _raise_invalid_result()
    if result.schema_ready_table_count != sum(
        table.schema_complete_and_compatible for table in result.tables
    ):
        _raise_invalid_result()
    return result


@dataclass(frozen=True, slots=True)
class _ReadOnlyRecordCounts:
    page_count: int
    record_count: int
    records_with_primary_value: int
    records_without_primary_value: int
    observed_field_name_count: int


@dataclass(frozen=True, slots=True)
class _ReadOnlyTableInspection:
    table_plan: FeishuV2TableSchemaPlan
    schema_plan: FeishuSchemaPlan
    primary_field_name: str
    record_counts: _ReadOnlyRecordCounts


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableSchemaInspection:
    """Validated GET-only schema state reusable by later read-only phases."""

    table_plan: FeishuV2TableSchemaPlan
    schema_plan: FeishuSchemaPlan
    primary_field_name: str

    @property
    def schema_complete_and_compatible(self) -> bool:
        """Return whether the live schema can safely receive business records."""

        return (
            self.schema_plan.missing_field_names == ()
            and self.schema_plan.incompatible_fields == ()
        )

    def __repr__(self) -> str:
        return (
            "FeishuV2TableSchemaInspection("
            f"table_key={self.table_plan.key!r}, "
            f"missing_field_count={len(self.schema_plan.missing_field_names)!r}, "
            f"incompatible_field_count={len(self.schema_plan.incompatible_fields)!r})"
        )


def run_feishu_v2_readonly_preflight(
    config: AppConfig,
    *,
    request: FeishuV2ReadOnlyPreflightRequest | None = None,
    transport: httpx.BaseTransport | None = None,
) -> FeishuV2ReadOnlyPreflightResult:
    """Inspect all five V2 tables with one authenticated read-only client."""

    if not isinstance(config, AppConfig):
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A requires a validated AppConfig"
        )
    active_request = (
        FeishuV2ReadOnlyPreflightRequest() if request is None else request
    )
    validate_feishu_v2_readonly_preflight_request(active_request)

    try:
        delivery_config = config.build_feishu_v2_delivery_config()
    except FeishuConfigurationError:
        raise
    except Exception:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A delivery configuration is invalid"
        ) from None

    try:
        schema_plan = build_feishu_v2_schema_plan()
        table_bindings = build_feishu_v2_table_bindings(schema_plan, delivery_config)
        client_config = build_feishu_v2_client_config(delivery_config, table_bindings[0][1])
    except FeishuV2ReadOnlyPreflightError:
        raise
    except FeishuError:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A schema planning failed"
        ) from None
    except Exception:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A schema planning failed"
        ) from None

    app_token = delivery_config.bitable_app_token.get_secret_value()
    try:
        with FeishuClient.from_config(client_config, transport=transport) as client:
            client.get_tenant_access_token()
            inspections = tuple(
                _inspect_table(
                    client,
                    app_token=app_token,
                    table_id=table_id,
                    table_plan=table_plan,
                )
                for table_plan, table_id in table_bindings
            )
    except FeishuV2ReadOnlyPreflightError:
        raise
    except FeishuSchemaIntegrityError:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A live schema integrity check failed"
        ) from None
    except FeishuError:
        raise
    except Exception:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A read-only inspection failed"
        ) from None

    result = _build_result(schema_plan, inspections)
    return validate_feishu_v2_readonly_preflight_result(result)


def format_feishu_v2_readonly_preflight_summary(
    result: FeishuV2ReadOnlyPreflightResult,
    *,
    elapsed_seconds: float | None = None,
) -> str:
    """Format only canonical keys, counts, and safe operation states."""

    validate_feishu_v2_readonly_preflight_result(result)
    if elapsed_seconds is not None and (
        isinstance(elapsed_seconds, bool)
        or not isfinite(elapsed_seconds)
        or elapsed_seconds < 0
    ):
        raise FeishuV2ReadOnlyPreflightError("FEISHU-004 D2A elapsed time is invalid")

    lines = [
        "FEISHU-004 D2A read-only preflight complete:",
        "mode=read-only",
        f"contract_version={result.contract_version}",
        f"table_count={result.table_count}",
        f"total_live_field_count={result.total_live_field_count}",
        f"total_desired_non_primary_field_count={result.total_desired_non_primary_field_count}",
        f"total_compatible_count={result.total_compatible_count}",
        f"total_missing_count={result.total_missing_count}",
        f"total_incompatible_count={result.total_incompatible_count}",
        f"total_record_count={result.total_record_count}",
        f"total_records_with_primary_values={result.total_records_with_primary_values}",
        f"total_records_without_primary_values={result.total_records_without_primary_values}",
        f"primary_invalid_table_count={result.primary_invalid_table_count}",
        f"provisioning_required_table_count={result.provisioning_required_table_count}",
        f"schema_ready_table_count={result.schema_ready_table_count}",
        f"blocked_table_count={result.blocked_table_count}",
        f"blocker_codes={_format_blocker_codes(result.blocker_codes)}",
        f"has_blockers={_display_bool(result.has_blockers)}",
        f"safe_for_provisioning={_display_bool(result.safe_for_provisioning)}",
        f"authenticated={_display_bool(result.authenticated)}",
        f"network_accessed={_display_bool(result.network_accessed)}",
        f"write_operations={result.write_operations}",
    ]
    if elapsed_seconds is not None:
        lines.append(f"elapsed_seconds={elapsed_seconds:.3f}")
    lines.append("")
    for table in result.tables:
        lines.extend(
            (
                f"table_key={table.table_key}",
                f"live_field_count={table.live_field_count}",
                f"desired_non_primary_field_count={table.desired_non_primary_field_count}",
                f"compatible_existing_count={table.compatible_existing_count}",
                f"missing_field_count={table.missing_field_count}",
                f"incompatible_field_count={table.incompatible_field_count}",
                f"primary_text_binding_valid={_display_bool(table.primary_text_binding_valid)}",
                f"provisioning_required={_display_bool(table.provisioning_required)}",
                "schema_complete_and_compatible="
                f"{_display_bool(table.schema_complete_and_compatible)}",
                f"blocker_codes={_format_blocker_codes(table.blocker_codes)}",
                f"has_blockers={_display_bool(table.has_blockers)}",
                f"safe_for_provisioning={_display_bool(table.safe_for_provisioning)}",
                f"record_page_count={table.record_page_count}",
                f"record_count={table.record_count}",
                f"records_with_primary_value={table.records_with_primary_value}",
                f"records_without_primary_value={table.records_without_primary_value}",
                f"observed_field_name_count={table.observed_field_name_count}",
                "",
            )
        )
    return "\n".join(lines).rstrip()


def build_feishu_v2_table_bindings(
    schema_plan: FeishuV2SchemaPlan,
    delivery_config: FeishuV2DeliveryConfig,
) -> tuple[tuple[FeishuV2TableSchemaPlan, str], ...]:
    if tuple(table.key for table in schema_plan.tables) != tuple(
        table_key for table_key, _target_field in _TABLE_TARGET_FIELDS
    ):
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A schema plan table order is invalid"
        )
    target_ids: list[str] = []
    for _table_key, target_field in _TABLE_TARGET_FIELDS:
        target_id = getattr(delivery_config.table_targets, target_field, None)
        if not isinstance(target_id, str) or not target_id.strip():
            raise FeishuV2ReadOnlyPreflightError(
                "FEISHU-004 D2A table target configuration is invalid"
            )
        target_ids.append(target_id)
    if len(target_ids) != 5 or len(set(target_ids)) != 5:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A table targets must be pairwise distinct"
        )
    return tuple(
        zip(schema_plan.tables, target_ids, strict=True)
    )


def _table_bindings(
    schema_plan: FeishuV2SchemaPlan,
    delivery_config: FeishuV2DeliveryConfig,
) -> tuple[tuple[FeishuV2TableSchemaPlan, str], ...]:
    """Backward-compatible internal alias for the shared binding helper."""

    return build_feishu_v2_table_bindings(schema_plan, delivery_config)


def build_feishu_v2_client_config(
    delivery_config: FeishuV2DeliveryConfig,
    compatibility_table_id: str,
) -> FeishuClientConfig:
    try:
        return FeishuClientConfig(
            base_url=delivery_config.api_base_url,
            app_id=delivery_config.app_id,
            app_secret=delivery_config.app_secret,
            bitable_app_token=delivery_config.bitable_app_token,
            bitable_table_id=compatibility_table_id,
            bitable_view_id=None,
            timeout_seconds=delivery_config.timeout_seconds,
        )
    except Exception:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A Feishu client configuration is invalid"
        ) from None


def _build_client_config(
    delivery_config: FeishuV2DeliveryConfig,
    compatibility_table_id: str,
) -> FeishuClientConfig:
    """Backward-compatible internal alias for the shared client helper."""

    return build_feishu_v2_client_config(delivery_config, compatibility_table_id)


def inspect_feishu_v2_table_schema(
    client: FeishuClient,
    *,
    app_token: str,
    table_id: str,
    table_plan: FeishuV2TableSchemaPlan,
) -> FeishuV2TableSchemaInspection:
    """Inspect one V2 table schema without reading records or writing state."""

    fields = client.list_fields(
        app_token=app_token,
        table_id=table_id,
        view_id=None,
    )
    primary_field = _validated_primary_field(fields)
    desired_fields = tuple(
        FeishuDesiredField(
            field_name=field.name,
            logical_type=field.logical_type,
            verified_api_type=field.verified_api_type,
            ui_type=field.ui_type,
            property=field.property,
            display_order=display_order,
        )
        for display_order, field in enumerate(table_plan.non_primary_fields, start=1)
    )
    try:
        schema_plan = build_feishu_schema_plan(
            fields,
            apply_requested=False,
            desired_fields=desired_fields,
        )
    except FeishuSchemaIntegrityError:
        raise
    except FeishuError:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A live schema comparison failed"
        ) from None
    except Exception:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A live schema comparison failed"
        ) from None

    if schema_plan.existing_primary_field_name != primary_field.field_name:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A primary Text binding is inconsistent"
        )
    return FeishuV2TableSchemaInspection(
        table_plan=table_plan,
        schema_plan=schema_plan,
        primary_field_name=primary_field.field_name,
    )


def _inspect_table(
    client: FeishuClient,
    *,
    app_token: str,
    table_id: str,
    table_plan: FeishuV2TableSchemaPlan,
) -> _ReadOnlyTableInspection:
    schema_inspection = inspect_feishu_v2_table_schema(
        client,
        app_token=app_token,
        table_id=table_id,
        table_plan=table_plan,
    )

    records = client.list_records(
        app_token=app_token,
        table_id=table_id,
        primary_field_name=schema_inspection.primary_field_name,
    )
    records_with_primary_value = records.records_with_primary_value
    record_counts = _ReadOnlyRecordCounts(
        page_count=records.page_count,
        record_count=records.record_count,
        records_with_primary_value=records_with_primary_value,
        records_without_primary_value=records.record_count - records_with_primary_value,
        observed_field_name_count=len(records.observed_field_names),
    )
    return _ReadOnlyTableInspection(
        table_plan=table_plan,
        schema_plan=schema_inspection.schema_plan,
        primary_field_name=schema_inspection.primary_field_name,
        record_counts=record_counts,
    )


def validate_feishu_v2_primary_field(fields: list[FeishuBitableField]) -> FeishuBitableField:
    primary_fields = tuple(field for field in fields if field.is_primary is True)
    if len(primary_fields) != 1:
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A requires exactly one primary field"
        )
    primary_field = primary_fields[0]
    if primary_field.type != 1 or not primary_field.field_name.strip():
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A primary field must be a valid Text field"
        )
    return primary_field


def _validated_primary_field(fields: list[FeishuBitableField]) -> FeishuBitableField:
    """Backward-compatible internal alias for the shared primary validator."""

    return validate_feishu_v2_primary_field(fields)


def _build_result(
    schema_plan: FeishuV2SchemaPlan,
    inspections: tuple[_ReadOnlyTableInspection, ...],
) -> FeishuV2ReadOnlyPreflightResult:
    if len(inspections) != len(CANONICAL_BUSINESS_TABLES):
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A did not inspect exactly five tables"
        )
    table_results = tuple(
        _public_table_result(inspection) for inspection in inspections
    )
    if tuple(table.table_key for table in table_results) != tuple(
        table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
    ):
        raise FeishuV2ReadOnlyPreflightError(
            "FEISHU-004 D2A table result order is invalid"
        )
    result = FeishuV2ReadOnlyPreflightResult(
        contract_version=schema_plan.contract_version,
        table_count=len(table_results),
        total_live_field_count=sum(table.live_field_count for table in table_results),
        total_desired_non_primary_field_count=sum(
            table.desired_non_primary_field_count for table in table_results
        ),
        total_compatible_count=sum(table.compatible_existing_count for table in table_results),
        total_missing_count=sum(table.missing_field_count for table in table_results),
        total_incompatible_count=sum(
            table.incompatible_field_count for table in table_results
        ),
        total_record_count=sum(table.record_count for table in table_results),
        total_records_with_primary_values=sum(
            table.records_with_primary_value for table in table_results
        ),
        total_records_without_primary_values=sum(
            table.records_without_primary_value for table in table_results
        ),
        primary_invalid_table_count=0,
        provisioning_required_table_count=sum(
            table.provisioning_required for table in table_results
        ),
        schema_ready_table_count=sum(
            table.schema_complete_and_compatible for table in table_results
        ),
        tables=table_results,
        authenticated=True,
        network_accessed=True,
        write_operations=0,
    )
    return validate_feishu_v2_readonly_preflight_result(result)


def _public_table_result(
    inspection: _ReadOnlyTableInspection,
) -> FeishuV2TableReadOnlyPreflight:
    schema_plan = inspection.schema_plan
    missing_field_count = len(schema_plan.missing_field_names)
    incompatible_field_count = len(schema_plan.incompatible_fields)
    schema_complete_and_compatible = (
        missing_field_count == 0 and incompatible_field_count == 0
    )
    records = inspection.record_counts
    return FeishuV2TableReadOnlyPreflight(
        table_key=inspection.table_plan.key,
        live_field_count=schema_plan.current_field_count,
        desired_non_primary_field_count=schema_plan.desired_field_count,
        compatible_existing_count=schema_plan.compatible_field_count,
        missing_field_count=missing_field_count,
        incompatible_field_count=incompatible_field_count,
        primary_text_binding_valid=True,
        provisioning_required=missing_field_count > 0,
        schema_complete_and_compatible=schema_complete_and_compatible,
        record_page_count=records.page_count,
        record_count=records.record_count,
        records_with_primary_value=records.records_with_primary_value,
        records_without_primary_value=records.records_without_primary_value,
        observed_field_name_count=records.observed_field_name_count,
    )


def _display_bool(value: bool) -> str:
    return "true" if value else "false"


def _format_blocker_codes(codes: tuple[str, ...]) -> str:
    return ",".join(codes) if codes else "none"


__all__ = [
    "FeishuV2ReadOnlyPreflightError",
    "FeishuV2ReadOnlyPreflightRequest",
    "FeishuV2ReadOnlyPreflightResult",
    "FeishuV2TableSchemaInspection",
    "FeishuV2TableReadOnlyPreflight",
    "build_feishu_v2_client_config",
    "build_feishu_v2_table_bindings",
    "format_feishu_v2_readonly_preflight_summary",
    "inspect_feishu_v2_table_schema",
    "run_feishu_v2_readonly_preflight",
    "validate_feishu_v2_primary_field",
    "validate_feishu_v2_readonly_preflight_request",
    "validate_feishu_v2_readonly_preflight_result",
    "validate_feishu_v2_table_readonly_preflight",
]

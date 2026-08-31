"""Read-only FEISHU-004 Phase D3B1 business-record synchronization.

The workflow composes the accepted D1 stored projection, D2A schema
inspection, authenticated field/record GET requests, and pure C2
reconciliation.  No mutation endpoints are supported.
It intentionally has no record-write or delete path.  The public result and
formatter retain only sanitized counts; private projection and plan state is
available only to the workflow boundary and focused tests.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Final, Literal

import httpx

from ..config import AppConfig
from ..feishu.business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
)
from ..feishu.business_projection import FeishuV2BusinessProjection
from ..feishu.business_reconciliation import (
    FeishuV2BusinessReconciliationPlan,
    FeishuV2ExistingTableSnapshot,
    FeishuV2PrimaryTextSnapshot,
    build_feishu_v2_primary_display_reconciliation_plan,
    validate_feishu_v2_business_reconciliation_plan,
)
from ..feishu.business_schema import FeishuV2TableSchemaPlan, build_feishu_v2_schema_plan
from ..feishu.client import FeishuClient
from ..feishu.errors import (
    FeishuError,
    FeishuFieldIntegrityError,
    FeishuRequestError,
    FeishuSchemaIntegrityError,
)
from ..feishu.primary_migration import (
    FeishuV2PhysicalTableSchemaInspection,
    inspect_feishu_v2_physical_table_schema,
)
from ..storage import CURRENT_SCHEMA_VERSION
from .errors import WorkflowError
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
from .feishu_v2_record_apply import (
    compute_feishu_v2_plan_fingerprint,
    is_valid_feishu_v2_plan_fingerprint,
)

_CANONICAL_TABLE_KEYS: Final[tuple[str, ...]] = tuple(
    table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
_RECONCILIATION_BLOCKER_CODES: Final[tuple[str, ...]] = (
    "duplicate_managed_keys",
    "stale_managed_records",
)
_SAFETY_GATE_RESULTS: Final[frozenset[str]] = frozenset({"passed", "blocked"})
SafetyGateResult = Literal["passed", "blocked"]


def _normalized_local_path(path: Path) -> str:
    """Normalize a local path without creating, opening, or changing files."""

    return os.path.normcase(str(path.expanduser().resolve(strict=False)))


def _validate_projection_source(
    config: AppConfig,
    projection_request: FeishuV2StoredProjectionRequest,
) -> None:
    """Require D1 to read the same configured source as the dry-run boundary."""

    if projection_request.scope_name != config.sensor_tower_scope_name:
        raise WorkflowError(
            "FEISHU-004 D3B1 projection source does not match configured source"
        )
    if projection_request.database_path is None:
        raise WorkflowError(
            "FEISHU-004 D3B1 projection database does not match configured source"
        )
    try:
        request_path = _normalized_local_path(projection_request.database_path)
        configured_path = _normalized_local_path(config.database_path)
    except (OSError, RuntimeError, ValueError):
        raise WorkflowError(
            "FEISHU-004 D3B1 projection database does not match configured source"
        ) from None
    if request_path != configured_path:
        raise WorkflowError(
            "FEISHU-004 D3B1 projection database does not match configured source"
        )


class FeishuV2RecordDryRunError(FeishuError):
    """Raised when the D3B1 read-only workflow cannot complete safely."""


class FeishuV2RecordDryRunSchemaError(FeishuSchemaIntegrityError):
    """Raised after the complete five-table schema gate finds a blocker."""

    def __init__(self, *, checked_table_count: int, blocked_table_count: int) -> None:
        if (
            isinstance(checked_table_count, bool)
            or not isinstance(checked_table_count, int)
            or checked_table_count < 0
        ):
            checked_table_count = -1
        if (
            isinstance(blocked_table_count, bool)
            or not isinstance(blocked_table_count, int)
            or blocked_table_count < 0
        ):
            blocked_table_count = -1
        self.checked_table_count = checked_table_count
        self.blocked_table_count = blocked_table_count
        super().__init__(
            "FEISHU-004 D3B1 schema preflight blocked business-record reconciliation; "
            f"checked_table_count={checked_table_count}; "
            f"blocked_table_count={blocked_table_count}"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2RecordDryRunRequest:
    """The explicit, write-free D3B1 request."""

    projection_request: FeishuV2StoredProjectionRequest
    dry_run: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.projection_request, FeishuV2StoredProjectionRequest):
            raise WorkflowError("FEISHU-004 D3B1 projection request is invalid")
        if self.projection_request.plan_only:
            raise WorkflowError("FEISHU-004 D3B1 requires a stored projection read")
        if self.dry_run is not True:
            raise WorkflowError("FEISHU-004 D3B1 requires explicit dry-run mode")

    def __repr__(self) -> str:
        return (
            "FeishuV2RecordDryRunRequest("
            f"scope_configured={bool(self.projection_request.scope_name.strip())!r}, "
            f"history_start_month={self.projection_request.history_start_month!r}, "
            f"history_end_month={self.projection_request.history_end_month!r}, "
            f"decision_month={self.projection_request.decision_month!r}, "
            "dry_run=True)"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableRecordDryRunSummary:
    """Sanitized reconciliation counts for one canonical table."""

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
    safety_gate_result: SafetyGateResult

    def __post_init__(self) -> None:
        _validate_table_summary(self)

    def __repr__(self) -> str:
        return (
            "FeishuV2TableRecordDryRunSummary("
            f"table_key={self.table_key!r}, "
            f"desired_record_count={self.desired_record_count!r}, "
            f"current_record_count={self.current_record_count!r}, "
            f"create_count={self.create_count!r}, "
            f"update_count={self.update_count!r}, "
            f"unchanged_count={self.unchanged_count!r}, "
            f"blocker_codes={self.blocker_codes!r}, "
            f"safety_gate_result={self.safety_gate_result!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2RecordDryRunSummary:
    """Count-only five-table D3B1 result with private plan state."""

    mode: Literal["dry_run"]
    contract_version: str
    source_schema_version: int
    table_count: int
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
    safety_gate_result: SafetyGateResult
    plan_fingerprint: str
    authenticated: bool
    network_accessed: bool
    field_write_operations: int
    record_write_operations: int
    delete_operations: int
    tables: tuple[FeishuV2TableRecordDryRunSummary, ...]
    reconciliation_plan: FeishuV2BusinessReconciliationPlan = field(repr=False)

    def __post_init__(self) -> None:
        _validate_summary(self)

    @property
    def table_summaries(self) -> tuple[FeishuV2TableRecordDryRunSummary, ...]:
        """Return the canonical sanitized table summaries."""

        return self.tables

    def __repr__(self) -> str:
        return (
            "FeishuV2RecordDryRunSummary("
            f"mode={self.mode!r}, contract_version={self.contract_version!r}, "
            f"source_schema_version={self.source_schema_version!r}, "
            f"table_count={self.table_count!r}, "
            f"desired_record_count={self.desired_record_count!r}, "
            f"current_record_count={self.current_record_count!r}, "
            f"create_count={self.create_count!r}, "
            f"update_count={self.update_count!r}, "
            f"unchanged_count={self.unchanged_count!r}, "
            f"blocked_table_count={self.blocked_table_count!r}, "
            f"safety_gate_result={self.safety_gate_result!r}, "
            "field_write_operations=0, record_write_operations=0, "
            "delete_operations=0)"
        )


def validate_feishu_v2_record_dry_run_request(
    request: object,
) -> FeishuV2RecordDryRunRequest:
    """Validate the explicit no-apply request boundary."""

    if not isinstance(request, FeishuV2RecordDryRunRequest):
        raise WorkflowError("FEISHU-004 D3B1 request is invalid")
    return request


def validate_feishu_v2_table_record_dry_run_summary(
    summary: object,
) -> FeishuV2TableRecordDryRunSummary:
    """Validate one sanitized table count summary."""

    if not isinstance(summary, FeishuV2TableRecordDryRunSummary):
        raise WorkflowError("FEISHU-004 D3B1 table summary is invalid")
    _validate_table_summary(summary)
    return summary


def validate_feishu_v2_record_dry_run_summary(
    summary: object,
) -> FeishuV2RecordDryRunSummary:
    """Validate the complete sanitized count summary."""

    if not isinstance(summary, FeishuV2RecordDryRunSummary):
        raise WorkflowError("FEISHU-004 D3B1 summary is invalid")
    _validate_summary(summary)
    return summary


def run_feishu_v2_record_dry_run(
    config: AppConfig,
    request: FeishuV2RecordDryRunRequest,
    *,
    current_utc: datetime | date | None = None,
    transport: httpx.BaseTransport | None = None,
) -> FeishuV2RecordDryRunSummary:
    """Run D1 and pure C2 planning with authentication plus field/record GET
    requests; no mutation endpoints are supported.
    """

    if not isinstance(config, AppConfig):
        raise WorkflowError("FEISHU-004 D3B1 requires a validated AppConfig")
    validate_feishu_v2_record_dry_run_request(request)
    _validate_projection_source(config, request.projection_request)

    try:
        delivery_config = config.build_feishu_v2_delivery_config()
        schema_plan = build_feishu_v2_schema_plan()
        table_bindings = build_feishu_v2_table_bindings(schema_plan, delivery_config)
        client_config = build_feishu_v2_client_config(
            delivery_config,
            table_bindings[0][1],
        )
    except WorkflowError:
        raise
    except FeishuError:
        raise
    except Exception:
        raise FeishuV2RecordDryRunError(
            "FEISHU-004 D3B1 local configuration or schema planning failed"
        ) from None

    projection_result = run_feishu_v2_stored_projection_workflow(
        request.projection_request,
        current_utc=current_utc,
    )
    projection = _require_projection_result(projection_result)
    app_token = delivery_config.bitable_app_token.get_secret_value()

    try:
        with FeishuClient.from_config(client_config, transport=transport) as client:
            client.get_tenant_access_token()
            schema_inspections = _run_complete_schema_preflight(
                client,
                app_token=app_token,
                table_bindings=table_bindings,
            )
            snapshots = tuple(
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
            reconciliation_plan = build_feishu_v2_primary_display_reconciliation_plan(
                projection,
                snapshots,
            )
            validate_feishu_v2_business_reconciliation_plan(reconciliation_plan)
    except FeishuV2RecordDryRunSchemaError:
        raise
    except (FeishuRequestError, FeishuFieldIntegrityError, FeishuError):
        raise
    except Exception:
        raise FeishuV2RecordDryRunError(
            "FEISHU-004 D3B1 read-only record planning failed"
        ) from None

    return _build_summary(projection_result, reconciliation_plan)


def format_feishu_v2_record_dry_run_summary(
    summary: FeishuV2RecordDryRunSummary,
) -> str:
    """Format only approved counts, canonical table keys, and safety states."""

    validate_feishu_v2_record_dry_run_summary(summary)
    lines = [
        "FEISHU-004 D3B1 record synchronization dry-run complete:",
        f"mode={summary.mode}",
        f"contract_version={summary.contract_version}",
        f"source_schema_version={summary.source_schema_version}",
        f"table_count={summary.table_count}",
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
        f"blocker_codes={_format_blocker_codes(summary.blocker_codes)}",
        f"safety_gate={summary.safety_gate_result}",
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
                f"managed_record_count={table.managed_record_count}",
                f"unmanaged_blank_count={table.unmanaged_blank_count}",
                f"unmanaged_nonblank_count={table.unmanaged_nonblank_count}",
                f"invalid_key_count={table.invalid_key_count}",
                f"create_count={table.create_count}",
                f"update_count={table.update_count}",
                f"unchanged_count={table.unchanged_count}",
                f"stale_managed_record_count={table.stale_managed_record_count}",
                f"duplicate_managed_key_count={table.duplicate_managed_key_count}",
                f"blocker_codes={_format_blocker_codes(table.blocker_codes)}",
                f"safety_gate={table.safety_gate_result}",
                "",
            )
        )
    return "\n".join(lines).rstrip()


def _require_projection_result(
    result: FeishuV2StoredProjectionResult,
) -> FeishuV2BusinessProjection:
    if not isinstance(result, FeishuV2StoredProjectionResult):
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D3B1 stored projection result is invalid"
        )
    if result.plan_only or result.projection is None:
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D3B1 requires a verified stored projection"
        )
    if result.schema_version is None:
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D3B1 stored projection schema version is unavailable"
        )
    return result.projection


def _run_complete_schema_preflight(
    client: FeishuClient,
    *,
    app_token: str,
    table_bindings: tuple[tuple[FeishuV2TableSchemaPlan, str], ...],
) -> tuple[FeishuV2PhysicalTableSchemaInspection, ...]:
    inspections: list[FeishuV2PhysicalTableSchemaInspection] = []
    schema_blocker_count = 0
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
            schema_blocker_count += 1
            continue
        except FeishuRequestError:
            request_failure_count += 1
            continue
        except FeishuError:
            request_failure_count += 1
            continue
        if not inspection.schema_complete_and_compatible:
            schema_blocker_count += 1
        inspections.append(inspection)

    if request_failure_count:
        raise FeishuV2RecordDryRunError(
            "FEISHU-004 D3B1 schema preflight request failed"
        )
    if schema_blocker_count or len(inspections) != len(_CANONICAL_TABLE_KEYS):
        raise FeishuV2RecordDryRunSchemaError(
            checked_table_count=len(table_bindings),
            blocked_table_count=schema_blocker_count,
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


def _build_summary(
    projection_result: FeishuV2StoredProjectionResult,
    plan: FeishuV2BusinessReconciliationPlan,
) -> FeishuV2RecordDryRunSummary:
    schema_version = projection_result.schema_version
    if isinstance(schema_version, bool) or not isinstance(schema_version, int):
        raise FeishuV2StoredProjectionWorkflowError(
            "FEISHU-004 D3B1 stored projection schema version is invalid"
        )
    table_summaries = tuple(
        FeishuV2TableRecordDryRunSummary(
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
            safety_gate_result=("passed" if table_plan.is_safe_to_apply else "blocked"),
        )
        for table_plan in plan.table_plans
    )
    return FeishuV2RecordDryRunSummary(
        mode="dry_run",
        contract_version=projection_result.contract_version,
        source_schema_version=schema_version,
        table_count=plan.table_count,
        desired_record_count=plan.desired_record_count,
        current_record_count=plan.current_record_count,
        managed_record_count=plan.managed_record_count,
        unmanaged_blank_count=plan.unmanaged_blank_count,
        unmanaged_nonblank_count=plan.unmanaged_nonblank_count,
        invalid_key_count=0,
        create_count=plan.create_count,
        update_count=plan.update_count,
        unchanged_count=plan.unchanged_count,
        stale_managed_record_count=plan.stale_managed_record_count,
        duplicate_managed_key_count=plan.duplicate_managed_key_group_count,
        blocked_table_count=plan.blocked_table_count,
        blocker_codes=plan.blocker_codes,
        safety_gate_result=("passed" if plan.is_safe_to_apply else "blocked"),
        plan_fingerprint=compute_feishu_v2_plan_fingerprint(plan),
        authenticated=True,
        network_accessed=True,
        field_write_operations=0,
        record_write_operations=0,
        delete_operations=0,
        tables=table_summaries,
        reconciliation_plan=plan,
    )


def _validate_table_summary(summary: FeishuV2TableRecordDryRunSummary) -> None:
    if summary.table_key not in _CANONICAL_TABLE_KEYS:
        raise WorkflowError("FEISHU-004 D3B1 table summary key is invalid")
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
    )
    if any(
        isinstance(getattr(summary, field_name), bool)
        or not isinstance(getattr(summary, field_name), int)
        or getattr(summary, field_name) < 0
        for field_name in count_fields
    ):
        raise WorkflowError("FEISHU-004 D3B1 table summary counts are invalid")
    if summary.current_record_count != (
        summary.managed_record_count
        + summary.unmanaged_blank_count
        + summary.unmanaged_nonblank_count
        + summary.invalid_key_count
    ):
        raise WorkflowError("FEISHU-004 D3B1 table summary record accounting is invalid")
    if any(code not in _RECONCILIATION_BLOCKER_CODES for code in summary.blocker_codes):
        raise WorkflowError("FEISHU-004 D3B1 table summary blockers are invalid")
    if summary.blocker_codes != tuple(
        code for code in _RECONCILIATION_BLOCKER_CODES if code in summary.blocker_codes
    ):
        raise WorkflowError("FEISHU-004 D3B1 table summary blocker order is invalid")
    if summary.safety_gate_result not in _SAFETY_GATE_RESULTS:
        raise WorkflowError("FEISHU-004 D3B1 table summary safety state is invalid")
    if summary.safety_gate_result == "passed" and summary.blocker_codes:
        raise WorkflowError("FEISHU-004 D3B1 table summary safety state is inconsistent")
    if summary.safety_gate_result == "blocked" and not summary.blocker_codes:
        raise WorkflowError("FEISHU-004 D3B1 table summary blocker state is inconsistent")


def _validate_summary(summary: FeishuV2RecordDryRunSummary) -> None:
    if summary.mode != "dry_run":
        raise WorkflowError("FEISHU-004 D3B1 summary mode is invalid")
    if summary.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        raise WorkflowError("FEISHU-004 D3B1 summary contract version is invalid")
    if (
        isinstance(summary.source_schema_version, bool)
        or not isinstance(summary.source_schema_version, int)
        or summary.source_schema_version != CURRENT_SCHEMA_VERSION
    ):
        raise WorkflowError("FEISHU-004 D3B1 summary source schema version is invalid")
    if summary.table_count != len(_CANONICAL_TABLE_KEYS):
        raise WorkflowError("FEISHU-004 D3B1 summary table count is invalid")
    if not isinstance(summary.tables, tuple):
        raise WorkflowError("FEISHU-004 D3B1 summary table summaries are invalid")
    if any(
        not isinstance(table, FeishuV2TableRecordDryRunSummary)
        for table in summary.tables
    ):
        raise WorkflowError("FEISHU-004 D3B1 summary table summaries are invalid")
    if tuple(table.table_key for table in summary.tables) != _CANONICAL_TABLE_KEYS:
        raise WorkflowError("FEISHU-004 D3B1 summary table order is invalid")
    for table in summary.tables:
        _validate_table_summary(table)
    if summary.invalid_key_count != 0:
        raise WorkflowError("FEISHU-004 D3B1 summary invalid-key count is unsupported")
    if not isinstance(summary.reconciliation_plan, FeishuV2BusinessReconciliationPlan):
        raise WorkflowError("FEISHU-004 D3B1 reconciliation plan is invalid")
    try:
        validated_plan = validate_feishu_v2_business_reconciliation_plan(
            summary.reconciliation_plan
        )
    except Exception:
        raise WorkflowError("FEISHU-004 D3B1 reconciliation plan is invalid") from None
    _validate_summary_table_plan_consistency(summary, validated_plan)
    _validate_summary_aggregate_plan_consistency(summary, validated_plan)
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
        "delete_operations",
    )
    if any(
        isinstance(getattr(summary, field_name), bool)
        or not isinstance(getattr(summary, field_name), int)
        or getattr(summary, field_name) < 0
        for field_name in count_fields
    ):
        raise WorkflowError("FEISHU-004 D3B1 summary counts are invalid")
    table_count_fields = count_fields[:11]
    if any(
        getattr(summary, field_name)
        != sum(getattr(table, field_name) for table in summary.tables)
        for field_name in table_count_fields
    ):
        raise WorkflowError("FEISHU-004 D3B1 aggregate counts are inconsistent")
    if summary.blocked_table_count != sum(
        table.safety_gate_result == "blocked" for table in summary.tables
    ):
        raise WorkflowError("FEISHU-004 D3B1 blocked-table count is inconsistent")
    if summary.blocker_codes != tuple(
        code
        for code in _RECONCILIATION_BLOCKER_CODES
        if any(code in table.blocker_codes for table in summary.tables)
    ):
        raise WorkflowError("FEISHU-004 D3B1 aggregate blockers are inconsistent")
    if summary.safety_gate_result not in _SAFETY_GATE_RESULTS:
        raise WorkflowError("FEISHU-004 D3B1 summary safety state is invalid")
    if not is_valid_feishu_v2_plan_fingerprint(summary.plan_fingerprint):
        raise WorkflowError("FEISHU-004 D3B1 summary plan fingerprint is invalid")
    try:
        expected_fingerprint = compute_feishu_v2_plan_fingerprint(
            summary.reconciliation_plan
        )
    except Exception:
        raise WorkflowError("FEISHU-004 D3B1 summary plan fingerprint is invalid") from None
    if summary.plan_fingerprint != expected_fingerprint:
        raise WorkflowError("FEISHU-004 D3B1 summary plan fingerprint is inconsistent")
    if summary.safety_gate_result == "passed" and summary.blocker_codes:
        raise WorkflowError("FEISHU-004 D3B1 summary safety state is inconsistent")
    if summary.safety_gate_result == "blocked" and not summary.blocker_codes:
        raise WorkflowError("FEISHU-004 D3B1 summary blocker state is inconsistent")
    if summary.authenticated is not True or summary.network_accessed is not True:
        raise WorkflowError("FEISHU-004 D3B1 summary access state is invalid")
    if (
        summary.field_write_operations != 0
        or summary.record_write_operations != 0
        or summary.delete_operations != 0
    ):
        raise WorkflowError("FEISHU-004 D3B1 summary reports an unsupported mutation")


def _validate_summary_table_plan_consistency(
    summary: FeishuV2RecordDryRunSummary,
    plan: FeishuV2BusinessReconciliationPlan,
) -> None:
    fields = (
        ("table_key", "table_key"),
        ("desired_record_count", "desired_record_count"),
        ("current_record_count", "current_record_count"),
        ("managed_record_count", "managed_record_count"),
        ("unmanaged_blank_count", "unmanaged_blank_count"),
        ("unmanaged_nonblank_count", "unmanaged_nonblank_count"),
        ("create_count", "create_count"),
        ("update_count", "update_count"),
        ("unchanged_count", "unchanged_count"),
        ("stale_managed_record_count", "stale_managed_record_count"),
        ("duplicate_managed_key_count", "duplicate_managed_key_group_count"),
        ("blocker_codes", "blocker_codes"),
    )
    for table_summary, table_plan in zip(summary.tables, plan.table_plans, strict=True):
        if any(
            getattr(table_summary, summary_field)
            != getattr(table_plan, plan_field)
            for summary_field, plan_field in fields
        ):
            raise WorkflowError("FEISHU-004 D3B1 table summary does not match plan")
        expected_safety = "passed" if table_plan.is_safe_to_apply else "blocked"
        if table_summary.safety_gate_result != expected_safety:
            raise WorkflowError("FEISHU-004 D3B1 table summary does not match plan")


def _validate_summary_aggregate_plan_consistency(
    summary: FeishuV2RecordDryRunSummary,
    plan: FeishuV2BusinessReconciliationPlan,
) -> None:
    fields = (
        ("table_count", "table_count"),
        ("desired_record_count", "desired_record_count"),
        ("current_record_count", "current_record_count"),
        ("managed_record_count", "managed_record_count"),
        ("unmanaged_blank_count", "unmanaged_blank_count"),
        ("unmanaged_nonblank_count", "unmanaged_nonblank_count"),
        ("create_count", "create_count"),
        ("update_count", "update_count"),
        ("unchanged_count", "unchanged_count"),
        ("stale_managed_record_count", "stale_managed_record_count"),
        ("duplicate_managed_key_count", "duplicate_managed_key_group_count"),
        ("blocked_table_count", "blocked_table_count"),
        ("blocker_codes", "blocker_codes"),
    )
    if any(
        getattr(summary, summary_field) != getattr(plan, plan_field)
        for summary_field, plan_field in fields
    ):
        raise WorkflowError("FEISHU-004 D3B1 summary does not match plan")
    expected_safety = "passed" if plan.is_safe_to_apply else "blocked"
    if summary.safety_gate_result != expected_safety:
        raise WorkflowError("FEISHU-004 D3B1 summary does not match plan")


def _format_blocker_codes(codes: tuple[str, ...]) -> str:
    return ",".join(codes) if codes else "none"


__all__ = [
    "FeishuV2RecordDryRunError",
    "FeishuV2RecordDryRunRequest",
    "FeishuV2RecordDryRunSchemaError",
    "FeishuV2RecordDryRunSummary",
    "FeishuV2TableRecordDryRunSummary",
    "format_feishu_v2_record_dry_run_summary",
    "run_feishu_v2_record_dry_run",
    "validate_feishu_v2_record_dry_run_request",
    "validate_feishu_v2_record_dry_run_summary",
    "validate_feishu_v2_table_record_dry_run_summary",
]

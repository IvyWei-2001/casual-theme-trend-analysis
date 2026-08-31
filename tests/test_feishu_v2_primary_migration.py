"""Mock-only focused tests for FEISHU-004 Phase D4C1."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import Any

import httpx
import pytest

import src.cli as cli_module
import src.feishu.primary_migration as primary_migration_module
import src.workflows.feishu_v2_primary_migration as migration_module
import src.workflows.feishu_v2_record_apply as normal_apply_module
import src.workflows.feishu_v2_record_dry_run as normal_dry_run_module
from src.feishu.business_contract import build_feishu_business_delivery_contract
from src.feishu.business_projection import (
    FeishuV2BusinessProjection,
    _with_unique_record_names,
    build_feishu_v2_business_projection,
)
from src.feishu.business_reconciliation import (
    FeishuV2ExistingTableSnapshot,
    FeishuV2PlannedCreate,
    FeishuV2PrimaryTextSnapshot,
    build_feishu_v2_primary_display_reconciliation_plan,
)
from src.feishu.business_schema import build_feishu_v2_schema_plan
from src.feishu.client import FeishuClient
from src.feishu.errors import (
    FeishuManagedRecordIntegrityError,
    FeishuSourceValidationError,
)
from src.feishu.models import FeishuSyncRecord
from src.feishu.primary_migration import (
    FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION,
    FeishuV2PrimaryMigrationState,
    FeishuV2PrimaryMigrationUpdate,
    build_feishu_v2_primary_migration_plan,
    classify_feishu_v2_primary_record,
    compute_feishu_v2_primary_migration_fingerprint,
    inspect_feishu_v2_physical_table_schema,
    validate_feishu_v2_primary_migration_plan,
)
from src.workflows.feishu_v2_primary_migration import (
    FeishuV2PrimaryMigrationConvergenceError,
    FeishuV2PrimaryMigrationError,
    FeishuV2PrimaryMigrationExpectedStateMismatchError,
    FeishuV2PrimaryMigrationFinalRecordRereadError,
    FeishuV2PrimaryMigrationFinalSchemaRereadError,
    FeishuV2PrimaryMigrationFingerprintMismatchError,
    FeishuV2PrimaryMigrationPartialError,
    FeishuV2PrimaryMigrationRequest,
    FeishuV2PrimaryMigrationRequestError,
    FeishuV2PrimaryMigrationSummary,
    format_feishu_v2_primary_migration_summary,
    run_feishu_v2_primary_migration,
    validate_feishu_v2_primary_migration_summary,
)
from src.workflows.feishu_v2_record_apply import (
    FeishuV2RecordApplyRequest,
    run_feishu_v2_record_apply,
)
from src.workflows.feishu_v2_record_dry_run import (
    FeishuV2RecordDryRunSchemaError,
    run_feishu_v2_record_dry_run,
)
from tests.test_workflow_feishu_v2_record_dry_run import (
    CURRENT_UTC,
    TABLE_IDS,
    _config,
    _field_items,
    _projection_result,
    _request,
    _sources,
)

PRIMARY_FIELD_NAME = "记录名称"


def _projection() -> FeishuV2BusinessProjection:
    return build_feishu_v2_business_projection(_sources())


def _physical_fields(
    table_key: str,
    *,
    primary_name: str = PRIMARY_FIELD_NAME,
    technical_key: bool = True,
) -> list[dict[str, object]]:
    fields = deepcopy(_field_items(table_key))
    fields[0]["field_name"] = primary_name
    if not technical_key:
        fields.pop()
    return fields


def _typed_fields(
    table_key: str,
    *,
    primary_name: str = PRIMARY_FIELD_NAME,
    technical_key: bool = True,
) -> tuple[Any, ...]:
    return tuple(
        FeishuClient._parse_field(item)
        for item in _physical_fields(
            table_key,
            primary_name=primary_name,
            technical_key=technical_key,
        )
    )


def _records(
    projection: FeishuV2BusinessProjection,
    *,
    layout: str,
    primary_name: str = PRIMARY_FIELD_NAME,
) -> dict[str, list[dict[str, object]]]:
    result: dict[str, list[dict[str, object]]] = {}
    for table in projection.tables:
        rows: list[dict[str, object]] = []
        for index, projected in enumerate(table.records):
            if layout == "legacy":
                fields = {primary_name: projected.managed_key}
            elif layout == "migrated":
                fields = {
                    primary_name: projected.record_name,
                    "technical_key": projected.managed_key,
                    **dict(projected.fields),
                }
            else:
                raise AssertionError(f"unsupported test layout: {layout}")
            rows.append(
                {
                    "record_id": f"rec-{table.table_key}-{index}",
                    "fields": fields,
                }
            )
        result[table.table_key] = rows
    return result


def _mixed_migration_records(
    projection: FeishuV2BusinessProjection,
    *,
    legacy_per_table: int = 1,
) -> dict[str, list[dict[str, object]]]:
    """Build a provisioned layout with a small resumable legacy subset."""

    records = _records(projection, layout="migrated")
    for table in projection.tables:
        for projected, row in zip(
            table.records[:legacy_per_table],
            records[table.table_key][:legacy_per_table],
            strict=True,
        ):
            row["fields"] = {PRIMARY_FIELD_NAME: projected.managed_key}
    return records


def _snapshots(
    projection: FeishuV2BusinessProjection,
    *,
    layout: str,
    primary_name: str = PRIMARY_FIELD_NAME,
) -> tuple[FeishuV2ExistingTableSnapshot, ...]:
    snapshots: list[FeishuV2ExistingTableSnapshot] = []
    for table in projection.tables:
        records: list[FeishuSyncRecord] = []
        for index, projected in enumerate(table.records):
            if layout == "legacy":
                primary_value = projected.managed_key
                fields: dict[str, object] = {}
            elif layout == "migrated":
                primary_value = projected.record_name
                fields = {
                    "technical_key": projected.managed_key,
                    **dict(projected.fields),
                }
            else:
                raise AssertionError(f"unsupported test layout: {layout}")
            records.append(
                FeishuSyncRecord(
                    record_id=f"rec-{table.table_key}-{index}",
                    primary_value=primary_value,
                    fields=MappingProxyType(fields),
                )
            )
        snapshots.append(
            FeishuV2ExistingTableSnapshot(
                table_key=table.table_key,
                primary_text_snapshot=FeishuV2PrimaryTextSnapshot(
                    table_key=table.table_key,
                    primary_field_name=primary_name,
                ),
                records=tuple(records),
            )
        )
    return tuple(snapshots)


def _schema_inspections(
    *,
    primary_name: str = PRIMARY_FIELD_NAME,
    technical_key: bool = True,
) -> tuple[Any, ...]:
    schema_plan = build_feishu_v2_schema_plan()
    return tuple(
        inspect_feishu_v2_physical_table_schema(
            _typed_fields(
                table.key,
                primary_name=primary_name,
                technical_key=technical_key,
            ),
            table_plan=table,
        )
        for table in schema_plan.tables
    )


def _projection_request(tmp_path: Path):
    return _request(tmp_path).projection_request


def _patch_projection(
    monkeypatch: pytest.MonkeyPatch,
    projection: FeishuV2BusinessProjection,
) -> None:
    result = _projection_result(projection)

    def fake_runner(*_args: object, **_kwargs: object) -> object:
        return result

    monkeypatch.setattr(
        migration_module,
        "run_feishu_v2_stored_projection_workflow",
        fake_runner,
    )


def _apply_request(
    tmp_path: Path,
    summary: FeishuV2PrimaryMigrationSummary,
) -> FeishuV2PrimaryMigrationRequest:
    return FeishuV2PrimaryMigrationRequest(
        projection_request=_projection_request(tmp_path),
        apply=True,
        expected_plan_fingerprint=summary.plan_fingerprint,
        expected_missing_technical_key_field_count=(
            summary.missing_technical_key_field_count
        ),
        expected_legacy_managed_count=summary.legacy_managed_count,
        expected_migrated_managed_count=summary.migrated_managed_count,
        expected_planned_record_update_count=summary.planned_record_update_count,
        expected_unchanged_count=summary.unchanged_count,
        expected_unmanaged_blank_count=summary.unmanaged_blank_count,
        expected_unmanaged_nonblank_count=summary.unmanaged_nonblank_count,
    )


class _PrimaryMigrationServer:
    """Stateful MockTransport for the complete D4C1 mutation sequence."""

    def __init__(
        self,
        records_by_key: dict[str, list[dict[str, object]]],
        *,
        technical_key: bool,
        primary_name: str = PRIMARY_FIELD_NAME,
        fail_field_create_at: int | None = None,
        fail_record_update_at: int | None = None,
        interrupt_field_create_at: int | None = None,
        interrupt_record_update_at: int | None = None,
        fail_schema_read_at: int | None = None,
        fail_record_read_at: int | None = None,
        ignore_record_update_field: str | None = None,
    ) -> None:
        self.records_by_key = deepcopy(records_by_key)
        self.fields_by_key = {
            key: _physical_fields(
                key,
                primary_name=primary_name,
                technical_key=technical_key,
            )
            for key in TABLE_IDS
        }
        self.primary_name = primary_name
        self.fail_field_create_at = fail_field_create_at
        self.fail_record_update_at = fail_record_update_at
        self.interrupt_field_create_at = interrupt_field_create_at
        self.interrupt_record_update_at = interrupt_record_update_at
        self.fail_schema_read_at = fail_schema_read_at
        self.fail_record_read_at = fail_record_read_at
        self.ignore_record_update_field = ignore_record_update_field
        self.schema_read_count = 0
        self.record_read_count = 0
        self.field_create_attempt_count = 0
        self.record_update_attempt_count = 0
        self.requests: list[httpx.Request] = []
        self.events: list[str] = []
        self.field_create_requests: list[httpx.Request] = []
        self.record_update_requests: list[httpx.Request] = []
        self.record_update_payloads: list[dict[str, object]] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def reset_observations(self) -> None:
        self.requests.clear()
        self.events.clear()
        self.field_create_requests.clear()
        self.record_update_requests.clear()
        self.record_update_payloads.clear()
        self.schema_read_count = 0
        self.record_read_count = 0
        self.field_create_attempt_count = 0
        self.record_update_attempt_count = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.method == "POST" and request.url.path.endswith(
            "/tenant_access_token/internal"
        ):
            return httpx.Response(
                200,
                json={"code": 0, "tenant_access_token": "synthetic-token"},
            )
        table_key = next(
            key
            for key, table_id in TABLE_IDS.items()
            if f"/{table_id}/" in request.url.path
        )
        if request.method == "GET" and request.url.path.endswith("/fields"):
            self.schema_read_count += 1
            self.events.append(f"fields:{table_key}")
            if self.fail_schema_read_at == self.schema_read_count:
                return httpx.Response(500, json={"code": 500})
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"items": deepcopy(self.fields_by_key[table_key]), "has_more": False},
                },
            )
        if request.method == "POST" and request.url.path.endswith("/fields"):
            self.field_create_attempt_count += 1
            self.events.append(f"field_create:{table_key}")
            self.field_create_requests.append(request)
            if self.interrupt_field_create_at == self.field_create_attempt_count:
                raise KeyboardInterrupt("synthetic field-create interruption")
            if self.fail_field_create_at == self.field_create_attempt_count:
                return httpx.Response(500, json={"code": 500})
            body = json.loads(request.content.decode("utf-8"))
            self.fields_by_key[table_key].append(
                {
                    "field_id": f"fld_{table_key}_technical_key_created",
                    "field_name": body["field_name"],
                    "type": body["type"],
                    "is_primary": False,
                }
            )
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "field": deepcopy(self.fields_by_key[table_key][-1]),
                    },
                },
            )
        if request.method == "GET" and request.url.path.endswith("/records"):
            self.record_read_count += 1
            self.events.append(f"records:{table_key}")
            if self.fail_record_read_at == self.record_read_count:
                return httpx.Response(500, json={"code": 500})
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"items": deepcopy(self.records_by_key[table_key]), "has_more": False},
                },
            )
        if request.method == "POST" and request.url.path.endswith("/records/batch_update"):
            self.record_update_attempt_count += 1
            self.events.append(f"record_update:{table_key}")
            self.record_update_requests.append(request)
            if self.interrupt_record_update_at == self.record_update_attempt_count:
                raise KeyboardInterrupt("synthetic record-update interruption")
            if self.fail_record_update_at == self.record_update_attempt_count:
                return httpx.Response(500, json={"code": 500})
            body = json.loads(request.content.decode("utf-8"))
            response_records: list[dict[str, str]] = []
            for payload in body["records"]:
                record_id = payload["record_id"]
                current = next(
                    row
                    for row in self.records_by_key[table_key]
                    if row["record_id"] == record_id
                )
                current_fields = current["fields"]
                current_fields.update(
                    {
                        field_name: value
                        for field_name, value in payload["fields"].items()
                        if field_name != self.ignore_record_update_field
                    }
                )
                self.record_update_payloads.append(deepcopy(payload))
                response_records.append({"record_id": record_id})
            return httpx.Response(
                200,
                json={"code": 0, "data": {"records": response_records}},
            )
        return httpx.Response(405, json={"code": 405})


def test_record_names_are_typed_deterministic_unique_and_key_free() -> None:
    projection = _projection()
    names = [record.record_name for table in projection.tables for record in table.records]
    assert names
    assert all(name and "ctta:v2:" not in name for name in names)
    for table in projection.tables:
        assert len({record.record_name for record in table.records}) == len(table.records)
    assert projection.tables[0].records[0].record_name == "2026-07｜Synthetic Theme"
    assert all(
        "｜适配｜" in record.record_name or "｜迁移｜" in record.record_name
        for record in projection.tables[2].records
    )
    metric_names = [
        record.record_name
        for record in projection.tables[4].records
        if record.record_type == "metric_definition"
    ]
    quality_names = [
        record.record_name
        for record in projection.tables[4].records
        if record.record_type == "data_quality_status"
    ]
    assert metric_names and all(name.startswith("指标｜") for name in metric_names)
    assert quality_names and all(name.startswith("质量｜") for name in quality_names)

    reordered_sources = replace(
        _sources(),
        theme_decision_summaries=tuple(
            reversed(_sources().theme_decision_summaries)
        ),
    )
    reordered = build_feishu_v2_business_projection(reordered_sources)
    assert [record.record_name for record in reordered.tables[0].records] == [
        record.record_name for record in projection.tables[0].records
    ]


def test_record_name_formats_cover_all_canonical_tables_and_mixed_record_types() -> None:
    projection = _projection()
    by_table = {table.table_key: table for table in projection.tables}

    assert by_table["theme_decision_overview"].records[0].record_name == (
        "2026-07｜Synthetic Theme"
    )
    assert by_table["theme_monthly_history"].records[0].record_name == (
        "2026-07｜Synthetic Theme"
    )
    category_names = {
        record.record_name
        for record in by_table["theme_subgenre_fit"].records
        if record.record_type == "category_fit"
    }
    assert category_names == {
        "2026-07｜Synthetic Theme｜适配｜observed target",
        "2026-07｜Synthetic Theme｜适配｜validated source",
    }
    migration_name = next(
        record.record_name
        for record in by_table["theme_subgenre_fit"].records
        if record.record_type == "migration_hypothesis"
    )
    assert migration_name == (
        "2026-07｜Synthetic Theme｜迁移｜validated source→observed target"
    )
    assert by_table["representative_game_evidence"].records[0].record_name == (
        "2026-07｜Synthetic Theme｜downloads_leader｜#1｜Synthetic Game"
    )
    quality_record = next(
        record
        for record in by_table["metric_definitions_data_quality"].records
        if record.record_type == "data_quality_status"
    )
    metric_record = next(
        record
        for record in by_table["metric_definitions_data_quality"].records
        if record.record_type == "metric_definition"
    )
    assert quality_record.record_name.startswith("质量｜2026-07｜")
    assert metric_record.record_name.startswith("指标｜")
    assert metric_record.record_name.count("｜") == 2


def test_duplicate_display_names_use_eight_character_identity_suffix() -> None:
    projection = _projection()
    table_projection = projection.tables[4]
    contract = build_feishu_business_delivery_contract()
    table_spec = next(table for table in contract.tables if table.key == table_projection.table_key)
    colliding_records = tuple(
        replace(record, record_name="same-readable-name")
        for record in table_projection.records
    )
    resolved = _with_unique_record_names(table_spec, colliding_records)
    suffixes = [record.record_name.rsplit("｜", 1)[-1] for record in resolved]
    assert len(set(record.record_name for record in resolved)) == len(resolved)
    assert all(
        len(suffix) == 8 and all(char in "0123456789abcdef" for char in suffix)
        for suffix in suffixes
    )
    assert all("ctta:v2:" not in record.record_name for record in resolved)

    reversed_resolved = _with_unique_record_names(table_spec, tuple(reversed(colliding_records)))
    names_by_identity = {
        record.source_identity: record.record_name for record in resolved
    }
    assert names_by_identity == {
        record.source_identity: record.record_name for record in reversed(reversed_resolved)
    }


@pytest.mark.parametrize(
    ("primary_value", "technical_value", "expected_state"),
    (
        ("__legacy__", None, FeishuV2PrimaryMigrationState.LEGACY_MANAGED),
        (
            "__copied__",
            "__copied__",
            FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING,
        ),
        (
            "__migrated__",
            "__migrated__",
            FeishuV2PrimaryMigrationState.MIGRATED_MANAGED,
        ),
        (
            "__drift__",
            "__drift__",
            FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT,
        ),
        (None, None, FeishuV2PrimaryMigrationState.UNMANAGED_BLANK),
        ("operator note", None, FeishuV2PrimaryMigrationState.UNMANAGED_NONBLANK),
    ),
)
def test_primary_classifier_distinguishes_legacy_migrated_and_unmanaged_states(
    primary_value: str | None,
    technical_value: str | None,
    expected_state: FeishuV2PrimaryMigrationState,
) -> None:
    projection = _projection()
    projected = projection.tables[0].records[0]
    expected_by_key = {projected.managed_key: projected}
    primary_values = {
        "__legacy__": projected.managed_key,
        "__copied__": projected.managed_key,
        "__migrated__": projected.record_name,
        "__drift__": "operator-renamed-title",
    }
    technical_values = {
        "__copied__": projected.managed_key,
        "__migrated__": projected.managed_key,
        "__drift__": projected.managed_key,
    }
    primary = (
        primary_values.get(primary_value, primary_value)
        if primary_value is not None
        else None
    )
    technical = (
        technical_values.get(technical_value, technical_value)
        if technical_value is not None
        else None
    )
    classified = classify_feishu_v2_primary_record(
        projected.table_key,
        FeishuSyncRecord(
            "synthetic-record",
            primary,
            MappingProxyType({"technical_key": technical}) if technical is not None else {},
        ),
        expected_by_key,
    )
    assert classified.state is expected_state


def test_conflicting_keys_and_duplicate_keys_block_the_pure_plan() -> None:
    projection = _projection()
    target = projection.tables[0].records[0]
    conflicting_key = "ctta:v2:theme_decision_overview:" + "a" * 64
    classified = classify_feishu_v2_primary_record(
        target.table_key,
        FeishuSyncRecord(
            "conflicting-record",
            conflicting_key,
            MappingProxyType({"technical_key": target.managed_key}),
        ),
        {target.managed_key: target},
    )
    assert classified.state is FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING
    assert conflicting_key not in repr(classified)
    assert target.managed_key not in repr(classified)
    snapshots = list(_snapshots(projection, layout="migrated"))
    snapshots[0] = replace(
        snapshots[0],
        records=(
            FeishuSyncRecord(
                "duplicate-a",
                target.record_name,
                MappingProxyType({"technical_key": target.managed_key}),
            ),
            FeishuSyncRecord(
                "duplicate-b",
                target.record_name,
                MappingProxyType({"technical_key": target.managed_key}),
            ),
        ),
    )
    plan = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(),
        tuple(snapshots),
    )
    assert plan.duplicate_managed_key_count == 1
    assert plan.safety_gate == "blocked"
    assert "duplicate_managed_keys" in plan.blocker_codes


@pytest.mark.parametrize(
    ("primary_value", "technical_value", "reason"),
    (
        ("ctta:v2:theme_decision_overview:" + "z" * 63, None, "invalid_primary_key"),
        (
            "ctta:v2:theme_monthly_history:" + "a" * 64,
            None,
            "cross_table_primary_key",
        ),
        (
            "operator title",
            "ctta:v2:theme_decision_overview:" + "z" * 63,
            "invalid_technical_key",
        ),
        ("2026-07｜Synthetic Theme", None, "readable_title_without_key"),
    ),
)
def test_classifier_rejects_invalid_cross_table_and_unrecoverable_readable_states(
    primary_value: str,
    technical_value: str | None,
    reason: str,
) -> None:
    projection = _projection()
    target = projection.tables[0].records[0]
    classified = classify_feishu_v2_primary_record(
        target.table_key,
        FeishuSyncRecord(
            "unsafe-record",
            primary_value,
            MappingProxyType(
                {"technical_key": technical_value}
                if technical_value is not None
                else {}
            ),
        ),
        {target.managed_key: target},
    )
    assert classified.state is FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING
    assert classified.reason_code == reason


def test_legacy_and_migrated_plans_are_response_order_independent() -> None:
    projection = _projection()
    legacy_plan = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(technical_key=False),
        _snapshots(projection, layout="legacy"),
    )
    migrated_plan = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(),
        _snapshots(projection, layout="migrated"),
    )
    reversed_snapshots = tuple(
        replace(snapshot, records=tuple(reversed(snapshot.records)))
        for snapshot in _snapshots(projection, layout="legacy")
    )
    reversed_plan = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(technical_key=False),
        reversed_snapshots,
    )
    assert legacy_plan.missing_technical_key_field_count == 5
    assert legacy_plan.legacy_managed_count == projection.total_record_count
    assert legacy_plan.planned_record_update_count == projection.total_record_count
    assert migrated_plan.migrated_managed_count == projection.total_record_count
    assert migrated_plan.unchanged_count == projection.total_record_count
    assert migrated_plan.planned_record_update_count == 0
    assert compute_feishu_v2_primary_migration_fingerprint(legacy_plan) == (
        compute_feishu_v2_primary_migration_fingerprint(reversed_plan)
    )
    assert legacy_plan == reversed_plan


def _legacy_migration_plan() -> Any:
    projection = _projection()
    return build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(technical_key=False),
        _snapshots(projection, layout="legacy"),
    )


def test_public_migration_plan_validator_rechecks_child_and_aggregate_counts() -> None:
    child_forged = _legacy_migration_plan()
    object.__setattr__(
        child_forged.table_plans[0],
        "legacy_managed_count",
        child_forged.table_plans[0].legacy_managed_count + 1,
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(child_forged)

    aggregate_forged = _legacy_migration_plan()
    object.__setattr__(
        aggregate_forged,
        "legacy_managed_count",
        aggregate_forged.legacy_managed_count + 1,
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(aggregate_forged)


def test_public_migration_plan_validator_rechecks_membership_ids_and_order() -> None:
    removed_update = _legacy_migration_plan()
    table = next(
        table_plan
        for table_plan in removed_update.table_plans
        if len(table_plan.planned_updates) > 1
    )
    object.__setattr__(table, "planned_updates", table.planned_updates[:-1])
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(removed_update)

    migrated_projection = _projection()
    migrated = build_feishu_v2_primary_migration_plan(
        migrated_projection,
        _schema_inspections(),
        _snapshots(migrated_projection, layout="migrated"),
    )
    migrated_table = next(
        table_plan for table_plan in migrated.table_plans if table_plan.records
    )
    migrated_record = migrated_table.records[0]
    assert migrated_record.expected_record is not None
    forged_update = FeishuV2PrimaryMigrationUpdate(
        table_key=migrated_table.table_key,
        record_id=migrated_record.record_id,
        expected_record=migrated_record.expected_record,
        current_state=FeishuV2PrimaryMigrationState.LEGACY_MANAGED,
        current_primary_value=migrated_record.primary_value,
        current_technical_key_value=migrated_record.technical_key_value,
    )
    object.__setattr__(
        migrated_table,
        "planned_updates",
        (forged_update,),
    )
    object.__setattr__(
        migrated_table,
        "planned_record_update_count",
        1,
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(migrated)

    reordered = _legacy_migration_plan()
    reordered_table = next(
        table_plan
        for table_plan in reordered.table_plans
        if len(table_plan.planned_updates) > 1
    )
    object.__setattr__(
        reordered_table,
        "planned_updates",
        tuple(reversed(reordered_table.planned_updates)),
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(reordered)


def test_public_migration_plan_validator_rechecks_record_ids_ownership_blockers_and_gate() -> None:
    duplicate_id = _legacy_migration_plan()
    duplicate_table = next(
        table_plan for table_plan in duplicate_id.table_plans if len(table_plan.records) > 1
    )
    duplicate_records = (
        duplicate_table.records[0],
        replace(
            duplicate_table.records[1],
            record_id=duplicate_table.records[0].record_id,
        ),
        *duplicate_table.records[2:],
    )
    object.__setattr__(duplicate_table, "records", duplicate_records)
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(duplicate_id)

    wrong_owner = _legacy_migration_plan()
    owner_table = wrong_owner.table_plans[0]
    object.__setattr__(owner_table.records[0], "table_key", "theme_monthly_history")
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(wrong_owner)

    forged_blocker = build_feishu_v2_primary_migration_plan(
        _projection(),
        _schema_inspections(),
        _snapshots(_projection(), layout="migrated"),
    )
    object.__setattr__(
        forged_blocker.table_plans[0],
        "blocker_codes",
        ("incompatible_existing_fields",),
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(forged_blocker)

    forged_gate = build_feishu_v2_primary_migration_plan(
        _projection(),
        _schema_inspections(),
        _snapshots(_projection(), layout="migrated"),
    )
    object.__setattr__(forged_gate, "safety_gate", "blocked")
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_primary_migration_plan(forged_gate)


def test_primary_migration_fingerprint_consumes_validated_action_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    projection = _projection()
    snapshots = list(_snapshots(projection, layout="legacy"))
    target_snapshot = snapshots[2]
    snapshots[2] = replace(
        target_snapshot,
        records=tuple(
            replace(record, record_id=f"target-{len(target_snapshot.records) - index:03d}")
            for index, record in enumerate(target_snapshot.records)
        ),
    )
    plan = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(technical_key=False),
        tuple(snapshots),
    )
    target_plan = plan.table_plans[2]
    assert [action.record_id for action in target_plan.planned_updates] != sorted(
        action.record_id for action in target_plan.planned_updates
    )
    captured_orders: list[tuple[str, ...]] = []
    original_builder = primary_migration_module._private_plan_document

    def capture(candidate: Any) -> dict[str, object]:
        captured_orders.append(
            tuple(
                action.record_id
                for table_plan in candidate.table_plans
                for action in table_plan.planned_updates
            )
        )
        return original_builder(candidate)

    monkeypatch.setattr(primary_migration_module, "_private_plan_document", capture)
    compute_feishu_v2_primary_migration_fingerprint(plan)
    assert captured_orders == [
        tuple(
            action.record_id
            for table_plan in plan.table_plans
            for action in table_plan.planned_updates
        )
    ]


def test_primary_migration_fingerprint_changes_for_private_state_changes() -> None:
    projection = _projection()
    migrated_snapshots = list(_snapshots(projection, layout="migrated"))
    baseline = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(),
        tuple(migrated_snapshots),
    )

    title_projection_tables = list(projection.tables)
    title_projection_tables[0] = replace(
        title_projection_tables[0],
        records=(
            replace(
                title_projection_tables[0].records[0],
                record_name="2026-07｜Synthetic Theme renamed",
            ),
            *title_projection_tables[0].records[1:],
        ),
    )
    title_projection = FeishuV2BusinessProjection(tuple(title_projection_tables))
    title_changed = build_feishu_v2_primary_migration_plan(
        title_projection,
        _schema_inspections(),
        tuple(migrated_snapshots),
    )

    current_value_snapshots = list(migrated_snapshots)
    current_value_snapshot = current_value_snapshots[0]
    current_value_snapshots[0] = replace(
        current_value_snapshot,
        records=(
            replace(current_value_snapshot.records[0], primary_value="operator title"),
            *current_value_snapshot.records[1:],
        ),
    )
    current_value_changed = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(),
        tuple(current_value_snapshots),
    )

    technical_value_snapshots = list(migrated_snapshots)
    technical_value_snapshot = technical_value_snapshots[0]
    technical_value_snapshots[0] = replace(
        technical_value_snapshot,
        records=(
            replace(
                technical_value_snapshot.records[0],
                fields=MappingProxyType(
                    {
                        "technical_key": (
                            "ctta:v2:theme_decision_overview:" + "a" * 64
                        )
                    }
                ),
            ),
            *technical_value_snapshot.records[1:],
        ),
    )
    technical_value_changed = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(),
        tuple(technical_value_snapshots),
    )

    legacy = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(technical_key=False),
        _snapshots(projection, layout="legacy"),
    )
    assert compute_feishu_v2_primary_migration_fingerprint(legacy) != (
        compute_feishu_v2_primary_migration_fingerprint(baseline)
    )
    assert compute_feishu_v2_primary_migration_fingerprint(title_changed) != (
        compute_feishu_v2_primary_migration_fingerprint(baseline)
    )
    assert compute_feishu_v2_primary_migration_fingerprint(current_value_changed) != (
        compute_feishu_v2_primary_migration_fingerprint(baseline)
    )
    assert compute_feishu_v2_primary_migration_fingerprint(technical_value_changed) != (
        compute_feishu_v2_primary_migration_fingerprint(baseline)
    )


def test_physical_schema_contract_distinguishes_missing_incompatible_and_duplicate_technical_fields(
) -> None:
    schema_plan = build_feishu_v2_schema_plan()
    table_plan = schema_plan.tables[0]
    missing = inspect_feishu_v2_physical_table_schema(
        _typed_fields(table_plan.key, technical_key=False),
        table_plan=table_plan,
    )
    assert missing.missing_technical_key_field
    assert missing.technical_key_field_count == 0
    incompatible_items = _physical_fields(table_plan.key)
    incompatible_items[-1]["type"] = 2
    incompatible = inspect_feishu_v2_physical_table_schema(
        tuple(FeishuClient._parse_field(item) for item in incompatible_items),
        table_plan=table_plan,
    )
    assert not incompatible.schema_complete_and_compatible
    assert incompatible.incompatible_technical_key_field
    duplicate_items = _physical_fields(table_plan.key) + [
        {
            "field_id": f"fld_{table_plan.key}_technical_key_duplicate",
            "field_name": "technical_key",
            "type": 1,
            "is_primary": False,
        }
    ]
    duplicate = inspect_feishu_v2_physical_table_schema(
        tuple(FeishuClient._parse_field(item) for item in duplicate_items),
        table_plan=table_plan,
    )
    assert duplicate.technical_key_field_count == 2
    assert duplicate.technical_key_field_state.value == "duplicate"
    assert not duplicate.schema_complete_and_compatible


def test_migration_dry_run_is_zero_write_and_supports_renamed_primary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        primary_name=PRIMARY_FIELD_NAME,
    )
    _patch_projection(monkeypatch, projection)
    summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    assert summary.mode == "dry_run"
    assert summary.migration_version == FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION
    assert summary.primary_text_field_count == 5
    assert summary.missing_technical_key_field_count == 5
    assert summary.legacy_managed_count == projection.total_record_count
    assert summary.planned_record_update_count == projection.total_record_count
    assert summary.field_write_operations == 0
    assert summary.record_write_operations == 0
    assert summary.delete_operations == 0
    assert server.field_create_requests == []
    assert server.record_update_requests == []
    assert sum(event.startswith("fields:") for event in server.events) == 5
    assert sum(event.startswith("records:") for event in server.events) == 5


def test_migration_apply_provisions_then_updates_existing_ids_only(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    apply_summary = run_feishu_v2_primary_migration(
        _config(feishu_v2_write_batch_size=2),
        _apply_request(tmp_path, dry_summary),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
        sleep=lambda _delay: None,
        record_write_delay_seconds=0,
    )
    first_field_mutation = next(
        index for index, event in enumerate(server.events) if event.startswith("field_create:")
    )
    first_record_mutation = next(
        index for index, event in enumerate(server.events) if event.startswith("record_update:")
    )
    assert sum(event.startswith("fields:") for event in server.events[:first_field_mutation]) == 5
    assert not any(
        event.startswith("record_update:") for event in server.events[:first_field_mutation]
    )
    assert first_field_mutation < first_record_mutation
    assert any(
        event.startswith("fields:")
        for event in server.events[first_field_mutation + 1 : first_record_mutation]
    )
    assert [
        request.url.path.endswith("/fields") for request in server.field_create_requests
    ] == [True] * 5
    assert apply_summary.mode == "apply"
    assert apply_summary.migrated_managed_count == projection.total_record_count
    assert apply_summary.legacy_managed_count == 0
    assert apply_summary.planned_record_update_count == 0
    assert apply_summary.unchanged_count == projection.total_record_count
    assert apply_summary.field_write_operations == 5
    assert apply_summary.record_write_operations == len(server.record_update_requests)
    expected_batches = sum(
        (len(table.records) + 1) // 2 for table in projection.tables
    )
    assert len(server.record_update_requests) == expected_batches
    assert server.record_update_payloads
    expected_record_ids = {
        f"rec-{table.table_key}-{index}"
        for table in projection.tables
        for index in range(len(table.records))
    }
    assert {payload["record_id"] for payload in server.record_update_payloads} == (
        expected_record_ids
    )
    assert all(
        set(payload["fields"]) == {PRIMARY_FIELD_NAME, "technical_key"}
        for payload in server.record_update_payloads
    )
    assert all(
        payload["fields"][PRIMARY_FIELD_NAME] != payload["fields"]["technical_key"]
        for payload in server.record_update_payloads
    )
    assert all(
        json.loads(request.content.decode("utf-8"))["field_name"] == "technical_key"
        for request in server.field_create_requests
    )
    assert all(
        "batch_create" not in request.url.path and "/delete" not in request.url.path
        for request in server.requests
    )


def test_migration_apply_expected_count_mismatch_is_zero_write(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    request = replace(
        _apply_request(tmp_path, dry_summary),
        expected_legacy_managed_count=dry_summary.legacy_managed_count + 1,
    )
    with pytest.raises(FeishuV2PrimaryMigrationExpectedStateMismatchError):
        run_feishu_v2_primary_migration(
            _config(),
            request,
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )
    assert server.field_create_requests == []
    assert server.record_update_requests == []


def test_migration_apply_fingerprint_mismatch_is_zero_write(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    request = replace(
        _apply_request(tmp_path, dry_summary),
        expected_plan_fingerprint="a" * 64,
    )
    with pytest.raises(FeishuV2PrimaryMigrationFingerprintMismatchError):
        run_feishu_v2_primary_migration(
            _config(),
            request,
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )
    assert server.field_create_requests == []
    assert server.record_update_requests == []


def test_migration_request_modes_and_expected_arguments_are_explicit_before_runtime_access(
    tmp_path: Path,
) -> None:
    projection_request = _projection_request(tmp_path)
    with pytest.raises(FeishuV2PrimaryMigrationRequestError):
        FeishuV2PrimaryMigrationRequest(projection_request=projection_request)
    with pytest.raises(FeishuV2PrimaryMigrationRequestError):
        FeishuV2PrimaryMigrationRequest(
            projection_request=projection_request,
            dry_run=True,
            expected_legacy_managed_count=0,
        )
    with pytest.raises(FeishuV2PrimaryMigrationRequestError):
        FeishuV2PrimaryMigrationRequest(
            projection_request=projection_request,
            apply=True,
            expected_plan_fingerprint="a" * 64,
        )


def test_cli_rejects_dry_run_expected_arguments_before_loading_configuration(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        cli_module,
        "load_config",
        lambda: pytest.fail("configuration must not load for malformed migration request"),
    )
    assert cli_module.main(
        [
            "migrate-feishu-primary-v2",
            "--dry-run",
            "--expected-legacy-managed-count",
            "1",
        ]
    ) == 2
    assert "Apply-only expected-state arguments" in capsys.readouterr().err


def test_cli_migration_mode_is_required() -> None:
    with pytest.raises(SystemExit):
        cli_module.build_parser().parse_args(["migrate-feishu-primary-v2"])


@pytest.mark.parametrize(
    ("sleep", "delay"),
    (
        (None, 0),
        (lambda _delay: None, float("nan")),
        (lambda _delay: None, float("inf")),
        (lambda _delay: None, float("-inf")),
        (lambda _delay: None, -1),
        (lambda _delay: None, True),
        (lambda _delay: None, object()),
    ),
)
def test_invalid_migration_pacing_fails_before_projection_auth_or_http(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    sleep: object,
    delay: object,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
    )
    monkeypatch.setattr(
        migration_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: pytest.fail("projection must not execute"),
    )
    with pytest.raises(migration_module.FeishuV2PrimaryMigrationRequestError):
        run_feishu_v2_primary_migration(
            _config(),
            FeishuV2PrimaryMigrationRequest(
                projection_request=_projection_request(tmp_path),
                dry_run=True,
            ),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=sleep,  # type: ignore[arg-type]
            record_write_delay_seconds=delay,  # type: ignore[arg-type]
        )
    assert server.requests == []
    assert server.field_create_requests == []
    assert server.record_update_requests == []


def test_dry_run_summary_validator_rejects_nonzero_write_counts() -> None:
    projection = _projection()
    plan = build_feishu_v2_primary_migration_plan(
        projection,
        _schema_inspections(),
        _snapshots(projection, layout="migrated"),
    )
    summary = migration_module._build_summary(
        plan,
        source_schema_version=9,
        mode="dry_run",
        field_write_operations=0,
        record_write_operations=0,
    )
    object.__setattr__(summary, "record_write_operations", 1)
    with pytest.raises(migration_module.WorkflowError):
        validate_feishu_v2_primary_migration_summary(summary)


def test_partial_field_provisioning_reports_only_safe_counts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        fail_field_create_at=2,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    with pytest.raises(FeishuV2PrimaryMigrationPartialError) as caught:
        run_feishu_v2_primary_migration(
            _config(),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            record_write_delay_seconds=0,
        )
    error = caught.value
    assert error.successful_field_create_request_count == 1
    assert error.created_field_count == 1
    assert error.successful_record_write_request_count == 0
    assert error.successful_record_count == 0
    assert error.operation_stage == "field_create"
    assert error.final_reread_started is False
    assert server.record_update_requests == []


def test_partial_record_migration_reports_successful_record_accounting(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        fail_record_update_at=2,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    with pytest.raises(FeishuV2PrimaryMigrationPartialError) as caught:
        run_feishu_v2_primary_migration(
            _config(feishu_v2_write_batch_size=1),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            record_write_delay_seconds=0,
        )
    error = caught.value
    assert error.successful_field_create_request_count == 5
    assert error.created_field_count == 5
    assert error.successful_record_write_request_count == 1
    assert error.successful_record_count == 1
    assert error.current_table_key == "theme_monthly_history"
    assert error.operation_stage == "record_update"
    assert error.final_reread_started is False


def test_keyboard_interrupt_during_field_pacing_retains_partial_accounting(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()

    def interrupt(_delay: float) -> None:
        raise KeyboardInterrupt

    with pytest.raises(FeishuV2PrimaryMigrationPartialError) as caught:
        run_feishu_v2_primary_migration(
            _config(),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=interrupt,
            record_write_delay_seconds=0,
        )
    error = caught.value
    assert error.successful_field_create_request_count == 1
    assert error.successful_record_write_request_count == 0
    assert error.operation_stage == "field_create"
    assert error.final_reread_started is False


def test_keyboard_interrupt_before_first_field_mutation_is_sanitized(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        interrupt_field_create_at=1,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    with pytest.raises(FeishuV2PrimaryMigrationError) as caught:
        run_feishu_v2_primary_migration(
            _config(),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            record_write_delay_seconds=0,
        )
    assert not isinstance(caught.value, FeishuV2PrimaryMigrationPartialError)
    assert "synthetic field-create interruption" not in str(caught.value)
    assert server.record_update_requests == []


def test_keyboard_interrupt_during_later_field_mutation_preserves_accounting(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        interrupt_field_create_at=2,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    with pytest.raises(FeishuV2PrimaryMigrationPartialError) as caught:
        run_feishu_v2_primary_migration(
            _config(),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            record_write_delay_seconds=0,
        )
    error = caught.value
    assert error.successful_field_create_request_count == 1
    assert error.created_field_count == 1
    assert error.successful_record_write_request_count == 0
    assert error.final_reread_started is False
    assert "synthetic record" not in str(error)
    assert server.field_create_attempt_count == 2
    assert server.record_update_requests == []


def test_keyboard_interrupt_before_first_record_mutation_preserves_field_accounting(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        interrupt_record_update_at=1,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    with pytest.raises(FeishuV2PrimaryMigrationPartialError) as caught:
        run_feishu_v2_primary_migration(
            _config(),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            record_write_delay_seconds=0,
        )
    error = caught.value
    assert error.successful_field_create_request_count == 5
    assert error.created_field_count == 5
    assert error.successful_record_write_request_count == 0
    assert error.successful_record_count == 0
    assert error.final_reread_started is False
    assert "synthetic record-update interruption" not in str(error)
    assert server.record_update_attempt_count == 1


def test_keyboard_interrupt_during_later_record_mutation_preserves_accounting(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        interrupt_record_update_at=2,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    with pytest.raises(FeishuV2PrimaryMigrationPartialError) as caught:
        run_feishu_v2_primary_migration(
            _config(feishu_v2_write_batch_size=1),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            record_write_delay_seconds=0,
        )
    error = caught.value
    assert error.successful_field_create_request_count == 5
    assert error.created_field_count == 5
    assert error.successful_record_write_request_count == 1
    assert error.successful_record_count == 1
    assert error.final_reread_started is False
    assert "synthetic record-update interruption" not in str(error)
    assert server.record_update_attempt_count == 2


def test_mixed_legacy_and_migrated_state_resumes_only_pending_records(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _mixed_migration_records(projection),
        technical_key=True,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    assert dry_summary.legacy_managed_count == 5
    assert dry_summary.migrated_managed_count == projection.total_record_count - 5
    assert dry_summary.planned_record_update_count == 5
    server.reset_observations()
    applied = run_feishu_v2_primary_migration(
        _config(),
        _apply_request(tmp_path, dry_summary),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
        sleep=lambda _delay: None,
        record_write_delay_seconds=0,
    )
    assert applied.migrated_managed_count == projection.total_record_count
    assert applied.planned_record_update_count == 0
    assert applied.field_write_operations == 0
    assert applied.record_write_operations == 5


@pytest.mark.parametrize(
    ("server_option", "error_type"),
    (
        ({"fail_schema_read_at": 11}, FeishuV2PrimaryMigrationFinalSchemaRereadError),
        ({"fail_record_read_at": 11}, FeishuV2PrimaryMigrationFinalRecordRereadError),
        (
            {"ignore_record_update_field": "technical_key"},
            FeishuV2PrimaryMigrationConvergenceError,
        ),
    ),
)
def test_final_reread_and_convergence_failures_are_distinct_and_sanitized(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    server_option: dict[str, object],
    error_type: type[Exception],
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        **server_option,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    with pytest.raises(error_type) as caught:
        run_feishu_v2_primary_migration(
            _config(),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            record_write_delay_seconds=0,
        )
    error = caught.value
    assert error.final_reread_started is True
    assert error.successful_field_create_request_count == 5
    assert error.successful_record_write_request_count > 0
    assert "rec-" not in str(error)
    assert "ctta:v2:" not in str(error)


@pytest.mark.parametrize(
    ("server_option", "error_type"),
    (
        ({"fail_schema_read_at": 6}, FeishuV2PrimaryMigrationFinalSchemaRereadError),
        ({"fail_record_read_at": 6}, FeishuV2PrimaryMigrationFinalRecordRereadError),
    ),
)
def test_post_field_reread_failures_keep_field_accounting_and_no_record_writes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    server_option: dict[str, object],
    error_type: type[Exception],
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
        **server_option,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    with pytest.raises(error_type) as caught:
        run_feishu_v2_primary_migration(
            _config(),
            _apply_request(tmp_path, dry_summary),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            record_write_delay_seconds=0,
        )
    error = caught.value
    assert error.final_reread_started is True
    assert error.successful_field_create_request_count == 5
    assert error.successful_record_write_request_count == 0
    assert server.record_update_requests == []


def test_normal_sync_blocks_legacy_physical_layout_before_record_reads(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    result = _projection_result(projection)
    monkeypatch.setattr(
        normal_dry_run_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: result,
    )
    server = _PrimaryMigrationServer(
        _records(projection, layout="legacy"),
        technical_key=False,
    )
    with pytest.raises(FeishuV2RecordDryRunSchemaError):
        run_feishu_v2_record_dry_run(
            _config(),
            _request(tmp_path),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )
    assert not any(event.startswith("records:") for event in server.events)
    assert server.record_update_requests == []


def test_normal_sync_blocks_partial_primary_key_title_pending_layout(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    result = _projection_result(projection)
    server = _PrimaryMigrationServer(
        _records(projection, layout="migrated"),
        technical_key=True,
    )
    first_table = projection.tables[0]
    first_row = server.records_by_key[first_table.table_key][0]
    first_fields = first_row["fields"]
    assert isinstance(first_fields, dict)
    first_fields[PRIMARY_FIELD_NAME] = first_table.records[0].managed_key
    monkeypatch.setattr(
        normal_dry_run_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: result,
    )
    with pytest.raises(FeishuManagedRecordIntegrityError) as caught:
        run_feishu_v2_record_dry_run(
            _config(),
            _request(tmp_path),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )
    assert "migration is incomplete" in str(caught.value)
    assert server.record_update_requests == []


def test_normal_sync_blocks_readable_expected_title_without_technical_key_before_write(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    result = _projection_result(projection)
    server = _PrimaryMigrationServer(
        _records(projection, layout="migrated"),
        technical_key=True,
    )
    first_table = projection.tables[0]
    first_fields = server.records_by_key[first_table.table_key][0]["fields"]
    assert isinstance(first_fields, dict)
    first_fields.pop("technical_key")
    monkeypatch.setattr(
        normal_dry_run_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: result,
    )
    with pytest.raises(FeishuManagedRecordIntegrityError) as dry_error:
        run_feishu_v2_record_dry_run(
            _config(),
            _request(tmp_path),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )
    assert "migration is incomplete" in str(dry_error.value)
    assert server.record_update_requests == []
    assert not any(
        request.method == "POST"
        and not request.url.path.endswith("/tenant_access_token/internal")
        for request in server.requests
    )

    server.reset_observations()
    monkeypatch.setattr(
        normal_apply_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: result,
    )
    with pytest.raises(FeishuManagedRecordIntegrityError) as apply_error:
        run_feishu_v2_record_apply(
            _config(),
            FeishuV2RecordApplyRequest(
                projection_request=_projection_request(tmp_path),
                expected_plan_fingerprint="a" * 64,
                expected_desired_record_count=0,
                expected_current_record_count=0,
                expected_create_count=0,
                expected_update_count=0,
                expected_unchanged_count=0,
            ),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=lambda _delay: None,
            write_delay_seconds=0,
        )
    assert "migration is incomplete" in str(apply_error.value)
    assert server.record_update_requests == []
    assert not any(
        request.method == "POST"
        and not request.url.path.endswith("/tenant_access_token/internal")
        for request in server.requests
    )


def test_post_migration_future_create_payload_uses_readable_primary_and_normal_key() -> None:
    record = _projection().tables[0].records[0]
    payload = normal_apply_module._create_payload(
        FeishuV2PlannedCreate(record),
        primary_field_name=PRIMARY_FIELD_NAME,
        storage_layout="primary_display",
    )
    fields = payload["fields"]
    assert isinstance(fields, dict)
    assert fields[PRIMARY_FIELD_NAME] == record.record_name
    assert fields["technical_key"] == record.managed_key
    assert record.managed_key not in str(fields[PRIMARY_FIELD_NAME])
    assert set(fields) == {
        PRIMARY_FIELD_NAME,
        "technical_key",
        *(field_name for field_name, value in record.fields.items() if value is not None),
    }


def test_post_migration_title_drift_is_a_primary_only_normal_update() -> None:
    projection = _projection()
    snapshots = list(_snapshots(projection, layout="migrated"))
    first_snapshot = snapshots[0]
    first_record = first_snapshot.records[0]
    snapshots[0] = replace(first_snapshot, records=(
        replace(first_record, primary_value="operator-renamed-title"),
        *first_snapshot.records[1:],
    ))
    plan = build_feishu_v2_primary_display_reconciliation_plan(projection, tuple(snapshots))
    first_table_plan = plan.table_plans[0]
    assert first_table_plan.update_count == 1
    update = first_table_plan.planned_updates[0]
    assert update.updates_record_name is True
    assert update.changed_fields == {}
    assert first_table_plan.changed_field_count == 1
    payload = normal_apply_module._update_payload(
        update,
        primary_field_name=PRIMARY_FIELD_NAME,
        storage_layout="primary_display",
    )
    assert payload["fields"] == {PRIMARY_FIELD_NAME: projection.tables[0].records[0].record_name}


def test_unmanaged_blank_and_nonblank_records_are_untouched_and_output_is_sanitized(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    records = _records(projection, layout="legacy")
    for table_key in TABLE_IDS:
        records[table_key].extend(
            (
                {"record_id": f"blank-{table_key}", "fields": {}},
                {
                    "record_id": f"manual-{table_key}",
                    "fields": {PRIMARY_FIELD_NAME: "operator note"},
                },
            )
        )
    server = _PrimaryMigrationServer(records, technical_key=False)
    _patch_projection(monkeypatch, projection)
    summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    assert summary.unmanaged_blank_count == 5
    assert summary.unmanaged_nonblank_count == 5
    rendered = format_feishu_v2_primary_migration_summary(summary)
    assert summary.plan_fingerprint in rendered
    assert "Synthetic Theme" not in rendered
    assert "rec-" not in rendered
    assert "ctta:v2:" not in rendered
    assert "d3b1_private" not in rendered
    assert "payload" not in rendered.lower()
    assert server.field_create_requests == []
    assert server.record_update_requests == []


def test_renamed_primary_migration_noop_and_normal_sync_apply_are_write_free(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    result = _projection_result(projection)
    server = _PrimaryMigrationServer(
        _records(projection, layout="migrated"),
        technical_key=True,
        primary_name=PRIMARY_FIELD_NAME,
    )
    _patch_projection(monkeypatch, projection)
    migration_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    assert migration_summary.migrated_managed_count == projection.total_record_count
    assert migration_summary.planned_record_update_count == 0
    assert server.field_create_requests == []
    assert server.record_update_requests == []

    server.reset_observations()
    monkeypatch.setattr(
        normal_dry_run_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: result,
    )
    normal_dry_summary = run_feishu_v2_record_dry_run(
        _config(),
        _request(tmp_path),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    assert normal_dry_summary.create_count == 0
    assert normal_dry_summary.update_count == 0
    assert normal_dry_summary.unchanged_count == projection.total_record_count

    server.reset_observations()
    monkeypatch.setattr(
        normal_apply_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: result,
    )
    normal_apply_request = FeishuV2RecordApplyRequest(
        projection_request=_projection_request(tmp_path),
        expected_plan_fingerprint=normal_dry_summary.plan_fingerprint,
        expected_desired_record_count=normal_dry_summary.desired_record_count,
        expected_current_record_count=normal_dry_summary.current_record_count,
        expected_create_count=normal_dry_summary.create_count,
        expected_update_count=normal_dry_summary.update_count,
        expected_unchanged_count=normal_dry_summary.unchanged_count,
    )
    normal_apply_summary = run_feishu_v2_record_apply(
        _config(),
        normal_apply_request,
        current_utc=CURRENT_UTC,
        transport=server.transport(),
        sleep=lambda _delay: None,
        write_delay_seconds=0,
    )
    assert normal_apply_summary.created_count == 0
    assert normal_apply_summary.updated_count == 0
    assert server.field_create_requests == []
    assert server.record_update_requests == []


def test_fully_migrated_noop_apply_performs_zero_migrations(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _PrimaryMigrationServer(
        _records(projection, layout="migrated"),
        technical_key=True,
        primary_name=PRIMARY_FIELD_NAME,
    )
    _patch_projection(monkeypatch, projection)
    dry_summary = run_feishu_v2_primary_migration(
        _config(),
        FeishuV2PrimaryMigrationRequest(
            projection_request=_projection_request(tmp_path),
            dry_run=True,
        ),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    applied = run_feishu_v2_primary_migration(
        _config(),
        _apply_request(tmp_path, dry_summary),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
        sleep=lambda _delay: None,
        record_write_delay_seconds=0,
    )
    assert applied.field_write_operations == 0
    assert applied.record_write_operations == 0
    assert applied.planned_record_update_count == 0
    assert applied.unchanged_count == projection.total_record_count
    assert server.field_create_requests == []
    assert server.record_update_requests == []


def test_malformed_classifier_record_fields_are_rejected_without_private_repr() -> None:
    projection = _projection()
    target = projection.tables[0].records[0]
    with pytest.raises(FeishuManagedRecordIntegrityError):
        classify_feishu_v2_primary_record(
            target.table_key,
            FeishuSyncRecord("bad-record", target.record_name, []),  # type: ignore[arg-type]
            {target.managed_key: target},
        )

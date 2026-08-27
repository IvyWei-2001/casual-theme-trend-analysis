"""Mock-only focused tests for FEISHU-004 Phase D3B2."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any

import httpx
import pytest

import src.cli as cli_module
import src.workflows.feishu_v2_record_apply as apply_module
import src.workflows.feishu_v2_record_dry_run as dry_run_module
from src.config import AppConfig
from src.feishu.business_contract import CANONICAL_BUSINESS_TABLES
from src.feishu.business_projection import (
    FeishuV2BusinessProjection,
    feishu_v2_managed_key_for_identity,
)
from src.feishu.business_reconciliation import (
    FeishuV2ExistingTableSnapshot,
    FeishuV2PrimaryTextSnapshot,
    FeishuV2ReconciliationSafetyError,
    build_feishu_v2_business_reconciliation_plan,
)
from src.feishu.errors import (
    FeishuMalformedResponseError,
    FeishuManagedRecordIntegrityError,
)
from src.feishu.models import FeishuSyncRecord
from src.workflows.feishu_v2_projection import (
    FeishuV2ProjectedTableCounts,
    FeishuV2StoredProjectionRequest,
    FeishuV2StoredProjectionResult,
    FeishuV2StoredSourceCounts,
)
from src.workflows.feishu_v2_record_apply import (
    FeishuV2RecordApplyConvergenceError,
    FeishuV2RecordApplyExpectedStateMismatchError,
    FeishuV2RecordApplyFinalRereadError,
    FeishuV2RecordApplyFingerprintMismatchError,
    FeishuV2RecordApplyPartialError,
    FeishuV2RecordApplyRequest,
    FeishuV2RecordApplyRequestError,
    FeishuV2RecordApplySchemaError,
    compute_feishu_v2_plan_fingerprint,
    format_feishu_v2_record_apply_summary,
    run_feishu_v2_record_apply,
)
from tests.test_workflow_feishu_v2_record_dry_run import (
    APP_ID,
    APP_SECRET,
    APP_TOKEN,
    CURRENT_UTC,
    PRIMARY_NAMES,
    TABLE_IDS,
    TENANT_TOKEN,
    _config,
    _field_items,
    _mixed_records,
    _projection,
    _raw_record,
    _request,
)


class _ApplyFeishuServer:
    """Stateful verified auth, schema, record, and batch-write mock."""

    def __init__(
        self,
        records_by_key: dict[str, list[dict[str, object]]],
        *,
        fields_by_key: dict[str, list[dict[str, object]]] | None = None,
        fail_mutation_number: int | None = None,
        malformed_mutation_number: int | None = None,
        fail_final_reread: bool = False,
        inject_stale_after_write: bool = False,
        inject_duplicate_after_write: bool = False,
        skip_mutation_apply: bool = False,
    ) -> None:
        self.records_by_key = deepcopy(records_by_key)
        self.fields_by_key = fields_by_key or {
            key: _field_items(key) for key in TABLE_IDS
        }
        self.fail_mutation_number = fail_mutation_number
        self.malformed_mutation_number = malformed_mutation_number
        self.fail_final_reread = fail_final_reread
        self.inject_stale_after_write = inject_stale_after_write
        self.inject_duplicate_after_write = inject_duplicate_after_write
        self.skip_mutation_apply = skip_mutation_apply
        self.requests: list[httpx.Request] = []
        self.events: list[str] = []
        self.mutation_requests: list[httpx.Request] = []
        self.mutation_operations: list[tuple[str, str, int]] = []
        self.mutation_count = 0
        self._created_record_count = 0
        self._stale_injected = False
        self._duplicate_injected = False

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def reset_observations(self) -> None:
        self.requests.clear()
        self.events.clear()
        self.mutation_requests.clear()
        self.mutation_operations.clear()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.method == "POST" and request.url.path.endswith(
            "/tenant_access_token/internal"
        ):
            return httpx.Response(
                200,
                json={"code": 0, "tenant_access_token": TENANT_TOKEN},
            )

        table_key = next(
            key
            for key, table_id in TABLE_IDS.items()
            if f"/{table_id}/" in request.url.path
        )
        if request.method == "GET" and request.url.path.endswith("/fields"):
            self.events.append(f"fields:{table_key}")
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": deepcopy(self.fields_by_key[table_key]),
                        "has_more": False,
                    },
                },
            )

        if request.method == "GET" and request.url.path.endswith("/records"):
            self.events.append(f"records:{table_key}")
            if self.fail_final_reread and self.mutation_count:
                return httpx.Response(503, json={"code": 503})
            if self.inject_stale_after_write and self.mutation_count and not self._stale_injected:
                self._stale_injected = True
                self.records_by_key[table_key].append(
                    _raw_record(
                        table_key,
                        "injected-stale-record",
                        managed_key=f"ctta:v2:{table_key}:" + "f" * 64,
                    )
                )
            if (
                self.inject_duplicate_after_write
                and table_key == "theme_decision_overview"
                and self.mutation_count
                and not self._duplicate_injected
            ):
                self._duplicate_injected = True
                managed_record = next(
                    record
                    for record in self.records_by_key[table_key]
                    if PRIMARY_NAMES[table_key] in record["fields"]
                )
                self.records_by_key[table_key].append(
                    {
                        "record_id": "injected-duplicate-record",
                        "fields": deepcopy(managed_record["fields"]),
                    }
                )
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": deepcopy(self.records_by_key[table_key]),
                        "has_more": False,
                    },
                },
            )

        if request.method != "POST":
            return httpx.Response(404, json={"code": 404})

        self.mutation_requests.append(request)
        body = json.loads(request.content.decode("utf-8"))
        raw_records = body.get("records")
        if not isinstance(raw_records, list):
            return httpx.Response(400, json={"code": 400})
        operation = "update" if request.url.path.endswith("/batch_update") else "create"
        self.mutation_count += 1
        self.mutation_operations.append((operation, table_key, len(raw_records)))
        self.events.append(f"mutation:{operation}:{table_key}")
        if self.fail_mutation_number == self.mutation_count:
            return httpx.Response(503, json={"code": 503})
        if self.malformed_mutation_number == self.mutation_count:
            return httpx.Response(200, json={"code": 0, "data": {"records": []}})

        response_records: list[dict[str, str]] = []
        if operation == "update":
            for raw_record in raw_records:
                record_id = raw_record["record_id"]
                if not self.skip_mutation_apply:
                    fields = raw_record["fields"]
                    current = next(
                        record
                        for record in self.records_by_key[table_key]
                        if record["record_id"] == record_id
                    )
                    current_fields = current["fields"]
                    current_fields.update(fields)
                response_records.append({"record_id": record_id})
        else:
            for raw_record in raw_records:
                self._created_record_count += 1
                record_id = f"created-{table_key}-{self._created_record_count}"
                if not self.skip_mutation_apply:
                    self.records_by_key[table_key].append(
                        {"record_id": record_id, "fields": dict(raw_record["fields"])}
                    )
                response_records.append({"record_id": record_id})
        return httpx.Response(
            200,
            json={"code": 0, "data": {"records": response_records}},
        )


def _projection_result(
    projection: FeishuV2BusinessProjection,
) -> FeishuV2StoredProjectionResult:
    return FeishuV2StoredProjectionResult(
        plan_only=False,
        contract_version="FEISHU004_V1",
        managed_key_version="ctta:v2",
        history_month_count=1,
        history_start_month="2026-07",
        history_end_month="2026-07",
        decision_month="2026-07",
        source_counts=FeishuV2StoredSourceCounts(),
        projected_table_counts=FeishuV2ProjectedTableCounts(**projection.record_counts),
        total_projection_records=projection.total_record_count,
        schema_version=9,
        verification_state="passed",
        read_only_state="verified",
        projection=projection,
    )


def _patch_projection(
    monkeypatch: pytest.MonkeyPatch,
    projection: FeishuV2BusinessProjection,
) -> None:
    result = _projection_result(projection)

    def fake_runner(
        _request: FeishuV2StoredProjectionRequest,
        *,
        current_utc: datetime | None = None,
    ) -> FeishuV2StoredProjectionResult:
        return result

    monkeypatch.setattr(
        apply_module,
        "run_feishu_v2_stored_projection_workflow",
        fake_runner,
    )


def _dry_run_expected_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    server: _ApplyFeishuServer,
    projection: FeishuV2BusinessProjection,
    *,
    config: AppConfig,
) -> tuple[FeishuV2RecordApplyRequest, Any]:
    result = _projection_result(projection)

    def fake_runner(
        _request: FeishuV2StoredProjectionRequest,
        *,
        current_utc: datetime | None = None,
    ) -> FeishuV2StoredProjectionResult:
        return result

    monkeypatch.setattr(dry_run_module, "run_feishu_v2_stored_projection_workflow", fake_runner)
    dry_summary = dry_run_module.run_feishu_v2_record_dry_run(
        config,
        _request(tmp_path, config=config),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    server.reset_observations()
    _patch_projection(monkeypatch, projection)
    apply_request = FeishuV2RecordApplyRequest(
        projection_request=_request(tmp_path, config=config).projection_request,
        expected_plan_fingerprint=dry_summary.plan_fingerprint,
        expected_desired_record_count=dry_summary.desired_record_count,
        expected_current_record_count=dry_summary.current_record_count,
        expected_create_count=dry_summary.create_count,
        expected_update_count=dry_summary.update_count,
        expected_unchanged_count=dry_summary.unchanged_count,
    )
    return apply_request, dry_summary


def _run_apply(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    server: _ApplyFeishuServer,
    *,
    config: AppConfig | None = None,
) -> tuple[Any, Any]:
    projection = _projection()
    selected_config = _config() if config is None else config
    request, dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        server,
        projection,
        config=selected_config,
    )
    result = run_feishu_v2_record_apply(
        selected_config,
        request,
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )
    return result, dry_summary


def _empty_records() -> dict[str, list[dict[str, object]]]:
    return {key: [] for key, _name in CANONICAL_BUSINESS_TABLES}


def _matching_records(
    projection: FeishuV2BusinessProjection,
    *,
    include_unmanaged: bool = False,
) -> dict[str, list[dict[str, object]]]:
    records: dict[str, list[dict[str, object]]] = {}
    for table in projection.tables:
        table_records = [
            {
                "record_id": f"managed-{table.table_key}-{index}",
                "fields": {
                    PRIMARY_NAMES[table.table_key]: record.record_name,
                    "technical_key": record.managed_key,
                    **{
                        field_name: value
                        for field_name, value in record.fields.items()
                        if value is not None
                    },
                },
            }
            for index, record in enumerate(table.records)
        ]
        if include_unmanaged:
            table_records.extend(
                (
                    _raw_record(table.table_key, f"blank-{table.table_key}"),
                    _raw_record(
                        table.table_key,
                        f"manual-{table.table_key}",
                        primary_value="manual-preserved-record",
                        fields={"manual-field": "preserved-value"},
                    ),
                )
            )
        records[table.table_key] = table_records
    return records


def test_cli_modes_and_expected_state_fail_before_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[bool] = []
    monkeypatch.setattr(cli_module, "load_config", lambda: calls.append(True))

    assert cli_module.main(["sync-feishu-v2", "--apply"]) == 2
    assert cli_module.main(["sync-feishu-v2", "--dry-run", "--expected-create-count", "1"]) == 2
    with pytest.raises(SystemExit):
        cli_module.build_parser().parse_args(
            ["sync-feishu-v2", "--apply", "--expected-plan-fingerprint", "bad"]
        )
    with pytest.raises(SystemExit):
        cli_module.build_parser().parse_args(
            ["sync-feishu-v2", "--dry-run", "--apply"]
        )
    assert calls == []


def test_fingerprint_is_response_order_independent_and_public_output_is_sanitized(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    first_server = _ApplyFeishuServer(_mixed_records(projection))
    first_request, first_dry = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        first_server,
        projection,
        config=_config(),
    )
    second_server = _ApplyFeishuServer(
        {
            key: list(reversed(records))
            for key, records in first_server.records_by_key.items()
        }
    )
    _dry_request, second_dry = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        second_server,
        projection,
        config=_config(),
    )
    assert first_request.expected_plan_fingerprint == second_dry.plan_fingerprint
    assert first_dry.plan_fingerprint == second_dry.plan_fingerprint
    rendered = format_feishu_v2_record_apply_summary
    assert callable(rendered)
    for private_value in (APP_ID, APP_SECRET, APP_TOKEN, TENANT_TOKEN, *TABLE_IDS.values()):
        assert private_value not in repr(first_request)


def test_fingerprint_changes_for_update_target_and_changed_field_value() -> None:
    projection = _projection()
    target_table = projection.tables[0]
    target_record = target_table.records[0]
    target_field = "market_scope_statement"
    changed_fields = dict(target_record.fields)
    changed_fields[target_field] = "old-observed-value"
    snapshots = [
        FeishuV2ExistingTableSnapshot(
            table_key=table.table_key,
            primary_text_snapshot=FeishuV2PrimaryTextSnapshot(
                table_key=table.table_key,
                primary_field_name=PRIMARY_NAMES[table.table_key],
            ),
            records=(
                FeishuSyncRecord(
                    "target-record",
                    target_record.managed_key,
                    changed_fields,
                ),
            )
            if table.table_key == target_table.table_key
            else (),
        )
        for table in projection.tables
    ]
    plan = build_feishu_v2_business_reconciliation_plan(projection, snapshots)
    fingerprint = compute_feishu_v2_plan_fingerprint(plan)
    update = plan.table_plans[0].planned_updates[0]
    target_changed_plan = replace(
        plan,
        table_plans=(
            replace(
                plan.table_plans[0],
                planned_updates=(replace(update, record_id="different-target"),),
            ),
            *plan.table_plans[1:],
        ),
    )
    assert compute_feishu_v2_plan_fingerprint(target_changed_plan) != fingerprint

    changed_record = replace(
        update.desired_record,
        fields=MappingProxyType({**update.desired_record.fields, target_field: "new-value"}),
    )
    changed_plan = replace(
        plan,
        table_plans=(
            replace(
                plan.table_plans[0],
                planned_updates=(
                    replace(
                        update,
                        desired_record=changed_record,
                        changed_fields=MappingProxyType({target_field: "new-value"}),
                    ),
                ),
            ),
            *plan.table_plans[1:],
        ),
    )
    assert compute_feishu_v2_plan_fingerprint(changed_plan) != fingerprint

    changed_name_record = replace(
        update.desired_record,
        fields=MappingProxyType(
            {
                **update.desired_record.fields,
                "category_fit_summary": "different-summary",
            }
        ),
    )
    changed_name_plan = replace(
        plan,
        table_plans=(
            replace(
                plan.table_plans[0],
                planned_updates=(
                    replace(
                        update,
                        desired_record=changed_name_record,
                        changed_fields=MappingProxyType(
                            {"category_fit_summary": "different-summary"}
                        ),
                    ),
                ),
            ),
            *plan.table_plans[1:],
        ),
    )
    assert compute_feishu_v2_plan_fingerprint(changed_name_plan) != fingerprint


def test_fingerprint_changes_for_create_identity() -> None:
    projection = _projection()
    target_table = projection.tables[0]
    target_record = target_table.records[0]
    identity_fields = (
        "scope_name",
        "cadence",
        "period_start",
        "period_end",
        "game_theme",
    )
    changed_identity = (
        "synthetic_scope_changed",
        *target_record.source_identity[1:],
    )
    changed_fields = dict(target_record.fields)
    changed_fields["scope_name"] = "synthetic_scope_changed"
    changed_record = replace(
        target_record,
        source_identity=changed_identity,
        managed_key=feishu_v2_managed_key_for_identity(
            target_record.table_key,
            target_record.record_type,
            identity_fields,
            changed_identity,
        ),
        fields=MappingProxyType(changed_fields),
    )
    changed_projection = replace(
        projection,
        tables=(
            replace(target_table, records=(changed_record,)),
            *projection.tables[1:],
        ),
    )
    snapshots = tuple(
        FeishuV2ExistingTableSnapshot(
            table_key=table.table_key,
            primary_text_snapshot=FeishuV2PrimaryTextSnapshot(
                table_key=table.table_key,
                primary_field_name=PRIMARY_NAMES[table.table_key],
            ),
            records=(),
        )
        for table in projection.tables
    )
    original_plan = build_feishu_v2_business_reconciliation_plan(
        projection,
        snapshots,
    )
    changed_plan = build_feishu_v2_business_reconciliation_plan(
        changed_projection,
        snapshots,
    )
    assert compute_feishu_v2_plan_fingerprint(changed_plan) != compute_feishu_v2_plan_fingerprint(
        original_plan
    )


def test_all_schema_and_record_reads_finish_before_first_mutation_and_batches_are_configured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _ApplyFeishuServer(_mixed_records(projection))
    config = _config(feishu_v2_write_batch_size=2)
    result, dry_summary = _run_apply(monkeypatch, tmp_path, server, config=config)

    first_mutation = next(
        index for index, event in enumerate(server.events) if event.startswith("mutation")
    )
    before_mutation = server.events[:first_mutation]
    assert before_mutation[:5] == [f"fields:{key}" for key, _name in CANONICAL_BUSINESS_TABLES]
    assert all(event.startswith("records:") for event in before_mutation[5:])
    assert len([event for event in before_mutation if event.startswith("records:")]) == 5
    assert all(size <= 2 for _operation, _table_key, size in server.mutation_operations)
    operation_kinds = [operation for operation, _table_key, _size in server.mutation_operations]
    assert operation_kinds == sorted(operation_kinds, key=lambda kind: 0 if kind == "update" else 1)
    table_order = {key: index for index, (key, _name) in enumerate(CANONICAL_BUSINESS_TABLES)}
    update_table_order = [
        table_order[table_key]
        for operation, table_key, _size in server.mutation_operations
        if operation == "update"
    ]
    create_table_order = [
        table_order[table_key]
        for operation, table_key, _size in server.mutation_operations
        if operation == "create"
    ]
    assert update_table_order == sorted(update_table_order)
    assert create_table_order == sorted(create_table_order)
    assert result.created_count == dry_summary.create_count
    assert result.updated_count == dry_summary.update_count
    assert result.delete_operations == 0
    assert all("delete" not in request.url.path for request in server.mutation_requests)


@pytest.mark.parametrize(
    ("delay", "expected_delay"),
    (
        (None, 0.5),
        (1.25, 1.25),
        (0, 0.0),
    ),
)
def test_record_write_pacing_is_between_successful_mutation_requests(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    delay: float | int | None,
    expected_delay: float,
) -> None:
    projection = _projection()
    server = _ApplyFeishuServer(_empty_records())
    config = _config(feishu_v2_write_batch_size=2)
    request, _dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        server,
        projection,
        config=config,
    )
    sleeps: list[float] = []
    apply_kwargs: dict[str, object] = {"sleep": sleeps.append}
    if delay is not None:
        apply_kwargs["write_delay_seconds"] = delay

    result = run_feishu_v2_record_apply(
        config,
        request,
        current_utc=CURRENT_UTC,
        transport=server.transport(),
        **apply_kwargs,
    )

    mutation_request_count = len(server.mutation_operations)
    assert mutation_request_count > 1
    assert result.record_write_operations == mutation_request_count
    assert sleeps == [expected_delay] * (mutation_request_count - 1)


def test_count_and_fingerprint_mismatches_fail_before_first_mutation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    for mismatch in ("count", "fingerprint"):
        server = _ApplyFeishuServer(_empty_records())
        sleeps: list[float] = []
        request, _dry_summary = _dry_run_expected_state(
            monkeypatch,
            tmp_path,
            server,
            projection,
            config=_config(),
        )
        if mismatch == "count":
            request = replace(
                request,
                expected_create_count=request.expected_create_count + 1,
            )
            expected_error = FeishuV2RecordApplyExpectedStateMismatchError
        else:
            request = replace(request, expected_plan_fingerprint="a" * 64)
            expected_error = FeishuV2RecordApplyFingerprintMismatchError
        with pytest.raises(expected_error):
            run_feishu_v2_record_apply(
                _config(),
                request,
                current_utc=CURRENT_UTC,
                transport=server.transport(),
                sleep=sleeps.append,
            )
        assert server.mutation_requests == []
        assert sleeps == []


def test_unmanaged_blank_and_nonblank_records_are_preserved(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _ApplyFeishuServer(_mixed_records(projection))
    before = deepcopy(server.records_by_key)
    result, _dry_summary = _run_apply(monkeypatch, tmp_path, server)
    assert result.unmanaged_blank_count == 5
    assert result.unmanaged_nonblank_count == 5
    for table_key in TABLE_IDS:
        preserved_ids = {f"blank-{table_key}", f"manual-{table_key}"}
        after_rows = {
            row["record_id"]: row
            for row in server.records_by_key[table_key]
            if row["record_id"] in preserved_ids
        }
        before_rows = {
            row["record_id"]: row
            for row in before[table_key]
            if row["record_id"] in preserved_ids
        }
        assert after_rows == before_rows


def test_explicit_none_survives_update_payload_construction(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    records = _empty_records()
    table = next(
        table for table in projection.tables if table.table_key == "theme_monthly_history"
    )
    desired = table.records[0]
    field_name = next(
        name for name, value in desired.fields.items() if value is None
    )
    existing_fields = dict(desired.fields)
    existing_fields[field_name] = 999
    records[table.table_key] = [
        _raw_record(
            table.table_key,
            "none-clear-record",
            managed_key=desired.managed_key,
            fields=existing_fields,
        )
    ]
    server = _ApplyFeishuServer(records)
    _result, _dry_summary = _run_apply(monkeypatch, tmp_path, server)
    update_payloads = [
        json.loads(request.content.decode("utf-8"))
        for request in server.mutation_requests
        if request.url.path.endswith("/batch_update")
    ]
    assert any(
        record["fields"].get(field_name, "missing") is None
        for payload in update_payloads
        for record in payload["records"]
    )


def test_duplicate_or_stale_plan_is_zero_write_and_schema_block_is_before_records(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    first = projection.tables[0].records[0]
    duplicate_records = _empty_records()
    duplicate_records["theme_decision_overview"] = [
        _raw_record("theme_decision_overview", "duplicate-a", managed_key=first.managed_key),
        _raw_record("theme_decision_overview", "duplicate-b", managed_key=first.managed_key),
    ]
    duplicate_server = _ApplyFeishuServer(duplicate_records)
    request, _dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        duplicate_server,
        projection,
        config=_config(),
    )
    with pytest.raises(FeishuV2ReconciliationSafetyError):
        run_feishu_v2_record_apply(
            _config(),
            request,
            current_utc=CURRENT_UTC,
            transport=duplicate_server.transport(),
            sleep=(duplicate_sleeps := []).append,
        )
    assert duplicate_server.mutation_requests == []
    assert duplicate_sleeps == []

    stale_records = _empty_records()
    stale_records["theme_decision_overview"] = [
        _raw_record(
            "theme_decision_overview",
            "stale-record",
            managed_key="ctta:v2:theme_decision_overview:" + "e" * 64,
        )
    ]
    stale_server = _ApplyFeishuServer(stale_records)
    stale_request, _dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        stale_server,
        projection,
        config=_config(),
    )
    with pytest.raises(FeishuV2ReconciliationSafetyError):
        run_feishu_v2_record_apply(
            _config(),
            stale_request,
            current_utc=CURRENT_UTC,
            transport=stale_server.transport(),
            sleep=(stale_sleeps := []).append,
        )
    assert stale_server.mutation_requests == []
    assert stale_sleeps == []

    fields = {key: _field_items(key) for key in TABLE_IDS}
    fields["theme_subgenre_fit"] = fields["theme_subgenre_fit"][:-1]
    schema_server = _ApplyFeishuServer(
        _empty_records(),
        fields_by_key=fields,
    )
    valid_request = FeishuV2RecordApplyRequest(
        projection_request=_request(tmp_path).projection_request,
        expected_plan_fingerprint="a" * 64,
        expected_desired_record_count=0,
        expected_current_record_count=0,
        expected_create_count=0,
        expected_update_count=0,
        expected_unchanged_count=0,
    )
    _patch_projection(monkeypatch, projection)
    with pytest.raises(FeishuV2RecordApplySchemaError):
        run_feishu_v2_record_apply(
            _config(),
            valid_request,
            current_utc=CURRENT_UTC,
            transport=schema_server.transport(),
            sleep=(schema_sleeps := []).append,
        )
    assert schema_server.mutation_requests == []
    assert not any(event.startswith("records:") for event in schema_server.events)
    assert schema_sleeps == []


def test_invalid_key_fails_before_write_and_malformed_first_response_is_not_partial(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    records = _empty_records()
    records["theme_decision_overview"] = [
        _raw_record(
            "theme_decision_overview",
            "invalid-record",
            managed_key="ctta:v2:theme_decision_overview:invalid",
        )
    ]
    server = _ApplyFeishuServer(records)
    _patch_projection(monkeypatch, projection)
    request = FeishuV2RecordApplyRequest(
        projection_request=_request(tmp_path).projection_request,
        expected_plan_fingerprint="a" * 64,
        expected_desired_record_count=0,
        expected_current_record_count=0,
        expected_create_count=0,
        expected_update_count=0,
        expected_unchanged_count=0,
    )
    with pytest.raises(FeishuManagedRecordIntegrityError):
        run_feishu_v2_record_apply(
            _config(), request, current_utc=CURRENT_UTC, transport=server.transport()
        )
    assert server.mutation_requests == []

    malformed_server = _ApplyFeishuServer(
        _empty_records(),
        malformed_mutation_number=1,
    )
    _request_value, _dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        malformed_server,
        projection,
        config=_config(),
    )
    with pytest.raises(FeishuMalformedResponseError):
        run_feishu_v2_record_apply(
            _config(),
            _request_value,
            current_utc=CURRENT_UTC,
            transport=malformed_server.transport(),
            sleep=(first_failure_sleeps := []).append,
        )
    assert malformed_server.mutation_count == 1
    assert first_failure_sleeps == []


def test_partial_failure_reports_sanitized_aggregate_state_without_reread(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _ApplyFeishuServer(
        _mixed_records(projection),
        fail_mutation_number=2,
    )
    request, dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        server,
        projection,
        config=_config(feishu_v2_write_batch_size=2),
    )
    sleeps: list[float] = []
    with pytest.raises(FeishuV2RecordApplyPartialError) as caught:
        run_feishu_v2_record_apply(
            _config(feishu_v2_write_batch_size=2),
            request,
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=sleeps.append,
        )
    error = caught.value
    first_successful_record_count = server.mutation_operations[0][2]
    assert error.successful_write_request_count == 1
    assert error.successful_record_count == first_successful_record_count
    assert error.completed_table_count >= 0
    assert error.final_reread_started is False
    assert "created-" not in str(error)
    assert dry_summary.create_count > 0
    assert sleeps == [0.5]


@pytest.mark.parametrize(
    ("sleep_error_type", "sleep_error_text"),
    (
        (RuntimeError, "synthetic inter-batch sleep failure"),
        (KeyboardInterrupt, "synthetic keyboard interrupt during sleep"),
    ),
)
def test_inter_batch_sleep_failure_reports_partial_write_and_stops(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    sleep_error_type: type[BaseException],
    sleep_error_text: str,
) -> None:
    projection = _projection()
    config = _config(feishu_v2_write_batch_size=2)
    server = _ApplyFeishuServer(_empty_records())
    request, dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        server,
        projection,
        config=config,
    )
    assert dry_summary.create_count > 2
    sleeps: list[float] = []

    def fail_sleep(delay: float) -> None:
        sleeps.append(delay)
        raise sleep_error_type(sleep_error_text)

    with pytest.raises(FeishuV2RecordApplyPartialError) as caught:
        run_feishu_v2_record_apply(
            config,
            request,
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            sleep=fail_sleep,
        )

    error = caught.value
    assert len(server.mutation_requests) == 1
    assert server.mutation_count == 1
    assert len(server.mutation_operations) == 1
    first_successful_record_count = server.mutation_operations[0][2]
    assert error.successful_write_request_count == 1
    assert error.successful_record_count == first_successful_record_count
    assert error.current_table_key == "theme_monthly_history"
    assert error.operation_stage == "record_create"
    assert error.final_reread_started is False
    assert sleeps == [0.5]

    first_mutation_index = next(
        index for index, event in enumerate(server.events) if event.startswith("mutation")
    )
    assert server.events[first_mutation_index + 1 :] == []
    assert sum(event.startswith("records:") for event in server.events) == len(
        CANONICAL_BUSINESS_TABLES
    )

    rendered = str(error)
    assert sleep_error_text not in rendered
    assert "ctta:v2:" not in rendered
    assert "created-" not in rendered
    for private_value in (APP_ID, APP_SECRET, APP_TOKEN, TENANT_TOKEN, *TABLE_IDS.values()):
        assert private_value not in rendered


def test_final_reread_and_convergence_are_distinct_and_noop_apply_is_write_free(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    reread_server = _ApplyFeishuServer(
        _empty_records(),
        fail_final_reread=True,
    )
    request, _dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        reread_server,
        projection,
        config=_config(),
    )
    with pytest.raises(FeishuV2RecordApplyFinalRereadError):
        run_feishu_v2_record_apply(
            _config(), request, current_utc=CURRENT_UTC, transport=reread_server.transport()
        )
    assert any(event.startswith("records:") for event in reread_server.events)
    assert reread_server.mutation_count > 0

    residue_server = _ApplyFeishuServer(
        _empty_records(),
        inject_stale_after_write=True,
    )
    residue_request, _dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        residue_server,
        projection,
        config=_config(),
    )
    with pytest.raises(FeishuV2RecordApplyConvergenceError):
        run_feishu_v2_record_apply(
            _config(),
            residue_request,
            current_utc=CURRENT_UTC,
            transport=residue_server.transport(),
        )

    duplicate_server = _ApplyFeishuServer(
        _empty_records(),
        inject_duplicate_after_write=True,
    )
    duplicate_request, _dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        duplicate_server,
        projection,
        config=_config(),
    )
    with pytest.raises(FeishuV2RecordApplyConvergenceError):
        run_feishu_v2_record_apply(
            _config(),
            duplicate_request,
            current_utc=CURRENT_UTC,
            transport=duplicate_server.transport(),
        )

    residue_write_server = _ApplyFeishuServer(
        _empty_records(),
        skip_mutation_apply=True,
    )
    residue_write_request, _dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        residue_write_server,
        projection,
        config=_config(),
    )
    with pytest.raises(FeishuV2RecordApplyConvergenceError):
        run_feishu_v2_record_apply(
            _config(),
            residue_write_request,
            current_utc=CURRENT_UTC,
            transport=residue_write_server.transport(),
        )

    noop_server = _ApplyFeishuServer(_matching_records(projection, include_unmanaged=True))
    noop_request, dry_summary = _dry_run_expected_state(
        monkeypatch,
        tmp_path,
        noop_server,
        projection,
        config=_config(),
    )
    noop_sleeps: list[float] = []
    result = run_feishu_v2_record_apply(
        _config(),
        noop_request,
        current_utc=CURRENT_UTC,
        transport=noop_server.transport(),
        sleep=noop_sleeps.append,
    )
    assert dry_summary.create_count == 0
    assert dry_summary.update_count == 0
    assert dry_summary.unchanged_count == dry_summary.desired_record_count
    assert result.record_write_operations == 0
    assert noop_server.mutation_requests == []
    assert noop_sleeps == []


@pytest.mark.parametrize(
    "pacing_kwargs",
    (
        {"write_delay_seconds": True},
        {"write_delay_seconds": "0.5"},
        {"write_delay_seconds": float("nan")},
        {"write_delay_seconds": float("inf")},
        {"write_delay_seconds": -0.1},
        {"sleep": None},
    ),
)
def test_invalid_record_write_pacing_fails_before_projection_authentication_or_network(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    pacing_kwargs: dict[str, object],
) -> None:
    config = _config()
    server = _ApplyFeishuServer(_empty_records())
    request = FeishuV2RecordApplyRequest(
        projection_request=_request(tmp_path, config=config).projection_request,
        expected_plan_fingerprint="a" * 64,
        expected_desired_record_count=0,
        expected_current_record_count=0,
        expected_create_count=0,
        expected_update_count=0,
        expected_unchanged_count=0,
    )

    def fail_projection(*_args: object, **_kwargs: object) -> object:
        pytest.fail("invalid pacing reached D1 projection")

    monkeypatch.setattr(
        apply_module,
        "run_feishu_v2_stored_projection_workflow",
        fail_projection,
    )
    with pytest.raises(FeishuV2RecordApplyRequestError):
        run_feishu_v2_record_apply(
            config,
            request,
            current_utc=CURRENT_UTC,
            transport=server.transport(),
            **pacing_kwargs,
        )
    assert server.requests == []


def test_apply_output_and_repr_contain_no_credentials_or_identifiers(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    server = _ApplyFeishuServer(_empty_records())
    result, _dry_summary = _run_apply(monkeypatch, tmp_path, server)
    rendered = f"{format_feishu_v2_record_apply_summary(result)}\n{result!r}"
    assert f"plan_fingerprint={result.plan_fingerprint}" in rendered
    assert len(result.plan_fingerprint) == 64
    for private_value in (APP_ID, APP_SECRET, APP_TOKEN, TENANT_TOKEN, *TABLE_IDS.values()):
        assert private_value not in rendered
    assert "ctta:v2:" not in rendered
    assert "created-" not in rendered

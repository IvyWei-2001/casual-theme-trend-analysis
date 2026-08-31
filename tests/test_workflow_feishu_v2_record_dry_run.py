"""Mock-only focused tests for FEISHU-004 Phase D3B1."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

import src.cli as cli_module
import src.workflows.feishu_v2_record_dry_run as workflow_module
from src.config import AppConfig
from src.feishu.business_projection import (
    FeishuV2BusinessProjection,
    FeishuV2TableProjection,
    build_feishu_v2_business_projection,
)
from src.feishu.business_schema import build_feishu_v2_schema_plan
from src.feishu.errors import (
    FeishuConfigurationError,
    FeishuManagedRecordIntegrityError,
    FeishuRecordIntegrityError,
)
from src.feishu.models import FeishuSyncRecord
from src.workflows.errors import WorkflowError
from src.workflows.feishu_v2_projection import (
    FeishuV2ProjectedTableCounts,
    FeishuV2StoredProjectionRequest,
    FeishuV2StoredProjectionResult,
    FeishuV2StoredSourceCounts,
)
from src.workflows.feishu_v2_record_dry_run import (
    FeishuV2RecordDryRunError,
    FeishuV2RecordDryRunRequest,
    FeishuV2RecordDryRunSchemaError,
    format_feishu_v2_record_dry_run_summary,
    run_feishu_v2_record_dry_run,
    validate_feishu_v2_record_dry_run_summary,
)
from tests.test_feishu_v2_projection import _sources

APP_ID = "d3b1_private_app_id"
APP_SECRET = "d3b1_private_app_secret"
APP_TOKEN = "d3b1_private_bitable_app_token"
TENANT_TOKEN = "d3b1_private_tenant_token"
BASE_URL = "https://d3b1.example.test"
TABLE_IDS = {
    "theme_decision_overview": "tbl_d3b1_decision_private",
    "theme_monthly_history": "tbl_d3b1_history_private",
    "theme_subgenre_fit": "tbl_d3b1_subgenre_private",
    "representative_game_evidence": "tbl_d3b1_representative_private",
    "metric_definitions_data_quality": "tbl_d3b1_quality_private",
}
PRIMARY_NAMES = {key: f"primary_{key}" for key in TABLE_IDS}
CURRENT_UTC = datetime(2026, 8, 21, 12, 0, tzinfo=UTC)


def _config(**overrides: object) -> AppConfig:
    values: dict[str, object] = {
        "feishu_api_base_url": BASE_URL,
        "feishu_app_id": APP_ID,
        "feishu_app_secret": APP_SECRET,
        "feishu_bitable_app_token": APP_TOKEN,
        "feishu_timeout_seconds": 5,
        "database_path": Path("data/synthetic.duckdb"),
        "sensor_tower_scope_name": "synthetic_scope",
        "feishu_v2_decision_table_id": TABLE_IDS["theme_decision_overview"],
        "feishu_v2_monthly_history_table_id": TABLE_IDS["theme_monthly_history"],
        "feishu_v2_subgenre_fit_table_id": TABLE_IDS["theme_subgenre_fit"],
        "feishu_v2_representative_game_table_id": TABLE_IDS[
            "representative_game_evidence"
        ],
        "feishu_v2_metric_data_quality_table_id": TABLE_IDS[
            "metric_definitions_data_quality"
        ],
    }
    values.update(overrides)
    return AppConfig.model_validate(values)


def _field_items(table_key: str) -> list[dict[str, object]]:
    table_plan = next(
        table for table in build_feishu_v2_schema_plan().tables if table.key == table_key
    )
    items: list[dict[str, object]] = [
        {
            "field_id": f"fld_{table_key}_primary",
            "field_name": PRIMARY_NAMES[table_key],
            "type": 1,
            "is_primary": True,
        }
    ]
    for index, field in enumerate(table_plan.non_primary_fields, start=1):
        item: dict[str, object] = {
            "field_id": f"fld_{table_key}_{index}",
            "field_name": field.name,
            "type": field.verified_api_type,
            "is_primary": False,
        }
        if field.property is not None:
            item["property"] = dict(field.property)
        items.append(item)
    items.append(
        {
            "field_id": f"fld_{table_key}_technical_key",
            "field_name": "technical_key",
            "type": 1,
            "is_primary": False,
        }
    )
    return items


class _MockFeishuServer:
    """Verified auth plus field/record GET double with no mutation endpoints."""

    def __init__(
        self,
        records_by_key: dict[str, list[dict[str, object]]],
        *,
        fields_by_key: dict[str, list[dict[str, object]]] | None = None,
        paginate_records: bool = True,
        repeat_record_page_token: bool = False,
    ) -> None:
        self.records_by_key = records_by_key
        self.fields_by_key = fields_by_key or {
            key: _field_items(key) for key in TABLE_IDS
        }
        self.paginate_records = paginate_records
        self.repeat_record_page_token = repeat_record_page_token
        self.requests: list[httpx.Request] = []
        self.mutation_requests: list[httpx.Request] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.method == "POST" and request.url.path.endswith(
            "/tenant_access_token/internal"
        ):
            return httpx.Response(
                200,
                json={"code": 0, "tenant_access_token": TENANT_TOKEN},
            )
        if request.method != "GET":
            self.mutation_requests.append(request)
            return httpx.Response(405, json={"code": 405})

        table_key = next(
            key
            for key, table_id in TABLE_IDS.items()
            if f"/{table_id}/" in request.url.path
        )
        if request.url.path.endswith("/fields"):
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
        if not request.url.path.endswith("/records"):
            return httpx.Response(404, json={"code": 404})

        items = deepcopy(self.records_by_key[table_key])
        page_token = request.url.params.get("page_token")
        next_token = f"next-{table_key}"
        if self.paginate_records and page_token is None:
            split_at = max(1, len(items) // 2)
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": items[:split_at],
                        "has_more": True,
                        "page_token": next_token,
                    },
                },
            )
        if self.repeat_record_page_token and page_token == next_token:
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": [],
                        "has_more": True,
                        "page_token": next_token,
                    },
                },
            )
        if self.paginate_records and page_token == next_token:
            split_at = max(1, len(items) // 2)
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"items": items[split_at:], "has_more": False},
                },
            )
        return httpx.Response(
            200,
            json={"code": 0, "data": {"items": items, "has_more": False}},
        )


def _projection() -> FeishuV2BusinessProjection:
    return build_feishu_v2_business_projection(_sources())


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


def _request(
    tmp_path: Path,
    *,
    config: AppConfig | None = None,
    scope_name: str | None = None,
    database_path: Path | None = None,
) -> FeishuV2RecordDryRunRequest:
    configured = _config() if config is None else config
    projection_request = FeishuV2StoredProjectionRequest(
        scope_name=(
            configured.sensor_tower_scope_name if scope_name is None else scope_name
        ),
        history_start_month="2026-07",
        history_end_month="2026-07",
        decision_month="2026-07",
        database_path=(
            configured.database_path if database_path is None else database_path
        ),
        plan_only=False,
    )
    return FeishuV2RecordDryRunRequest(projection_request=projection_request)


def _patch_projection(
    monkeypatch: pytest.MonkeyPatch,
    projection: FeishuV2BusinessProjection,
) -> list[FeishuV2StoredProjectionRequest]:
    calls: list[FeishuV2StoredProjectionRequest] = []
    result = _projection_result(projection)

    def fake_runner(
        request: FeishuV2StoredProjectionRequest,
        *,
        current_utc: datetime | None = None,
    ) -> FeishuV2StoredProjectionResult:
        calls.append(request)
        return result

    monkeypatch.setattr(
        workflow_module,
        "run_feishu_v2_stored_projection_workflow",
        fake_runner,
    )
    return calls


def _raw_record(
    table_key: str,
    record_id: str,
    *,
    managed_key: str | None = None,
    primary_value: str | None = None,
    record_name: str | None = None,
    fields: dict[str, object] | None = None,
) -> dict[str, object]:
    raw_fields = {} if fields is None else dict(fields)
    if primary_value is not None:
        raw_fields[PRIMARY_NAMES[table_key]] = primary_value
    if record_name is not None:
        raw_fields[PRIMARY_NAMES[table_key]] = record_name
    if managed_key is not None:
        raw_fields["technical_key"] = managed_key
    return {"record_id": record_id, "fields": raw_fields}


def _mixed_records(
    projection: FeishuV2BusinessProjection,
) -> dict[str, list[dict[str, object]]]:
    records: dict[str, list[dict[str, object]]] = {}
    for table in projection.tables:
        table_records = [
            _raw_record(table.table_key, f"blank-{table.table_key}"),
            _raw_record(
                table.table_key,
                f"manual-{table.table_key}",
                primary_value="manual-preserved-record",
            ),
        ]
        if table.records:
            desired = table.records[0]
            fields = dict(desired.fields)
            if table.table_key == "theme_decision_overview":
                field_name = next(
                    name for name, value in fields.items() if isinstance(value, str)
                )
                fields[field_name] = "old-observed-value"
            table_records.append(
                _raw_record(
                    table.table_key,
                    f"managed-{table.table_key}",
                    managed_key=desired.managed_key,
                    record_name=desired.record_name,
                    fields=fields,
                )
            )
        records[table.table_key] = table_records
    return records


def _record_requests(server: _MockFeishuServer) -> list[httpx.Request]:
    return [
        request for request in server.requests if request.url.path.endswith("/records")
    ]


def _field_requests(server: _MockFeishuServer) -> list[httpx.Request]:
    return [
        request for request in server.requests if request.url.path.endswith("/fields")
    ]


def _run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    server: _MockFeishuServer,
    *,
    config: AppConfig | None = None,
) -> Any:
    projection = _projection()
    _patch_projection(monkeypatch, projection)
    selected_config = _config() if config is None else config
    return run_feishu_v2_record_dry_run(
        selected_config,
        _request(tmp_path, config=selected_config),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )


def test_cli_help_exposes_mutually_exclusive_dry_run_and_apply_modes() -> None:
    help_text = cli_module.build_parser().format_help()
    normalized_help = " ".join(help_text.split()).replace("read- only", "read-only")
    assert "sync-feishu-v2" in normalized_help
    assert "read-only" in normalized_help
    assert "business-record Apply workflow" in normalized_help

    with pytest.raises(SystemExit):
        cli_module.build_parser().parse_args(["sync-feishu-v2"])
    parsed_apply = cli_module.build_parser().parse_args(
        [
            "sync-feishu-v2",
            "--apply",
            "--expected-plan-fingerprint",
            "a" * 64,
            "--expected-desired-record-count",
            "0",
            "--expected-current-record-count",
            "0",
            "--expected-create-count",
            "0",
            "--expected-update-count",
            "0",
            "--expected-unchanged-count",
            "0",
        ]
    )
    assert parsed_apply.apply is True


def test_cli_successful_dry_run_returns_zero_without_an_apply_option(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli_module, "load_config", lambda: _config())
    monkeypatch.setattr(cli_module, "configure_logging", lambda _level: None)
    monkeypatch.setattr(
        cli_module,
        "run_feishu_v2_record_dry_run",
        lambda *_args, **_kwargs: SimpleNamespace(safety_gate_result="passed"),
    )
    monkeypatch.setattr(
        cli_module,
        "format_feishu_v2_record_dry_run_summary",
        lambda _summary: "mode=dry_run",
    )

    assert cli_module.main(["sync-feishu-v2", "--dry-run"]) == 0


@pytest.mark.parametrize(
    ("error", "expected_exit_code"),
    (
        (FeishuV2RecordDryRunSchemaError(checked_table_count=5, blocked_table_count=1), 4),
        (FeishuManagedRecordIntegrityError("managed record is unsafe"), 4),
        (FeishuV2RecordDryRunError("record dry-run failed"), 3),
    ),
)
def test_cli_maps_dry_run_errors_to_categorized_exit_codes(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected_exit_code: int,
) -> None:
    monkeypatch.setattr(cli_module, "load_config", lambda: _config())
    monkeypatch.setattr(cli_module, "configure_logging", lambda _level: None)

    def raise_error(*_args: object, **_kwargs: object) -> object:
        raise error

    monkeypatch.setattr(cli_module, "run_feishu_v2_record_dry_run", raise_error)

    assert cli_module.main(["sync-feishu-v2", "--dry-run"]) == expected_exit_code


def test_dry_run_uses_one_auth_post_and_field_record_get_requests(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _MockFeishuServer(_mixed_records(projection), paginate_records=True)
    calls = _patch_projection(monkeypatch, projection)

    summary = run_feishu_v2_record_dry_run(
        _config(),
        _request(tmp_path),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )

    assert len(calls) == 1
    assert sum(
        request.method == "POST"
        and request.url.path.endswith("/tenant_access_token/internal")
        for request in server.requests
    ) == 1
    assert server.mutation_requests == []
    assert len(_field_requests(server)) == 5
    assert len(_record_requests(server)) >= 10
    assert all(request.method == "GET" for request in _field_requests(server))
    assert all(request.method == "GET" for request in _record_requests(server))
    assert all("view_id" not in request.url.params for request in _record_requests(server))
    assert summary.authenticated is True
    assert summary.network_accessed is True
    assert summary.field_write_operations == 0
    assert summary.record_write_operations == 0
    assert summary.delete_operations == 0


def test_all_five_schema_preflights_finish_before_any_record_read(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _MockFeishuServer(_mixed_records(projection), paginate_records=False)
    _patch_projection(monkeypatch, projection)

    run_feishu_v2_record_dry_run(
        _config(),
        _request(tmp_path),
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )

    first_record_index = next(
        index
        for index, request in enumerate(server.requests)
        if request.url.path.endswith("/records")
    )
    assert all(
        request.url.path.endswith("/fields")
        for request in server.requests[1:first_record_index]
    )
    assert len(_field_requests(server)) == 5


def test_missing_schema_checks_all_tables_and_stops_before_record_reconciliation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    fields = {key: _field_items(key) for key in TABLE_IDS}
    fields["theme_subgenre_fit"] = fields["theme_subgenre_fit"][:-1]
    server = _MockFeishuServer(
        _mixed_records(projection),
        fields_by_key=fields,
        paginate_records=False,
    )
    _patch_projection(monkeypatch, projection)

    with pytest.raises(FeishuV2RecordDryRunSchemaError) as error:
        run_feishu_v2_record_dry_run(
            _config(),
            _request(tmp_path),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )

    assert error.value.checked_table_count == 5
    assert len(_field_requests(server)) == 5
    assert _record_requests(server) == []
    assert server.mutation_requests == []
    assert TABLE_IDS["theme_subgenre_fit"] not in str(error.value)


def test_duplicate_configured_table_ids_fail_before_projection_or_network(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    server = _MockFeishuServer({key: [] for key in TABLE_IDS}, paginate_records=False)
    duplicate_config = _config(
        feishu_v2_monthly_history_table_id=TABLE_IDS["theme_decision_overview"]
    )
    monkeypatch.setattr(
        workflow_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: pytest.fail("D1 must not run after config failure"),
    )

    with pytest.raises(FeishuConfigurationError):
        run_feishu_v2_record_dry_run(
            duplicate_config,
            _request(tmp_path, config=duplicate_config),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )
    assert server.requests == []


def test_projection_scope_mismatch_fails_before_d1_and_network(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    config = _config()
    request = _request(tmp_path, config=config, scope_name="different_scope")
    server = _MockFeishuServer({key: [] for key in TABLE_IDS}, paginate_records=False)
    monkeypatch.setattr(
        workflow_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: pytest.fail("D1 must not run after source mismatch"),
    )

    with pytest.raises(WorkflowError) as error:
        run_feishu_v2_record_dry_run(
            config,
            request,
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )

    assert config.sensor_tower_scope_name not in str(error.value)
    assert request.projection_request.scope_name not in str(error.value)
    assert server.requests == []


def test_projection_database_mismatch_fails_before_d1_and_network(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    configured_path = tmp_path / "configured" / "synthetic.duckdb"
    requested_path = tmp_path / "requested" / "synthetic.duckdb"
    config = _config(database_path=configured_path)
    request = _request(tmp_path, config=config, database_path=requested_path)
    server = _MockFeishuServer({key: [] for key in TABLE_IDS}, paginate_records=False)
    monkeypatch.setattr(
        workflow_module,
        "run_feishu_v2_stored_projection_workflow",
        lambda *_args, **_kwargs: pytest.fail("D1 must not run after path mismatch"),
    )

    with pytest.raises(WorkflowError) as error:
        run_feishu_v2_record_dry_run(
            config,
            request,
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )

    assert str(configured_path) not in str(error.value)
    assert str(requested_path) not in str(error.value)
    assert server.requests == []


def test_equivalent_normalized_database_paths_are_accepted(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    configured_path = tmp_path / "nested" / ".." / "synthetic.duckdb"
    requested_path = tmp_path / "synthetic.duckdb"
    config = _config(database_path=configured_path)
    request = _request(tmp_path, config=config, database_path=requested_path)
    server = _MockFeishuServer(_mixed_records(projection), paginate_records=False)
    calls = _patch_projection(monkeypatch, projection)

    summary = run_feishu_v2_record_dry_run(
        config,
        request,
        current_utc=CURRENT_UTC,
        transport=server.transport(),
    )

    assert len(calls) == 1
    assert sum(
        request.method == "POST"
        and request.url.path.endswith("/tenant_access_token/internal")
        for request in server.requests
    ) == 1
    assert summary.field_write_operations == 0
    assert summary.record_write_operations == 0
    assert summary.delete_operations == 0
    assert server.mutation_requests == []


def test_summary_counts_are_dynamic_and_blank_records_are_preserved(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _MockFeishuServer(_mixed_records(projection), paginate_records=False)
    summary = _run(monkeypatch, tmp_path, server)

    assert summary.source_schema_version == 9
    assert summary.table_count == 5
    assert summary.desired_record_count == projection.total_record_count
    assert all(table.unmanaged_blank_count == 1 for table in summary.tables)
    assert all(table.unmanaged_nonblank_count == 1 for table in summary.tables)
    assert all(table.invalid_key_count == 0 for table in summary.tables)
    assert summary.current_record_count == sum(
        len(records) for records in server.records_by_key.values()
    )
    assert summary.create_count == summary.reconciliation_plan.create_count
    assert summary.update_count == summary.reconciliation_plan.update_count
    assert summary.unchanged_count == summary.reconciliation_plan.unchanged_count
    assert summary.safety_gate_result == "passed"


def test_c2_planner_is_used_and_update_values_are_revalidated_in_canonical_order(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _MockFeishuServer(_mixed_records(projection), paginate_records=False)
    original = workflow_module.build_feishu_v2_primary_display_reconciliation_plan
    call_count = 0

    def wrapped(*args: object, **kwargs: object) -> Any:
        nonlocal call_count
        call_count += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(
        workflow_module,
        "build_feishu_v2_primary_display_reconciliation_plan",
        wrapped,
    )
    summary = _run(monkeypatch, tmp_path, server)

    assert call_count == 1
    assert tuple(table.table_key for table in summary.tables) == tuple(
        key for key in TABLE_IDS
    )
    assert summary.tables[0].update_count == 1
    assert summary.reconciliation_plan.tables[0].planned_updates


def test_duplicate_managed_key_is_summarized_as_blocked_without_writes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    records = {key: [] for key in TABLE_IDS}
    first = projection.tables[0].records[0]
    records["theme_decision_overview"] = [
        _raw_record("theme_decision_overview", "blank"),
        _raw_record(
            "theme_decision_overview",
            "duplicate-a",
            managed_key=first.managed_key,
            fields=dict(first.fields),
        ),
        _raw_record(
            "theme_decision_overview",
            "duplicate-b",
            managed_key=first.managed_key,
            fields=dict(first.fields),
        ),
    ]
    for key in TABLE_IDS:
        if not records[key]:
            records[key] = [_raw_record(key, f"blank-{key}")]
    server = _MockFeishuServer(records, paginate_records=False)
    summary = _run(monkeypatch, tmp_path, server)

    assert summary.duplicate_managed_key_count == 1
    assert summary.blocked_table_count == 1
    assert summary.safety_gate_result == "blocked"
    assert summary.tables[0].create_count == 0
    assert summary.tables[0].update_count == 0
    assert summary.record_write_operations == 0
    assert summary.delete_operations == 0
    assert server.mutation_requests == []


def test_stale_managed_record_blocks_and_has_no_delete_action(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    first = projection.tables[0].records[0]
    records = {
        key: [_raw_record(key, f"blank-{key}")] for key in TABLE_IDS
    }
    records["theme_decision_overview"].append(
        _raw_record(
            "theme_decision_overview",
            "stale-record",
            managed_key="ctta:v2:theme_decision_overview:" + "f" * 64,
            fields=dict(first.fields),
        )
    )
    server = _MockFeishuServer(records, paginate_records=False)
    summary = _run(monkeypatch, tmp_path, server)

    assert summary.stale_managed_record_count == 1
    assert summary.safety_gate_result == "blocked"
    assert summary.delete_operations == 0
    assert not hasattr(summary.reconciliation_plan.tables[0], "planned_deletes")
    assert server.mutation_requests == []


def test_invalid_v2_key_fails_with_categorized_integrity_error_and_no_writes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    records = {
        key: [_raw_record(key, f"blank-{key}")] for key in TABLE_IDS
    }
    records["theme_decision_overview"].append(
        _raw_record(
            "theme_decision_overview",
            "invalid-record",
            managed_key="ctta:v2:theme_decision_overview:invalid",
        )
    )
    server = _MockFeishuServer(records, paginate_records=False)
    _patch_projection(monkeypatch, projection)

    with pytest.raises(FeishuManagedRecordIntegrityError) as error:
        run_feishu_v2_record_dry_run(
            _config(),
            _request(tmp_path),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )
    assert "ctta:v2:theme_decision_overview:invalid" not in repr(error.value)
    assert server.mutation_requests == []


def test_explicit_none_update_value_survives_workflow_layer(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    target_table: FeishuV2TableProjection | None = None
    target_record: Any = None
    target_field: str | None = None
    for table in projection.tables:
        for record in table.records:
            for field_name, value in record.fields.items():
                if value is None:
                    target_table = table
                    target_record = record
                    target_field = field_name
                    break
            if target_table is not None:
                break
        if target_table is not None:
            break
    assert target_table is not None
    assert target_record is not None
    assert target_field is not None

    records = {
        key: [_raw_record(key, f"blank-{key}")] for key in TABLE_IDS
    }
    fields = dict(target_record.fields)
    schema_table = next(
        table for table in build_feishu_v2_schema_plan().tables
        if table.key == target_table.table_key
    )
    logical_type = next(
        field.logical_type
        for field in schema_table.non_primary_fields
        if field.name == target_field
    )
    fields[target_field] = {
        "text": "observed-old-value",
        "number": 999,
        "date": 1,
        "date-time": 1,
        "checkbox": False,
    }[logical_type]
    records[target_table.table_key].append(
        _raw_record(
            target_table.table_key,
            "none-clear-record",
            managed_key=target_record.managed_key,
            fields=fields,
        )
    )
    server = _MockFeishuServer(records, paginate_records=False)
    summary = _run(monkeypatch, tmp_path, server)

    updates = [
        update
        for table in summary.reconciliation_plan.tables
        for update in table.planned_updates
        if target_field in update.changed_fields
    ]
    assert len(updates) == 1
    assert updates[0].changed_fields[target_field] is None
    assert summary.record_write_operations == 0


def test_record_response_order_does_not_change_plan_or_summary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    source_records = _mixed_records(projection)
    first_server = _MockFeishuServer(source_records, paginate_records=False)
    first = _run(monkeypatch, tmp_path, first_server)

    reversed_records = {
        key: list(reversed(records)) for key, records in source_records.items()
    }
    second_server = _MockFeishuServer(reversed_records, paginate_records=False)
    second = _run(monkeypatch, tmp_path, second_server)

    assert first == second


def test_summary_validator_rejects_forged_source_schema_version(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    summary = _run(
        monkeypatch,
        tmp_path,
        _MockFeishuServer(_mixed_records(_projection()), paginate_records=False),
    )
    object.__setattr__(summary, "source_schema_version", 8)

    with pytest.raises(WorkflowError) as error:
        validate_feishu_v2_record_dry_run_summary(summary)

    assert str(error.value) == (
        "FEISHU-004 D3B1 summary source schema version is invalid"
    )


def test_summary_validator_rejects_table_count_forgery_against_c2_plan(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    summary = _run(
        monkeypatch,
        tmp_path,
        _MockFeishuServer(_mixed_records(_projection()), paginate_records=False),
    )
    object.__setattr__(summary.tables[0], "create_count", summary.tables[0].create_count + 1)

    with pytest.raises(WorkflowError) as error:
        validate_feishu_v2_record_dry_run_summary(summary)

    assert str(error.value) == "FEISHU-004 D3B1 table summary does not match plan"


def test_summary_validator_rejects_table_blocker_forgery_against_c2_plan(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    summary = _run(
        monkeypatch,
        tmp_path,
        _MockFeishuServer(_mixed_records(_projection()), paginate_records=False),
    )
    object.__setattr__(summary.tables[0], "blocker_codes", ("stale_managed_records",))
    object.__setattr__(summary.tables[0], "safety_gate_result", "blocked")

    with pytest.raises(WorkflowError) as error:
        validate_feishu_v2_record_dry_run_summary(summary)

    assert str(error.value) == "FEISHU-004 D3B1 table summary does not match plan"


def test_summary_validator_rejects_aggregate_safety_forgery_against_c2_plan(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    summary = _run(
        monkeypatch,
        tmp_path,
        _MockFeishuServer(_mixed_records(_projection()), paginate_records=False),
    )
    object.__setattr__(summary, "safety_gate_result", "blocked")

    with pytest.raises(WorkflowError) as error:
        validate_feishu_v2_record_dry_run_summary(summary)

    assert str(error.value) == "FEISHU-004 D3B1 summary does not match plan"


def test_summary_validator_rejects_forged_private_reconciliation_plan(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    summary = _run(
        monkeypatch,
        tmp_path,
        _MockFeishuServer(_mixed_records(_projection()), paginate_records=False),
    )
    object.__setattr__(summary, "reconciliation_plan", object())

    with pytest.raises(WorkflowError) as error:
        validate_feishu_v2_record_dry_run_summary(summary)

    assert str(error.value) == "FEISHU-004 D3B1 reconciliation plan is invalid"


def test_repeated_record_page_token_fails_before_any_mutation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _MockFeishuServer(
        _mixed_records(projection),
        paginate_records=True,
        repeat_record_page_token=True,
    )
    _patch_projection(monkeypatch, projection)

    with pytest.raises(FeishuRecordIntegrityError):
        run_feishu_v2_record_dry_run(
            _config(),
            _request(tmp_path),
            current_utc=CURRENT_UTC,
            transport=server.transport(),
        )
    assert server.mutation_requests == []


def test_summary_output_is_count_only_and_sanitized(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _MockFeishuServer(_mixed_records(projection), paginate_records=False)
    summary = _run(monkeypatch, tmp_path, server)
    formatted = format_feishu_v2_record_dry_run_summary(summary)
    rendered = f"{formatted}\n{summary!r}"

    assert "mode=dry_run" in formatted
    assert "contract_version=FEISHU004_V1" in formatted
    assert "source_schema_version=9" in formatted
    assert "field_write_operations=0" in formatted
    assert "record_write_operations=0" in formatted
    assert "delete_operations=0" in formatted
    for private_value in (
        APP_ID,
        APP_SECRET,
        APP_TOKEN,
        TENANT_TOKEN,
        *TABLE_IDS.values(),
        "managed-theme-key",
        "old-observed-value",
        "blank-theme_decision_overview",
    ):
        assert private_value not in rendered


def test_client_closes_on_success_and_schema_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projection = _projection()
    server = _MockFeishuServer(_mixed_records(projection), paginate_records=False)
    _patch_projection(monkeypatch, projection)
    closed: list[bool] = []
    original_close = workflow_module.FeishuClient.close

    def tracked_close(client: object) -> None:
        closed.append(True)
        original_close(client)  # type: ignore[arg-type]

    monkeypatch.setattr(workflow_module.FeishuClient, "close", tracked_close)
    _run(monkeypatch, tmp_path, server)
    assert closed == [True]

    bad_fields = {key: _field_items(key) for key in TABLE_IDS}
    bad_fields["theme_monthly_history"] = bad_fields["theme_monthly_history"][:-1]
    failing_server = _MockFeishuServer(
        _mixed_records(projection),
        fields_by_key=bad_fields,
        paginate_records=False,
    )
    with pytest.raises(FeishuV2RecordDryRunSchemaError):
        run_feishu_v2_record_dry_run(
            _config(),
            _request(tmp_path),
            current_utc=CURRENT_UTC,
            transport=failing_server.transport(),
        )
    assert closed == [True, True]


def test_feishu_sync_record_model_remains_private_and_value_free_in_repr() -> None:
    record = FeishuSyncRecord("record-id", "managed-key", {"field": "value"})
    assert "record-id" not in repr(record)
    assert "managed-key" not in repr(record)
    assert "value" not in repr(record)

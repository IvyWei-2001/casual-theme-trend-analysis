"""Mock-only tests for the FEISHU-004 Phase D2A read-only preflight."""

from __future__ import annotations

import importlib
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import httpx
import pytest

from src.config import AppConfig
from src.feishu.business_schema import build_feishu_v2_schema_plan
from src.feishu.config import FeishuV2DeliveryConfig
from src.feishu.errors import (
    FeishuConfigurationError,
    FeishuMalformedResponseError,
    FeishuRecordIntegrityError,
)
from src.workflows.feishu_v2_readonly_preflight import (
    FeishuV2ReadOnlyPreflightError,
    FeishuV2ReadOnlyPreflightRequest,
    FeishuV2ReadOnlyPreflightResult,
    FeishuV2TableReadOnlyPreflight,
    format_feishu_v2_readonly_preflight_summary,
    run_feishu_v2_readonly_preflight,
    validate_feishu_v2_readonly_preflight_request,
    validate_feishu_v2_readonly_preflight_result,
    validate_feishu_v2_table_readonly_preflight,
)

APP_ID = "d2a_private_app_id"
APP_SECRET = "d2a_private_app_secret"
APP_TOKEN = "d2a_private_bitable_app_token"
TENANT_TOKEN = "d2a_private_tenant_token"
BASE_URL = "https://d2a.example.test"
PRIMARY_VALUE = "d2a_private_primary_value"
CELL_VALUE = "d2a_private_cell_value"
RECORD_ID_ONE = "d2a_private_record_1"
RECORD_ID_TWO = "d2a_private_record_2"

TABLE_IDS = {
    "theme_decision_overview": "tbl_d2a_decision_private",
    "theme_monthly_history": "tbl_d2a_history_private",
    "theme_subgenre_fit": "tbl_d2a_subgenre_private",
    "representative_game_evidence": "tbl_d2a_representative_private",
    "metric_definitions_data_quality": "tbl_d2a_quality_private",
}
PRIMARY_NAMES = {
    key: f"primary_{key}"
    for key in TABLE_IDS
}
CANONICAL_KEYS = tuple(TABLE_IDS)


def _config() -> AppConfig:
    return AppConfig.model_validate(
        {
            "feishu_api_base_url": BASE_URL,
            "feishu_app_id": APP_ID,
            "feishu_app_secret": APP_SECRET,
            "feishu_bitable_app_token": APP_TOKEN,
            "feishu_timeout_seconds": 5,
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
    )


def _field_item(
    key: str,
    index: int,
    *,
    field_name: str,
    field_type: int,
    property_value: Mapping[str, object] | None = None,
    is_primary: bool = False,
) -> dict[str, object]:
    item: dict[str, object] = {
        "field_id": f"fld_{key}_{index}",
        "field_name": field_name,
        "type": field_type,
        "is_primary": is_primary,
    }
    if property_value is not None:
        item["property"] = dict(property_value)
    return item


def _complete_field_items(key: str) -> list[dict[str, object]]:
    table_plan = next(
        table for table in build_feishu_v2_schema_plan().tables if table.key == key
    )
    items = [
        _field_item(
            key,
            0,
            field_name=PRIMARY_NAMES[key],
            field_type=1,
            is_primary=True,
        )
    ]
    for index, field in enumerate(table_plan.non_primary_fields, start=1):
        property_value = dict(field.property) if field.property is not None else None
        items.append(
            _field_item(
                key,
                index,
                field_name=field.name,
                field_type=field.verified_api_type,
                property_value=property_value,
            )
        )
    return items


def _record_items(key: str) -> list[dict[str, object]]:
    primary_name = PRIMARY_NAMES[key]
    return [
        {
            "record_id": RECORD_ID_ONE,
            "fields": {primary_name: PRIMARY_VALUE, "cell_name": CELL_VALUE},
        },
        {"record_id": RECORD_ID_TWO, "fields": {"cell_name": CELL_VALUE}},
    ]


class _ReadOnlyServer:
    def __init__(
        self,
        *,
        fields_by_key: dict[str, list[dict[str, object]]] | None = None,
        records_by_key: dict[str, list[dict[str, object]]] | None = None,
        paginate: bool = False,
    ) -> None:
        self.fields_by_key = fields_by_key or {
            key: _complete_field_items(key) for key in CANONICAL_KEYS
        }
        self.records_by_key = records_by_key or {
            key: _record_items(key) for key in CANONICAL_KEYS
        }
        self.paginate = paginate
        self.requests: list[httpx.Request] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.method == "POST":
            if request.url.path.endswith("/tenant_access_token/internal"):
                return httpx.Response(
                    200,
                    json={"code": 0, "tenant_access_token": TENANT_TOKEN},
                )
            return httpx.Response(405, json={"code": 405})
        if request.method != "GET":
            return httpx.Response(405, json={"code": 405})

        key = next(
            key for key, table_id in TABLE_IDS.items() if f"/{table_id}/" in request.url.path
        )
        page_token = request.url.params.get("page_token")
        if request.url.path.endswith("/fields"):
            items = self.fields_by_key[key]
            page_name = "field-next"
        elif request.url.path.endswith("/records"):
            items = self.records_by_key[key]
            page_name = "record-next"
        else:
            return httpx.Response(404, json={"code": 404})

        if self.paginate and page_token is None:
            split_at = max(1, len(items) // 2)
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": items[:split_at],
                        "has_more": True,
                        "page_token": page_name,
                    },
                },
            )
        if self.paginate and page_token == page_name:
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


def _run(
    server: _ReadOnlyServer,
    *,
    config: AppConfig | None = None,
) -> Any:
    return run_feishu_v2_readonly_preflight(
        _config() if config is None else config,
        request=FeishuV2ReadOnlyPreflightRequest(),
        transport=server.transport(),
    )


def _assert_private_values_absent(value: object) -> None:
    rendered = repr(value)
    for private_value in (
        APP_ID,
        APP_SECRET,
        APP_TOKEN,
        TENANT_TOKEN,
        TABLE_IDS["theme_decision_overview"],
        TABLE_IDS["theme_monthly_history"],
        TABLE_IDS["theme_subgenre_fit"],
        TABLE_IDS["representative_game_evidence"],
        TABLE_IDS["metric_definitions_data_quality"],
        RECORD_ID_ONE,
        RECORD_ID_TWO,
        PRIMARY_VALUE,
        CELL_VALUE,
    ):
        assert private_value not in rendered


def test_valid_preflight_inspects_five_tables_in_canonical_order_and_is_sanitized() -> None:
    server = _ReadOnlyServer()

    result = _run(server)
    assert result.contract_version == "FEISHU004_V1"
    assert result.table_count == 5
    assert tuple(table.table_key for table in result.tables) == CANONICAL_KEYS
    assert result.total_live_field_count == 191
    assert result.total_desired_non_primary_field_count == 186
    assert result.total_compatible_count == 186
    assert result.total_missing_count == 0
    assert result.total_incompatible_count == 0
    assert result.total_record_count == 10
    assert result.total_records_with_primary_values == 5
    assert result.total_records_without_primary_values == 5
    assert result.primary_invalid_table_count == 0
    assert result.provisioning_required_table_count == 0
    assert result.schema_ready_table_count == 5
    assert result.authenticated is True
    assert result.network_accessed is True
    assert result.write_operations == 0
    assert all(table.primary_text_binding_valid for table in result.tables)
    assert all(table.schema_complete_and_compatible for table in result.tables)
    assert all(table.record_page_count == 1 for table in result.tables)
    assert all(table.record_count == 2 for table in result.tables)
    assert all(table.records_with_primary_value == 1 for table in result.tables)
    assert all(table.records_without_primary_value == 1 for table in result.tables)
    assert all(table.observed_field_name_count == 2 for table in result.tables)

    summary = format_feishu_v2_readonly_preflight_summary(result, elapsed_seconds=0.125)
    _assert_private_values_absent(result)
    _assert_private_values_absent(summary)
    for key in CANONICAL_KEYS:
        assert f"table_key={key}" in summary
    assert "missing_field_names" not in summary
    assert "write_operations=0" in summary


def test_paginated_fields_and_records_are_counted_without_view_parameters() -> None:
    server = _ReadOnlyServer(paginate=True)

    result = _run(server)
    assert all(table.record_page_count == 2 for table in result.tables)
    assert all(table.record_count == 2 for table in result.tables)
    assert all(table.live_field_count > 2 for table in result.tables)

    assert sum(request.method == "POST" for request in server.requests) == 1
    bitable_requests = [
        request
        for request in server.requests
        if request.url.path.startswith("/open-apis/bitable/")
    ]
    assert len(bitable_requests) == 20
    assert all(request.method == "GET" for request in bitable_requests)
    assert sum(request.url.path.endswith("/fields") for request in bitable_requests) == 10
    assert sum(request.url.path.endswith("/records") for request in bitable_requests) == 10
    assert all("view_id" not in request.url.params for request in bitable_requests)
    assert not any(
        request.url.path.endswith(("/batch_create", "/batch_update"))
        for request in server.requests
    )


@pytest.mark.parametrize("mutation", ["missing", "multiple", "non_text"])
def test_invalid_primary_field_is_a_sanitized_integrity_failure(mutation: str) -> None:
    fields_by_key = {key: _complete_field_items(key) for key in CANONICAL_KEYS}
    key = CANONICAL_KEYS[0]
    if mutation == "missing":
        fields_by_key[key][0]["is_primary"] = False
    elif mutation == "multiple":
        fields_by_key[key].append(
            _field_item(
                key,
                999,
                field_name="another_primary",
                field_type=1,
                is_primary=True,
            )
        )
    else:
        fields_by_key[key][0]["type"] = 2

    server = _ReadOnlyServer(fields_by_key=fields_by_key)
    with pytest.raises(FeishuV2ReadOnlyPreflightError) as error:
        _run(server)
    _assert_private_values_absent(error.value)
    assert "primary" in str(error.value).lower()
    assert sum(request.method == "POST" for request in server.requests) == 1
    assert sum(request.url.path.endswith("/records") for request in server.requests) == 0


def test_missing_desired_fields_are_reported_without_mutation() -> None:
    fields_by_key = {key: _complete_field_items(key) for key in CANONICAL_KEYS}
    key = CANONICAL_KEYS[0]
    fields_by_key[key].pop()
    server = _ReadOnlyServer(fields_by_key=fields_by_key)

    result = _run(server)
    table = result.tables[0]
    assert table.missing_field_count == 1
    assert table.incompatible_field_count == 0
    assert table.provisioning_required is True
    assert table.schema_complete_and_compatible is False
    assert result.schema_ready_table_count == 4
    assert result.write_operations == 0
    assert sum(request.method == "POST" for request in server.requests) == 1


def test_incompatible_desired_fields_are_reported_without_mutation() -> None:
    fields_by_key = {key: _complete_field_items(key) for key in CANONICAL_KEYS}
    key = CANONICAL_KEYS[0]
    incompatible = next(item for item in fields_by_key[key][1:] if item["type"] == 2)
    incompatible["type"] = 1
    server = _ReadOnlyServer(fields_by_key=fields_by_key)

    result = _run(server)
    table = result.tables[0]
    assert table.missing_field_count == 0
    assert table.incompatible_field_count == 1
    assert table.provisioning_required is False
    assert table.schema_complete_and_compatible is False
    assert result.schema_ready_table_count == 4
    assert result.total_incompatible_count == 1


def test_duplicate_live_desired_field_name_is_rejected_by_existing_pure_plan() -> None:
    fields_by_key = {key: _complete_field_items(key) for key in CANONICAL_KEYS}
    key = CANONICAL_KEYS[0]
    duplicate = dict(fields_by_key[key][1])
    duplicate["field_id"] = "fld_duplicate_private"
    fields_by_key[key].append(duplicate)
    server = _ReadOnlyServer(fields_by_key=fields_by_key)

    with pytest.raises(FeishuV2ReadOnlyPreflightError) as error:
        _run(server)
    _assert_private_values_absent(error.value)
    assert "schema integrity" in str(error.value).lower()


def test_duplicate_record_ids_are_rejected_by_existing_count_only_client() -> None:
    records_by_key = {key: _record_items(key) for key in CANONICAL_KEYS}
    records_by_key[CANONICAL_KEYS[0]][1]["record_id"] = RECORD_ID_ONE
    server = _ReadOnlyServer(records_by_key=records_by_key)

    with pytest.raises(FeishuRecordIntegrityError) as error:
        _run(server)
    _assert_private_values_absent(error.value)


def test_malformed_record_field_mapping_is_rejected_by_existing_client() -> None:
    records_by_key = {key: _record_items(key) for key in CANONICAL_KEYS}
    records_by_key[CANONICAL_KEYS[0]][0]["fields"] = [CELL_VALUE]
    server = _ReadOnlyServer(records_by_key=records_by_key)

    with pytest.raises(FeishuMalformedResponseError) as error:
        _run(server)
    _assert_private_values_absent(error.value)


def test_malformed_field_mapping_is_rejected_before_record_inspection() -> None:
    fields_by_key = {key: _complete_field_items(key) for key in CANONICAL_KEYS}
    fields_by_key[CANONICAL_KEYS[0]][0]["type"] = "not-an-api-type"
    server = _ReadOnlyServer(fields_by_key=fields_by_key)

    with pytest.raises(FeishuMalformedResponseError) as error:
        _run(server)
    _assert_private_values_absent(error.value)
    assert sum(request.url.path.endswith("/records") for request in server.requests) == 0


def test_incomplete_config_fails_before_client_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preflight_module = importlib.import_module(
        "src.workflows.feishu_v2_readonly_preflight"
    )
    factory_calls = 0

    def fail_factory(*args: object, **kwargs: object) -> object:
        nonlocal factory_calls
        factory_calls += 1
        raise AssertionError("client construction crossed the invalid config boundary")

    monkeypatch.setattr(preflight_module.FeishuClient, "from_config", fail_factory)
    with pytest.raises(FeishuConfigurationError) as error:
        run_feishu_v2_readonly_preflight(AppConfig())
    assert factory_calls == 0
    assert APP_SECRET not in str(error.value)
    assert APP_TOKEN not in str(error.value)


def test_workflow_uses_only_the_shared_v2_builder_for_raw_config_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preflight_module = importlib.import_module(
        "src.workflows.feishu_v2_readonly_preflight"
    )
    builder_calls = 0

    delivery_config = _config().build_feishu_v2_delivery_config()

    def builder(_config: AppConfig) -> FeishuV2DeliveryConfig:
        nonlocal builder_calls
        builder_calls += 1
        return delivery_config

    monkeypatch.setattr(AppConfig, "build_feishu_v2_delivery_config", builder)
    server = _ReadOnlyServer()

    result = run_feishu_v2_readonly_preflight(AppConfig(), transport=server.transport())
    assert result.table_count == 5
    assert builder_calls == 1
    assert preflight_module._TABLE_TARGET_FIELDS == (
        ("theme_decision_overview", "decision_table_id"),
        ("theme_monthly_history", "monthly_history_table_id"),
        ("theme_subgenre_fit", "subgenre_fit_table_id"),
        ("representative_game_evidence", "representative_game_table_id"),
        ("metric_definitions_data_quality", "metric_data_quality_table_id"),
    )


def _valid_public_table(table_key: str = CANONICAL_KEYS[0]) -> FeishuV2TableReadOnlyPreflight:
    return FeishuV2TableReadOnlyPreflight(
        table_key=table_key,
        live_field_count=4,
        desired_non_primary_field_count=3,
        compatible_existing_count=3,
        missing_field_count=0,
        incompatible_field_count=0,
        primary_text_binding_valid=True,
        provisioning_required=False,
        schema_complete_and_compatible=True,
        record_page_count=1,
        record_count=2,
        records_with_primary_value=1,
        records_without_primary_value=1,
        observed_field_name_count=2,
    )


def _valid_public_result() -> FeishuV2ReadOnlyPreflightResult:
    tables = tuple(_valid_public_table(key) for key in CANONICAL_KEYS)
    return FeishuV2ReadOnlyPreflightResult(
        contract_version="FEISHU004_V1",
        table_count=5,
        total_live_field_count=20,
        total_desired_non_primary_field_count=15,
        total_compatible_count=15,
        total_missing_count=0,
        total_incompatible_count=0,
        total_record_count=10,
        total_records_with_primary_values=5,
        total_records_without_primary_values=5,
        primary_invalid_table_count=0,
        provisioning_required_table_count=0,
        schema_ready_table_count=5,
        tables=tables,
        authenticated=True,
        network_accessed=True,
        write_operations=0,
    )


def test_public_request_validator_rejects_forged_non_read_only_state() -> None:
    request = FeishuV2ReadOnlyPreflightRequest()
    object.__setattr__(request, "read_only", False)

    with pytest.raises(FeishuV2ReadOnlyPreflightError) as error:
        validate_feishu_v2_readonly_preflight_request(request)
    assert "False" not in repr(error.value)
    assert "False" not in str(error.value)


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("table_key", "tbl_public_result_sentinel"),
        ("live_field_count", -1),
        ("live_field_count", True),
        ("desired_non_primary_field_count", 4),
        ("records_with_primary_value", 3),
        ("provisioning_required", True),
        ("schema_complete_and_compatible", False),
    ],
)
def test_public_table_validator_rejects_inconsistent_or_sensitive_values(
    field_name: str,
    value: object,
) -> None:
    table = _valid_public_table()

    with pytest.raises(FeishuV2ReadOnlyPreflightError) as error:
        replace(table, **{field_name: value})
    assert "tbl_public_result_sentinel" not in str(error.value)
    assert "tbl_public_result_sentinel" not in repr(error.value)


def test_forged_table_key_is_hidden_by_repr_and_rejected_by_validator() -> None:
    table = _valid_public_table()
    object.__setattr__(table, "table_key", TABLE_IDS["theme_decision_overview"])

    assert TABLE_IDS["theme_decision_overview"] not in repr(table)
    with pytest.raises(FeishuV2ReadOnlyPreflightError) as error:
        validate_feishu_v2_table_readonly_preflight(table)
    assert TABLE_IDS["theme_decision_overview"] not in str(error.value)
    assert TABLE_IDS["theme_decision_overview"] not in repr(error.value)


def test_table_blocker_properties_distinguish_missing_and_incompatible_fields() -> None:
    missing = replace(
        _valid_public_table(),
        live_field_count=3,
        compatible_existing_count=2,
        missing_field_count=1,
        schema_complete_and_compatible=False,
        provisioning_required=True,
    )
    incompatible = replace(
        _valid_public_table(),
        compatible_existing_count=2,
        incompatible_field_count=1,
        schema_complete_and_compatible=False,
    )

    assert missing.blocker_codes == ()
    assert missing.has_blockers is False
    assert missing.safe_for_provisioning is True
    assert incompatible.blocker_codes == ("incompatible_existing_fields",)
    assert incompatible.has_blockers is True
    assert incompatible.safe_for_provisioning is False


def test_public_aggregate_validator_rejects_mismatches_order_and_writes() -> None:
    result = _valid_public_result()
    assert validate_feishu_v2_readonly_preflight_result(result) is result

    with pytest.raises(FeishuV2ReadOnlyPreflightError):
        replace(result, total_record_count=9)
    with pytest.raises(FeishuV2ReadOnlyPreflightError):
        replace(result, tables=tuple(reversed(result.tables)))
    with pytest.raises(FeishuV2ReadOnlyPreflightError):
        replace(result, write_operations=1)


def test_forged_aggregate_is_rejected_before_formatting_and_repr_is_sanitized() -> None:
    result = _valid_public_result()
    object.__setattr__(result, "contract_version", APP_TOKEN)

    assert APP_TOKEN not in repr(result)
    with pytest.raises(FeishuV2ReadOnlyPreflightError) as error:
        format_feishu_v2_readonly_preflight_summary(result)
    assert APP_TOKEN not in str(error.value)
    assert APP_TOKEN not in repr(error.value)


def test_aggregate_blocker_properties_have_stable_union_and_safe_missing_state() -> None:
    missing_tables = list(_valid_public_result().tables)
    missing_tables[0] = replace(
        missing_tables[0],
        live_field_count=3,
        compatible_existing_count=2,
        missing_field_count=1,
        provisioning_required=True,
        schema_complete_and_compatible=False,
    )
    missing_result = replace(
        _valid_public_result(),
        total_live_field_count=19,
        total_compatible_count=14,
        total_missing_count=1,
        provisioning_required_table_count=1,
        schema_ready_table_count=4,
        tables=tuple(missing_tables),
    )
    incompatible_tables = list(_valid_public_result().tables)
    incompatible_tables[1] = replace(
        incompatible_tables[1],
        compatible_existing_count=2,
        incompatible_field_count=1,
        schema_complete_and_compatible=False,
    )
    incompatible_result = replace(
        _valid_public_result(),
        total_compatible_count=14,
        total_incompatible_count=1,
        schema_ready_table_count=4,
        tables=tuple(incompatible_tables),
    )

    assert missing_result.blocked_table_count == 0
    assert missing_result.blocker_codes == ()
    assert missing_result.has_blockers is False
    assert missing_result.safe_for_provisioning is True
    assert incompatible_result.blocked_table_count == 1
    assert incompatible_result.blocker_codes == ("incompatible_existing_fields",)
    assert incompatible_result.has_blockers is True
    assert incompatible_result.safe_for_provisioning is False

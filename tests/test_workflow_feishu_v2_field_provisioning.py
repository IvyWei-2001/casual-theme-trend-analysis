"""Mock-only tests for FEISHU-004 Phase D3A1 field provisioning."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping

import httpx
import pytest

from src.config import AppConfig
from src.feishu.business_contract import CANONICAL_BUSINESS_TABLES
from src.feishu.business_schema import build_feishu_v2_schema_plan
from src.feishu.errors import (
    FeishuHTTPError,
    FeishuV2FieldProvisioningVerificationError,
    FeishuV2PartialFieldProvisioningError,
)
from src.workflows.feishu_v2_field_provisioning import (
    FeishuV2ExpectedMissingFieldCountMismatchError,
    FeishuV2FieldProvisioningBlockedError,
    FeishuV2FieldProvisioningIntegrityError,
    FeishuV2FieldProvisioningRequest,
    FeishuV2FieldProvisioningRequestError,
    format_feishu_v2_field_provisioning_plan,
    format_feishu_v2_field_provisioning_result,
    plan_feishu_v2_field_provisioning,
    provision_feishu_v2_fields,
)

APP_ID = "d3a1_private_app_id"
APP_SECRET = "d3a1_private_app_secret"
APP_TOKEN = "d3a1_private_app_token"
TENANT_TOKEN = "d3a1_private_tenant_token"
BASE_URL = "https://d3a1.example.test"
TABLE_IDS = {
    key: f"tbl_d3a1_{index}"
    for index, (key, _name) in enumerate(CANONICAL_BUSINESS_TABLES, start=1)
}
PRIMARY_NAMES = {key: f"primary_{key}" for key in TABLE_IDS}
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


def _primary_item(key: str) -> dict[str, object]:
    return {
        "field_id": f"fld_primary_{key}",
        "field_name": PRIMARY_NAMES[key],
        "type": 1,
        "ui_type": "Text",
        "is_primary": True,
    }


def _field_from_body(
    key: str,
    index: int,
    body: Mapping[str, object],
) -> dict[str, object]:
    field_type = body["type"]
    ui_types = {1: "Text", 2: "Number", 5: "DateTime", 7: "Checkbox"}
    field: dict[str, object] = {
        "field_id": f"fld_created_{key}_{index}",
        "field_name": body["field_name"],
        "type": field_type,
        "ui_type": ui_types[field_type],  # type: ignore[index]
        "is_primary": False,
    }
    if "property" in body:
        field["property"] = copy.deepcopy(body["property"])
    return field


class _ProvisioningServer:
    def __init__(
        self,
        *,
        fail_create_at: int | None = None,
        incompatible_response_at: int | None = None,
        fail_field_list_at: int | None = None,
        hide_last_field_on_final_read: bool = False,
    ) -> None:
        self.fields_by_key = {key: [_primary_item(key)] for key in CANONICAL_KEYS}
        self.fail_create_at = fail_create_at
        self.incompatible_response_at = incompatible_response_at
        self.fail_field_list_at = fail_field_list_at
        self.hide_last_field_on_final_read = hide_last_field_on_final_read
        self.create_count = 0
        self.field_list_count = 0
        self.requests: list[httpx.Request] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def _key_for_request(self, request: httpx.Request) -> str:
        return next(
            key
            for key, table_id in TABLE_IDS.items()
            if f"/{table_id}/" in request.url.path
        )

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path.endswith("/tenant_access_token/internal"):
            return httpx.Response(
                200,
                json={"code": 0, "tenant_access_token": TENANT_TOKEN},
            )
        if not request.url.path.endswith("/fields"):
            return httpx.Response(404, json={"code": 404})
        key = self._key_for_request(request)
        if request.method == "GET":
            self.field_list_count += 1
            if self.fail_field_list_at == self.field_list_count:
                return httpx.Response(503, json={"code": 503})
            fields = self.fields_by_key[key]
            if self.hide_last_field_on_final_read and self.field_list_count > 5:
                fields = fields[:-1]
            return httpx.Response(
                200,
                json={"code": 0, "data": {"items": copy.deepcopy(fields), "has_more": False}},
            )
        if request.method != "POST":
            return httpx.Response(405, json={"code": 405})
        self.create_count += 1
        if self.fail_create_at == self.create_count:
            return httpx.Response(503, json={"code": 503})
        body = json.loads(request.content.decode("utf-8"))
        field = _field_from_body(key, self.create_count, body)
        if self.incompatible_response_at == self.create_count:
            field["type"] = 1 if body["type"] != 1 else 2
            field.pop("property", None)
        self.fields_by_key[key].append(field)
        return httpx.Response(200, json={"code": 0, "data": {"field": field}})


def _field_create_requests(server: _ProvisioningServer) -> list[httpx.Request]:
    return [
        request
        for request in server.requests
        if request.method == "POST" and request.url.path.endswith("/fields")
    ]


def _assert_private_values_absent(value: object) -> None:
    rendered = repr(value)
    for private_value in (*TABLE_IDS.values(), APP_ID, APP_SECRET, APP_TOKEN, TENANT_TOKEN):
        assert private_value not in rendered


def test_empty_five_table_dry_run_is_ordered_and_read_only() -> None:
    server = _ProvisioningServer()
    plan = plan_feishu_v2_field_provisioning(
        _config(),
        FeishuV2FieldProvisioningRequest(dry_run=True),
        transport=server.transport(),
    )

    assert tuple(table.table_key for table in plan.tables) == CANONICAL_KEYS
    assert plan.total_live_field_count == 5
    assert plan.total_desired_non_primary_field_count == 186
    assert plan.total_compatible_count == 0
    assert plan.total_missing_count == 186
    assert plan.total_incompatible_count == 0
    assert plan.provisioning_required_table_count == 5
    assert plan.blocked_table_count == 0
    assert plan.safe_for_provisioning is True
    assert plan.create_operations == 0
    assert len([request for request in server.requests if request.method == "POST"]) == 1
    assert len([request for request in server.requests if request.method == "GET"]) == 5
    assert _field_create_requests(server) == []
    assert all("technical_key" not in repr(table) for table in plan.tables)

    summary = format_feishu_v2_field_provisioning_plan(plan, elapsed_seconds=0.125)
    assert "total_missing_count=186" in summary
    assert "create_operations=0" in summary
    assert "field_name" not in summary
    assert "missing_field_names" not in summary
    assert "table_key=theme_decision_overview" in summary
    _assert_private_values_absent(plan)
    _assert_private_values_absent(summary)


def test_apply_creates_all_186_fields_in_contract_order_and_paces_between_creates() -> None:
    server = _ProvisioningServer()
    sleeps: list[float] = []
    result = provision_feishu_v2_fields(
        _config(),
        FeishuV2FieldProvisioningRequest(
            apply=True,
            expected_missing_field_count=186,
        ),
        transport=server.transport(),
        sleep=sleeps.append,
    )

    expected_names = [
        field.name
        for table in build_feishu_v2_schema_plan().tables
        for field in table.non_primary_fields
    ]
    payload_names = [
        json.loads(request.content.decode("utf-8"))["field_name"]
        for request in _field_create_requests(server)
    ]
    assert payload_names == expected_names
    assert result.total_created_field_count == 186
    assert result.total_final_missing_count == 0
    assert result.total_final_incompatible_count == 0
    assert result.total_final_compatible_count == 186
    assert result.write_operations == 186
    assert result.record_operations == 0
    assert len(sleeps) == 185
    assert sleeps == [0.5] * 185
    assert len([request for request in server.requests if request.method == "POST"]) == 187
    assert len([request for request in server.requests if request.method == "GET"]) == 10
    assert all("/records" not in request.url.path for request in server.requests)
    assert all("view_id" not in request.url.query.decode("utf-8") for request in server.requests)
    summary = format_feishu_v2_field_provisioning_result(result, elapsed_seconds=1.0)
    assert "total_created_field_count=186" in summary
    assert "write_operations=186" in summary
    assert "field_name" not in summary
    _assert_private_values_absent(result)
    _assert_private_values_absent(summary)


def test_expected_count_gate_and_request_contract_stop_before_configuration_or_writes() -> None:
    server = _ProvisioningServer()
    with pytest.raises(FeishuV2ExpectedMissingFieldCountMismatchError) as mismatch:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=185),
            transport=server.transport(),
            sleep=lambda _delay: None,
        )
    assert mismatch.value.expected_count == 185
    assert mismatch.value.observed_count == 186
    assert _field_create_requests(server) == []
    assert "field_name" not in str(mismatch.value)
    assert "table_id" not in str(mismatch.value)

    with pytest.raises(FeishuV2FieldProvisioningRequestError):
        FeishuV2FieldProvisioningRequest(apply=True)
    with pytest.raises(FeishuV2FieldProvisioningRequestError):
        FeishuV2FieldProvisioningRequest(dry_run=True, expected_missing_field_count=0)
    with pytest.raises(FeishuV2FieldProvisioningRequestError):
        FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=-1)
    with pytest.raises(FeishuV2FieldProvisioningRequestError):
        FeishuV2FieldProvisioningRequest(
            apply=True,
            expected_missing_field_count=True,  # type: ignore[arg-type]
        )


def test_apply_rerun_is_idempotent_and_second_dry_run_has_no_missing_fields() -> None:
    server = _ProvisioningServer()
    first = provision_feishu_v2_fields(
        _config(),
        FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
        transport=server.transport(),
        sleep=lambda _delay: None,
    )
    assert first.total_created_field_count == 186
    server.requests.clear()
    server.field_list_count = 0
    second_plan = plan_feishu_v2_field_provisioning(
        _config(),
        FeishuV2FieldProvisioningRequest(dry_run=True),
        transport=server.transport(),
    )
    assert second_plan.total_missing_count == 0
    assert second_plan.total_compatible_count == 186
    server.requests.clear()
    server.field_list_count = 0
    sleeps: list[float] = []
    second = provision_feishu_v2_fields(
        _config(),
        FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=0),
        transport=server.transport(),
        sleep=sleeps.append,
    )
    assert second.total_created_field_count == 0
    assert _field_create_requests(server) == []
    assert len([request for request in server.requests if request.method == "GET"]) == 10
    assert sleeps == []


def test_incompatible_existing_field_is_a_safe_blocker_before_any_create() -> None:
    server = _ProvisioningServer()
    desired = next(
        field
        for field in build_feishu_v2_schema_plan().tables[0].non_primary_fields
        if field.logical_type != "text"
    )
    server.fields_by_key[CANONICAL_KEYS[0]].append(
        {
            "field_id": "fld_incompatible",
            "field_name": desired.name,
            "type": 1,
            "ui_type": "Text",
            "is_primary": False,
        }
    )
    plan = plan_feishu_v2_field_provisioning(
        _config(),
        FeishuV2FieldProvisioningRequest(dry_run=True),
        transport=server.transport(),
    )
    assert plan.total_incompatible_count == 1
    assert plan.safe_for_provisioning is False
    with pytest.raises(FeishuV2FieldProvisioningBlockedError) as blocked:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=185),
            transport=server.transport(),
            sleep=lambda _delay: None,
        )
    assert blocked.value.blocker_codes == ("incompatible_existing_fields",)
    assert _field_create_requests(server) == []
    assert desired.name not in str(blocked.value)


def test_invalid_primary_and_duplicate_desired_name_fail_before_writes() -> None:
    invalid_primary_server = _ProvisioningServer()
    invalid_primary_server.fields_by_key[CANONICAL_KEYS[1]][0]["type"] = 2
    with pytest.raises(FeishuV2FieldProvisioningIntegrityError):
        plan_feishu_v2_field_provisioning(
            _config(),
            FeishuV2FieldProvisioningRequest(dry_run=True),
            transport=invalid_primary_server.transport(),
        )
    assert _field_create_requests(invalid_primary_server) == []

    duplicate_server = _ProvisioningServer()
    desired = build_feishu_v2_schema_plan().tables[0].non_primary_fields[0]
    duplicate_one = {
        "field_id": "fld_duplicate_one",
        "field_name": desired.name,
        "type": desired.verified_api_type,
        "is_primary": False,
    }
    duplicate_two = copy.deepcopy(duplicate_one)
    duplicate_two["field_id"] = "fld_duplicate_two"
    duplicate_server.fields_by_key[CANONICAL_KEYS[0]].extend(
        [duplicate_one, duplicate_two]
    )
    with pytest.raises(FeishuV2FieldProvisioningIntegrityError) as error:
        plan_feishu_v2_field_provisioning(
            _config(),
            FeishuV2FieldProvisioningRequest(dry_run=True),
            transport=duplicate_server.transport(),
        )
    assert "duplicate" not in str(error.value).lower() or "field" not in str(error.value).lower()
    assert _field_create_requests(duplicate_server) == []


def test_partial_create_is_sanitized_and_rerun_sees_only_remaining_fields() -> None:
    server = _ProvisioningServer(fail_create_at=4)
    with pytest.raises(FeishuV2PartialFieldProvisioningError) as error:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
            transport=server.transport(),
            sleep=lambda _delay: None,
        )
    assert error.value.successful_create_request_count == 3
    assert error.value.completed_table_count == 0
    assert error.value.current_table_key == CANONICAL_KEYS[0]
    assert error.value.post_write_verification_started is False
    assert "field_name" not in str(error.value)
    assert all(private not in str(error.value) for private in (*TABLE_IDS.values(), APP_SECRET))

    server.fail_create_at = None
    server.requests.clear()
    server.field_list_count = 0
    remaining_plan = plan_feishu_v2_field_provisioning(
        _config(),
        FeishuV2FieldProvisioningRequest(dry_run=True),
        transport=server.transport(),
    )
    assert remaining_plan.total_missing_count == 183
    assert remaining_plan.tables[0].missing_field_count == 28
    result = provision_feishu_v2_fields(
        _config(),
        FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=183),
        transport=server.transport(),
        sleep=lambda _delay: None,
    )
    assert result.total_created_field_count == 183


def test_first_create_request_failure_retains_sanitized_request_error() -> None:
    server = _ProvisioningServer(fail_create_at=1)
    with pytest.raises(FeishuHTTPError) as error:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
            transport=server.transport(),
            sleep=lambda _delay: None,
        )
    assert error.value.status_code == 503
    assert "field_name" not in str(error.value)
    assert all(private not in str(error.value) for private in (*TABLE_IDS.values(), APP_SECRET))
    assert server.create_count == 1


def test_incompatible_create_response_counts_the_returned_write_and_blocks_rerun() -> None:
    response_server = _ProvisioningServer(incompatible_response_at=1)
    with pytest.raises(FeishuV2PartialFieldProvisioningError) as response_error:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
            transport=response_server.transport(),
            sleep=lambda _delay: None,
        )
    assert response_error.value.successful_create_request_count == 1
    assert response_error.value.completed_table_count == 0
    assert response_error.value.current_table_key == CANONICAL_KEYS[0]
    assert response_error.value.post_write_verification_started is False
    assert response_server.create_count == 1
    assert len(_field_create_requests(response_server)) == 1
    response_server.requests.clear()
    response_server.field_list_count = 0
    response_plan = plan_feishu_v2_field_provisioning(
        _config(),
        FeishuV2FieldProvisioningRequest(dry_run=True),
        transport=response_server.transport(),
    )
    assert response_plan.total_incompatible_count == 1
    assert response_plan.blocker_codes == ("incompatible_existing_fields",)
    assert _field_create_requests(response_server) == []


def test_later_incompatible_create_response_includes_the_current_write() -> None:
    server = _ProvisioningServer(incompatible_response_at=4)
    with pytest.raises(FeishuV2PartialFieldProvisioningError) as error:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
            transport=server.transport(),
            sleep=lambda _delay: None,
        )
    assert error.value.successful_create_request_count == 4
    assert error.value.completed_table_count == 0
    assert error.value.current_table_key == CANONICAL_KEYS[0]
    assert server.create_count == 4
    assert len(_field_create_requests(server)) == 4


def test_sleep_failure_after_intermediate_field_reports_prior_completed_tables() -> None:
    server = _ProvisioningServer()

    def fail_sleep(_delay: float) -> None:
        raise RuntimeError("sleep sentinel")

    with pytest.raises(FeishuV2PartialFieldProvisioningError) as error:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
            transport=server.transport(),
            sleep=fail_sleep,
        )
    assert error.value.successful_create_request_count == 1
    assert error.value.completed_table_count == 0
    assert error.value.current_table_key == CANONICAL_KEYS[0]


def test_sleep_failure_after_last_field_of_table_counts_that_table() -> None:
    server = _ProvisioningServer()
    first_table_field_count = build_feishu_v2_schema_plan().tables[0].non_primary_field_count
    sleep_count = 0

    def fail_after_first_table(_delay: float) -> None:
        nonlocal sleep_count
        sleep_count += 1
        if sleep_count == first_table_field_count:
            raise RuntimeError("sleep sentinel")

    with pytest.raises(FeishuV2PartialFieldProvisioningError) as error:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
            transport=server.transport(),
            sleep=fail_after_first_table,
        )
    assert error.value.successful_create_request_count == first_table_field_count
    assert error.value.completed_table_count == 1
    assert error.value.current_table_key == CANONICAL_KEYS[0]


def test_partial_error_public_inputs_are_fixed_and_sanitized() -> None:
    sentinel = "partial-error-secret-sentinel"
    class _Unprintable:
        def __repr__(self) -> str:
            return sentinel

        def __str__(self) -> str:
            return sentinel

    submitted_values: tuple[object, ...] = (
        sentinel,
        APP_ID,
        APP_SECRET,
        APP_TOKEN,
        TENANT_TOKEN,
        BASE_URL,
        TABLE_IDS[CANONICAL_KEYS[0]],
        "private_field_name",
        _Unprintable(),
    )
    for submitted_value in submitted_values:
        error = FeishuV2PartialFieldProvisioningError(
            successful_create_request_count=submitted_value,
            completed_table_count=submitted_value,
            current_table_key=submitted_value,
            post_write_verification_started=submitted_value,
        )
        rendered = f"{error!s} {error!r}"
        assert sentinel not in rendered
        assert all(private_value not in rendered for private_value in submitted_values[:-1])

    invalid_state = FeishuV2PartialFieldProvisioningError(
        successful_create_request_count=sentinel,
        completed_table_count=5,
        current_table_key=CANONICAL_KEYS[0],
        post_write_verification_started=sentinel,
    )
    assert invalid_state.successful_create_request_count == "<invalid>"
    assert invalid_state.completed_table_count == "<invalid>"
    assert invalid_state.current_table_key == CANONICAL_KEYS[0]
    assert invalid_state.post_write_verification_started == "<invalid>"

    valid = FeishuV2PartialFieldProvisioningError(
        successful_create_request_count=4,
        completed_table_count=1,
        current_table_key=CANONICAL_KEYS[0],
        post_write_verification_started=False,
    )
    assert valid.successful_create_request_count == 4
    assert valid.completed_table_count == 1
    assert valid.current_table_key == CANONICAL_KEYS[0]
    assert valid.post_write_verification_started is False
    assert "successful_create_request_count=4" in str(valid)


def test_incompatible_create_response_and_final_reread_are_sanitized() -> None:
    final_reread_server = _ProvisioningServer(fail_field_list_at=6)
    with pytest.raises(FeishuV2FieldProvisioningVerificationError) as reread_error:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
            transport=final_reread_server.transport(),
            sleep=lambda _delay: None,
        )
    assert reread_error.value.stage == "final_reread"
    assert final_reread_server.create_count == 186
    assert all(request.method != "DELETE" for request in final_reread_server.requests)

    final_server = _ProvisioningServer(hide_last_field_on_final_read=True)
    with pytest.raises(FeishuV2FieldProvisioningVerificationError) as final_error:
        provision_feishu_v2_fields(
            _config(),
            FeishuV2FieldProvisioningRequest(apply=True, expected_missing_field_count=186),
            transport=final_server.transport(),
            sleep=lambda _delay: None,
        )
    assert final_error.value.stage == "final_schema"
    assert final_server.create_count == 186
    assert all(request.method != "DELETE" for request in final_server.requests)

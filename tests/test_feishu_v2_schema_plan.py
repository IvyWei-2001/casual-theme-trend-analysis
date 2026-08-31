"""Pure and immutable FEISHU-004 V2 schema-plan tests."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from types import MappingProxyType

import pytest

import src.feishu.business_schema as business_schema_module
from src.feishu.business_contract import (
    FEISHU_DASHBOARD_SETUP_STATUS,
    FEISHU_NOTIFICATION_CARD_STATUS,
    build_feishu_business_delivery_contract,
)
from src.feishu.business_schema import (
    FEISHU_V2_CAPABILITY_API_COVERAGE,
    FEISHU_V2_MANUAL_DASHBOARD_STATUS,
    FEISHU_V2_MANUAL_VIEW_STATUS,
    FEISHU_V2_NOTIFICATION_CARD_STATUS,
    FeishuV2SchemaPlan,
    build_feishu_v2_schema_plan,
    format_feishu_v2_schema_plan_only,
    validate_feishu_v2_schema_plan,
)
from src.feishu.errors import FeishuSchemaValidationError

EXPECTED_TABLE_COUNTS = {
    "theme_decision_overview": (32, 31),
    "theme_monthly_history": (80, 79),
    "theme_subgenre_fit": (26, 25),
    "representative_game_evidence": (30, 29),
    "metric_definitions_data_quality": (23, 22),
}
EXPECTED_CAPABILITY_CODES = (
    "role_views",
    "dashboards",
    "interactive_cards",
    "field_option_colors",
    "multi_select_values",
    "hyperlink_values",
    "record_deletion",
    "stale_record_deletion",
)


def test_plan_has_exact_phase_a_table_order_counts_and_primary_bindings() -> None:
    plan = build_feishu_v2_schema_plan()

    assert plan.contract_version == "FEISHU004_V1"
    assert tuple(table.key for table in plan.tables) == tuple(EXPECTED_TABLE_COUNTS)
    assert plan.table_count == 5
    assert plan.total_logical_field_count == 191
    assert plan.total_required_primary_binding_count == 5
    assert plan.total_non_primary_field_count == 186
    assert plan.total_supported_non_primary_field_count == 186
    assert plan.total_unsupported_schema_field_count == 0

    for table in plan.tables:
        total_count, non_primary_count = EXPECTED_TABLE_COUNTS[table.key]
        assert table.total_field_count == total_count
        assert table.non_primary_field_count == non_primary_count
        assert table.supported_field_count == non_primary_count
        assert table.unsupported_field_count == 0
        assert table.primary_binding.logical_field_name == "technical_key"
        assert table.primary_binding.logical_type == "text"
        assert table.primary_binding.verified_api_type == 1
        assert table.primary_binding.required_existing_primary_count == 1
        assert table.primary_binding.create_payload is None
        assert "technical_key" not in tuple(field.name for field in table.non_primary_fields)
        assert table.stale_record_policy == "fail_before_write"
        assert table.manual_view_status == FEISHU_V2_MANUAL_VIEW_STATUS
        assert table.manual_dashboard_status == FEISHU_V2_MANUAL_DASHBOARD_STATUS
        assert table.identity_specs == next(
            expected.identity_specs
            for expected in build_feishu_business_delivery_contract().tables
            if expected.key == table.key
        )


def test_plan_fields_preserve_phase_a_order_and_verified_api_properties() -> None:
    contract = build_feishu_business_delivery_contract()
    plan = build_feishu_v2_schema_plan()

    for expected_table, planned_table in zip(contract.tables, plan.tables, strict=True):
        expected_fields = tuple(
            field for field in expected_table.fields if not field.is_primary_technical_key
        )
        assert tuple(field.name for field in planned_table.non_primary_fields) == tuple(
            field.name for field in expected_fields
        )
        assert tuple(field.display_order for field in planned_table.non_primary_fields) == tuple(
            field.display_order for field in expected_fields
        )
        for expected_field, planned_field in zip(
            expected_fields, planned_table.non_primary_fields, strict=True
        ):
            expected_api_type = {
                "text": 1,
                "number": 2,
                "date": 5,
                "date-time": 5,
                "checkbox": 7,
            }[expected_field.logical_type]
            assert planned_field.logical_type == expected_field.logical_type
            assert planned_field.verified_api_type == expected_api_type
            assert planned_field.ui_type is None
            if expected_field.logical_type == "number":
                assert planned_field.property == {"formatter": expected_field.formatter}
                assert planned_field.formatter == expected_field.formatter
                assert planned_field.auto_fill is None
            elif expected_field.logical_type in {"date", "date-time"}:
                assert planned_field.property == {
                    "date_formatter": expected_field.formatter,
                    "auto_fill": False,
                }
                assert planned_field.auto_fill is False
            else:
                assert planned_field.property is None
                assert planned_field.formatter is None
                assert planned_field.auto_fill is None


def test_plan_is_frozen_and_does_not_expose_create_payloads() -> None:
    plan = build_feishu_v2_schema_plan()
    number_field = next(
        field
        for table in plan.tables
        for field in table.non_primary_fields
        if field.logical_type == "number"
    )

    with pytest.raises(FrozenInstanceError):
        plan.tables[0].key = "changed"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        number_field.name = "changed"  # type: ignore[misc]
    assert isinstance(number_field.property, MappingProxyType)
    with pytest.raises(TypeError):
        number_field.property["formatter"] = "changed"  # type: ignore[index]
    assert not hasattr(number_field, "api_payload")


def test_unsupported_capabilities_are_stable_and_have_boundaries() -> None:
    plan = build_feishu_v2_schema_plan()
    contract = build_feishu_business_delivery_contract()

    assert plan.unsupported_capability_codes == EXPECTED_CAPABILITY_CODES
    assert plan.unsupported_capability_count == len(EXPECTED_CAPABILITY_CODES)
    for capability in plan.unsupported_capabilities:
        assert capability.code
        assert capability.status
        assert capability.reason
        assert capability.owning_later_phase
    assert {capability.status for capability in plan.unsupported_capabilities} == {
        "manual_or_deferred",
        "reference_only",
        "reference_observed_not_accepted",
        "deferred",
    }
    covered_entries = tuple(
        entry
        for capability in plan.unsupported_capabilities
        for entry in capability.covered_api_support_entries
    )
    expected_entries = tuple(
        (status, entry)
        for status, entries in contract.api_support_matrix.items()
        if status != "already_verified_current_repository"
        for entry in entries
    )
    assert len(covered_entries) == len(set(covered_entries))
    assert set(covered_entries) == set(expected_entries)
    for capability in plan.unsupported_capabilities:
        assert capability.covered_api_support_entries == FEISHU_V2_CAPABILITY_API_COVERAGE[
            capability.code
        ]


def test_plan_uses_exact_phase_a_dashboard_and_card_statuses() -> None:
    plan = build_feishu_v2_schema_plan()

    assert plan.dashboard_setup_status == FEISHU_DASHBOARD_SETUP_STATUS
    assert plan.manual_dashboard_status == FEISHU_V2_MANUAL_DASHBOARD_STATUS
    assert plan.notification_card_implementation_status == FEISHU_NOTIFICATION_CARD_STATUS
    assert plan.notification_card_status == FEISHU_V2_NOTIFICATION_CARD_STATUS


def test_plan_flags_are_all_disabled_and_repeated_builds_are_equal() -> None:
    first = build_feishu_v2_schema_plan()
    second = build_feishu_v2_schema_plan()

    assert first == second
    assert first.config_accessed is False
    assert first.credentials_accessed is False
    assert first.network_accessed is False
    assert first.database_accessed is False
    assert first.file_writes is False
    assert first.runtime_target_identifiers_present is False
    assert first.stale_record_policy_summary == tuple(
        (table.key, "fail_before_write") for table in first.tables
    )
    assert format_feishu_v2_schema_plan_only(first) == format_feishu_v2_schema_plan_only(second)


def test_supplied_contract_schema_plan_matches_the_no_argument_output() -> None:
    contract = build_feishu_business_delivery_contract()

    assert build_feishu_v2_schema_plan(contract=contract) == build_feishu_v2_schema_plan()


def test_supplied_contract_schema_build_and_validation_do_not_rebuild_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract = build_feishu_business_delivery_contract()
    plan = build_feishu_v2_schema_plan(contract=contract)
    contract_calls = 0

    def unexpected_contract_builder() -> object:
        nonlocal contract_calls
        contract_calls += 1
        raise AssertionError("supplied schema contract was rebuilt")

    monkeypatch.setattr(
        business_schema_module,
        "build_feishu_business_delivery_contract",
        unexpected_contract_builder,
    )

    assert build_feishu_v2_schema_plan(contract=contract) == plan
    assert validate_feishu_v2_schema_plan(plan, contract=contract) == plan
    assert contract_calls == 0


def test_no_argument_schema_plan_build_constructs_one_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract_calls = 0
    original_builder = business_schema_module.build_feishu_business_delivery_contract

    def counted_contract_builder() -> object:
        nonlocal contract_calls
        contract_calls += 1
        return original_builder()

    monkeypatch.setattr(
        business_schema_module,
        "build_feishu_business_delivery_contract",
        counted_contract_builder,
    )

    assert business_schema_module.build_feishu_v2_schema_plan().table_count == 5
    assert contract_calls == 1


def test_no_argument_schema_plan_validation_constructs_one_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = build_feishu_v2_schema_plan()
    contract_calls = 0
    original_builder = business_schema_module.build_feishu_business_delivery_contract

    def counted_contract_builder() -> object:
        nonlocal contract_calls
        contract_calls += 1
        return original_builder()

    monkeypatch.setattr(
        business_schema_module,
        "build_feishu_business_delivery_contract",
        counted_contract_builder,
    )

    assert business_schema_module.validate_feishu_v2_schema_plan(plan) == plan
    assert contract_calls == 1


def test_plan_builder_does_not_construct_config_client_database_or_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object, **kwargs: object) -> object:
        raise AssertionError("pure V2 schema plan crossed a disabled boundary")

    monkeypatch.setattr("src.config.AppConfig", fail)
    monkeypatch.setattr("src.feishu.client.FeishuClient", fail)
    monkeypatch.setattr("duckdb.connect", fail)
    monkeypatch.setattr("builtins.open", fail)

    plan = build_feishu_v2_schema_plan()
    assert plan.table_count == 5
    assert plan.config_accessed is False


def test_validate_rejects_mutated_aggregate_and_capability_metadata() -> None:
    plan = build_feishu_v2_schema_plan()
    invalid_aggregate: FeishuV2SchemaPlan = replace(
        plan,
        total_non_primary_field_count=0,
    )
    with pytest.raises(FeishuSchemaValidationError):
        validate_feishu_v2_schema_plan(invalid_aggregate)

    invalid_capabilities = replace(
        plan,
        unsupported_capabilities=plan.unsupported_capabilities[:-1],
    )
    with pytest.raises(FeishuSchemaValidationError):
        validate_feishu_v2_schema_plan(invalid_capabilities)


def test_validate_rejects_mutated_identity_specs() -> None:
    plan = build_feishu_v2_schema_plan()
    first_table = plan.tables[0]
    invalid_table = replace(first_table, identity_specs=first_table.identity_specs[:-1])
    invalid_plan = replace(plan, tables=(invalid_table, *plan.tables[1:]))

    with pytest.raises(FeishuSchemaValidationError):
        validate_feishu_v2_schema_plan(invalid_plan)


def test_plan_rejects_mutated_phase_a_api_support_matrix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract = build_feishu_business_delivery_contract()
    matrix = dict(contract.api_support_matrix)
    matrix["reference_observed_not_yet_accepted"] = (
        *matrix["reference_observed_not_yet_accepted"],
        "invented capability",
    )

    def mutated_contract() -> object:
        return replace(contract, api_support_matrix=matrix)

    monkeypatch.setattr(
        business_schema_module,
        "build_feishu_business_delivery_contract",
        mutated_contract,
    )
    with pytest.raises(FeishuSchemaValidationError):
        build_feishu_v2_schema_plan()

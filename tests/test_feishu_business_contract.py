"""Focused tests for the immutable FEISHU-004 Phase A registry."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import pytest

from src.feishu import (
    ALLOWED_FEISHU_SOURCE_TABLES,
    CANONICAL_BUSINESS_TABLES,
    CANONICAL_DASHBOARD_NAMES,
    CANONICAL_NOTIFICATION_CARD_KEY,
    CANONICAL_ROLE_KEYS,
    CATEGORY_FIT_IDENTITY_FIELDS,
    CATEGORY_FIT_RECORD_IDENTITY_FIELDS,
    DATA_QUALITY_STATUS_IDENTITY_FIELDS,
    FEISHU_BUSINESS_CONTRACT_VERSION,
    FEISHU_DASHBOARD_SETUP_STATUS,
    FEISHU_DATA_QUALITY_CODES,
    FEISHU_DATA_QUALITY_STATUS_SPECS,
    FEISHU_DOWNLOADS_FORMATTER,
    FEISHU_METRIC_DEFINITION_SPECS,
    FEISHU_NOTIFICATION_CARD_STATUS,
    FEISHU_OBSERVABLE_REVENUE_FORMATTER,
    FEISHU_OPERATIONAL_WRITE_BATCH_SIZE,
    FEISHU_QUALITY_COUNT_BOUNDS_RULE,
    FEISHU_QUALITY_COVERAGE_RULE,
    FEISHU_QUALITY_STATUS_RULES,
    FEISHU_RATIO_FORMATTER,
    FEISHU_REQUIRED_METRIC_CODES,
    FEISHU_SOURCE_FIELD_REGISTRY,
    FEISHU_SOURCE_MODEL_REGISTRY,
    FEISHU_TYPED_SOURCE_FIELD_REGISTRY,
    METRIC_DEFINITION_IDENTITY_FIELDS,
    MIGRATION_HYPOTHESIS_IDENTITY_FIELDS,
    MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS,
    REPRESENTATIVE_GAME_MANAGED_KEY_FIELDS,
    THEME_DECISION_OVERVIEW_IDENTITY_FIELDS,
    THEME_MONTHLY_HISTORY_IDENTITY_FIELDS,
    FeishuBusinessDeliveryContract,
    FeishuBusinessFieldSourceSpec,
    FeishuNotificationCardFieldSpec,
    FeishuSortSpec,
    build_feishu_business_delivery_contract,
    validate_feishu_business_delivery_contract,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _invalid_contract_with_table(
    table_index: int, **changes: object
) -> FeishuBusinessDeliveryContract:
    contract = build_feishu_business_delivery_contract()
    tables = list(contract.tables)
    tables[table_index] = replace(tables[table_index], **changes)
    return replace(contract, tables=tuple(tables))


def test_contract_version_and_canonical_collections_are_frozen() -> None:
    contract = build_feishu_business_delivery_contract()

    assert contract.contract_version == FEISHU_BUSINESS_CONTRACT_VERSION == "FEISHU004_V1"
    assert tuple((table.key, table.name) for table in contract.tables) == CANONICAL_BUSINESS_TABLES
    assert tuple(dashboard.name for dashboard in contract.dashboards) == CANONICAL_DASHBOARD_NAMES
    assert tuple(role.key for role in contract.role_views) == CANONICAL_ROLE_KEYS
    assert contract.notification_card.key == CANONICAL_NOTIFICATION_CARD_KEY
    assert len(contract.notification_cards) == 1


def test_repeated_builds_are_equal_and_immutable() -> None:
    first = build_feishu_business_delivery_contract()
    second = build_feishu_business_delivery_contract()

    assert first == second
    assert first.tables == second.tables
    assert isinstance(first.api_support_matrix, MappingProxyType)
    assert isinstance(first.tables, tuple)
    assert isinstance(first.configuration_keys, tuple)
    with pytest.raises(TypeError):
        first.api_support_matrix["new"] = ("value",)  # type: ignore[index]
    with pytest.raises(AttributeError):
        first.tables.append(first.tables[0])  # type: ignore[attr-defined]
    with pytest.raises(AttributeError):
        first.tables[0].fields.append(first.tables[0].fields[0])  # type: ignore[attr-defined]


def test_tables_have_unique_keys_fields_contiguous_orders_and_one_primary_field() -> None:
    contract = build_feishu_business_delivery_contract()

    assert len({table.key for table in contract.tables}) == 5
    for table in contract.tables:
        assert len({field.name for field in table.fields}) == len(table.fields)
        assert [field.display_order for field in table.fields] == list(
            range(1, len(table.fields) + 1)
        )
        assert sum(field.is_primary_technical_key for field in table.fields) == 1
        assert table.source_tables
        assert set(table.source_tables).issubset(ALLOWED_FEISHU_SOURCE_TABLES)
        assert table.source_models


def test_validator_rejects_invented_source_table() -> None:
    contract = build_feishu_business_delivery_contract()
    table = contract.tables[0]
    fields = list(table.fields)
    fields[1] = replace(fields[1], source_table="invented_table")
    invalid = replace(contract, tables=(replace(table, fields=tuple(fields)), *contract.tables[1:]))

    with pytest.raises(ValueError, match="source table"):
        validate_feishu_business_delivery_contract(invalid)


def test_validator_rejects_duplicate_fields_and_display_orders() -> None:
    contract = build_feishu_business_delivery_contract()
    table = contract.tables[0]

    duplicate_name = replace(table.fields[1], name=table.fields[0].name)
    duplicate_name_contract = _invalid_contract_with_table(
        0,
        fields=(table.fields[0], duplicate_name, *table.fields[2:]),
    )
    with pytest.raises(ValueError, match="field names"):
        validate_feishu_business_delivery_contract(duplicate_name_contract)

    duplicate_order = replace(table.fields[1], display_order=table.fields[0].display_order)
    duplicate_order_contract = _invalid_contract_with_table(
        0,
        fields=(table.fields[0], duplicate_order, *table.fields[2:]),
    )
    with pytest.raises(ValueError, match="display orders"):
        validate_feishu_business_delivery_contract(duplicate_order_contract)


def test_validator_rejects_missing_source_definition_and_null_semantics() -> None:
    contract = build_feishu_business_delivery_contract()
    table = contract.tables[0]

    missing_source = replace(table.fields[1], source_field=None, derivation=None)
    invalid_source = _invalid_contract_with_table(
        0,
        fields=(table.fields[0], missing_source, *table.fields[2:]),
    )
    with pytest.raises(ValueError, match="source definition"):
        validate_feishu_business_delivery_contract(invalid_source)

    missing_null = replace(table.fields[1], null_semantics="")
    invalid_null = _invalid_contract_with_table(
        0,
        fields=(table.fields[0], missing_null, *table.fields[2:]),
    )
    with pytest.raises(ValueError, match="NULL semantics"):
        validate_feishu_business_delivery_contract(invalid_null)


def test_phase_a_statuses_and_batch_default_are_exact() -> None:
    contract = build_feishu_business_delivery_contract()

    assert all(
        dashboard.setup_status == FEISHU_DASHBOARD_SETUP_STATUS for dashboard in contract.dashboards
    )
    assert contract.notification_card.implementation_status == FEISHU_NOTIFICATION_CARD_STATUS
    batch = next(
        key for key in contract.configuration_keys if key.name.endswith("WRITE_BATCH_SIZE")
    )
    assert batch.default_value == FEISHU_OPERATIONAL_WRITE_BATCH_SIZE == 100


def test_two_record_type_tables_are_explicitly_distinguishable() -> None:
    contract = build_feishu_business_delivery_contract()

    subgenre = next(table for table in contract.tables if table.key == "theme_subgenre_fit")
    quality = next(
        table for table in contract.tables if table.key == "metric_definitions_data_quality"
    )
    assert subgenre.record_types == ("category_fit", "migration_hypothesis")
    assert quality.record_types == ("metric_definition", "data_quality_status")
    assert any(field.name == "record_type" for field in subgenre.fields)
    assert any(field.name == "record_type" for field in quality.fields)


def test_guardrails_and_source_contracts_are_explicit() -> None:
    contract = build_feishu_business_delivery_contract()
    guardrails = " ".join(contract.interpretation_guardrails).lower()
    document = (REPOSITORY_ROOT / "docs/FEISHU_V2.md").read_text(encoding="utf-8").lower()

    assert "product greenlight" in guardrails
    assert "non-forecast" in guardrails
    assert "null" in guardrails and "observed zero" in guardrails
    assert "observable revenue" in guardrails
    assert "opaque score" in guardrails
    assert "does not claim product greenlight" in document
    assert "non-forecast" in document
    assert "null" in document and "observed zero" in document
    assert "observable revenue (usd)" in document
    assert "apps script" not in document
    assert "no field maps directly from raw" in document
    assert "sensor tower json" in document

    for table in contract.tables:
        assert table.source_models
        assert table.source_tables
        for field in table.fields:
            assert field.source_table in ALLOWED_FEISHU_SOURCE_TABLES
            assert field.source_definition
            assert "sensor tower" not in field.source_definition.lower()
            assert "custom_fields" not in field.source_definition.lower()


def test_representative_metadata_limit_and_no_opaque_v2_score() -> None:
    contract = build_feishu_business_delivery_contract()
    representative = next(
        table for table in contract.tables if table.key == "representative_game_evidence"
    )
    history = next(table for table in contract.tables if table.key == "theme_monthly_history")

    store_url = next(field for field in representative.fields if field.name == "store_url")
    assert "unavailable" in store_url.derivation.lower()  # type: ignore[union-attr]
    assert "legacy_6m_momentum_score" in {field.name for field in history.fields}
    assert not any(
        "investment" in field.name.lower() or "v2_score" in field.name.lower()
        for field in history.fields
    )


def test_notification_card_uses_existing_fields_and_explicit_url_configuration() -> None:
    card = build_feishu_business_delivery_contract().notification_card

    assert card.presentation_url_configuration_key == "APP_FEISHU_V2_PRESENTATION_URL"
    assert "attention_items" in card.required_fields
    assert "generated_at" in card.required_fields
    assert any("existing" in limitation.lower() for limitation in card.limitations)
    assert any("no new score" in item.lower() for item in card.limitations)


def _table(contract: FeishuBusinessDeliveryContract, key: str):
    return next(table for table in contract.tables if table.key == key)


def _replace_table_field(
    contract: FeishuBusinessDeliveryContract,
    table_key: str,
    field_name: str,
    **changes: object,
) -> FeishuBusinessDeliveryContract:
    tables = list(contract.tables)
    index = next(index for index, table in enumerate(tables) if table.key == table_key)
    table = tables[index]
    fields = list(table.fields)
    field_index = next(index for index, field in enumerate(fields) if field.name == field_name)
    fields[field_index] = replace(fields[field_index], **changes)
    tables[index] = replace(table, fields=tuple(fields))
    return replace(contract, tables=tuple(tables))


def test_logical_types_and_verified_formatters_are_exact() -> None:
    contract = build_feishu_business_delivery_contract()
    fields = [field for table in contract.tables for field in table.fields]

    assert {field.logical_type for field in fields} == {
        "text",
        "number",
        "date",
        "date-time",
        "checkbox",
    }
    assert all(
        field.formatter == "yyyy/MM/dd"
        for field in fields
        if field.logical_type == "date"
    )
    assert all(
        field.formatter == "yyyy-MM-dd HH:mm"
        for field in fields
        if field.logical_type == "date-time"
    )

    history = _table(contract, "theme_monthly_history")
    contribution_formatters = {
        field.name: field.formatter
        for field in history.fields
        if "contribution" in field.name
    }
    assert contribution_formatters == {
        "downloads_continuing_contribution": FEISHU_DOWNLOADS_FORMATTER,
        "downloads_theme_entry_contribution": FEISHU_DOWNLOADS_FORMATTER,
        "downloads_theme_exit_contribution": FEISHU_DOWNLOADS_FORMATTER,
        "observable_revenue_continuing_contribution": FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        "observable_revenue_theme_entry_contribution": FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        "observable_revenue_theme_exit_contribution": FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        "downloads_market_new_entry_positive_contribution_share": FEISHU_RATIO_FORMATTER,
        "downloads_continuing_positive_contribution_share": FEISHU_RATIO_FORMATTER,
        "downloads_top_10_positive_contribution_share": FEISHU_RATIO_FORMATTER,
        "observable_revenue_market_new_entry_positive_contribution_share": FEISHU_RATIO_FORMATTER,
        "observable_revenue_continuing_positive_contribution_share": FEISHU_RATIO_FORMATTER,
        "observable_revenue_top_10_positive_contribution_share": FEISHU_RATIO_FORMATTER,
    }
    assert (
        next(field for field in history.fields if field.name == "downloads_sum").formatter
        == "1,000.00"
    )
    assert (
        next(
            field for field in history.fields if field.name == "observable_revenue_usd_sum"
        ).formatter
        == "$0.00"
    )


@pytest.mark.parametrize(
    ("table_key", "field_name", "changes", "message"),
    (
        ("theme_decision_overview", "calculated_at", {"logical_type": "datetime"}, "logical type"),
        ("theme_decision_overview", "period_start", {"formatter": "MM-dd"}, "must use"),
        (
            "theme_decision_overview",
            "calculated_at",
            {"formatter": "yyyy-MM-dd HH:mm:ss"},
            "must use",
        ),
        (
            "theme_monthly_history",
            "downloads_continuing_contribution",
            {"formatter": FEISHU_RATIO_FORMATTER},
            "incompatible",
        ),
    ),
)
def test_validator_rejects_incompatible_logical_types_and_formatters(
    table_key: str,
    field_name: str,
    changes: dict[str, object],
    message: str,
) -> None:
    invalid = _replace_table_field(
        build_feishu_business_delivery_contract(), table_key, field_name, **changes
    )

    with pytest.raises(ValueError, match=message):
        validate_feishu_business_delivery_contract(invalid)


def test_exact_identity_tuples_are_frozen_for_all_business_rows() -> None:
    contract = build_feishu_business_delivery_contract()

    assert THEME_DECISION_OVERVIEW_IDENTITY_FIELDS == (
        "scope_name",
        "cadence",
        "period_start",
        "period_end",
        "game_theme",
    )
    assert THEME_MONTHLY_HISTORY_IDENTITY_FIELDS == THEME_DECISION_OVERVIEW_IDENTITY_FIELDS
    assert REPRESENTATIVE_GAME_MANAGED_KEY_FIELDS == (
        *THEME_MONTHLY_HISTORY_IDENTITY_FIELDS,
        "evidence_type",
        "evidence_rank",
    )
    assert CATEGORY_FIT_IDENTITY_FIELDS[-1] == "game_subgenre"
    assert MIGRATION_HYPOTHESIS_IDENTITY_FIELDS[-2:] == (
        "validated_source_game_subgenre",
        "target_observed_game_subgenre",
    )
    assert METRIC_DEFINITION_IDENTITY_FIELDS == (
        "record_type",
        "metric_code",
        "policy_or_contract_version",
    )
    assert DATA_QUALITY_STATUS_IDENTITY_FIELDS == (
        "record_type",
        "scope_name",
        "cadence",
        "covered_month_or_range",
        "quality_code",
    )

    overview = _table(contract, "theme_decision_overview")
    representative = _table(contract, "representative_game_evidence")
    assert "ThemeDecisionSummary.identity" in overview.record_identity
    assert "child identities are not key components" in overview.technical_key_strategy
    assert "source_app_id" not in representative.technical_key_strategy
    assert "unified_app_id" not in representative.technical_key_strategy


def test_record_type_source_specs_are_exact_and_traceable() -> None:
    contract = build_feishu_business_delivery_contract()
    subgenre = _table(contract, "theme_subgenre_fit")

    for field_name in (
        "scope_name",
        "cadence",
        "period_start",
        "period_end",
        "game_theme",
        "decision_policy_version",
        "calculated_at",
    ):
        field = next(field for field in subgenre.fields if field.name == field_name)
        source_by_record_type = {
            spec.record_type: spec.source_table for spec in field.source_specs
        }
        assert source_by_record_type == {
            "category_fit": "theme_category_fit_assessments",
            "migration_hypothesis": "theme_migration_hypotheses",
        }

    quality = _table(contract, "metric_definitions_data_quality")
    metric_code = next(field for field in quality.fields if field.name == "metric_code")
    quality_code = next(field for field in quality.fields if field.name == "quality_code")
    assert metric_code.source_specs[0].source_table == "feishu_metric_definition_registry"
    assert quality_code.source_specs[0].source_table == "monthly_market_totals"
    assert quality_code.source_specs[0].derivation_code == "quality_code_from_monthly_totals"


def test_exact_typed_source_registry_rejects_all_four_invalid_source_shapes() -> None:
    contract = build_feishu_business_delivery_contract()
    invented_spec = FeishuBusinessFieldSourceSpec(
        source_table="theme_monthly_metrics",
        source_field="invented_source_field",
    )
    invented = _replace_table_field(
        contract,
        "theme_monthly_history",
        "product_count",
        source_field="invented_source_field",
        source_specs=(invented_spec,),
    )
    with pytest.raises(ValueError, match="unsupported source field"):
        validate_feishu_business_delivery_contract(invented)

    undeclared_spec = FeishuBusinessFieldSourceSpec(
        source_table="theme_decision_summaries",
        source_field="product_count",
    )
    undeclared = _replace_table_field(
        contract,
        "theme_monthly_history",
        "product_count",
        source_table="theme_decision_summaries",
        source_specs=(undeclared_spec,),
    )
    with pytest.raises(ValueError, match="not declared"):
        validate_feishu_business_delivery_contract(undeclared)

    foreign_model_spec = FeishuBusinessFieldSourceSpec(
        source_table="theme_monthly_metrics",
        source_field="theme_present_count",
    )
    foreign_model = _replace_table_field(
        contract,
        "theme_monthly_history",
        "product_count",
        source_field="theme_present_count",
        source_specs=(foreign_model_spec,),
    )
    with pytest.raises(ValueError, match="unsupported source field"):
        validate_feishu_business_delivery_contract(foreign_model)

    subgenre = _table(contract, "theme_subgenre_fit")
    scope_name = next(field for field in subgenre.fields if field.name == "scope_name")
    missing_record_type = _replace_table_field(
        contract,
        "theme_subgenre_fit",
        "scope_name",
        source_specs=(scope_name.source_specs[0],),
    )
    with pytest.raises(ValueError, match="every applicable record type"):
        validate_feishu_business_delivery_contract(missing_record_type)

    wrong_record_type_table = _replace_table_field(
        contract,
        "theme_subgenre_fit",
        "scope_name",
        source_specs=(
            scope_name.source_specs[0],
            replace(
                scope_name.source_specs[1],
                source_table="theme_category_fit_assessments",
            ),
        ),
    )
    with pytest.raises(ValueError, match="wrong for record type"):
        validate_feishu_business_delivery_contract(wrong_record_type_table)

    assert "product_count" in FEISHU_TYPED_SOURCE_FIELD_REGISTRY["theme_monthly_metrics"]
    assert "theme_present_count" not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY["theme_monthly_metrics"]
    assert "metric_code" in FEISHU_SOURCE_FIELD_REGISTRY["feishu_metric_definition_registry"]
    assert (
        FEISHU_SOURCE_MODEL_REGISTRY["feishu_metric_definition_registry"].__name__
        == "FeishuMetricDefinitionSpec"
    )


@pytest.mark.parametrize(
    "attribute",
    ("visible_fields", "hidden_technical_fields", "required_filters", "required_sort", "groupings"),
)
def test_role_view_field_references_must_exist(attribute: str) -> None:
    contract = build_feishu_business_delivery_contract()
    roles = list(contract.role_views)
    role_index = next(
        index for index, role in enumerate(roles) if role.key == "market_intelligence"
    )
    role = roles[role_index]
    values = dict(
        visible_fields=role.visible_fields,
        hidden_technical_fields=role.hidden_technical_fields,
        required_filters=role.required_filters,
        required_sort=role.required_sort,
        groupings=role.groupings,
    )
    values[attribute] = ("missing_field",)
    roles[role_index] = replace(role, **values)

    with pytest.raises(ValueError, match="missing field|disagree"):
        validate_feishu_business_delivery_contract(replace(contract, role_views=tuple(roles)))


def test_table_references_history_population_and_timestamps_are_frozen() -> None:
    contract = build_feishu_business_delivery_contract()
    history = _table(contract, "theme_monthly_history")

    assert history.population_anchor == "theme_metrics"
    assert history.population_anchor_source_table == "theme_monthly_metrics"
    assert {join.source_table for join in history.join_contracts} == {
        "monthly_market_totals",
        "theme_market_structure_metrics",
        "theme_growth_source_metrics",
        "theme_model_summaries",
        "theme_trend_scores",
        "theme_monetization_observability_metrics",
    }
    assert all(join.join_type == "left" for join in history.join_contracts)
    assert all(join.optional_evidence for join in history.join_contracts)
    assert {timestamp.source_family for timestamp in history.source_timestamp_provenance} == {
        "theme_metrics",
        "monthly_market_totals",
        "market_structure",
        "growth_source",
        "model_summary",
        "trend_score",
        "monetization_observability",
    }


def test_data_quality_codes_and_formulas_are_exact() -> None:
    assert FEISHU_DATA_QUALITY_CODES == (
        "theme_classification_coverage",
        "metadata_coverage",
        "downloads_coverage",
        "observable_revenue_coverage",
    )
    expected_observed = {
        "theme_classification_coverage": "theme_present_count",
        "metadata_coverage": "metadata_coverage_count",
        "downloads_coverage": "units_absolute_coverage_count",
        "observable_revenue_coverage": "revenue_absolute_coverage_count",
    }
    for spec in FEISHU_DATA_QUALITY_STATUS_SPECS:
        assert spec.source_table == "monthly_market_totals"
        assert spec.expected_count_source_field == "snapshot_count"
        assert spec.observed_count_source_field == expected_observed[spec.quality_code]
        assert spec.coverage_derivation_code == "quality_coverage_ratio_from_counts"
        assert spec.status_derivation_code == "quality_status_from_counts"
        assert spec.allowed_status_values == ("complete", "partial", "unavailable")
        assert spec.count_bounds_rule == FEISHU_QUALITY_COUNT_BOUNDS_RULE
        assert spec.coverage_rule == FEISHU_QUALITY_COVERAGE_RULE
        assert spec.status_rules == FEISHU_QUALITY_STATUS_RULES
        assert spec.affected_source_or_metric
        assert "1000" in spec.limitation


def test_risk_is_not_attributed_to_horizon_and_order_contracts_are_exact() -> None:
    contract = build_feishu_business_delivery_contract()
    dashboard = next(
        dashboard
        for dashboard in contract.dashboards
        if dashboard.key == "project_launch_window"
    )
    assert all(
        "risk severity by horizon" not in value.lower()
        for value in dashboard.required_charts_or_grouped_summaries
    )
    assert (
        dashboard.required_charts_or_grouped_summaries[-1]
        == "risk severity distribution by theme/month"
    )

    assert contract.notification_card.attention_list_sort == (
        "recommendation",
        "confidence",
        "highest_risk_severity",
        "game_theme",
    )
    assert contract.notification_card.attention_list_max_items == 5
    assert "no new score" in " ".join(contract.notification_card.limitations).lower()
    assert len(contract.notification_card.attention_list_sort_specs) == 4

    for table in contract.tables:
        assert (
            tuple(spec.field_name for spec in table.stable_sort_specs)
            == table.stable_sort_fields
        )
        assert all(isinstance(spec, FeishuSortSpec) for spec in table.stable_sort_specs)


def test_executable_identity_sort_and_stale_policies_are_frozen() -> None:
    contract = build_feishu_business_delivery_contract()
    subgenre = _table(contract, "theme_subgenre_fit")
    quality = _table(contract, "metric_definitions_data_quality")

    assert tuple(identity.identity_fields for identity in subgenre.identity_specs) == (
        CATEGORY_FIT_RECORD_IDENTITY_FIELDS,
        MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS,
    )
    assert tuple(identity.identity_fields for identity in quality.identity_specs) == (
        METRIC_DEFINITION_IDENTITY_FIELDS,
        DATA_QUALITY_STATUS_IDENTITY_FIELDS,
    )
    assert all(table.stale_record_policy == "fail_before_write" for table in contract.tables)
    assert all(
        spec.order_reference != "lexical_ascending"
        for table in contract.tables
        for spec in table.stable_sort_specs
    )
    assert all(
        spec.null_placement in {"first", "last", "not_applicable"}
        for table in contract.tables
        for spec in table.stable_sort_specs
    )
    assert next(
        spec for spec in subgenre.stable_sort_specs if spec.field_name == "record_type"
    ).order_reference == "subgenre_record_type_display_order"
    assert next(
        spec for spec in quality.stable_sort_specs if spec.field_name == "record_type"
    ).order_reference == "quality_record_type_display_order"


def test_scalar_risk_fields_replace_serialized_risk_sorting() -> None:
    contract = build_feishu_business_delivery_contract()
    overview = _table(contract, "theme_decision_overview")
    risk_fields = {field.name for field in overview.fields}
    assert {"highest_risk_severity", "high_severity_risk_count"}.issubset(risk_fields)
    operations = next(role for role in contract.role_views if role.key == "operations")
    assert "highest_risk_severity" in operations.required_filters
    assert "highest_risk_severity" in operations.required_sort
    assert "risk_severities" not in operations.required_filters
    assert "risk_severities" not in operations.required_sort
    assert "risk_severities" not in contract.notification_card.attention_list_sort


def test_metric_registry_has_exact_machine_readable_code_set() -> None:
    contract = build_feishu_business_delivery_contract()
    specs = contract.metric_definition_specs
    assert tuple(spec.metric_code for spec in specs) == FEISHU_REQUIRED_METRIC_CODES
    assert len(specs) == 32
    for spec in specs:
        assert spec.definition
        assert spec.role_visibility
        assert set(spec.role_visibility).issubset(set(CANONICAL_ROLE_KEYS))
        assert spec.technical_source_fields
        assert spec.unit
        assert spec.null_meaning
        assert spec.known_limitation
    assert not any("investment" in spec.metric_code.lower() for spec in specs)


def test_derivation_inputs_and_horizons_are_explicit() -> None:
    contract = build_feishu_business_delivery_contract()
    overview = _table(contract, "theme_decision_overview")
    technical_key = next(field for field in overview.fields if field.name == "technical_key")
    assert technical_key.source_specs[0].source_fields == THEME_DECISION_OVERVIEW_IDENTITY_FIELDS
    assert technical_key.source_specs[0].parameters == (
        ("identity_source", "theme_decision_overview"),
    )
    for horizon, suffix in ((1, "t_plus_1"), (2, "t_plus_2"), (3, "t_plus_3")):
        evidence = next(
            field for field in overview.fields if field.name == f"{suffix}_evidence_state"
        )
        assert evidence.source_specs[0].source_fields == ("evidence_state",)
        assert evidence.source_specs[0].parameters == (("horizon_months", horizon),)
    highest = next(field for field in overview.fields if field.name == "highest_risk_severity")
    count = next(field for field in overview.fields if field.name == "high_severity_risk_count")
    assert highest.source_specs[0].source_fields == ("severity",)
    assert count.source_specs[0].source_fields == ("severity",)


def test_notification_card_field_registry_is_exact_and_typed() -> None:
    card = build_feishu_business_delivery_contract().notification_card
    assert all(isinstance(field, FeishuNotificationCardFieldSpec) for field in card.field_specs)
    assert tuple(field.field_name for field in card.field_specs) == card.required_fields
    attention = next(field for field in card.field_specs if field.field_name == "attention_items")
    assert attention.source_fields == (
        "recommendation",
        "confidence",
        "highest_risk_severity",
        "game_theme",
    )
    assert card.attention_list_max_items == 5
    assert "high_severity_risk_count > 0" in card.attention_list_inclusion_rule


def test_validator_rejects_wrong_record_order() -> None:
    contract = build_feishu_business_delivery_contract()
    table = _table(contract, "theme_subgenre_fit")
    sort_specs = list(table.stable_sort_specs)
    index = next(index for index, spec in enumerate(sort_specs) if spec.field_name == "record_type")
    sort_specs[index] = replace(
        sort_specs[index], order_reference="category_fit_state_display_order"
    )
    invalid = replace(
        contract,
        tables=tuple(
            replace(candidate, stable_sort_specs=tuple(sort_specs))
            if candidate.key == table.key
            else candidate
            for candidate in contract.tables
        ),
    )
    with pytest.raises(ValueError, match="incompatible|record-type order"):
        validate_feishu_business_delivery_contract(invalid)


def test_validator_rejects_list_valued_risk_scalar_sort() -> None:
    contract = build_feishu_business_delivery_contract()
    roles = list(contract.role_views)
    index = next(index for index, role in enumerate(roles) if role.key == "operations")
    role = roles[index]
    roles[index] = replace(
        role,
        required_sort=("period_start", "risk_severities", "game_theme"),
        sort_specs=(
            role.sort_specs[0],
            FeishuSortSpec(
                "risk_severities",
                order_reference="risk_severity_display_order",
                null_placement="last",
            ),
            role.sort_specs[2],
        ),
    )
    with pytest.raises(ValueError, match="list-valued"):
        validate_feishu_business_delivery_contract(replace(contract, role_views=tuple(roles)))


def test_validator_rejects_missing_quality_status_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    import src.feishu.business_contract as contract_module

    contract = build_feishu_business_delivery_contract()
    first = FEISHU_DATA_QUALITY_STATUS_SPECS[0]
    monkeypatch.setattr(
        contract_module,
        "FEISHU_DATA_QUALITY_STATUS_SPECS",
        (replace(first, status_rules=()), *FEISHU_DATA_QUALITY_STATUS_SPECS[1:]),
    )
    with pytest.raises(ValueError, match="status rules"):
        validate_feishu_business_delivery_contract(contract)


def test_validator_rejects_missing_metric_definition(monkeypatch: pytest.MonkeyPatch) -> None:
    import src.feishu.business_contract as contract_module

    contract = build_feishu_business_delivery_contract()
    monkeypatch.setattr(
        contract_module,
        "FEISHU_METRIC_DEFINITION_SPECS",
        FEISHU_METRIC_DEFINITION_SPECS[1:],
    )
    with pytest.raises(ValueError, match="code set|code count"):
        validate_feishu_business_delivery_contract(contract)


def test_validator_rejects_wrong_horizon_input() -> None:
    contract = build_feishu_business_delivery_contract()
    overview = _table(contract, "theme_decision_overview")
    field = next(field for field in overview.fields if field.name == "t_plus_1_evidence_state")
    wrong_source = replace(field.source_specs[0], parameters=(("horizon_months", 2),))
    invalid = _replace_table_field(
        contract,
        "theme_decision_overview",
        field.name,
        source_specs=(wrong_source,),
    )
    with pytest.raises(ValueError, match="parameters"):
        validate_feishu_business_delivery_contract(invalid)


def test_validator_rejects_missing_card_aggregation_source() -> None:
    contract = build_feishu_business_delivery_contract()
    card = contract.notification_card
    field = next(field for field in card.field_specs if field.field_name == "attention_items")
    invalid_card = replace(
        card,
        field_specs=(
            replace(field, source_fields=()),
            *(candidate for candidate in card.field_specs if candidate is not field),
        ),
    )
    with pytest.raises(ValueError, match="source mapping|source fields|source-field registry"):
        validate_feishu_business_delivery_contract(
            replace(contract, notification_card=invalid_card)
        )


def test_validator_rejects_non_fail_before_write_stale_policy() -> None:
    invalid = _invalid_contract_with_table(0, stale_record_policy="retain")
    with pytest.raises(ValueError, match="stale-record policy"):
        validate_feishu_business_delivery_contract(invalid)

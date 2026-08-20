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
    FEISHU_BUSINESS_CONTRACT_VERSION,
    FEISHU_DASHBOARD_SETUP_STATUS,
    FEISHU_NOTIFICATION_CARD_STATUS,
    FEISHU_OPERATIONAL_WRITE_BATCH_SIZE,
    FeishuBusinessDeliveryContract,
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

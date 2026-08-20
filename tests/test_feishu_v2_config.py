"""Focused tests for the config-aware FEISHU-004 V2 boundary."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import AppConfig, load_config
from src.feishu.config import (
    FEISHU_V2_ROLE_VIEW_KEYS,
    FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT,
    FeishuV2DeliveryConfig,
    FeishuV2RoleViewTargets,
)
from src.feishu.errors import FeishuConfigurationError

TABLE_VALUES = {
    "decision_table_id": "tbl_decision_secret",
    "monthly_history_table_id": "tbl_history_secret",
    "subgenre_fit_table_id": "tbl_subgenre_secret",
    "representative_game_table_id": "tbl_representative_secret",
    "metric_data_quality_table_id": "tbl_quality_secret",
}
SHARED_VALUES = {
    "app_id": "cli_a_secret_safe_id",
    "app_secret": "shared_app_secret_value",
    "bitable_app_token": "shared_bitable_app_token_value",
}


def _delivery_values(**overrides: object) -> dict[str, object]:
    values = {
        **TABLE_VALUES,
        **SHARED_VALUES,
        "role_view_ids": '{"analyst":"vew_analyst"}',
        "presentation_url": "https://example.test/feishu-v2",
        "chat_ids": " chat_one, ,chat_two ",
        "write_batch_size": FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT,
    }
    values.update(overrides)
    return values


def _app_config_values(**overrides: object) -> dict[str, object]:
    values = {
        "feishu_app_id": SHARED_VALUES["app_id"],
        "feishu_app_secret": SHARED_VALUES["app_secret"],
        "feishu_bitable_app_token": SHARED_VALUES["bitable_app_token"],
        "feishu_v2_decision_table_id": TABLE_VALUES["decision_table_id"],
        "feishu_v2_monthly_history_table_id": TABLE_VALUES["monthly_history_table_id"],
        "feishu_v2_subgenre_fit_table_id": TABLE_VALUES["subgenre_fit_table_id"],
        "feishu_v2_representative_game_table_id": TABLE_VALUES["representative_game_table_id"],
        "feishu_v2_metric_data_quality_table_id": TABLE_VALUES["metric_data_quality_table_id"],
        "feishu_v2_role_view_ids": '{"analyst":"vew_analyst"}',
        "feishu_v2_presentation_url": "https://example.test/feishu-v2",
        "feishu_v2_chat_ids": "chat_one, ,chat_two",
        "feishu_v2_write_batch_size": 100,
    }
    values.update(overrides)
    return values


def test_general_app_config_bootstraps_without_any_v2_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    config = load_config(environ={})

    assert config.feishu_app_id is None
    assert config.feishu_v2_decision_table_id is None
    assert config.feishu_v2_role_view_ids is None
    assert config.feishu_v2_write_batch_size == 100

    with pytest.raises(FeishuConfigurationError):
        config.build_feishu_v2_delivery_config()


def test_v2_delivery_config_parses_all_nine_keys_with_shared_credentials() -> None:
    config = FeishuV2DeliveryConfig.from_values(**_delivery_values())

    assert config.table_targets.decision_table_id == TABLE_VALUES["decision_table_id"]
    assert (
        config.table_targets.metric_data_quality_table_id
        == TABLE_VALUES["metric_data_quality_table_id"]
    )
    assert tuple(config.role_view_targets.configured_view_ids) == ("analyst",)
    assert tuple(config.role_view_targets.configured_view_ids) == FEISHU_V2_ROLE_VIEW_KEYS[-1:]
    assert config.chat_ids == ("chat_one", "chat_two")
    assert config.write_batch_size == 100
    assert config.app_secret.get_secret_value() == SHARED_VALUES["app_secret"]
    assert config.bitable_app_token.get_secret_value() == SHARED_VALUES["bitable_app_token"]


def test_app_config_dedicated_v2_builder_is_config_aware_only() -> None:
    app_config = AppConfig.model_validate(_app_config_values())
    delivery = app_config.feishu_v2_delivery_config

    assert delivery.table_targets.decision_table_id == TABLE_VALUES["decision_table_id"]
    assert delivery.role_view_targets.analyst == "vew_analyst"
    assert delivery.chat_ids == ("chat_one", "chat_two")


@pytest.mark.parametrize(
    "field_name",
    [
        "decision_table_id",
        "monthly_history_table_id",
        "subgenre_fit_table_id",
        "representative_game_table_id",
        "metric_data_quality_table_id",
    ],
)
def test_table_ids_are_required_and_tbl_prefixed(field_name: str) -> None:
    with pytest.raises((ValidationError, ValueError)):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(**{field_name: None}))
    with pytest.raises((ValidationError, ValueError)):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(**{field_name: "bad-id"}))


@pytest.mark.parametrize(
    "role_view_json",
    [
        "{'analyst': 'vew_bad_json'}",
        '{"unknown":"vew_unknown"}',
        '{"analyst":"bad_view"}',
        '{"analyst":"vew_one","analyst":"vew_two"}',
    ],
)
def test_role_view_configuration_requires_exact_json_and_vew_values(
    role_view_json: str,
) -> None:
    with pytest.raises((ValidationError, ValueError)):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(role_view_ids=role_view_json))


def test_role_view_configuration_is_optional_and_has_no_prose_fallback() -> None:
    empty = FeishuV2RoleViewTargets.from_json(None)
    assert empty.configured_view_ids == {}
    direct_mapping = FeishuV2RoleViewTargets.from_json({"analyst": "vew_analyst"})
    assert direct_mapping.analyst == "vew_analyst"

    with pytest.raises(ValueError):
        FeishuV2RoleViewTargets.from_json("analyst=vew_analyst")


def test_chat_ids_trim_empty_values_preserve_order_and_reject_duplicates() -> None:
    config = FeishuV2DeliveryConfig.from_values(
        **_delivery_values(chat_ids="first, , second,third")
    )
    assert config.chat_ids == ("first", "second", "third")

    with pytest.raises((ValidationError, ValueError)):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(chat_ids="first,first"))


@pytest.mark.parametrize(
    "presentation_url",
    [
        "http://example.test/path",
        "https://user:password@example.test/path",
        "not-a-url",
    ],
)
def test_presentation_url_is_optional_absolute_https_without_userinfo(
    presentation_url: str,
) -> None:
    with pytest.raises((ValidationError, ValueError)):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(presentation_url=presentation_url))


def test_presentation_url_cannot_contain_the_shared_bitable_token() -> None:
    token = str(SHARED_VALUES["bitable_app_token"])
    with pytest.raises((ValidationError, ValueError)) as error:
        FeishuV2DeliveryConfig.from_values(
            **_delivery_values(presentation_url=f"https://example.test/{token}")
        )
    assert token not in str(error.value)


def test_non_string_presentation_url_is_not_silently_treated_as_absent() -> None:
    with pytest.raises((ValidationError, ValueError)):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(presentation_url=123))


@pytest.mark.parametrize("batch_size", [0, -1, 1001, True, "100"])
def test_v2_batch_size_reuses_current_project_range(batch_size: object) -> None:
    with pytest.raises((ValidationError, ValueError)):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(write_batch_size=batch_size))


def test_v2_identifiers_credentials_urls_and_chats_do_not_appear_in_repr_or_errors() -> None:
    config = FeishuV2DeliveryConfig.from_values(**_delivery_values())
    rendered = repr(config) + repr(config.table_targets) + repr(config.role_view_targets)
    serialized = config.model_dump_json()
    for sensitive_value in (
        *TABLE_VALUES.values(),
        SHARED_VALUES["app_secret"],
        SHARED_VALUES["bitable_app_token"],
        "https://example.test/feishu-v2",
        "chat_one",
    ):
        assert sensitive_value not in rendered
        assert sensitive_value not in serialized

    app_config = AppConfig.model_validate(_app_config_values())
    app_config_snapshot = app_config.model_dump_json()
    for sensitive_value in (*TABLE_VALUES.values(), "https://example.test/feishu-v2"):
        assert sensitive_value not in app_config_snapshot

    with pytest.raises(FeishuConfigurationError) as error:
        AppConfig.model_validate(
            _app_config_values(
                feishu_v2_decision_table_id="not-a-table",
                feishu_v2_presentation_url="https://example.test/secret",
            )
        ).build_feishu_v2_delivery_config()
    rendered_error = str(error.value)
    assert "not-a-table" not in rendered_error
    assert "secret" not in rendered_error


def test_v2_configuration_has_no_second_credential_or_token_key() -> None:
    model_fields = set(FeishuV2DeliveryConfig.model_fields)
    assert "app_secret" in model_fields
    assert "bitable_app_token" in model_fields
    assert not any(
        field_name.startswith("v2_") and "secret" in field_name for field_name in model_fields
    )

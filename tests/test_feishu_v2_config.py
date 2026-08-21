"""Focused tests for the config-aware FEISHU-004 V2 boundary."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

import pytest
from pydantic import ValidationError

from src.config import AppConfig, load_config
from src.feishu.config import (
    FEISHU_V2_ROLE_VIEW_KEYS,
    FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT,
    FeishuV2DeliveryConfig,
    FeishuV2RoleViewTargets,
    FeishuV2TableTargets,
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


def _delivery_json_text(
    *,
    role_view_json: str = '{"analyst":"vew_analyst"}',
    write_batch_json: str = '"write_batch_size":100',
) -> str:
    return (
        '{"table_targets":'
        + json.dumps(TABLE_VALUES, separators=(",", ":"))
        + ',"role_view_targets":'
        + role_view_json
        + ',"presentation_url":"https://example.test/feishu-v2"'
        + ',"chat_ids":["chat_one","chat_two"]'
        + ","
        + write_batch_json
        + ',"app_id":"cli_a_secret_safe_id"'
        + ',"app_secret":"shared_app_secret_value"'
        + ',"bitable_app_token":"shared_bitable_app_token_value"'
        + '}'
    )


def _assert_sanitized_error(error: FeishuConfigurationError, *submitted_values: str) -> None:
    rendered = str(error) + repr(error)
    for submitted_value in submitted_values:
        assert submitted_value not in rendered
    assert not isinstance(error, ValidationError)
    assert not hasattr(error, "errors")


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


def test_malformed_unused_v2_batch_setting_is_deferred_until_the_dedicated_builder() -> None:
    config = load_config(
        environ={"APP_FEISHU_V2_WRITE_BATCH_SIZE": "invalid"},
    )

    assert config.feishu_v2_write_batch_size == "invalid"
    with pytest.raises(FeishuConfigurationError):
        config.build_feishu_v2_delivery_config()

    valid = AppConfig.model_validate(_app_config_values(feishu_v2_write_batch_size="100"))
    assert valid.build_feishu_v2_delivery_config().write_batch_size == 100


@pytest.mark.parametrize(
    ("field_name", "malformed_value", "submitted_value"),
    [
        ("feishu_v2_decision_table_id", {"raw": "tbl_lazy_target"}, "tbl_lazy_target"),
        ("feishu_v2_decision_table_id", ["tbl_lazy_target"], "tbl_lazy_target"),
        ("feishu_v2_decision_table_id", 424242, "424242"),
        ("feishu_v2_role_view_ids", {"analyst": "bad_lazy_view"}, "bad_lazy_view"),
        ("feishu_v2_chat_ids", ["chat_lazy", 7], "chat_lazy"),
        ("feishu_v2_presentation_url", {"url": "https://lazy.invalid"}, "lazy.invalid"),
        ("feishu_v2_write_batch_size", {"size": "lazy_batch"}, "lazy_batch"),
    ],
)
def test_all_malformed_v2_values_are_retained_until_the_dedicated_builder(
    field_name: str,
    malformed_value: object,
    submitted_value: str,
) -> None:
    config = AppConfig.model_validate(_app_config_values(**{field_name: malformed_value}))

    assert getattr(config, field_name) == malformed_value
    with pytest.raises(FeishuConfigurationError) as error:
        config.build_feishu_v2_delivery_config()
    _assert_sanitized_error(error.value, submitted_value)


def test_yaml_structured_v2_values_remain_raw_until_the_dedicated_builder(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    config_file = tmp_path / "app.yaml"
    config_file.write_text(
        "\n".join(
            (
                f"feishu_app_id: {SHARED_VALUES['app_id']}",
                f"feishu_app_secret: {SHARED_VALUES['app_secret']}",
                f"feishu_bitable_app_token: {SHARED_VALUES['bitable_app_token']}",
                f"feishu_v2_decision_table_id: {TABLE_VALUES['decision_table_id']}",
                f"feishu_v2_monthly_history_table_id: {TABLE_VALUES['monthly_history_table_id']}",
                f"feishu_v2_subgenre_fit_table_id: {TABLE_VALUES['subgenre_fit_table_id']}",
                "feishu_v2_representative_game_table_id: "
                f"{TABLE_VALUES['representative_game_table_id']}",
                "feishu_v2_metric_data_quality_table_id: "
                f"{TABLE_VALUES['metric_data_quality_table_id']}",
                "feishu_v2_role_view_ids:",
                "  analyst: vew_analyst",
                "feishu_v2_chat_ids:",
                "  - chat_one",
                "  - chat_two",
                "feishu_v2_write_batch_size: 100",
            )
        ),
        encoding="utf-8",
    )

    config = load_config(config_file, environ={})

    assert config.feishu_v2_role_view_ids == {"analyst": "vew_analyst"}
    assert config.feishu_v2_chat_ids == ["chat_one", "chat_two"]
    delivery = config.build_feishu_v2_delivery_config()
    assert delivery.role_view_targets.analyst == "vew_analyst"
    assert delivery.chat_ids == ("chat_one", "chat_two")


def test_environment_json_and_csv_v2_values_remain_exact_until_the_builder(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    environment = {
        "APP_FEISHU_APP_ID": SHARED_VALUES["app_id"],
        "APP_FEISHU_APP_SECRET": SHARED_VALUES["app_secret"],
        "APP_FEISHU_BITABLE_APP_TOKEN": SHARED_VALUES["bitable_app_token"],
        "APP_FEISHU_V2_DECISION_TABLE_ID": TABLE_VALUES["decision_table_id"],
        "APP_FEISHU_V2_MONTHLY_HISTORY_TABLE_ID": TABLE_VALUES["monthly_history_table_id"],
        "APP_FEISHU_V2_SUBGENRE_FIT_TABLE_ID": TABLE_VALUES["subgenre_fit_table_id"],
        "APP_FEISHU_V2_REPRESENTATIVE_GAME_TABLE_ID": TABLE_VALUES[
            "representative_game_table_id"
        ],
        "APP_FEISHU_V2_METRIC_DATA_QUALITY_TABLE_ID": TABLE_VALUES[
            "metric_data_quality_table_id"
        ],
        "APP_FEISHU_V2_ROLE_VIEW_IDS": '{"analyst":"vew_analyst"}',
        "APP_FEISHU_V2_CHAT_IDS": "chat_one,chat_two",
        "APP_FEISHU_V2_WRITE_BATCH_SIZE": "100",
    }

    config = load_config(environ=environment)

    assert config.feishu_v2_role_view_ids == environment["APP_FEISHU_V2_ROLE_VIEW_IDS"]
    assert config.feishu_v2_chat_ids == environment["APP_FEISHU_V2_CHAT_IDS"]
    delivery = config.build_feishu_v2_delivery_config()
    assert delivery.role_view_targets.analyst == "vew_analyst"
    assert delivery.chat_ids == ("chat_one", "chat_two")


def test_app_config_accepts_all_raw_v2_shapes_without_v2_validation() -> None:
    raw_values = {
        "feishu_v2_decision_table_id": True,
        "feishu_v2_monthly_history_table_id": 123,
        "feishu_v2_subgenre_fit_table_id": None,
        "feishu_v2_representative_game_table_id": ["tbl_raw_list"],
        "feishu_v2_metric_data_quality_table_id": {"raw": "tbl_raw_mapping"},
        "feishu_v2_role_view_ids": False,
        "feishu_v2_presentation_url": 456,
        "feishu_v2_chat_ids": ["chat_raw_shape"],
        "feishu_v2_write_batch_size": {"raw": "batch_shape"},
    }

    config = AppConfig.model_validate(_app_config_values(**raw_values))

    for field_name, raw_value in raw_values.items():
        assert getattr(config, field_name) == raw_value


def test_app_config_v2_repr_and_serialization_mask_sensitive_raw_shapes() -> None:
    config = AppConfig.model_validate(
        _app_config_values(
            feishu_v2_decision_table_id="tbl_serialized_raw",
            feishu_v2_role_view_ids={"analyst": "vew_serialized_raw"},
            feishu_v2_presentation_url="https://serialized.example",
            feishu_v2_chat_ids=["chat_serialized_raw"],
        )
    )
    rendered = repr(config) + config.model_dump_json()

    for sensitive_value in (
        "tbl_serialized_raw",
        "vew_serialized_raw",
        "serialized.example",
        "chat_serialized_raw",
    ):
        assert sensitive_value not in rendered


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
    with pytest.raises(FeishuConfigurationError):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(**{field_name: None}))
    with pytest.raises(FeishuConfigurationError):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(**{field_name: "bad-id"}))


def test_table_targets_require_five_distinct_physical_tables() -> None:
    accepted = FeishuV2DeliveryConfig.from_values(**_delivery_values())
    accepted_ids = tuple(
        getattr(accepted.table_targets, field_name) for field_name in TABLE_VALUES
    )
    assert len(set(accepted_ids)) == 5

    with pytest.raises(FeishuConfigurationError) as all_duplicate:
        FeishuV2DeliveryConfig.from_values(
            **_delivery_values(**{field_name: "tbl_same_target" for field_name in TABLE_VALUES})
        )
    assert "pairwise distinct" in str(all_duplicate.value)
    assert "tbl_same_target" not in str(all_duplicate.value)

    with pytest.raises(FeishuConfigurationError) as one_duplicate:
        FeishuV2DeliveryConfig.from_values(
            **_delivery_values(
                monthly_history_table_id=TABLE_VALUES["decision_table_id"],
            )
        )
    assert "pairwise distinct" in str(one_duplicate.value)
    assert TABLE_VALUES["decision_table_id"] not in str(one_duplicate.value)


@pytest.mark.parametrize(
    "role_view_json",
    [
        "{'analyst': 'vew_bad_json'}",
        '{"unknown":"vew_unknown"}',
        '{"analyst":"bad_view"}',
        '{"analyst":"vew_one","analyst":"vew_two"}',
        '{"analyst":null}',
        '{"analyst":false}',
        '{"analyst":123}',
        '{"analyst":"   "}',
    ],
)
def test_role_view_configuration_requires_exact_json_and_vew_values(
    role_view_json: str,
) -> None:
    with pytest.raises(FeishuConfigurationError):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(role_view_ids=role_view_json))


def test_role_view_configuration_is_optional_and_has_no_prose_fallback() -> None:
    empty = FeishuV2RoleViewTargets.from_json(None)
    assert empty.configured_view_ids == {}
    direct_mapping = FeishuV2RoleViewTargets.from_json({"analyst": "vew_analyst"})
    assert direct_mapping.analyst == "vew_analyst"

    with pytest.raises(FeishuConfigurationError):
        FeishuV2RoleViewTargets.from_json("analyst=vew_analyst")
    with pytest.raises(FeishuConfigurationError):
        FeishuV2RoleViewTargets.from_json({"analyst": None})


def test_chat_ids_trim_empty_values_preserve_order_and_reject_duplicates() -> None:
    config = FeishuV2DeliveryConfig.from_values(
        **_delivery_values(chat_ids="first, , second,third")
    )
    assert config.chat_ids == ("first", "second", "third")

    with pytest.raises(FeishuConfigurationError):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(chat_ids="first,first"))


@pytest.mark.parametrize(
    "presentation_url",
    [
        "http://example.test/path",
        "https://user:password@example.test/path",
        "not-a-url",
        "https://example.test:99999/path",
    ],
)
def test_presentation_url_is_optional_absolute_https_without_userinfo(
    presentation_url: str,
) -> None:
    with pytest.raises(FeishuConfigurationError):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(presentation_url=presentation_url))


def test_valid_https_presentation_url_with_valid_port_is_accepted() -> None:
    config = FeishuV2DeliveryConfig.from_values(
        **_delivery_values(presentation_url="https://example.test:443/feishu-v2")
    )
    assert config.presentation_url == "https://example.test:443/feishu-v2"


def test_presentation_url_cannot_contain_the_shared_bitable_token() -> None:
    token = str(SHARED_VALUES["bitable_app_token"])
    encoded_once = "".join(f"%{ord(character):02X}" for character in token)
    encoded_twice = quote(encoded_once, safe="")
    for encoded_token in (token, encoded_once, encoded_twice):
        for url in (
            f"https://example.test/{encoded_token}",
            f"https://example.test/path?token={encoded_token}",
        ):
            with pytest.raises(FeishuConfigurationError) as error:
                FeishuV2DeliveryConfig.from_values(
                    **_delivery_values(presentation_url=url)
                )
            assert token not in str(error.value)
            assert token not in repr(error.value)


def test_non_string_presentation_url_is_not_silently_treated_as_absent() -> None:
    with pytest.raises(FeishuConfigurationError):
        FeishuV2DeliveryConfig.from_values(**_delivery_values(presentation_url=123))


@pytest.mark.parametrize(
    "batch_size",
    [0, -1, 1001, True, False, 100.5, {}, [], "invalid"],
)
def test_v2_batch_size_reuses_current_project_range(batch_size: object) -> None:
    with pytest.raises(FeishuConfigurationError) as error:
        FeishuV2DeliveryConfig.from_values(**_delivery_values(write_batch_size=batch_size))
    _assert_sanitized_error(error.value, "100.5", "batch")


def test_v2_batch_size_string_is_parsed_only_at_the_delivery_boundary() -> None:
    config = FeishuV2DeliveryConfig.from_values(**_delivery_values(write_batch_size="100"))
    assert config.write_batch_size == 100


def test_v2_batch_size_omitted_or_null_uses_the_default() -> None:
    omitted_values = _delivery_values()
    del omitted_values["write_batch_size"]

    omitted = FeishuV2DeliveryConfig.from_values(**omitted_values)
    null_value = FeishuV2DeliveryConfig.from_values(
        **_delivery_values(write_batch_size=None)
    )

    assert omitted.write_batch_size == FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT
    assert null_value.write_batch_size == FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT


def test_public_json_validation_rejects_duplicate_keys_at_every_entrypoint() -> None:
    duplicate_role_json = '{"analyst":"vew_one","analyst":"vew_two"}'

    with pytest.raises(FeishuConfigurationError) as role_model_error:
        FeishuV2RoleViewTargets.model_validate_json(duplicate_role_json)
    _assert_sanitized_error(role_model_error.value, "vew_one", "vew_two")

    with pytest.raises(FeishuConfigurationError) as role_from_json_error:
        FeishuV2RoleViewTargets.from_json(duplicate_role_json)
    _assert_sanitized_error(role_from_json_error.value, "vew_one", "vew_two")

    with pytest.raises(FeishuConfigurationError) as nested_delivery_error:
        FeishuV2DeliveryConfig.model_validate_json(
            _delivery_json_text(role_view_json=duplicate_role_json)
        )
    _assert_sanitized_error(nested_delivery_error.value, "vew_one", "vew_two")

    with pytest.raises(FeishuConfigurationError) as top_level_delivery_error:
        FeishuV2DeliveryConfig.model_validate_json(
            _delivery_json_text(write_batch_json='"write_batch_size":100,"write_batch_size":101')
        )
    _assert_sanitized_error(top_level_delivery_error.value, "100", "101")


def test_public_json_validation_rejects_invalid_json_without_exposing_input() -> None:
    invalid_json = '{"analyst":"submitted_json_value"'

    with pytest.raises(FeishuConfigurationError) as role_error:
        FeishuV2RoleViewTargets.model_validate_json(invalid_json)
    _assert_sanitized_error(role_error.value, "submitted_json_value")

    with pytest.raises(FeishuConfigurationError) as delivery_error:
        FeishuV2DeliveryConfig.model_validate_json(invalid_json)
    _assert_sanitized_error(delivery_error.value, "submitted_json_value")


def test_public_json_validation_accepts_valid_input_deterministically() -> None:
    role = FeishuV2RoleViewTargets.model_validate_json('{"analyst":"vew_analyst"}')
    first = FeishuV2DeliveryConfig.model_validate_json(_delivery_json_text())
    second = FeishuV2DeliveryConfig.model_validate_json(_delivery_json_text())

    assert role.analyst == "vew_analyst"
    assert first.model_dump_json() == second.model_dump_json()
    assert first.role_view_targets.analyst == "vew_analyst"
    assert first.write_batch_size == 100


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
    assert "not-a-table" not in repr(error.value)
    assert "secret" not in repr(error.value)
    assert not isinstance(error.value, ValidationError)
    assert not hasattr(error.value, "errors")


def test_public_v2_validation_paths_convert_structured_errors_to_sanitized_errors() -> None:
    with pytest.raises(FeishuConfigurationError) as table_error:
        FeishuV2TableTargets.model_validate(
            {
                "decision_table_id": "tbl_sensitive_value",
                "monthly_history_table_id": "bad",
                "subgenre_fit_table_id": "tbl_subgenre",
                "representative_game_table_id": "tbl_representative",
                "metric_data_quality_table_id": "tbl_quality",
            }
        )
    assert "tbl_sensitive_value" not in str(table_error.value)
    assert "tbl_sensitive_value" not in repr(table_error.value)
    assert not isinstance(table_error.value, ValidationError)

    with pytest.raises(FeishuConfigurationError) as role_error:
        FeishuV2RoleViewTargets.model_validate({"analyst": "bad_sensitive_value"})
    assert "bad_sensitive_value" not in str(role_error.value)
    assert "bad_sensitive_value" not in repr(role_error.value)

    with pytest.raises(FeishuConfigurationError) as delivery_error:
        FeishuV2DeliveryConfig.model_validate(
            {
                "table_targets": {
                    **TABLE_VALUES,
                    "decision_table_id": "tbl_delivery_sensitive",
                },
                "role_view_targets": {"analyst": "bad_delivery_sensitive"},
                "presentation_url": "https://example.test/delivery-sensitive",
                "chat_ids": ("chat_delivery_sensitive",),
                "write_batch_size": "invalid",
                "app_id": "app_delivery_sensitive",
                "app_secret": "secret_delivery_sensitive",
                "bitable_app_token": "token_delivery_sensitive",
            }
        )
    rendered = str(delivery_error.value) + repr(delivery_error.value)
    for sensitive_value in (
        "tbl_delivery_sensitive",
        "bad_delivery_sensitive",
        "delivery-sensitive",
        "chat_delivery_sensitive",
        "secret_delivery_sensitive",
        "token_delivery_sensitive",
    ):
        assert sensitive_value not in rendered


def test_v2_configuration_has_no_second_credential_or_token_key() -> None:
    model_fields = set(FeishuV2DeliveryConfig.model_fields)
    assert "app_secret" in model_fields
    assert "bitable_app_token" in model_fields
    assert not any(
        field_name.startswith("v2_") and "secret" in field_name for field_name in model_fields
    )

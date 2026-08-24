"""Focused tests for the credential-free FEISHU-004 V2 CLI command."""

from __future__ import annotations

import pytest

from src.cli import main
from src.config import AppConfig
from src.feishu.business_contract import CANONICAL_BUSINESS_TABLES
from src.workflows.feishu_v2_readonly_preflight import (
    FeishuV2ReadOnlyPreflightResult,
    FeishuV2TableReadOnlyPreflight,
)


def _block_disabled_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> object:
        raise AssertionError("plan-only CLI crossed a disabled boundary")

    monkeypatch.setattr("src.cli.load_config", fail)
    monkeypatch.setattr("src.cli.configure_logging", fail)
    monkeypatch.setattr("src.cli.AppConfig", fail)
    monkeypatch.setattr("src.feishu.client.FeishuClient", fail)
    monkeypatch.setattr("duckdb.connect", fail)
    monkeypatch.setattr("builtins.open", fail)


def test_plan_feishu_v2_plan_only_is_sanitized_and_side_effect_free(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _block_disabled_boundaries(monkeypatch)

    exit_code = main(["plan-feishu-v2", "--plan-only"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert "total_logical_field_count=191" in captured.out
    assert "total_non_primary_field_count=186" in captured.out
    assert "total_supported_non_primary_field_count=186" in captured.out
    assert "total_unsupported_schema_field_count=0" in captured.out
    assert "unsupported_capability_count=8" in captured.out
    assert "table_theme_decision_overview_logical_field_count=32" in captured.out
    assert "table_theme_decision_overview_non_primary_field_count=31" in captured.out
    assert "table_theme_monthly_history_logical_field_count=80" in captured.out
    assert "table_theme_monthly_history_non_primary_field_count=79" in captured.out
    assert "table_theme_subgenre_fit_logical_field_count=26" in captured.out
    assert "table_theme_subgenre_fit_non_primary_field_count=25" in captured.out
    assert "table_representative_game_evidence_logical_field_count=30" in captured.out
    assert "table_representative_game_evidence_non_primary_field_count=29" in captured.out
    assert "table_metric_definitions_data_quality_logical_field_count=23" in captured.out
    assert "table_metric_definitions_data_quality_non_primary_field_count=22" in captured.out
    assert (
        "stale_record_policy_summary=theme_decision_overview:fail_before_write,"
        "theme_monthly_history:fail_before_write,theme_subgenre_fit:fail_before_write,"
        "representative_game_evidence:fail_before_write,"
        "metric_definitions_data_quality:fail_before_write" in captured.out
    )
    assert "dashboard_setup_status=manual_setup_until_verified_api_contract" in captured.out
    assert (
        "notification_card_implementation_status=reference_pattern_not_yet_implemented"
        in captured.out
    )
    assert (
        "canonical_table_keys=theme_decision_overview,theme_monthly_history,"
        "theme_subgenre_fit,representative_game_evidence,"
        "metric_definitions_data_quality" in captured.out
    )
    assert (
        "unsupported_capability_codes=role_views,dashboards,interactive_cards,"
        "field_option_colors,multi_select_values,hyperlink_values,"
        "record_deletion,stale_record_deletion" in captured.out
    )
    assert "tbl_" not in captured.out
    assert "vew_" not in captured.out
    assert "APP_FEISHU" not in captured.out


def test_plan_feishu_v2_without_flag_fails_before_configuration(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _block_disabled_boundaries(monkeypatch)

    exit_code = main(["plan-feishu-v2"])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert captured.out == ""
    assert captured.err == (
        "error: live FEISHU-004 V2 operations are not implemented in Phase B; use --plan-only\n"
    )


def test_plan_feishu_v2_has_no_apply_mode_and_does_not_load_configuration(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _block_disabled_boundaries(monkeypatch)

    with pytest.raises(SystemExit) as error:
        main(["plan-feishu-v2", "--plan-only", "--apply"])
    captured = capsys.readouterr()

    assert error.value.code == 2
    assert "unrecognized arguments: --apply" in captured.err


def test_plan_feishu_v2_output_is_deterministic(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _block_disabled_boundaries(monkeypatch)

    assert main(["plan-feishu-v2", "--plan-only"]) == 0
    first = capsys.readouterr()
    assert main(["plan-feishu-v2", "--plan-only"]) == 0
    second = capsys.readouterr()

    assert first.out == second.out
    assert first.err == second.err == ""


def test_inspect_feishu_v2_requires_read_only_before_loading_configuration(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*args: object, **kwargs: object) -> object:
        raise AssertionError("D2A parser boundary loaded configuration")

    monkeypatch.setattr("src.cli.load_config", fail)
    monkeypatch.setattr("src.cli.configure_logging", fail)

    with pytest.raises(SystemExit) as error:
        main(["inspect-feishu-v2"])
    captured = capsys.readouterr()

    assert error.value.code == 2
    assert "the following arguments are required: --read-only" in captured.err
    assert captured.out == ""


def test_inspect_feishu_v2_has_no_apply_mode(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*args: object, **kwargs: object) -> object:
        raise AssertionError("D2A parser boundary loaded configuration")

    monkeypatch.setattr("src.cli.load_config", fail)

    with pytest.raises(SystemExit) as error:
        main(["inspect-feishu-v2", "--read-only", "--apply"])
    captured = capsys.readouterr()

    assert error.value.code == 2
    assert "unrecognized arguments: --apply" in captured.err
    assert captured.out == ""


def _synthetic_d2a_result(
    *,
    missing_index: int | None = None,
    incompatible_index: int | None = None,
) -> FeishuV2ReadOnlyPreflightResult:
    tables = tuple(
        FeishuV2TableReadOnlyPreflight(
            table_key=table_key,
            live_field_count=(3 if index == missing_index else 4),
            desired_non_primary_field_count=3,
            compatible_existing_count=(
                2 if index in {missing_index, incompatible_index} else 3
            ),
            missing_field_count=(1 if index == missing_index else 0),
            incompatible_field_count=(1 if index == incompatible_index else 0),
            primary_text_binding_valid=True,
            provisioning_required=index == missing_index,
            schema_complete_and_compatible=(
                index != missing_index and index != incompatible_index
            ),
            record_page_count=1,
            record_count=2,
            records_with_primary_value=1,
            records_without_primary_value=1,
            observed_field_name_count=2,
        )
        for index, (table_key, _table_name) in enumerate(CANONICAL_BUSINESS_TABLES)
    )
    return FeishuV2ReadOnlyPreflightResult(
        contract_version="FEISHU004_V1",
        table_count=5,
        total_live_field_count=sum(table.live_field_count for table in tables),
        total_desired_non_primary_field_count=sum(
            table.desired_non_primary_field_count for table in tables
        ),
        total_compatible_count=sum(table.compatible_existing_count for table in tables),
        total_missing_count=sum(table.missing_field_count for table in tables),
        total_incompatible_count=sum(
            table.incompatible_field_count for table in tables
        ),
        total_record_count=sum(table.record_count for table in tables),
        total_records_with_primary_values=sum(
            table.records_with_primary_value for table in tables
        ),
        total_records_without_primary_values=sum(
            table.records_without_primary_value for table in tables
        ),
        primary_invalid_table_count=0,
        provisioning_required_table_count=sum(
            table.provisioning_required for table in tables
        ),
        schema_ready_table_count=sum(
            table.schema_complete_and_compatible for table in tables
        ),
        tables=tables,
        authenticated=True,
        network_accessed=True,
        write_operations=0,
    )


def test_inspect_feishu_v2_success_output_is_sanitized_and_canonical(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = _synthetic_d2a_result()
    monkeypatch.setattr("src.cli.load_config", lambda: AppConfig())
    monkeypatch.setattr("src.cli.configure_logging", lambda level: None)
    monkeypatch.setattr(
        "src.cli.run_feishu_v2_readonly_preflight",
        lambda config, request: result,
    )

    assert main(["inspect-feishu-v2", "--read-only"]) == 0
    captured = capsys.readouterr()

    assert captured.err == ""
    assert "mode=read-only" in captured.out
    assert "contract_version=FEISHU004_V1" in captured.out
    assert "write_operations=0" in captured.out
    assert "blocked_table_count=0" in captured.out
    assert "blocker_codes=none" in captured.out
    assert "safe_for_provisioning=true" in captured.out
    for table_key, _table_name in CANONICAL_BUSINESS_TABLES:
        assert f"table_key={table_key}" in captured.out
    for private_value in (
        "tbl_",
        "app_token",
        "secret",
        "d2a_private_record",
        "primary_value_private",
        "https://",
        "ctta:v2",
    ):
        assert private_value not in captured.out


def test_inspect_feishu_v2_missing_fields_are_safe_and_exit_zero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = _synthetic_d2a_result(missing_index=0)
    monkeypatch.setattr("src.cli.load_config", lambda: AppConfig())
    monkeypatch.setattr("src.cli.configure_logging", lambda level: None)
    monkeypatch.setattr(
        "src.cli.run_feishu_v2_readonly_preflight",
        lambda config, request: result,
    )

    assert main(["inspect-feishu-v2", "--read-only"]) == 0
    captured = capsys.readouterr()

    assert captured.err == ""
    assert "total_missing_count=1" in captured.out
    assert "blocked_table_count=0" in captured.out
    assert "blocker_codes=none" in captured.out
    assert "safe_for_provisioning=true" in captured.out


def test_inspect_feishu_v2_incompatible_schema_prints_counts_and_exits_nonzero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = _synthetic_d2a_result(incompatible_index=1)
    monkeypatch.setattr("src.cli.load_config", lambda: AppConfig())
    monkeypatch.setattr("src.cli.configure_logging", lambda level: None)
    monkeypatch.setattr(
        "src.cli.run_feishu_v2_readonly_preflight",
        lambda config, request: result,
    )

    assert main(["inspect-feishu-v2", "--read-only"]) == 4
    captured = capsys.readouterr()

    assert captured.err == ""
    assert "total_incompatible_count=1" in captured.out
    assert "blocked_table_count=1" in captured.out
    assert "blocker_codes=incompatible_existing_fields" in captured.out
    assert "safe_for_provisioning=false" in captured.out
    assert "tbl_" not in captured.out
    assert "d2a_private" not in captured.out

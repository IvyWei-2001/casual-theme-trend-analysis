"""Focused tests for the credential-free FEISHU-004 V2 CLI command."""

from __future__ import annotations

import pytest

from src.cli import main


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

"""Focused CLI tests for the FEISHU-004 Phase D3A1 boundary."""

from __future__ import annotations

import pytest

from src.cli import main
from src.config import AppConfig
from src.feishu.business_contract import CANONICAL_BUSINESS_TABLES
from src.feishu.business_schema import build_feishu_v2_schema_plan
from src.feishu.errors import (
    FeishuV2FieldProvisioningVerificationError,
    FeishuV2PartialFieldProvisioningError,
)
from src.workflows.feishu_v2_field_provisioning import (
    FeishuV2ExpectedMissingFieldCountMismatchError,
    FeishuV2FieldProvisioningPlan,
    FeishuV2FieldProvisioningResult,
    FeishuV2TableFieldProvisioningPlan,
    FeishuV2TableFieldProvisioningResult,
)

APP_ID = "cli_d3a1_private_app_id"
APP_SECRET = "cli_d3a1_private_app_secret"
TABLE_ID = "tbl_cli_d3a1_private"


def _synthetic_plan() -> FeishuV2FieldProvisioningPlan:
    schema_plan = build_feishu_v2_schema_plan()
    tables = tuple(
        FeishuV2TableFieldProvisioningPlan(
            table_key=table.key,
            live_field_count=1,
            desired_non_primary_field_count=table.non_primary_field_count,
            compatible_existing_count=0,
            missing_field_count=table.non_primary_field_count,
            incompatible_field_count=0,
            primary_text_binding_valid=True,
            provisioning_required=True,
            safe_for_provisioning=True,
        )
        for table in schema_plan.tables
    )
    return FeishuV2FieldProvisioningPlan(
        contract_version="FEISHU004_V1",
        mode="dry_run",
        table_count=5,
        total_live_field_count=5,
        total_desired_non_primary_field_count=186,
        total_compatible_count=0,
        total_missing_count=186,
        total_incompatible_count=0,
        provisioning_required_table_count=5,
        tables=tables,
        authenticated=True,
        network_accessed=True,
        create_operations=0,
    )


def _synthetic_result() -> FeishuV2FieldProvisioningResult:
    schema_plan = build_feishu_v2_schema_plan()
    tables = tuple(
        FeishuV2TableFieldProvisioningResult(
            table_key=table.key,
            before_live_field_count=1,
            desired_non_primary_field_count=table.non_primary_field_count,
            planned_compatible_existing_count=0,
            planned_missing_field_count=table.non_primary_field_count,
            planned_incompatible_field_count=0,
            created_field_count=table.non_primary_field_count,
            final_live_field_count=table.total_field_count,
            final_compatible_existing_count=table.non_primary_field_count,
            final_missing_field_count=0,
            final_incompatible_field_count=0,
            primary_text_binding_valid=True,
        )
        for table in schema_plan.tables
    )
    return FeishuV2FieldProvisioningResult(
        contract_version="FEISHU004_V1",
        mode="apply",
        table_count=5,
        total_before_live_field_count=5,
        total_desired_non_primary_field_count=186,
        total_planned_compatible_count=0,
        total_planned_missing_count=186,
        total_planned_incompatible_count=0,
        total_created_field_count=186,
        total_final_live_field_count=191,
        total_final_compatible_count=186,
        total_final_missing_count=0,
        total_final_incompatible_count=0,
        tables=tables,
        authenticated=True,
        network_accessed=True,
        write_operations=186,
    )


def test_invalid_mode_and_count_fail_before_loading_configuration(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail_load() -> AppConfig:
        raise AssertionError("configuration must not load")

    monkeypatch.setattr("src.cli.load_config", fail_load)
    assert main(["provision-feishu-v2", "--dry-run", "--expected-missing-field-count", "186"]) == 2
    assert "expected-missing-field-count" in capsys.readouterr().err
    assert main(["provision-feishu-v2", "--apply"]) == 2
    assert capsys.readouterr().err


def test_cli_mode_is_mutually_exclusive() -> None:
    with pytest.raises(SystemExit) as error:
        main(["provision-feishu-v2", "--dry-run", "--apply"])
    assert error.value.code == 2


def test_cli_dry_run_output_is_sanitized_and_returns_zero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plan = _synthetic_plan()
    monkeypatch.setattr("src.cli.load_config", lambda: AppConfig())
    monkeypatch.setattr("src.cli.configure_logging", lambda _level: None)
    monkeypatch.setattr(
        "src.cli.plan_feishu_v2_field_provisioning",
        lambda config, request: plan,
    )

    assert main(["provision-feishu-v2", "--dry-run"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "total_missing_count=186" in captured.out
    assert "create_operations=0" in captured.out
    assert "safe_for_provisioning=true" in captured.out
    assert "field_name" not in captured.out
    assert APP_ID not in captured.out
    assert APP_SECRET not in captured.out
    assert TABLE_ID not in captured.out


def test_cli_apply_output_is_sanitized_and_returns_zero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = _synthetic_result()
    monkeypatch.setattr("src.cli.load_config", lambda: AppConfig())
    monkeypatch.setattr("src.cli.configure_logging", lambda _level: None)
    monkeypatch.setattr(
        "src.cli.provision_feishu_v2_fields",
        lambda config, request: result,
    )

    assert main(["provision-feishu-v2", "--apply", "--expected-missing-field-count", "186"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "total_created_field_count=186" in captured.out
    assert "write_operations=186" in captured.out
    assert "record_operations=0" in captured.out
    assert "field_name" not in captured.out
    assert APP_SECRET not in captured.out


def test_cli_maps_count_and_partial_blockers_to_sanitized_exit_codes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("src.cli.load_config", lambda: AppConfig())
    monkeypatch.setattr("src.cli.configure_logging", lambda _level: None)
    monkeypatch.setattr(
        "src.cli.provision_feishu_v2_fields",
        lambda config, request: (_ for _ in ()).throw(
            FeishuV2ExpectedMissingFieldCountMismatchError(
                expected_count=186,
                observed_count=185,
            )
        ),
    )
    assert main(["provision-feishu-v2", "--apply", "--expected-missing-field-count", "186"]) == 4
    captured = capsys.readouterr()
    assert "expected=186" in captured.err
    assert "observed=185" in captured.err
    assert APP_SECRET not in captured.err

    monkeypatch.setattr(
        "src.cli.provision_feishu_v2_fields",
        lambda config, request: (_ for _ in ()).throw(
            FeishuV2PartialFieldProvisioningError(
                successful_create_request_count=3,
                completed_table_count=0,
                current_table_key=CANONICAL_BUSINESS_TABLES[0][0],
                post_write_verification_started=False,
            )
        ),
    )
    assert main(["provision-feishu-v2", "--apply", "--expected-missing-field-count", "186"]) == 5
    captured = capsys.readouterr()
    assert "successful_create_request_count=3" in captured.err
    assert "table_id" not in captured.err


def test_cli_maps_final_verification_to_exit_code_six(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("src.cli.load_config", lambda: AppConfig())
    monkeypatch.setattr("src.cli.configure_logging", lambda _level: None)
    monkeypatch.setattr(
        "src.cli.provision_feishu_v2_fields",
        lambda config, request: (_ for _ in ()).throw(
            FeishuV2FieldProvisioningVerificationError(stage="final_schema")
        ),
    )

    assert main(["provision-feishu-v2", "--apply", "--expected-missing-field-count", "186"]) == 6
    captured = capsys.readouterr()
    assert "stage=final_schema" in captured.err
    assert captured.out == ""
    assert APP_SECRET not in captured.err

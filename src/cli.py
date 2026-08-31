"""Command-line interface for the local application and collection workflow."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from pydantic import ValidationError

from .analysis.errors import AggregationError
from .config import DEFAULT_DATABASE_PATH, DEFAULT_EXPORT_DIRECTORY, AppConfig, load_config
from .feishu.business_schema import (
    build_feishu_v2_schema_plan,
    format_feishu_v2_schema_plan_only,
    validate_feishu_v2_schema_plan,
)
from .feishu.errors import (
    FeishuConfigurationError,
    FeishuError,
    FeishuSchemaIntegrityError,
    FeishuSyncIntegrityError,
    FeishuV2FieldProvisioningVerificationError,
)
from .feishu.inspection import (
    format_feishu_inspection_plan,
    format_feishu_inspection_summary,
    format_feishu_record_inspection_plan,
    format_feishu_record_inspection_summary,
    inspect_feishu,
    inspect_feishu_records,
)
from .feishu.provisioning import (
    format_feishu_schema_plan,
    format_feishu_schema_plan_only,
    format_feishu_schema_provision_result,
    plan_feishu_schema,
    provision_feishu_schema,
)
from .logging_config import configure_logging
from .sensor_tower.errors import SensorTowerConfigurationError, SensorTowerError
from .storage.errors import StorageError
from .workflows import (
    AggregateThemesRequest,
    BackfillMonthsError,
    BackfillMonthsRequest,
    BacktestThemesError,
    BacktestThemesRequest,
    CollectMonthRequest,
    DecideThemesRequest,
    DecisionThemesError,
    DeriveMonetizationRequest,
    FeishuV2ExpectedMissingFieldCountMismatchError,
    FeishuV2FieldProvisioningBlockedError,
    FeishuV2FieldProvisioningError,
    FeishuV2FieldProvisioningRequest,
    FeishuV2FieldProvisioningRequestError,
    FeishuV2PartialFieldProvisioningError,
    FeishuV2PrimaryMigrationBlockedError,
    FeishuV2PrimaryMigrationConvergenceError,
    FeishuV2PrimaryMigrationError,
    FeishuV2PrimaryMigrationExpectedStateMismatchError,
    FeishuV2PrimaryMigrationFinalRecordRereadError,
    FeishuV2PrimaryMigrationFinalSchemaRereadError,
    FeishuV2PrimaryMigrationFingerprintMismatchError,
    FeishuV2PrimaryMigrationPartialError,
    FeishuV2PrimaryMigrationRequest,
    FeishuV2PrimaryMigrationRequestError,
    FeishuV2PrimaryMigrationSchemaError,
    FeishuV2ReadOnlyPreflightError,
    FeishuV2ReadOnlyPreflightRequest,
    FeishuV2RecordApplyConvergenceError,
    FeishuV2RecordApplyError,
    FeishuV2RecordApplyExpectedStateMismatchError,
    FeishuV2RecordApplyFinalRereadError,
    FeishuV2RecordApplyFingerprintMismatchError,
    FeishuV2RecordApplyPartialError,
    FeishuV2RecordApplyRequest,
    FeishuV2RecordApplyRequestError,
    FeishuV2RecordApplySchemaError,
    FeishuV2RecordDryRunError,
    FeishuV2RecordDryRunRequest,
    FeishuV2RecordDryRunSchemaError,
    FeishuV2StoredProjectionRequest,
    FeishuV2StoredProjectionWorkflowError,
    HistoryInspectionRequest,
    InvalidMonthError,
    ModelThemesError,
    ModelThemesRequest,
    ScoreThemesRequest,
    SyncFeishuTrendsRequest,
    WorkflowError,
    aggregate_themes,
    backfill_months,
    backtest_themes,
    collect_month,
    derive_monetization,
    format_aggregate_themes_summary,
    format_backfill_summary,
    format_backtest_themes_summary,
    format_collection_summary,
    format_decide_themes_summary,
    format_derive_monetization_summary,
    format_feishu_trend_sync_plan_only,
    format_feishu_trend_sync_summary,
    format_feishu_v2_field_provisioning_plan,
    format_feishu_v2_field_provisioning_result,
    format_feishu_v2_primary_migration_summary,
    format_feishu_v2_readonly_preflight_summary,
    format_feishu_v2_record_apply_summary,
    format_feishu_v2_record_dry_run_summary,
    format_history_inspection_plan,
    format_history_inspection_summary,
    format_model_themes_summary,
    format_score_themes_summary,
    inspect_history,
    is_valid_feishu_v2_plan_fingerprint,
    model_themes,
    plan_feishu_v2_field_provisioning,
    provision_feishu_v2_fields,
    run_feishu_v2_primary_migration,
    run_feishu_v2_readonly_preflight,
    run_feishu_v2_record_apply,
    run_feishu_v2_record_dry_run,
    run_theme_decision_workflow,
    score_themes,
    sync_feishu_trends,
    validate_feishu_v2_field_provisioning_plan,
    validate_feishu_v2_field_provisioning_request,
    validate_feishu_v2_field_provisioning_result,
    validate_feishu_v2_primary_migration_request,
    validate_feishu_v2_primary_migration_summary,
    validate_feishu_v2_readonly_preflight_request,
    validate_feishu_v2_readonly_preflight_result,
    validate_feishu_v2_record_apply_request,
    validate_feishu_v2_record_apply_summary,
)

LOGGER = logging.getLogger(__name__)


def _parse_non_negative_cli_int(value: str) -> int:
    try:
        parsed = int(value, 10)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("expected a non-negative integer") from None
    if parsed < 0:
        raise argparse.ArgumentTypeError("expected a non-negative integer")
    return parsed


def _parse_plan_fingerprint(value: str) -> str:
    if not is_valid_feishu_v2_plan_fingerprint(value):
        raise argparse.ArgumentTypeError(
            "expected a 64-character lowercase SHA-256 fingerprint"
        )
    return value


def build_parser() -> argparse.ArgumentParser:
    """Build the small command parser without loading configuration."""

    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Casual Theme Trend Analysis local workflows",
    )
    subparsers = parser.add_subparsers(dest="command")
    collect_parser = subparsers.add_parser(
        "collect-month",
        help="collect one completed natural calendar month",
    )
    collect_parser.add_argument(
        "--month",
        required=True,
        help="completed natural calendar month in YYYY-MM format",
    )
    collect_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the execution plan without network or database access",
    )
    collect_parser.add_argument(
        "--skip-export",
        action="store_true",
        help="store DuckDB rows but skip both Parquet exports",
    )
    decision_parser = subparsers.add_parser(
        "decide-themes",
        help="calculate one stored-evidence DECISION-001 theme decision month",
    )
    decision_parser.add_argument(
        "--month",
        required=True,
        help="one completed natural calendar month in YYYY-MM format",
    )
    decision_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate month syntax and semantics without config, storage, or file access",
    )
    decision_parser.add_argument(
        "--skip-export",
        action="store_true",
        help="commit and verify DuckDB rows but skip all five decision Parquet exports",
    )
    monetization_parser = subparsers.add_parser(
        "derive-monetization",
        help="derive observable-Revenue monetization candidates from stored snapshots",
    )
    monetization_parser.add_argument(
        "--start",
        required=True,
        help="oldest completed natural calendar month in YYYY-MM format",
    )
    monetization_parser.add_argument(
        "--end",
        required=True,
        help="newest completed natural calendar month in YYYY-MM format",
    )
    monetization_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the offline plan without config, storage, or file access",
    )
    monetization_parser.add_argument(
        "--skip-export",
        action="store_true",
        help="write DuckDB rows but skip both MONETIZATION-001 Parquet exports",
    )
    backfill_parser = subparsers.add_parser(
        "backfill-months",
        help="run an inclusive, resumable range of completed calendar months",
    )
    backfill_parser.add_argument(
        "--start",
        required=True,
        help="oldest completed natural calendar month in YYYY-MM format",
    )
    backfill_parser.add_argument(
        "--end",
        required=True,
        help="newest completed natural calendar month in YYYY-MM format",
    )
    backfill_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the month plan without network or database access",
    )
    backfill_parser.add_argument(
        "--refresh-existing",
        action="store_true",
        help="recollect and atomically replace existing stored months",
    )
    backfill_parser.add_argument(
        "--skip-export",
        action="store_true",
        help="store DuckDB rows but skip the final Parquet exports",
    )
    history_parser = subparsers.add_parser(
        "inspect-history",
        help="inspect stored monthly history without network or writes",
    )
    history_parser.add_argument(
        "--start", required=True, help="oldest completed month in YYYY-MM format"
    )
    history_parser.add_argument(
        "--end", required=True, help="newest completed month in YYYY-MM format"
    )
    history_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate the range without configuration or storage access",
    )
    history_parser.add_argument(
        "--require-complete",
        action="store_true",
        help="return exit code 4 unless history is structurally complete",
    )
    aggregate_parser = subparsers.add_parser(
        "aggregate-themes",
        help="aggregate stored monthly Game Theme rows without network access",
    )
    aggregate_parser.add_argument(
        "--start",
        required=True,
        help="oldest completed natural calendar month in YYYY-MM format",
    )
    aggregate_parser.add_argument(
        "--end",
        required=True,
        help="newest completed natural calendar month in YYYY-MM format",
    )
    aggregate_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the month plan without database or file access",
    )
    aggregate_parser.add_argument(
        "--skip-export",
        action="store_true",
        help="store derived DuckDB rows but skip both derived Parquet exports",
    )
    score_parser = subparsers.add_parser(
        "score-themes",
        help="calculate explainable monthly Game Theme trend scores without network access",
    )
    score_parser.add_argument(
        "--start",
        required=True,
        help="oldest completed natural calendar month in YYYY-MM format",
    )
    score_parser.add_argument(
        "--end",
        required=True,
        help="newest completed natural calendar month in YYYY-MM format",
    )
    score_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the score plan without database or file access",
    )
    score_parser.add_argument(
        "--skip-export",
        action="store_true",
        help="store trend rows but skip the trend Parquet export",
    )
    score_parser.add_argument(
        "--top",
        type=int,
        default=20,
        help="positive number of latest-month actionable themes to display (default: 20)",
    )
    model_parser = subparsers.add_parser(
        "model-themes",
        help="calculate MODEL-002 horizon, lifecycle, and seasonality evidence",
    )
    model_parser.add_argument(
        "--start",
        required=True,
        help="oldest completed natural calendar month in YYYY-MM format",
    )
    model_parser.add_argument(
        "--end",
        required=True,
        help="newest completed natural calendar month in YYYY-MM format",
    )
    model_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the model plan without database or file access",
    )
    model_parser.add_argument(
        "--skip-export",
        action="store_true",
        help="store model rows but skip all four Parquet exports",
    )
    backtest_parser = subparsers.add_parser(
        "backtest-themes",
        help="evaluate leakage-safe T+1, T+2, and T+3 theme launch windows",
    )
    backtest_parser.add_argument(
        "--start",
        required=True,
        help="oldest completed natural calendar month in YYYY-MM format",
    )
    backtest_parser.add_argument(
        "--end",
        required=True,
        help="newest completed natural calendar month in YYYY-MM format",
    )
    backtest_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the backtest plan without database or file access",
    )
    backtest_parser.add_argument(
        "--skip-export",
        action="store_true",
        help="store backtest rows but skip the three Parquet exports",
    )
    inspect_parser = subparsers.add_parser(
        "inspect-feishu",
        help="inspect configured Feishu Bitable field metadata without writes",
    )
    inspect_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the read-only plan without network or local storage access",
    )
    inspect_records_parser = subparsers.add_parser(
        "inspect-feishu-records",
        help="inspect configured Feishu Bitable records without writes",
    )
    inspect_records_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="print the read-only record plan without configuration or network access",
    )
    inspect_v2_parser = subparsers.add_parser(
        "inspect-feishu-v2",
        help="inspect all FEISHU-004 V2 tables without writes",
    )
    inspect_v2_parser.add_argument(
        "--read-only",
        required=True,
        action="store_true",
        help="require the GET-only field and record-count preflight mode",
    )
    v2_provision_parser = subparsers.add_parser(
        "provision-feishu-v2",
        help="plan or explicitly provision the five FEISHU-004 V2 table schemas",
    )
    v2_provision_mode = v2_provision_parser.add_mutually_exclusive_group(required=True)
    v2_provision_mode.add_argument(
        "--dry-run",
        action="store_true",
        help="inspect all five table schemas without creating fields",
    )
    v2_provision_mode.add_argument(
        "--apply",
        action="store_true",
        help="create only missing fields after the complete gated preflight",
    )
    v2_provision_parser.add_argument(
        "--expected-missing-field-count",
        type=int,
        default=None,
        help="required exact missing-field count for --apply",
    )
    provision_parser = subparsers.add_parser(
        "provision-feishu-schema",
        help="plan or provision the configured Feishu Bitable trend-score fields",
    )
    provision_mode = provision_parser.add_mutually_exclusive_group()
    provision_mode.add_argument(
        "--plan-only",
        action="store_true",
        help="validate and print the desired schema without network or local storage access",
    )
    provision_mode.add_argument(
        "--apply",
        action="store_true",
        help="create missing fields after a complete live compatibility check",
    )
    v2_plan_parser = subparsers.add_parser(
        "plan-feishu-v2",
        help="print the credential-free FEISHU-004 V2 schema plan",
    )
    v2_plan_parser.add_argument(
        "--plan-only",
        action="store_true",
        help="build the pure local schema plan without configuration or side effects",
    )
    sync_parser = subparsers.add_parser(
        "sync-feishu-trends",
        help="plan or explicitly synchronize stored monthly trend scores to Feishu",
    )
    sync_mode = sync_parser.add_mutually_exclusive_group()
    sync_mode.add_argument(
        "--plan-only",
        action="store_true",
        help="print the credential-free synchronization contract",
    )
    sync_mode.add_argument(
        "--apply",
        action="store_true",
        help="apply idempotent batch record synchronization and verify it",
    )
    v2_record_parser = subparsers.add_parser(
        "sync-feishu-v2",
        help=(
            "run the explicitly gated FEISHU-004 five-table read-only dry-run "
            "or business-record Apply workflow"
        ),
    )
    v2_record_mode = v2_record_parser.add_mutually_exclusive_group(required=True)
    v2_record_mode.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "run the authenticated read-only dry-run; no field, record, or "
            "delete mutation endpoints are used"
        ),
    )
    v2_record_mode.add_argument(
        "--apply",
        action="store_true",
        help=(
            "run the explicitly gated record Apply; all expected-state arguments "
            "are required"
        ),
    )
    v2_record_parser.add_argument(
        "--expected-plan-fingerprint",
        type=_parse_plan_fingerprint,
        help="expected deterministic plan fingerprint from the immediately preceding Dry-run",
    )
    v2_record_parser.add_argument(
        "--expected-desired-record-count",
        type=_parse_non_negative_cli_int,
        help="expected desired-record count from the immediately preceding Dry-run",
    )
    v2_record_parser.add_argument(
        "--expected-current-record-count",
        type=_parse_non_negative_cli_int,
        help="expected current-record count from the immediately preceding Dry-run",
    )
    v2_record_parser.add_argument(
        "--expected-create-count",
        type=_parse_non_negative_cli_int,
        help="expected create count from the immediately preceding Dry-run",
    )
    v2_record_parser.add_argument(
        "--expected-update-count",
        type=_parse_non_negative_cli_int,
        help="expected update count from the immediately preceding Dry-run",
    )
    v2_record_parser.add_argument(
        "--expected-unchanged-count",
        type=_parse_non_negative_cli_int,
        help="expected unchanged count from the immediately preceding Dry-run",
    )
    v2_record_parser.add_argument(
        "--history-start",
        default="2023-08",
        help="first completed history month for the stored projection (default: 2023-08)",
    )
    v2_record_parser.add_argument(
        "--history-end",
        default="2026-07",
        help="last completed history month for the stored projection (default: 2026-07)",
    )
    v2_record_parser.add_argument(
        "--decision-month",
        default="2026-07",
        help="stored decision month to project (default: 2026-07)",
    )
    migration_parser = subparsers.add_parser(
        "migrate-feishu-primary-v2",
        help=(
            "run the explicitly gated FEISHU-004 business-readable Primary Text "
            "migration Dry-run or Apply workflow"
        ),
    )
    migration_mode = migration_parser.add_mutually_exclusive_group(required=True)
    migration_mode.add_argument(
        "--dry-run",
        action="store_true",
        help="inspect and classify all five tables without mutation",
    )
    migration_mode.add_argument(
        "--apply",
        action="store_true",
        help="apply the explicitly approved title/key migration",
    )
    migration_parser.add_argument(
        "--expected-plan-fingerprint",
        type=_parse_plan_fingerprint,
        help="expected fingerprint from the immediately preceding migration Dry-run",
    )
    migration_parser.add_argument(
        "--expected-missing-technical-key-field-count",
        type=_parse_non_negative_cli_int,
        help="expected missing normal technical_key field count",
    )
    migration_parser.add_argument(
        "--expected-legacy-managed-count",
        type=_parse_non_negative_cli_int,
        help="expected legacy managed-record count",
    )
    migration_parser.add_argument(
        "--expected-migrated-managed-count",
        type=_parse_non_negative_cli_int,
        help="expected already migrated managed-record count",
    )
    migration_parser.add_argument(
        "--expected-record-update-count",
        dest="expected_planned_record_update_count",
        type=_parse_non_negative_cli_int,
        help="expected planned Record-ID update count",
    )
    migration_parser.add_argument(
        "--expected-unchanged-count",
        type=_parse_non_negative_cli_int,
        help="expected unchanged managed-record count",
    )
    migration_parser.add_argument(
        "--expected-unmanaged-blank-count",
        type=_parse_non_negative_cli_int,
        help="expected unmanaged blank-record count",
    )
    migration_parser.add_argument(
        "--expected-unmanaged-nonblank-count",
        type=_parse_non_negative_cli_int,
        help="expected unmanaged nonblank-record count",
    )
    optional_migration_expected_args = (
        (
            "desired-record-count",
            "expected_desired_record_count",
            "expected desired record count",
        ),
        (
            "current-record-count",
            "expected_current_record_count",
            "expected current record count",
        ),
        (
            "compatible-technical-key-field-count",
            "expected_compatible_technical_key_field_count",
            "expected compatible technical_key field count",
        ),
        (
            "incompatible-technical-key-field-count",
            "expected_incompatible_technical_key_field_count",
            "expected incompatible technical_key field count",
        ),
        (
            "technical-key-copied-title-pending-count",
            "expected_technical_key_copied_title_pending_count",
            "expected copied-key/title-pending count",
        ),
        ("title-drift-count", "expected_title_drift_count", "expected title-drift count"),
        ("invalid-count", "expected_invalid_count", "expected invalid-record count"),
        ("conflict-count", "expected_conflict_count", "expected conflicting-record count"),
        (
            "duplicate-managed-key-count",
            "expected_duplicate_managed_key_count",
            "expected duplicate managed-key count",
        ),
        (
            "planned-field-create-count",
            "expected_planned_field_create_count",
            "expected planned field-create count",
        ),
    )
    for option_name, destination, help_text in optional_migration_expected_args:
        migration_parser.add_argument(
            f"--expected-{option_name}",
            dest=destination,
            type=_parse_non_negative_cli_int,
            help=help_text,
        )
    migration_parser.add_argument(
        "--history-start",
        default="2023-08",
        help="first completed history month for the stored projection (default: 2023-08)",
    )
    migration_parser.add_argument(
        "--history-end",
        default="2026-07",
        help="last completed history month for the stored projection (default: 2026-07)",
    )
    migration_parser.add_argument(
        "--decision-month",
        default="2026-07",
        help="stored decision month to project (default: 2026-07)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the requested local command and return a categorized exit code."""

    args = build_parser().parse_args(argv)
    if args.command == "sync-feishu-v2":
        expected_state_arguments = (
            "expected_plan_fingerprint",
            "expected_desired_record_count",
            "expected_current_record_count",
            "expected_create_count",
            "expected_update_count",
            "expected_unchanged_count",
        )
        supplied_expected_state = tuple(
            name
            for name in expected_state_arguments
            if getattr(args, name) is not None
        )
        if args.dry_run and supplied_expected_state:
            _print_error("Apply-only expected-state arguments are invalid with --dry-run")
            return 2
        if args.apply and len(supplied_expected_state) != len(expected_state_arguments):
            _print_error(
                "--apply requires all expected-state arguments: "
                "plan fingerprint and desired/current/create/update/unchanged counts"
            )
            return 2
    if args.command == "migrate-feishu-primary-v2":
        migration_expected_arguments = (
            "expected_plan_fingerprint",
            "expected_missing_technical_key_field_count",
            "expected_legacy_managed_count",
            "expected_migrated_managed_count",
            "expected_planned_record_update_count",
            "expected_unchanged_count",
            "expected_unmanaged_blank_count",
            "expected_unmanaged_nonblank_count",
            "expected_desired_record_count",
            "expected_current_record_count",
            "expected_compatible_technical_key_field_count",
            "expected_incompatible_technical_key_field_count",
            "expected_technical_key_copied_title_pending_count",
            "expected_title_drift_count",
            "expected_invalid_count",
            "expected_conflict_count",
            "expected_duplicate_managed_key_count",
            "expected_planned_field_create_count",
        )
        supplied_migration_expected = tuple(
            name
            for name in migration_expected_arguments
            if getattr(args, name) is not None
        )
        if args.dry_run and supplied_migration_expected:
            _print_error(
                "Apply-only expected-state arguments are invalid with "
                "--dry-run"
            )
            return 2
        minimum_migration_expected = migration_expected_arguments[:8]
        if args.apply and any(
            getattr(args, name) is None for name in minimum_migration_expected
        ):
            _print_error(
                "--apply requires all minimum migration expected-state arguments"
            )
            return 2
    if args.command == "provision-feishu-v2":
        if args.dry_run and args.expected_missing_field_count is not None:
            _print_error(
                "--expected-missing-field-count is only valid with --apply"
            )
            return 2
        try:
            provisioning_request = FeishuV2FieldProvisioningRequest(
                dry_run=args.dry_run,
                apply=args.apply,
                expected_missing_field_count=args.expected_missing_field_count,
            )
            validate_feishu_v2_field_provisioning_request(provisioning_request)
        except FeishuV2FieldProvisioningRequestError as error:
            _print_error(str(error))
            return 2
    if args.command == "plan-feishu-v2":
        if not args.plan_only:
            _print_error(
                "live FEISHU-004 V2 operations are not implemented in Phase B; use --plan-only"
            )
            return 2
        try:
            v2_schema_plan = build_feishu_v2_schema_plan()
            validate_feishu_v2_schema_plan(v2_schema_plan)
            print(format_feishu_v2_schema_plan_only(v2_schema_plan))
        except FeishuError:
            _print_error("FEISHU-004 V2 schema plan is invalid")
            return 2
        except Exception:
            _print_error("FEISHU-004 V2 schema planning failed")
            return 4
        return 0
    if args.command == "derive-monetization" and args.plan_only:
        try:
            monetization_plan = derive_monetization(
                DeriveMonetizationRequest(
                    start_month=args.start,
                    end_month=args.end,
                    database_path=Path(DEFAULT_DATABASE_PATH),
                    export_directory=Path(DEFAULT_EXPORT_DIRECTORY),
                    plan_only=True,
                ),
                current_utc=datetime.now(UTC),
            )
        except (InvalidMonthError, WorkflowError) as error:
            _print_error(str(error))
            return 2
        print(format_derive_monetization_summary(monetization_plan))
        return 0
    if args.command == "decide-themes" and args.plan_only:
        try:
            decision_plan = run_theme_decision_workflow(
                DecideThemesRequest(
                    month=args.month,
                    database_path=Path(DEFAULT_DATABASE_PATH),
                    export_directory=Path(DEFAULT_EXPORT_DIRECTORY),
                    plan_only=True,
                    skip_export=args.skip_export,
                ),
                current_utc=datetime.now(UTC),
            )
        except (InvalidMonthError, WorkflowError) as error:
            _print_error(str(error))
            return 2
        print(format_decide_themes_summary(decision_plan))
        return 0
    if args.command == "provision-feishu-schema" and args.plan_only:
        try:
            print(format_feishu_schema_plan_only())
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        return 0
    if args.command == "inspect-feishu-records" and args.plan_only:
        print(format_feishu_record_inspection_plan())
        return 0
    if args.command == "sync-feishu-trends" and args.plan_only:
        try:
            print(format_feishu_trend_sync_plan_only())
        except (FeishuConfigurationError, FeishuSyncIntegrityError) as error:
            _print_error(str(error))
            return 2
        return 0
    if args.command == "aggregate-themes" and args.plan_only:
        try:
            aggregate_plan_summary = aggregate_themes(
                AggregateThemesRequest(
                    start_month=args.start,
                    end_month=args.end,
                    database_path=Path(DEFAULT_DATABASE_PATH),
                    export_directory=Path(DEFAULT_EXPORT_DIRECTORY),
                    plan_only=True,
                ),
                AppConfig.model_construct(),
                current_utc=datetime.now(UTC),
            )
        except (InvalidMonthError, WorkflowError) as error:
            _print_error(str(error))
            return 2
        print(format_aggregate_themes_summary(aggregate_plan_summary))
        return 0
    if args.command == "model-themes" and args.plan_only:
        try:
            model_plan_summary = model_themes(
                ModelThemesRequest(
                    start_month=args.start,
                    end_month=args.end,
                    database_path=Path(DEFAULT_DATABASE_PATH),
                    export_directory=Path(DEFAULT_EXPORT_DIRECTORY),
                    plan_only=True,
                ),
                AppConfig.model_construct(),
                current_utc=datetime.now(UTC),
            )
        except (InvalidMonthError, WorkflowError) as error:
            _print_error(str(error))
            return 2
        print(format_model_themes_summary(model_plan_summary))
        return 0
    if args.command == "backtest-themes" and args.plan_only:
        try:
            backtest_plan_summary = backtest_themes(
                BacktestThemesRequest(
                    start_month=args.start,
                    end_month=args.end,
                    database_path=Path(DEFAULT_DATABASE_PATH),
                    export_directory=Path(DEFAULT_EXPORT_DIRECTORY),
                    plan_only=True,
                ),
                AppConfig.model_construct(),
                current_utc=datetime.now(UTC),
            )
        except (InvalidMonthError, WorkflowError, ValueError) as error:
            _print_error(str(error))
            return 2
        print(format_backtest_themes_summary(backtest_plan_summary))
        return 0
    if args.command == "inspect-history" and args.plan_only:
        try:
            history_plan_summary = inspect_history(
                HistoryInspectionRequest(
                    start_month=args.start,
                    end_month=args.end,
                    plan_only=True,
                    require_complete=args.require_complete,
                ),
                current_utc=datetime.now(UTC),
            )
        except (InvalidMonthError, WorkflowError) as error:
            _print_error(str(error))
            return 2
        print(format_history_inspection_plan(history_plan_summary))
        return 0

    try:
        config = load_config()
        configure_logging(config.log_level)
    except (ValidationError, ValueError, OSError):
        _print_error("invalid local configuration")
        return 2
    except Exception:
        _print_error("invalid local configuration")
        return 2

    if args.command == "migrate-feishu-primary-v2":
        try:
            migration_request = FeishuV2PrimaryMigrationRequest(
                projection_request=FeishuV2StoredProjectionRequest(
                    scope_name=config.sensor_tower_scope_name,
                    history_start_month=args.history_start,
                    history_end_month=args.history_end,
                    decision_month=args.decision_month,
                    database_path=config.database_path,
                    plan_only=False,
                ),
                dry_run=args.dry_run,
                apply=args.apply,
                expected_plan_fingerprint=args.expected_plan_fingerprint,
                expected_missing_technical_key_field_count=(
                    args.expected_missing_technical_key_field_count
                ),
                expected_legacy_managed_count=args.expected_legacy_managed_count,
                expected_migrated_managed_count=args.expected_migrated_managed_count,
                expected_planned_record_update_count=(
                    args.expected_planned_record_update_count
                ),
                expected_unchanged_count=args.expected_unchanged_count,
                expected_unmanaged_blank_count=args.expected_unmanaged_blank_count,
                expected_unmanaged_nonblank_count=args.expected_unmanaged_nonblank_count,
                expected_desired_record_count=args.expected_desired_record_count,
                expected_current_record_count=args.expected_current_record_count,
                expected_compatible_technical_key_field_count=(
                    args.expected_compatible_technical_key_field_count
                ),
                expected_incompatible_technical_key_field_count=(
                    args.expected_incompatible_technical_key_field_count
                ),
                expected_technical_key_copied_title_pending_count=(
                    args.expected_technical_key_copied_title_pending_count
                ),
                expected_title_drift_count=args.expected_title_drift_count,
                expected_invalid_count=args.expected_invalid_count,
                expected_conflict_count=args.expected_conflict_count,
                expected_duplicate_managed_key_count=(
                    args.expected_duplicate_managed_key_count
                ),
                expected_planned_field_create_count=(
                    args.expected_planned_field_create_count
                ),
            )
            validate_feishu_v2_primary_migration_request(migration_request)
            migration_summary = run_feishu_v2_primary_migration(
                config,
                migration_request,
                current_utc=datetime.now(UTC),
            )
            validate_feishu_v2_primary_migration_summary(migration_summary)
        except FeishuV2PrimaryMigrationRequestError as error:
            _print_error(str(error))
            return 2
        except FeishuV2PrimaryMigrationExpectedStateMismatchError as error:
            _print_error(str(error))
            return 4
        except FeishuV2PrimaryMigrationFingerprintMismatchError as error:
            _print_error(str(error))
            return 4
        except (FeishuV2PrimaryMigrationSchemaError, FeishuV2PrimaryMigrationBlockedError) as error:
            _print_error(str(error))
            return 4
        except FeishuV2PrimaryMigrationPartialError as error:
            _print_error(str(error))
            return 5
        except (
            FeishuV2PrimaryMigrationFinalSchemaRereadError,
            FeishuV2PrimaryMigrationFinalRecordRereadError,
            FeishuV2PrimaryMigrationConvergenceError,
        ) as error:
            _print_error(str(error))
            return 6
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuV2PrimaryMigrationError as error:
            _print_error(str(error))
            return 3
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 2
        except OSError:
            _print_error("local FEISHU-004 D4C1 migration operation failed")
            return 4
        except Exception:
            _print_error("FEISHU-004 D4C1 migration failed")
            return 4

        print(format_feishu_v2_primary_migration_summary(migration_summary))
        return 0 if migration_summary.safety_gate == "passed" else 4

    if args.command == "sync-feishu-v2" and args.dry_run:
        try:
            dry_run_request = FeishuV2RecordDryRunRequest(
                projection_request=FeishuV2StoredProjectionRequest(
                    scope_name=config.sensor_tower_scope_name,
                    history_start_month=args.history_start,
                    history_end_month=args.history_end,
                    decision_month=args.decision_month,
                    database_path=config.database_path,
                    plan_only=False,
                ),
                dry_run=True,
            )
            dry_run_summary = run_feishu_v2_record_dry_run(
                config,
                dry_run_request,
                current_utc=datetime.now(UTC),
            )
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuV2RecordDryRunSchemaError as error:
            _print_error(str(error))
            return 4
        except FeishuSyncIntegrityError as error:
            _print_error(str(error))
            return 4
        except FeishuV2StoredProjectionWorkflowError as error:
            _print_error(str(error))
            return 4
        except FeishuV2RecordDryRunError as error:
            _print_error(str(error))
            return 3
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 2
        except OSError:
            _print_error("local FEISHU-004 D3B1 record dry-run operation failed")
            return 4
        except Exception:
            _print_error("FEISHU-004 D3B1 record dry-run failed")
            return 4

        print(format_feishu_v2_record_dry_run_summary(dry_run_summary))
        return 0 if dry_run_summary.safety_gate_result == "passed" else 4

    if args.command == "sync-feishu-v2" and args.apply:
        try:
            apply_request = FeishuV2RecordApplyRequest(
                projection_request=FeishuV2StoredProjectionRequest(
                    scope_name=config.sensor_tower_scope_name,
                    history_start_month=args.history_start,
                    history_end_month=args.history_end,
                    decision_month=args.decision_month,
                    database_path=config.database_path,
                    plan_only=False,
                ),
                expected_plan_fingerprint=args.expected_plan_fingerprint,
                expected_desired_record_count=args.expected_desired_record_count,
                expected_current_record_count=args.expected_current_record_count,
                expected_create_count=args.expected_create_count,
                expected_update_count=args.expected_update_count,
                expected_unchanged_count=args.expected_unchanged_count,
            )
            validate_feishu_v2_record_apply_request(apply_request)
            apply_summary = run_feishu_v2_record_apply(
                config,
                apply_request,
                current_utc=datetime.now(UTC),
            )
            validate_feishu_v2_record_apply_summary(apply_summary)
        except FeishuV2RecordApplyRequestError as error:
            _print_error(str(error))
            return 2
        except FeishuV2RecordApplyExpectedStateMismatchError as error:
            _print_error(str(error))
            return 4
        except FeishuV2RecordApplyFingerprintMismatchError as error:
            _print_error(str(error))
            return 4
        except FeishuV2RecordApplySchemaError as error:
            _print_error(str(error))
            return 4
        except FeishuV2RecordApplyPartialError as error:
            _print_error(str(error))
            return 5
        except (FeishuV2RecordApplyFinalRereadError, FeishuV2RecordApplyConvergenceError) as error:
            _print_error(str(error))
            return 6
        except FeishuSyncIntegrityError as error:
            _print_error(str(error))
            return 4
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuV2RecordApplyError as error:
            _print_error(str(error))
            return 3
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 2
        except OSError:
            _print_error("local FEISHU-004 D3B2 record Apply operation failed")
            return 4
        except Exception:
            _print_error("FEISHU-004 D3B2 record Apply failed")
            return 4

        print(format_feishu_v2_record_apply_summary(apply_summary))
        return 0

    if args.command == "inspect-feishu-v2":
        started_at = perf_counter()
        try:
            preflight_request = FeishuV2ReadOnlyPreflightRequest(
                read_only=args.read_only
            )
            validate_feishu_v2_readonly_preflight_request(preflight_request)
            preflight_result = run_feishu_v2_readonly_preflight(
                config,
                request=preflight_request,
            )
            validate_feishu_v2_readonly_preflight_result(preflight_result)
            preflight_summary = format_feishu_v2_readonly_preflight_summary(
                preflight_result,
                elapsed_seconds=perf_counter() - started_at,
            )
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuV2ReadOnlyPreflightError as error:
            _print_error(str(error))
            return 4
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local FEISHU-004 V2 inspection operation failed")
            return 4
        except Exception:
            _print_error("FEISHU-004 V2 read-only inspection failed")
            return 4

        print(preflight_summary)
        return 4 if preflight_result.has_blockers else 0

    if args.command == "provision-feishu-v2":
        started_at = perf_counter()
        try:
            if provisioning_request.dry_run:
                provisioning_plan = plan_feishu_v2_field_provisioning(
                    config,
                    provisioning_request,
                )
                validate_feishu_v2_field_provisioning_plan(provisioning_plan)
                provisioning_summary = format_feishu_v2_field_provisioning_plan(
                    provisioning_plan,
                    elapsed_seconds=perf_counter() - started_at,
                )
            else:
                provisioning_result = provision_feishu_v2_fields(
                    config,
                    provisioning_request,
                )
                validate_feishu_v2_field_provisioning_result(provisioning_result)
                provisioning_summary = format_feishu_v2_field_provisioning_result(
                    provisioning_result,
                    elapsed_seconds=perf_counter() - started_at,
                )
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuV2ExpectedMissingFieldCountMismatchError as error:
            _print_error(str(error))
            return 4
        except FeishuV2FieldProvisioningBlockedError as error:
            _print_error(str(error))
            return 4
        except FeishuV2PartialFieldProvisioningError as error:
            _print_error(str(error))
            return 5
        except FeishuV2FieldProvisioningVerificationError as error:
            _print_error(str(error))
            return 6
        except FeishuV2FieldProvisioningRequestError as error:
            _print_error(str(error))
            return 2
        except FeishuV2FieldProvisioningError as error:
            _print_error(str(error))
            return 3
        except FeishuSchemaIntegrityError as error:
            _print_error(str(error))
            return 3
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local FEISHU-004 D3A1 provisioning operation failed")
            return 3
        except Exception:
            _print_error("FEISHU-004 D3A1 field provisioning failed")
            return 3

        print(provisioning_summary)
        if provisioning_request.dry_run and provisioning_plan.has_blockers:
            return 4
        return 0

    if args.command is None:
        LOGGER.info("bootstrap startup complete: %s", config.app_name)
        return 0

    if args.command == "inspect-feishu":
        if args.plan_only:
            print(format_feishu_inspection_plan(config))
            return 0
        try:
            inspection_result = inspect_feishu(config)
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local Feishu inspection operation failed")
            return 4
        except Exception:
            _print_error("Feishu inspection failed")
            return 4

        print(format_feishu_inspection_summary(inspection_result))
        return 0

    if args.command == "inspect-feishu-records":
        try:
            record_inspection_result = inspect_feishu_records(config)
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuSchemaIntegrityError as error:
            _print_error(str(error))
            return 4
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local Feishu record inspection operation failed")
            return 4
        except Exception:
            _print_error("Feishu record inspection failed")
            return 4

        print(format_feishu_record_inspection_summary(record_inspection_result))
        return 0

    if args.command == "provision-feishu-schema":
        try:
            if args.apply:
                provision_result = provision_feishu_schema(config)
                print(format_feishu_schema_provision_result(provision_result))
            else:
                schema_plan = plan_feishu_schema(config)
                print(format_feishu_schema_plan(schema_plan))
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuSchemaIntegrityError as error:
            _print_error(str(error))
            return 4
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local Feishu schema operation failed")
            return 4
        except Exception:
            _print_error("Feishu schema provisioning failed")
            return 4
        return 0

    if args.command == "sync-feishu-trends":
        try:
            sync_request = SyncFeishuTrendsRequest(
                database_path=config.database_path,
                plan_only=args.plan_only,
                apply=args.apply,
            )
            sync_summary = sync_feishu_trends(sync_request, config)
        except FeishuConfigurationError as error:
            _print_error(str(error))
            return 2
        except FeishuSchemaIntegrityError as error:
            _print_error(str(error))
            return 4
        except FeishuSyncIntegrityError as error:
            _print_error(str(error))
            return 4
        except FeishuError as error:
            _print_error(str(error))
            return 3
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 2
        except OSError:
            _print_error("local Feishu trend synchronization operation failed")
            return 4
        except Exception:
            _print_error("Feishu trend synchronization failed")
            return 4

        print(format_feishu_trend_sync_summary(sync_summary))
        return 0

    if args.command == "collect-month":
        current_utc = datetime.now(UTC)
        request = CollectMonthRequest(
            month=args.month,
            database_path=config.database_path,
            export_directory=config.export_directory,
            plan_only=args.plan_only,
            skip_export=args.skip_export,
        )
        try:
            summary = collect_month(
                request,
                config,
                current_utc=current_utc,
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except SensorTowerConfigurationError as error:
            _print_error(str(error))
            return 2
        except SensorTowerError as error:
            _print_error(str(error))
            return 3
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local storage operation failed")
            return 4
        except Exception:
            _print_error("collection failed")
            return 4

        print(format_collection_summary(summary))
        return 0

    if args.command == "decide-themes":
        decision_request = DecideThemesRequest(
            month=args.month,
            database_path=config.database_path,
            export_directory=config.export_directory,
            plan_only=False,
            skip_export=args.skip_export,
        )
        try:
            decision_summary = run_theme_decision_workflow(
                decision_request,
                config,
                current_utc=datetime.now(UTC),
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except DecisionThemesError:
            _print_error("DECISION-001 workflow failed")
            return 4
        except StorageError:
            _print_error("local DECISION-001 storage operation failed")
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 2
        except OSError:
            _print_error("local DECISION-001 storage operation failed")
            return 4
        except Exception:
            _print_error("theme decision workflow failed")
            return 4

        print(format_decide_themes_summary(decision_summary))
        return 0

    if args.command == "derive-monetization":
        current_utc = datetime.now(UTC)
        monetization_request = DeriveMonetizationRequest(
            start_month=args.start,
            end_month=args.end,
            database_path=config.database_path,
            export_directory=config.export_directory,
            plan_only=args.plan_only,
            skip_export=args.skip_export,
        )
        try:
            monetization_summary = derive_monetization(
                monetization_request,
                current_utc=current_utc,
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local monetization derivation operation failed")
            return 4
        except Exception:
            _print_error("monetization derivation failed")
            return 4

        print(format_derive_monetization_summary(monetization_summary))
        return 0

    if args.command == "backfill-months":
        current_utc = datetime.now(UTC)
        backfill_request = BackfillMonthsRequest(
            start_month=args.start,
            end_month=args.end,
            database_path=config.database_path,
            export_directory=config.export_directory,
            plan_only=args.plan_only,
            refresh_existing=args.refresh_existing,
            skip_export=args.skip_export,
        )
        try:
            backfill_summary = backfill_months(
                backfill_request,
                config,
                current_utc=current_utc,
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except BackfillMonthsError as error:
            _print_error(str(error))
            return _backfill_failure_exit_code(error.failure_kind)
        except SensorTowerConfigurationError as error:
            _print_error(str(error))
            return 2
        except SensorTowerError as error:
            _print_error(str(error))
            return 3
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local storage operation failed")
            return 4
        except Exception:
            _print_error("backfill failed")
            return 4

        print(format_backfill_summary(backfill_summary))
        return 0

    if args.command == "inspect-history":
        try:
            history_summary = inspect_history(
                HistoryInspectionRequest(
                    start_month=args.start,
                    end_month=args.end,
                    database_path=config.database_path,
                    require_complete=args.require_complete,
                ),
                config,
                current_utc=datetime.now(UTC),
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except StorageError:
            _print_error("local read-only history inspection failed")
            return 4
        except WorkflowError:
            _print_error("invalid history inspection request")
            return 2
        except OSError:
            _print_error("local read-only history inspection failed")
            return 4
        except Exception:
            _print_error("history inspection failed")
            return 4
        print(format_history_inspection_summary(history_summary))
        return 0 if not args.require_complete or history_summary.structurally_complete else 4

    if args.command == "aggregate-themes":
        current_utc = datetime.now(UTC)
        aggregate_request = AggregateThemesRequest(
            start_month=args.start,
            end_month=args.end,
            database_path=config.database_path,
            export_directory=config.export_directory,
            plan_only=args.plan_only,
            skip_export=args.skip_export,
        )
        try:
            aggregate_summary = aggregate_themes(
                aggregate_request,
                config,
                current_utc=current_utc,
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except AggregationError as error:
            _print_error(str(error))
            return 3
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 3
        except OSError:
            _print_error("local storage operation failed")
            return 4
        except Exception:
            _print_error("theme aggregation failed")
            return 4

        print(format_aggregate_themes_summary(aggregate_summary))
        return 0

    if args.command == "score-themes":
        current_utc = datetime.now(UTC)
        try:
            score_request = ScoreThemesRequest(
                start_month=args.start,
                end_month=args.end,
                database_path=config.database_path,
                export_directory=config.export_directory,
                plan_only=args.plan_only,
                skip_export=args.skip_export,
                top_n=args.top,
            )
            score_summary = score_themes(
                score_request,
                config,
                current_utc=current_utc,
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except AggregationError as error:
            _print_error(str(error))
            return 3
        except StorageError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 2
        except OSError:
            _print_error("local storage operation failed")
            return 4
        except Exception:
            _print_error("theme trend scoring failed")
            return 4

        print(format_score_themes_summary(score_summary))
        return 0

    if args.command == "model-themes":
        current_utc = datetime.now(UTC)
        model_request = ModelThemesRequest(
            start_month=args.start,
            end_month=args.end,
            database_path=config.database_path,
            export_directory=config.export_directory,
            plan_only=args.plan_only,
            skip_export=args.skip_export,
        )
        try:
            model_summary = model_themes(
                model_request,
                config,
                current_utc=current_utc,
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except AggregationError as error:
            _print_error(str(error))
            return 4
        except StorageError as error:
            _print_error("local MODEL-002 storage operation failed")
            LOGGER.debug("MODEL-002 storage failure: %s", error)
            return 4
        except ModelThemesError as error:
            _print_error(str(error))
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 2
        except OSError:
            _print_error("local MODEL-002 storage operation failed")
            return 4
        except Exception:
            _print_error("theme model calculation failed")
            return 4

        print(format_model_themes_summary(model_summary))
        return 0

    if args.command == "backtest-themes":
        current_utc = datetime.now(UTC)
        backtest_request = BacktestThemesRequest(
            start_month=args.start,
            end_month=args.end,
            database_path=config.database_path,
            export_directory=config.export_directory,
            plan_only=args.plan_only,
            skip_export=args.skip_export,
        )
        try:
            backtest_summary = backtest_themes(
                backtest_request,
                config,
                current_utc=current_utc,
            )
        except InvalidMonthError as error:
            _print_error(str(error))
            return 2
        except BacktestThemesError as error:
            _print_error(str(error))
            return 4
        except StorageError:
            _print_error("local BACKTEST-001 storage operation failed")
            return 4
        except WorkflowError as error:
            _print_error(str(error))
            return 2
        except OSError:
            _print_error("local BACKTEST-001 storage operation failed")
            return 4
        except Exception:
            _print_error("theme launch-window backtest failed")
            return 4

        print(format_backtest_themes_summary(backtest_summary))
        return 0

    _print_error("unsupported command")
    return 2


def _print_error(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)


def _backfill_failure_exit_code(failure_kind: str) -> int:
    if failure_kind == "configuration":
        return 2
    if failure_kind == "storage":
        return 4
    return 3

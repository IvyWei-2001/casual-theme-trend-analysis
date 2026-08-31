"""Focused tests for FEISHU-004 Phase D1 stored projection loading."""

from __future__ import annotations

import hashlib
import json
from calendar import monthrange
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

import src.workflows.feishu_v2_projection as workflow_module
from src.analysis.models import MonthlyMarketTotal, ThemeMonthlyMetric
from src.analysis.monetization_models import (
    ThemeMonetizationObservabilityMetric,
    build_app_monetization_profiles,
)
from src.analysis.opportunity_models import ThemeRepresentativeGame
from src.storage import DuckDBRepository, MarketSnapshotRow
from src.workflows.errors import WorkflowError
from src.workflows.feishu_v2_projection import (
    FeishuV2StoredProjectionRequest,
    FeishuV2StoredProjectionResult,
    FeishuV2StoredProjectionWorkflowError,
    build_feishu_v2_stored_projection_plan,
    format_feishu_v2_stored_projection_summary,
    run_feishu_v2_stored_projection_workflow,
)

CURRENT_UTC = datetime(2026, 8, 21, 12, 0, tzinfo=UTC)
SCOPE = "synthetic_scope"
CALCULATED_AT = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)


def _period(month: str) -> tuple[date, date]:
    start = date.fromisoformat(f"{month}-01")
    return start, date(start.year, start.month, monthrange(start.year, start.month)[1])


def _total(month: str) -> MonthlyMarketTotal:
    period_start, period_end = _period(month)
    return MonthlyMarketTotal(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=period_start,
        period_end=period_end,
        snapshot_count=1,
        theme_present_count=1,
        theme_missing_count=0,
        metadata_coverage_count=1,
        units_absolute_coverage_count=1,
        units_absolute_sum=10.0,
        revenue_absolute_coverage_count=1,
        revenue_absolute_sum=20.0,
        calculated_at=CALCULATED_AT,
    )


def _metric(month: str, *, theme: str = "Theme") -> ThemeMonthlyMetric:
    period_start, period_end = _period(month)
    return ThemeMonthlyMetric(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=period_start,
        period_end=period_end,
        game_theme=theme,
        product_count=1,
        product_share=1.0,
        top_100_count=1,
        top_500_count=1,
        average_rank=1.0,
        median_rank=1.0,
        units_absolute_coverage_count=1,
        units_absolute_sum=10.0,
        units_absolute_share=1.0,
        revenue_absolute_coverage_count=1,
        revenue_absolute_sum=20.0,
        revenue_absolute_share=1.0,
        has_previous_month=True,
        new_entry_count=0,
        returning_product_count=1,
        new_entry_share=0.0,
        publisher_coverage_count=1,
        publisher_count=1,
        top_publisher_product_share=1.0,
        calculated_at=CALCULATED_AT,
    )


def _representative(month: str) -> ThemeRepresentativeGame:
    period_start, period_end = _period(month)
    return ThemeRepresentativeGame(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=period_start,
        period_end=period_end,
        game_theme="Theme",
        evidence_type="downloads_leader",
        evidence_rank=1,
        source_app_id="source-1",
        unified_app_id="unified-1",
        game_name="Game",
        publisher_display_name="Publisher",
        game_subgenre=None,
        game_product_model=None,
        game_art_style=None,
        game_setting=None,
        release_date_ww=None,
        rank_position=1,
        previous_rank_position=None,
        downloads=1.0,
        previous_downloads=None,
        downloads_change=None,
        revenue_usd=None,
        previous_revenue_usd=None,
        revenue_usd_change=None,
        is_market_new_entry=None,
        is_theme_entry=None,
        calculated_at=CALCULATED_AT,
    )


def _monetization(
    month: str,
    *,
    scope_name: str = SCOPE,
) -> ThemeMonetizationObservabilityMetric:
    period_start, period_end = _period(month)
    return ThemeMonetizationObservabilityMetric(
        scope_name=scope_name,
        cadence="monthly",
        period_start=period_start,
        period_end=period_end,
        game_theme="Theme",
        monetization_policy_version="MONETIZATION001_OBSERVABLE_REVENUE_PROXY_V1",
        product_count=2,
        observable_revenue_usd_coverage_count=2,
        observable_revenue_usd_coverage_ratio=1.0,
        observable_revenue_usd_sum=20.0,
        iaa_candidate_product_count=1,
        iaa_candidate_product_share=0.5,
        iap_or_hybrid_candidate_product_count=1,
        iap_or_hybrid_candidate_product_share=0.5,
        unknown_product_count=0,
        unknown_product_share=0.0,
        downloads_coverage_count=2,
        downloads_coverage_ratio=1.0,
        downloads_sum=10.0,
        iaa_candidate_downloads_sum=5.0,
        iaa_candidate_downloads_share=0.5,
        iap_or_hybrid_candidate_downloads_sum=5.0,
        iap_or_hybrid_candidate_downloads_share=0.5,
        unknown_downloads_sum=0.0,
        unknown_downloads_share=0.0,
        calculated_at=CALCULATED_AT,
    )


def _snapshot(month: str, source_app_id: str, rank_position: int) -> MarketSnapshotRow:
    period_start, period_end = _period(month)
    return MarketSnapshotRow(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=period_start,
        period_end=period_end,
        rank_position=rank_position,
        source_app_id=source_app_id,
        unified_app_id=f"unified-{source_app_id}",
        scope_country="WW",
        device_type="total",
        category=7012,
        data_model="DM_2025_Q2",
        source_date=datetime(period_start.year, period_start.month, 15, tzinfo=UTC),
        source_country=None,
        current_units_value=None,
        units_absolute=10.0,
        comparison_units_value=None,
        units_delta=None,
        units_transformed_delta=None,
        current_revenue_value=None,
        revenue_absolute=20.0,
        comparison_revenue_value=None,
        revenue_delta=None,
        revenue_transformed_delta=None,
        absolute=None,
        delta=None,
        transformed_delta=None,
        game_theme="Theme",
        game_genre="Puzzle",
        game_subgenre=None,
        game_product_model="context",
        game_art_style=None,
        game_setting=None,
        earliest_release_date=None,
        release_date_ww=None,
        publisher_country=None,
        most_popular_country_by_revenue=None,
        is_unified_source_value=None,
        collected_at=CALCULATED_AT,
    )


def _nonmonthly_monetization() -> ThemeMonetizationObservabilityMetric:
    row = _monetization("2026-06")
    object.__setattr__(row, "cadence", "weekly")
    return row


SOURCE_FIELDS = (
    "monthly_market_totals",
    "theme_monthly_metrics",
    "theme_market_structure_metrics",
    "theme_growth_source_metrics",
    "theme_model_summaries",
    "theme_trend_scores",
    "theme_monetization_observability_metrics",
    "theme_decision_summaries",
    "theme_launch_window_assessments",
    "theme_decision_risks",
    "theme_category_fit_assessments",
    "theme_migration_hypotheses",
    "theme_representative_games",
)


class FakeRepository:
    """Typed-reader double that exposes only D1's approved read methods."""

    def __init__(self, rows: dict[str, tuple[object, ...]], *, schema_version: int = 9) -> None:
        self.rows = rows
        self.schema_version = schema_version
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.opened_read_only = False
        self.closed = False

    def open_read_only(self) -> object:
        self.opened_read_only = True
        return self

    def verify_read_only_schema(self) -> None:
        self.calls.append(("verify_read_only_schema", {}))

    def get_schema_version(self) -> int:
        self.calls.append(("get_schema_version", {}))
        return self.schema_version

    def _get(self, name: str, **kwargs: object) -> list[Any]:
        self.calls.append((name, kwargs))
        return list(self.rows.get(name.removeprefix("get_"), ()))

    def get_monthly_market_totals(self, **kwargs: object) -> list[Any]:
        return self._get("get_monthly_market_totals", **kwargs)

    def get_theme_monthly_metrics(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_monthly_metrics", **kwargs)

    def get_theme_market_structure_metrics(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_market_structure_metrics", **kwargs)

    def get_theme_growth_source_metrics(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_growth_source_metrics", **kwargs)

    def get_theme_model_summaries(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_model_summaries", **kwargs)

    def get_theme_trend_scores(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_trend_scores", **kwargs)

    def get_theme_monetization_observability_metrics(self, **kwargs: object) -> list[Any]:
        self.calls.append(("get_theme_monetization_observability_metrics", kwargs))
        if (
            kwargs.get("period_start") is not None
            or kwargs.get("period_end") is not None
        ):
            return []
        return list(self.rows.get("theme_monetization_observability_metrics", ()))

    def get_theme_decision_summaries(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_decision_summaries", **kwargs)

    def get_theme_launch_window_assessments(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_launch_window_assessments", **kwargs)

    def get_theme_decision_risks(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_decision_risks", **kwargs)

    def get_theme_category_fit_assessments(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_category_fit_assessments", **kwargs)

    def get_theme_migration_hypotheses(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_migration_hypotheses", **kwargs)

    def get_theme_representative_games(self, **kwargs: object) -> list[Any]:
        return self._get("get_theme_representative_games", **kwargs)

    def close(self) -> None:
        self.closed = True


def _rows(
    *,
    totals: tuple[MonthlyMarketTotal, ...] = (),
    metrics: tuple[ThemeMonthlyMetric, ...] = (),
    monetization: tuple[object, ...] = (),
    representatives: tuple[ThemeRepresentativeGame, ...] = (),
) -> dict[str, tuple[object, ...]]:
    values = {field_name: () for field_name in SOURCE_FIELDS}
    values["monthly_market_totals"] = totals
    values["theme_monthly_metrics"] = metrics
    values["theme_monetization_observability_metrics"] = monetization
    values["theme_representative_games"] = representatives
    return values


def _request(
    path: Path | None = None,
    *,
    plan_only: bool = False,
) -> FeishuV2StoredProjectionRequest:
    return FeishuV2StoredProjectionRequest(
        scope_name=SCOPE,
        history_start_month="2023-08",
        history_end_month="2026-07",
        decision_month="2026-07",
        database_path=path,
        plan_only=plan_only,
    )


def _prepare_path(tmp_path: Path) -> Path:
    path = tmp_path / "evidence.duckdb"
    path.touch()
    return path


def test_plan_only_is_deterministic_and_resource_free(tmp_path: Path) -> None:
    request = _request(tmp_path / "not-created.duckdb", plan_only=True)

    def fail_factory(_: Path) -> FakeRepository:
        raise AssertionError("plan-only must not construct a repository")

    first = run_feishu_v2_stored_projection_workflow(
        request,
        current_utc=CURRENT_UTC,
        repository_factory=fail_factory,
    )
    second = run_feishu_v2_stored_projection_workflow(request, current_utc=CURRENT_UTC)

    assert first == second
    assert isinstance(first, FeishuV2StoredProjectionResult)
    assert first.plan is not None
    assert first.plan.history_month_count == 36
    assert first.plan.expected_table_keys == (
        "theme_decision_overview",
        "theme_monthly_history",
        "theme_subgenre_fit",
        "representative_game_evidence",
        "metric_definitions_data_quality",
    )
    rendered = format_feishu_v2_stored_projection_summary(first)
    assert "database=false" in rendered
    assert "file_writes=false" in rendered
    assert not request.database_path.is_file()  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("field_name", "value"),
    (
        ("history_start_month", "2023-8"),
        ("history_end_month", "2026-08"),
        ("decision_month", "2026-08"),
    ),
)
def test_plan_only_rejects_invalid_or_incomplete_months(
    field_name: str,
    value: str,
) -> None:
    values = {
        "scope_name": SCOPE,
        "history_start_month": "2023-08",
        "history_end_month": "2026-07",
        "decision_month": "2026-07",
        "plan_only": True,
    }
    values[field_name] = value
    request = FeishuV2StoredProjectionRequest(**values)  # type: ignore[arg-type]
    with pytest.raises(WorkflowError):
        build_feishu_v2_stored_projection_plan(request, current_utc=CURRENT_UTC)


def test_plan_only_rejects_reversed_and_outside_decision_range() -> None:
    reversed_request = replace(
        _request(plan_only=True),
        history_start_month="2026-07",
        history_end_month="2023-08",
    )
    outside_request = replace(_request(plan_only=True), decision_month="2022-12")
    with pytest.raises(WorkflowError):
        build_feishu_v2_stored_projection_plan(reversed_request, current_utc=CURRENT_UTC)
    with pytest.raises(WorkflowError):
        build_feishu_v2_stored_projection_plan(outside_request, current_utc=CURRENT_UTC)


def test_stored_loading_uses_exact_thirteen_families_and_delegates_to_c1(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = _prepare_path(tmp_path)
    rows = _rows(
        totals=(_total("2026-06"), _total("2026-07")),
        metrics=(_metric("2026-06"), _metric("2026-07")),
        representatives=(_representative("2026-06"), _representative("2026-07")),
        monetization=(
            _monetization("2026-06"),
            _monetization("2026-07"),
            _monetization("2026-05"),
        ),
    )
    repository = FakeRepository(rows)
    captured: list[object] = []
    real_builder = workflow_module.build_feishu_v2_business_projection

    def capture_builder(sources: object) -> Any:
        captured.append(sources)
        return real_builder(sources)  # type: ignore[arg-type]

    monkeypatch.setattr(workflow_module, "build_feishu_v2_business_projection", capture_builder)
    result = run_feishu_v2_stored_projection_workflow(
        replace(
            _request(path),
            history_start_month="2026-06",
            history_end_month="2026-07",
        ),
        current_utc=CURRENT_UTC,
        repository=repository,
    )

    assert len(captured) == 1
    assert result.source_counts.monthly_market_totals == 2
    assert result.source_counts.theme_monthly_metrics == 2
    assert result.source_counts.theme_monetization_observability_metrics == 2
    assert result.source_counts.theme_representative_games == 2
    assert result.projected_table_counts.theme_monthly_history == 2
    assert result.projected_table_counts.metric_definitions_data_quality == 40
    assert result.projection is not None
    history = next(
        table for table in result.projection.tables if table.table_key == "theme_monthly_history"
    )
    statuses = [record.fields["monetization_observability_status"] for record in history.records]
    assert all(status is not None for status in statuses)
    assert [json.loads(status)["product_count"] for status in statuses] == [2, 2]
    monetization_calls = [
        kwargs
        for name, kwargs in repository.calls
        if name == "get_theme_monetization_observability_metrics"
    ]
    assert len(monetization_calls) == 1
    assert monetization_calls[0]["scope_name"] == SCOPE
    assert monetization_calls[0]["cadence"] == "monthly"
    assert monetization_calls[0].get("period_start") is None
    assert monetization_calls[0].get("period_end") is None
    reader_names = [name for name, _kwargs in repository.calls]
    assert reader_names[:2] == ["verify_read_only_schema", "get_schema_version"]
    assert reader_names[2:] == [
        f"get_{field_name}" for field_name in SOURCE_FIELDS
    ]
    assert repository.opened_read_only is True
    assert repository.closed is True
    assert all("database_path" not in repr(result) for _ in [0])


def test_stored_loading_is_order_independent_and_preserves_optional_absence(tmp_path: Path) -> None:
    path = _prepare_path(tmp_path)
    forward = _rows(
        totals=(_total("2026-06"), _total("2026-07")),
        metrics=(_metric("2026-06"), _metric("2026-07")),
    )
    shuffled = _rows(
        totals=(_total("2026-07"), _total("2026-06")),
        metrics=(_metric("2026-07"), _metric("2026-06")),
    )
    request = replace(
        _request(path),
        history_start_month="2026-06",
        history_end_month="2026-07",
    )
    first = run_feishu_v2_stored_projection_workflow(
        request,
        current_utc=CURRENT_UTC,
        repository=FakeRepository(forward),
    )
    second = run_feishu_v2_stored_projection_workflow(
        request,
        current_utc=CURRENT_UTC,
        repository=FakeRepository(shuffled),
    )
    assert first == second
    assert first.source_counts.theme_market_structure_metrics == 0
    assert first.source_counts.theme_model_summaries == 0
    assert first.projection is not None
    history = next(
        table for table in first.projection.tables if table.table_key == "theme_monthly_history"
    )
    assert all(
        record.fields["monetization_observability_status"] is None
        for record in history.records
    )
    assert "source_identity" not in repr(first)
    assert "Theme" not in repr(first)


def test_monetization_history_population_order_is_deterministic(tmp_path: Path) -> None:
    path = _prepare_path(tmp_path)
    request = replace(
        _request(path),
        history_start_month="2026-06",
        history_end_month="2026-07",
    )
    forward = _rows(
        totals=(_total("2026-06"), _total("2026-07")),
        metrics=(_metric("2026-06"), _metric("2026-07")),
        monetization=(
            _monetization("2026-06"),
            _monetization("2026-07"),
            _monetization("2026-05"),
        ),
    )
    shuffled = _rows(
        totals=(_total("2026-07"), _total("2026-06")),
        metrics=(_metric("2026-07"), _metric("2026-06")),
        monetization=(
            _monetization("2026-05"),
            _monetization("2026-07"),
            _monetization("2026-06"),
        ),
    )

    first = run_feishu_v2_stored_projection_workflow(
        request,
        current_utc=CURRENT_UTC,
        repository=FakeRepository(forward),
    )
    second = run_feishu_v2_stored_projection_workflow(
        request,
        current_utc=CURRENT_UTC,
        repository=FakeRepository(shuffled),
    )

    assert first == second
    assert first.source_counts.theme_monetization_observability_metrics == 2


@pytest.mark.parametrize(
    "invalid_row",
    [
        pytest.param(
            _monetization("2026-06", scope_name="other_scope"),
            id="wrong_scope",
        ),
        pytest.param(_nonmonthly_monetization(), id="non_monthly"),
        pytest.param(object(), id="unexpected_model"),
    ],
)
def test_monetization_history_rejects_invalid_population_rows(
    tmp_path: Path,
    invalid_row: object,
) -> None:
    request = replace(
        _request(_prepare_path(tmp_path)),
        history_start_month="2026-06",
        history_end_month="2026-07",
    )
    with pytest.raises(FeishuV2StoredProjectionWorkflowError):
        run_feishu_v2_stored_projection_workflow(
            request,
            current_utc=CURRENT_UTC,
            repository=FakeRepository(
                _rows(
                    totals=(_total("2026-06"), _total("2026-07")),
                    metrics=(_metric("2026-06"), _metric("2026-07")),
                    monetization=(invalid_row,),
                )
            ),
        )


def test_monetization_history_rejects_duplicate_selected_identity(tmp_path: Path) -> None:
    request = replace(
        _request(_prepare_path(tmp_path)),
        history_start_month="2026-06",
        history_end_month="2026-07",
    )
    with pytest.raises(FeishuV2StoredProjectionWorkflowError):
        run_feishu_v2_stored_projection_workflow(
            request,
            current_utc=CURRENT_UTC,
            repository=FakeRepository(
                _rows(
                    totals=(_total("2026-06"), _total("2026-07")),
                    metrics=(_metric("2026-06"), _metric("2026-07")),
                    monetization=(_monetization("2026-06"), _monetization("2026-06")),
                )
            ),
        )


def test_stored_loading_rejects_scope_duplicate_and_anchor_mismatch(tmp_path: Path) -> None:
    path = _prepare_path(tmp_path)
    request = replace(
        _request(path),
        history_start_month="2026-06",
        history_end_month="2026-07",
    )
    wrong_scope = replace(_total("2026-06"), scope_name="other_scope")
    with pytest.raises(FeishuV2StoredProjectionWorkflowError):
        run_feishu_v2_stored_projection_workflow(
            request,
            current_utc=CURRENT_UTC,
            repository=FakeRepository(
                _rows(
                    totals=(wrong_scope, _total("2026-07")),
                    metrics=(_metric("2026-06"), _metric("2026-07")),
                )
            ),
        )
    with pytest.raises(FeishuV2StoredProjectionWorkflowError):
        run_feishu_v2_stored_projection_workflow(
            request,
            current_utc=CURRENT_UTC,
            repository=FakeRepository(
                _rows(
                    totals=(_total("2026-06"), _total("2026-06")),
                    metrics=(_metric("2026-06"), _metric("2026-07")),
                )
            ),
        )
    with pytest.raises(FeishuV2StoredProjectionWorkflowError):
        run_feishu_v2_stored_projection_workflow(
            request,
            current_utc=CURRENT_UTC,
            repository=FakeRepository(
                _rows(
                    totals=(_total("2026-06"), _total("2026-07")),
                    metrics=(_metric("2026-06"), _metric("2026-06")),
                )
            ),
        )


def test_schema_version_must_be_exactly_nine(tmp_path: Path) -> None:
    path = _prepare_path(tmp_path)
    repository = FakeRepository(_rows(), schema_version=8)
    with pytest.raises(FeishuV2StoredProjectionWorkflowError, match="schema version 9"):
        run_feishu_v2_stored_projection_workflow(
            replace(_request(path), history_start_month="2026-07"),
            current_utc=CURRENT_UTC,
            repository=repository,
        )
    assert repository.closed is True


def test_temp_schema_v9_run_is_read_only_and_leaves_store_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "schema-v9.duckdb"
    writer = DuckDBRepository(path)
    writer.open()
    writer.initialize_schema()
    months = ("2026-06", "2026-07")
    writer.replace_theme_monthly_range(
        [_total(month) for month in months],
        [_metric(month) for month in months],
    )
    for month in months:
        snapshots = (
            _snapshot(month, "source-1", 1),
            _snapshot(month, "source-2", 2),
        )
        writer.replace_market_snapshot_and_monetization_period(
            snapshots,
            build_app_monetization_profiles(snapshots, calculated_at=CALCULATED_AT),
            [_monetization(month)],
        )
    writer.close()
    before = (path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
    wal_path = Path(f"{path}.wal")
    assert not wal_path.exists()

    result = run_feishu_v2_stored_projection_workflow(
        replace(
            _request(path),
            history_start_month="2026-06",
            history_end_month="2026-07",
        ),
        current_utc=CURRENT_UTC,
    )

    after = (path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
    assert result.schema_version == 9
    assert result.verification_state == "passed"
    assert result.read_only_state == "verified"
    assert result.source_counts.theme_monetization_observability_metrics == 2
    assert result.projected_table_counts.theme_monthly_history == 2
    assert result.projection is not None
    history = next(
        table for table in result.projection.tables if table.table_key == "theme_monthly_history"
    )
    assert all(
        record.fields["monetization_observability_status"] is not None
        for record in history.records
    )
    assert before == after
    assert not wal_path.exists()
    assert not list(tmp_path.glob("*.parquet"))

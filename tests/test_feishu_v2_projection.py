"""Focused synthetic tests for FEISHU-004 Phase C1 projection."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from math import inf

import pytest

import src.feishu.business_projection as projection_module
import src.feishu.business_schema as schema_module
from src.analysis.decision_models import (
    CategoryFitState,
    CompetitiveStructureRiskBand,
    DecisionConfidence,
    DecisionRecommendation,
    EvidenceAvailability,
    GrowthQualityState,
    LaunchWindowEvidenceState,
    MarketSizeBand,
    MigrationHypothesisStatus,
    NextValidationActionCode,
    PrimaryReasonCode,
    RiskCode,
    RiskSeverity,
    ThemeCategoryFitAssessment,
    ThemeDecisionRisk,
    ThemeDecisionSummary,
    ThemeLaunchWindowAssessment,
    ThemeMigrationHypothesis,
)
from src.analysis.models import MonthlyMarketTotal, ThemeMonthlyMetric
from src.analysis.monetization_models import ThemeMonetizationObservabilityMetric
from src.analysis.opportunity_models import (
    ThemeMarketStructureMetric,
    ThemeRepresentativeGame,
)
from src.feishu.business_contract import (
    CATEGORY_FIT_RECORD_IDENTITY_FIELDS,
    DATA_QUALITY_STATUS_IDENTITY_FIELDS,
    FEISHU_DATA_QUALITY_CODES,
    FEISHU_DATA_QUALITY_STATUS_SPECS,
    FEISHU_METRIC_DEFINITION_SPECS,
    METRIC_DEFINITION_IDENTITY_FIELDS,
    MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS,
    build_feishu_business_delivery_contract,
)
from src.feishu.business_projection import (
    FEISHU_V2_MANAGED_KEY_PATTERN,
    FEISHU_V2_MANAGED_KEY_VERSION,
    FeishuV2BusinessProjection,
    FeishuV2ProjectedRecord,
    FeishuV2ProjectionSources,
    FeishuV2TableProjection,
    build_feishu_v2_business_projection,
    canonical_feishu_v2_identity_document,
    feishu_v2_managed_key_for_identity,
    is_valid_feishu_v2_managed_key,
    normalize_feishu_v2_logical_value,
    serialize_feishu_v2_tuple_text,
    validate_feishu_v2_business_projection,
    validate_feishu_v2_table_projection,
)
from src.feishu.business_schema import build_feishu_v2_schema_plan
from src.feishu.errors import FeishuSourceValidationError

SCOPE = "synthetic_scope"
START = date(2026, 7, 1)
END = date(2026, 7, 31)
CALCULATED_AT = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)
THEME = "Synthetic Theme"


def _monthly_total(
    *,
    period_start: date = START,
    period_end: date = END,
    snapshot_count: int = 2,
    theme_present_count: int | None = None,
    metadata_coverage_count: int = 2,
    units_absolute_coverage_count: int = 2,
    revenue_absolute_coverage_count: int = 2,
) -> MonthlyMarketTotal:
    present = snapshot_count if theme_present_count is None else theme_present_count
    return MonthlyMarketTotal(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=period_start,
        period_end=period_end,
        snapshot_count=snapshot_count,
        theme_present_count=present,
        theme_missing_count=snapshot_count - present,
        metadata_coverage_count=metadata_coverage_count,
        units_absolute_coverage_count=units_absolute_coverage_count,
        units_absolute_sum=10.0 if units_absolute_coverage_count else None,
        revenue_absolute_coverage_count=revenue_absolute_coverage_count,
        revenue_absolute_sum=20.0 if revenue_absolute_coverage_count else None,
        calculated_at=CALCULATED_AT,
    )


def _theme_metric(
    *,
    theme: str = THEME,
    period_start: date = START,
    period_end: date = END,
    product_count: int = 2,
    has_previous_month: bool = True,
) -> ThemeMonthlyMetric:
    if has_previous_month:
        new_entry_count: int | None = 1
        returning_product_count: int | None = product_count - 1
        new_entry_share: float | None = 0.5
    else:
        new_entry_count = None
        returning_product_count = None
        new_entry_share = None
    return ThemeMonthlyMetric(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=period_start,
        period_end=period_end,
        game_theme=theme,
        product_count=product_count,
        product_share=0.5 if product_count == 2 else 0.0,
        top_100_count=min(1, product_count),
        top_500_count=product_count,
        average_rank=10.0,
        median_rank=10.0,
        units_absolute_coverage_count=2 if product_count == 2 else 0,
        units_absolute_sum=10.0 if product_count == 2 else None,
        units_absolute_share=0.5 if product_count == 2 else None,
        revenue_absolute_coverage_count=2 if product_count == 2 else 0,
        revenue_absolute_sum=20.0 if product_count == 2 else None,
        revenue_absolute_share=0.5 if product_count == 2 else None,
        has_previous_month=has_previous_month,
        new_entry_count=new_entry_count,
        returning_product_count=returning_product_count,
        new_entry_share=new_entry_share,
        publisher_coverage_count=product_count,
        publisher_count=1 if product_count else 0,
        top_publisher_product_share=0.5 if product_count else None,
        calculated_at=CALCULATED_AT,
    )


def _summary(
    *,
    theme: str = THEME,
    period_start: date = START,
    period_end: date = END,
    source_policy_references: tuple[str, ...] = ("DECISION001_V1", "MODEL002_V1"),
) -> ThemeDecisionSummary:
    return ThemeDecisionSummary(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=period_start,
        period_end=period_end,
        game_theme=theme,
        decision_policy_version="DECISION001_V1",
        market_size_band=MarketSizeBand.STRONG,
        growth_quality_state=GrowthQualityState.BALANCED_GROWTH,
        competitive_structure_risk_band=CompetitiveStructureRiskBand.LOWER_STRUCTURAL_RISK,
        category_fit_summary=CategoryFitState.VALIDATED_FIT,
        confidence=DecisionConfidence.HIGH,
        recommendation=DecisionRecommendation.PRIORITIZE_VALIDATION,
        primary_reason_code=PrimaryReasonCode.BALANCED_GROWING_EVIDENCE,
        next_validation_action_code=NextValidationActionCode.PRIORITIZE_THEME_VALIDATION,
        source_policy_references=source_policy_references,
        calculated_at=CALCULATED_AT,
    )


def _launches(
    *,
    theme: str = THEME,
    period_start: date = START,
    period_end: date = END,
    source_policy_references: tuple[str, ...] = ("DECISION001_V1", "MODEL002_V1"),
) -> tuple[ThemeLaunchWindowAssessment, ...]:
    return tuple(
        ThemeLaunchWindowAssessment(
            scope_name=SCOPE,
            cadence="monthly",
            period_start=period_start,
            period_end=period_end,
            game_theme=theme,
            decision_policy_version="DECISION001_V1",
            horizon_months=horizon,
            evidence_state=LaunchWindowEvidenceState.SUPPORTED_VALIDATION_WINDOW,
            confidence=DecisionConfidence.HIGH,
            reason_code=PrimaryReasonCode.BALANCED_GROWING_EVIDENCE,
            is_forecast=False,
            source_policy_references=source_policy_references,
            calculated_at=CALCULATED_AT,
        )
        for horizon in (1, 2, 3)
    )


def _risk(
    *,
    risk_code: RiskCode = RiskCode.VOLATILE_EVIDENCE,
    severity: RiskSeverity = RiskSeverity.HIGH,
    source_metric_name: str | None = "stability_band_6m",
    theme: str = THEME,
) -> ThemeDecisionRisk:
    return ThemeDecisionRisk(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=START,
        period_end=END,
        game_theme=theme,
        decision_policy_version="DECISION001_V1",
        risk_code=risk_code,
        severity=severity,
        evidence_availability=EvidenceAvailability.OBSERVED,
        source_metric_name=source_metric_name,
        calculated_at=CALCULATED_AT,
    )


def _fit(game_subgenre: str, fit_state: CategoryFitState) -> ThemeCategoryFitAssessment:
    return ThemeCategoryFitAssessment(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=START,
        period_end=END,
        game_theme=THEME,
        decision_policy_version="DECISION001_V1",
        game_subgenre=game_subgenre,
        fit_state=fit_state,
        observation_month_count=3,
        target_month_product_count=2,
        target_month_downloads_coverage_count=2,
        target_month_downloads_sum=10.0,
        target_month_observable_revenue_coverage_count=2,
        target_month_observable_revenue_usd_sum=20.0,
        supporting_representative_product_count=1,
        evidence_limitations=(),
        calculated_at=CALCULATED_AT,
    )


def _migration() -> ThemeMigrationHypothesis:
    return ThemeMigrationHypothesis(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=START,
        period_end=END,
        game_theme=THEME,
        decision_policy_version="DECISION001_V1",
        validated_source_game_subgenre="validated source",
        target_observed_game_subgenre="observed target",
        hypothesis_status=MigrationHypothesisStatus.REQUIRES_PRODUCT_VALIDATION,
        supporting_evidence_codes=("validated_source_fit", "observed_target_fit"),
        risk_limitation_codes=(RiskCode.MIGRATION_NOT_VALIDATED,),
        is_validated_fit=False,
        requires_product_validation=True,
        calculated_at=CALCULATED_AT,
    )


def _representative(
    *,
    source_app_id: str = "source-1",
    unified_app_id: str = "unified-1",
    evidence_rank: int = 1,
) -> ThemeRepresentativeGame:
    return ThemeRepresentativeGame(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=START,
        period_end=END,
        game_theme=THEME,
        evidence_type="downloads_leader",
        evidence_rank=evidence_rank,
        source_app_id=source_app_id,
        unified_app_id=unified_app_id,
        game_name="Synthetic Game",
        publisher_display_name="Synthetic Publisher",
        game_subgenre="validated source",
        game_product_model="model",
        game_art_style="style",
        game_setting="setting",
        release_date_ww=date(2025, 1, 1),
        rank_position=1,
        previous_rank_position=None,
        downloads=0.0,
        previous_downloads=None,
        downloads_change=0.0,
        revenue_usd=0.0,
        previous_revenue_usd=None,
        revenue_usd_change=0.0,
        is_market_new_entry=False,
        is_theme_entry=False,
        calculated_at=CALCULATED_AT,
    )


def _structure() -> ThemeMarketStructureMetric:
    return ThemeMarketStructureMetric(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=START,
        period_end=END,
        game_theme=THEME,
        product_count=2,
        product_share=0.5,
        top_100_count=1,
        top_500_count=2,
        average_rank=10.0,
        median_rank=10.0,
        downloads_coverage_count=2,
        downloads_coverage_ratio=1.0,
        downloads_sum=10.0,
        downloads_share=0.5,
        downloads_mean_per_covered_product=5.0,
        downloads_median_per_covered_product=5.0,
        downloads_top_1_product_share=0.5,
        downloads_top_3_product_share=0.5,
        downloads_top_10_product_share=0.5,
        downloads_product_hhi=0.5,
        revenue_usd_coverage_count=2,
        revenue_usd_coverage_ratio=1.0,
        revenue_usd_sum=20.0,
        revenue_usd_share=0.5,
        revenue_usd_mean_per_covered_product=10.0,
        revenue_usd_median_per_covered_product=10.0,
        revenue_usd_top_1_product_share=0.5,
        revenue_usd_top_3_product_share=0.5,
        revenue_usd_top_10_product_share=0.5,
        revenue_usd_product_hhi=0.5,
        publisher_coverage_count=2,
        publisher_coverage_ratio=1.0,
        publisher_count=1,
        top_1_publisher_product_share=0.5,
        top_3_publisher_product_share=0.5,
        publisher_product_hhi=0.5,
        publisher_downloads_coverage_count=2,
        publisher_downloads_coverage_ratio=1.0,
        top_1_publisher_downloads_share=0.5,
        top_3_publisher_downloads_share=0.5,
        publisher_downloads_hhi=0.5,
        publisher_revenue_usd_coverage_count=2,
        publisher_revenue_usd_coverage_ratio=1.0,
        top_1_publisher_revenue_usd_share=0.5,
        top_3_publisher_revenue_usd_share=0.5,
        publisher_revenue_usd_hhi=0.5,
        release_date_ww_coverage_count=2,
        release_date_ww_coverage_ratio=1.0,
        release_date_ww_valid_age_count=2,
        release_date_ww_future_count=0,
        median_product_age_days=100.0,
        downloads_top_10_median_product_age_days=100.0,
        revenue_usd_top_10_median_product_age_days=100.0,
        calculated_at=CALCULATED_AT,
    )


def _monetization() -> ThemeMonetizationObservabilityMetric:
    return ThemeMonetizationObservabilityMetric(
        scope_name=SCOPE,
        cadence="monthly",
        period_start=START,
        period_end=END,
        game_theme=THEME,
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


def _sources(**changes: object) -> FeishuV2ProjectionSources:
    values: dict[str, object] = {
        "scope_name": SCOPE,
        "monthly_market_totals": (_monthly_total(),),
        "theme_monthly_metrics": (_theme_metric(),),
        "theme_market_structure_metrics": (),
        "theme_growth_source_metrics": (),
        "theme_model_summaries": (),
        "theme_trend_scores": (),
        "theme_monetization_observability_metrics": (),
        "theme_decision_summaries": (_summary(),),
        "theme_launch_window_assessments": _launches(),
        "theme_decision_risks": (_risk(),),
        "theme_category_fit_assessments": (
            _fit("validated source", CategoryFitState.VALIDATED_FIT),
            _fit("observed target", CategoryFitState.OBSERVED_FIT),
        ),
        "theme_migration_hypotheses": (_migration(),),
        "theme_representative_games": (_representative(),),
    }
    values.update(changes)
    return FeishuV2ProjectionSources(**values)


def _two_month_sources() -> FeishuV2ProjectionSources:
    later_start = date(2026, 8, 1)
    later_end = date(2026, 8, 31)
    later_risk = replace(_risk(), period_start=later_start, period_end=later_end)
    return _sources(
        monthly_market_totals=(
            _monthly_total(),
            _monthly_total(period_start=later_start, period_end=later_end),
        ),
        theme_monthly_metrics=(
            _theme_metric(),
            _theme_metric(period_start=later_start, period_end=later_end),
        ),
        theme_decision_summaries=(
            _summary(),
            _summary(period_start=later_start, period_end=later_end),
        ),
        theme_launch_window_assessments=(
            *_launches(),
            *_launches(period_start=later_start, period_end=later_end),
        ),
        theme_decision_risks=(_risk(), later_risk),
    )


def _table(projection: FeishuV2BusinessProjection, key: str) -> FeishuV2TableProjection:
    return next(item for item in projection.tables if item.table_key == key)


def _replace_table_records(
    projection: FeishuV2BusinessProjection,
    key: str,
    records: tuple[FeishuV2ProjectedRecord, ...],
) -> FeishuV2BusinessProjection:
    return replace(
        projection,
        tables=tuple(
            replace(table, records=records) if table.table_key == key else table
            for table in projection.tables
        ),
    )


def _replace_record_fields(
    record: FeishuV2ProjectedRecord,
    **changes: object,
) -> FeishuV2ProjectedRecord:
    return replace(record, fields={**record.fields, **changes})


def _epoch_date(value: date) -> int:
    return int(datetime.combine(value, datetime.min.time(), tzinfo=UTC).timestamp() * 1000)


def test_five_table_shape_and_exact_phase_b_fields() -> None:
    projection = build_feishu_v2_business_projection(_sources())
    contract = build_feishu_business_delivery_contract()
    plan = build_feishu_v2_schema_plan()
    assert tuple(item.table_key for item in projection.tables) == tuple(
        item.key for item in contract.tables
    )
    assert tuple(item.table_key for item in projection.tables) == tuple(
        item.key for item in plan.tables
    )
    for projected, planned in zip(projection.tables, plan.tables, strict=True):
        assert projected.logical_field_count == planned.total_field_count
        assert projected.non_primary_field_count == planned.non_primary_field_count
        assert all(
            tuple(record.fields) == tuple(field.name for field in planned.non_primary_fields)
            for record in projected.records
        )
        assert all("technical_key" not in record.fields for record in projected.records)


def test_projection_is_equal_after_repeated_build_and_shuffling() -> None:
    sources = _sources(
        theme_decision_risks=(
            _risk(risk_code=RiskCode.TOP10_GROWTH_CONCENTRATION, severity=RiskSeverity.MEDIUM),
            _risk(),
        )
    )
    repeated = build_feishu_v2_business_projection(sources)
    shuffled = replace(
        sources,
        monthly_market_totals=tuple(reversed(sources.monthly_market_totals)),
        theme_monthly_metrics=tuple(reversed(sources.theme_monthly_metrics)),
        theme_decision_summaries=tuple(reversed(sources.theme_decision_summaries)),
        theme_launch_window_assessments=tuple(reversed(sources.theme_launch_window_assessments)),
        theme_decision_risks=tuple(reversed(sources.theme_decision_risks)),
        theme_category_fit_assessments=tuple(reversed(sources.theme_category_fit_assessments)),
        theme_migration_hypotheses=tuple(reversed(sources.theme_migration_hypotheses)),
        theme_representative_games=tuple(reversed(sources.theme_representative_games)),
    )
    assert repeated == build_feishu_v2_business_projection(sources)
    assert repeated == build_feishu_v2_business_projection(shuffled)


def test_managed_key_version_identity_scope_and_safe_repr() -> None:
    identity_fields = ("scope_name", "cadence", "period_start", "period_end", "game_theme")
    identity = (SCOPE, "monthly", START, END, THEME)
    key = feishu_v2_managed_key_for_identity(
        "theme_decision_overview", None, identity_fields, identity
    )
    assert FEISHU_V2_MANAGED_KEY_PATTERN.fullmatch(key)
    assert key.startswith(f"{FEISHU_V2_MANAGED_KEY_VERSION}:theme_decision_overview:")
    assert key == feishu_v2_managed_key_for_identity(
        "theme_decision_overview", None, identity_fields, identity
    )
    assert key != feishu_v2_managed_key_for_identity(
        "theme_monthly_history", None, identity_fields, identity
    )
    assert key != feishu_v2_managed_key_for_identity(
        "theme_subgenre_fit",
        "category_fit",
        ("record_type", *identity_fields, "game_subgenre"),
        ("category_fit", *identity, "validated source"),
    )
    assert key != feishu_v2_managed_key_for_identity(
        "theme_decision_overview",
        None,
        identity_fields,
        (SCOPE, "monthly", START, END, "Other Theme"),
    )
    document = json.loads(
        canonical_feishu_v2_identity_document(
            "theme_decision_overview", None, identity_fields, identity
        )
    )
    assert document["contract_version"] == "FEISHU004_V1"
    assert document["identity_fields"] == list(identity_fields)
    assert [item["type"] for item in document["identity_values"]] == [
        "string",
        "string",
        "date",
        "date",
        "string",
    ]
    record = _table(
        build_feishu_v2_business_projection(_sources()), "representative_game_evidence"
    ).records[0]  # type: ignore[attr-defined]
    safe_repr = repr(record)
    assert record.managed_key not in safe_repr
    assert "source-1" not in safe_repr
    assert THEME not in safe_repr
    assert "validated source" not in safe_repr


def test_non_identity_evidence_does_not_change_overview_or_representative_key() -> None:
    baseline = build_feishu_v2_business_projection(_sources())
    changed_launch = replace(
        _launches()[0],
        evidence_state=LaunchWindowEvidenceState.CAUTION_OR_MONITOR,
        reason_code=PrimaryReasonCode.DECLINING_EVIDENCE,
    )
    changed_risk = replace(_risk(), severity=RiskSeverity.LOW)
    changed_app = _representative(source_app_id="source-2", unified_app_id="unified-2")
    changed_sources = _sources(
        theme_launch_window_assessments=(
            changed_launch,
            *_launches()[1:],
        ),
        theme_decision_risks=(changed_risk,),
        theme_representative_games=(changed_app,),
    )
    changed = build_feishu_v2_business_projection(changed_sources)
    assert _table(baseline, "theme_decision_overview").records[0].managed_key == _table(  # type: ignore[attr-defined]
        changed, "theme_decision_overview"
    ).records[0].managed_key  # type: ignore[attr-defined]
    assert _table(baseline, "representative_game_evidence").records[0].managed_key == _table(  # type: ignore[attr-defined]
        changed, "representative_game_evidence"
    ).records[0].managed_key  # type: ignore[attr-defined]


def test_logical_value_normalization_preserves_null_zero_false_and_enums() -> None:
    assert normalize_feishu_v2_logical_value(None, "number") is None
    assert normalize_feishu_v2_logical_value(0, "number") == 0
    assert normalize_feishu_v2_logical_value(False, "checkbox") is False
    assert normalize_feishu_v2_logical_value(DecisionConfidence.HIGH, "text") == "high"
    assert normalize_feishu_v2_logical_value(date(1970, 1, 1), "date") == 0
    assert normalize_feishu_v2_logical_value(
        datetime(1970, 1, 1, tzinfo=UTC), "date-time"
    ) == 0
    with pytest.raises(FeishuSourceValidationError):
        normalize_feishu_v2_logical_value(datetime(2026, 7, 1), "date-time")
    with pytest.raises(FeishuSourceValidationError):
        normalize_feishu_v2_logical_value(True, "number")
    with pytest.raises(FeishuSourceValidationError):
        normalize_feishu_v2_logical_value(inf, "number")


def test_overview_requires_exact_child_rows_and_aggregates_risks() -> None:
    projection = build_feishu_v2_business_projection(
        _sources(
            theme_decision_risks=(
                _risk(risk_code=RiskCode.TOP10_GROWTH_CONCENTRATION, severity=RiskSeverity.MEDIUM),
                _risk(),
            )
        )
    )
    record = _table(projection, "theme_decision_overview").records[0]  # type: ignore[attr-defined]
    assert record.fields["risk_codes"] == '["top10_growth_concentration","volatile_evidence"]'
    assert record.fields["risk_severities"] == '["medium","high"]'
    assert record.fields["highest_risk_severity"] == "high"
    assert record.fields["high_severity_risk_count"] == 1
    no_risk = build_feishu_v2_business_projection(_sources(theme_decision_risks=()))
    no_risk_record = _table(no_risk, "theme_decision_overview").records[0]  # type: ignore[attr-defined]
    assert no_risk_record.fields["risk_codes"] == "[]"
    assert no_risk_record.fields["risk_severities"] == "[]"
    assert no_risk_record.fields["highest_risk_severity"] is None
    assert no_risk_record.fields["high_severity_risk_count"] == 0
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(theme_launch_window_assessments=_launches()[:2])
        )
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(theme_launch_window_assessments=(*_launches(), _launches()[0]))
        )
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(theme_decision_risks=(_risk(), _risk()))
        )
    orphan = replace(_launches()[0], game_theme="Orphan")
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(theme_launch_window_assessments=(*_launches(), orphan))
        )
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(
                theme_launch_window_assessments=(
                    replace(_launches()[0], source_policy_references=("other",)),
                    *_launches()[1:],
                )
            )
        )


def test_overview_latest_month_flag_uses_maximum_supplied_period() -> None:
    later_start = date(2026, 8, 1)
    later_end = date(2026, 8, 31)
    later_summary = _summary(period_start=later_start, period_end=later_end)
    later_launches = _launches(period_start=later_start, period_end=later_end)
    projection = build_feishu_v2_business_projection(
        _sources(
            theme_decision_summaries=(_summary(), later_summary),
            theme_launch_window_assessments=(*_launches(), *later_launches),
        )
    )
    flags = {
        record.fields["period_start"]: record.fields["is_latest_month"]
        for record in _table(projection, "theme_decision_overview").records  # type: ignore[attr-defined]
    }
    assert flags[_epoch_date(START)] is False
    assert flags[_epoch_date(later_start)] is True


def test_history_anchor_left_joins_optional_evidence_and_serializes_counts() -> None:
    baseline = build_feishu_v2_business_projection(_sources())
    history = _table(baseline, "theme_monthly_history")
    record = history.records[0]  # type: ignore[attr-defined]
    assert record.fields["product_count"] == 2
    assert record.fields["downloads_top_10_product_share"] is None
    assert record.fields["lifecycle_stage"] is None
    assert record.fields["calculated_at"] == int(CALCULATED_AT.timestamp() * 1000)

    with_optional = build_feishu_v2_business_projection(
        _sources(
            theme_market_structure_metrics=(_structure(),),
            theme_monetization_observability_metrics=(_monetization(),),
        )
    )
    optional_record = _table(with_optional, "theme_monthly_history").records[0]  # type: ignore[attr-defined]
    assert optional_record.fields["downloads_top_10_product_share"] == 0.5
    status = optional_record.fields["monetization_observability_status"]
    assert list(json.loads(status).keys()) == [
        "observable_revenue_usd_coverage_count",
        "product_count",
        "iaa_candidate_product_count",
        "iap_or_hybrid_candidate_product_count",
        "unknown_product_count",
    ]
    assert json.loads(status)["unknown_product_count"] == 0

    outside = replace(_structure(), game_theme="Outside Anchor")
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(theme_market_structure_metrics=(outside,))
        )
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(theme_market_structure_metrics=(_structure(), _structure()))
        )
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(_sources(monthly_market_totals=()))
    extra = _monthly_total(
        period_start=date(2026, 6, 1), period_end=date(2026, 6, 30)
    )
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(monthly_market_totals=(_monthly_total(), extra))
        )


def test_subgenre_record_types_keep_separate_identities_and_none_fields() -> None:
    projection = build_feishu_v2_business_projection(_sources())
    records = _table(projection, "theme_subgenre_fit").records  # type: ignore[attr-defined]
    assert {record.record_type for record in records} == {
        "category_fit",
        "migration_hypothesis",
    }
    category = next(record for record in records if record.record_type == "category_fit")
    migration = next(record for record in records if record.record_type == "migration_hypothesis")
    assert category.fields["validated_source_game_subgenre"] is None
    assert category.fields["supporting_evidence_codes"] is None
    assert migration.fields["game_subgenre"] is None
    assert migration.fields["supporting_evidence_codes"] == (
        '["validated_source_fit","observed_target_fit"]'
    )
    assert migration.fields["risk_limitation_codes"] == '["migration_not_validated"]'
    invalid_source = replace(_fit("validated source", CategoryFitState.OBSERVED_FIT))
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_business_projection(
            _sources(
                theme_category_fit_assessments=(
                    invalid_source,
                    _fit("observed target", CategoryFitState.OBSERVED_FIT),
                )
            )
        )


def test_representative_slot_key_excludes_app_ids_and_keeps_store_url_null() -> None:
    first = build_feishu_v2_business_projection(_sources())
    second = build_feishu_v2_business_projection(
        _sources(
            theme_representative_games=(
                _representative(source_app_id="source-new", unified_app_id="unified-new"),
            )
        )
    )
    first_record = _table(first, "representative_game_evidence").records[0]  # type: ignore[attr-defined]
    second_record = _table(second, "representative_game_evidence").records[0]  # type: ignore[attr-defined]
    assert first_record.managed_key == second_record.managed_key
    assert first_record.fields["store_url"] is None
    assert first_record.fields["source_metadata_limitation"] == (
        "Presentation note that only typed row metadata is available; no raw metadata "
        "join is allowed."
    )


def test_metric_definition_and_quality_row_contracts() -> None:
    projection = build_feishu_v2_business_projection(_sources())
    records = _table(projection, "metric_definitions_data_quality").records  # type: ignore[attr-defined]
    definitions = [record for record in records if record.record_type == "metric_definition"]
    quality = [record for record in records if record.record_type == "data_quality_status"]
    assert len(definitions) == 32
    assert len(quality) == 4
    assert {record.fields["quality_code"] for record in quality} == set(FEISHU_DATA_QUALITY_CODES)
    for spec in FEISHU_METRIC_DEFINITION_SPECS:
        record = next(
            item for item in definitions if item.fields["metric_code"] == spec.metric_code
        )
        assert record.fields["business_label"] == spec.business_label
        assert record.fields["source_table_name"] == spec.technical_source_table
        assert record.fields["policy_or_contract_version"] == spec.policy_or_contract_version
        assert record.fields["definition"] == spec.definition
        assert record.fields["role_visibility"] == json.dumps(
            list(spec.role_visibility), ensure_ascii=False, separators=(",", ":")
        )
    complete = {record.fields["quality_code"]: record for record in quality}
    assert all(record.fields["status"] == "complete" for record in quality)
    assert complete["theme_classification_coverage"].fields["coverage"] == 1.0

    partial_sources = _sources(
        monthly_market_totals=(
            _monthly_total(
                metadata_coverage_count=1,
                units_absolute_coverage_count=0,
                revenue_absolute_coverage_count=1,
            ),
        ),
        theme_monthly_metrics=(_theme_metric(),),
    )
    partial_records = _table(
        build_feishu_v2_business_projection(partial_sources),
        "metric_definitions_data_quality",
    ).records  # type: ignore[attr-defined]
    partial_by_code = {
        record.fields["quality_code"]: record
        for record in partial_records
        if record.record_type == "data_quality_status"
    }
    assert partial_by_code["metadata_coverage"].fields["status"] == "partial"
    assert partial_by_code["downloads_coverage"].fields["status"] == "unavailable"
    assert partial_by_code["metadata_coverage"].fields["coverage"] == 0.5

    zero_total_sources = _sources(
        monthly_market_totals=(
            _monthly_total(
                snapshot_count=0,
                theme_present_count=0,
                metadata_coverage_count=0,
                units_absolute_coverage_count=0,
                revenue_absolute_coverage_count=0,
            ),
        ),
        theme_monthly_metrics=(_theme_metric(product_count=1, has_previous_month=False),),
    )
    zero_records = _table(
        build_feishu_v2_business_projection(zero_total_sources),
        "metric_definitions_data_quality",
    ).records  # type: ignore[attr-defined]
    assert all(
        record.fields["coverage"] is None
        for record in zero_records
        if record.record_type == "data_quality_status"
    )
    assert len(FEISHU_DATA_QUALITY_STATUS_SPECS) == 4


def _projection_with_duplicate_record(
    projection: FeishuV2BusinessProjection,
    table_key: str,
) -> FeishuV2BusinessProjection:
    records = _table(projection, table_key).records
    return _replace_table_records(projection, table_key, (*records, records[0]))


def test_validator_rejects_duplicate_projected_record_value() -> None:
    projection = build_feishu_v2_business_projection(_sources())
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_business_projection(
            _projection_with_duplicate_record(projection, "theme_monthly_history")
        )


def test_standalone_table_validator_matches_the_complete_projection_contract() -> None:
    projection = build_feishu_v2_business_projection(_sources())
    contract = build_feishu_business_delivery_contract()
    schema_plan = build_feishu_v2_schema_plan(contract=contract)
    for table in projection.tables:
        assert (
            validate_feishu_v2_table_projection(
                table,
                contract=contract,
                schema_plan=schema_plan,
            )
            == table
        )

    table = _table(projection, "theme_decision_overview")
    forged = replace(
        table.records[0],
        managed_key=f"ctta:v2:{table.table_key}:{'2' * 64}",
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_table_projection(
            replace(table, records=(forged,)),
            contract=contract,
            schema_plan=schema_plan,
        )


def test_validator_rejects_duplicate_source_identity_and_managed_key() -> None:
    projection = build_feishu_v2_business_projection(_sources())
    duplicate = _projection_with_duplicate_record(projection, "theme_monthly_history")
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_business_projection(duplicate)
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_business_projection(duplicate)


@pytest.mark.parametrize(
    "table_key",
    ("theme_subgenre_fit", "metric_definitions_data_quality"),
)
def test_validator_rejects_duplicate_records_in_each_dual_type_table(table_key: str) -> None:
    projection = build_feishu_v2_business_projection(_sources())
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_business_projection(
            _projection_with_duplicate_record(projection, table_key)
        )


@pytest.mark.parametrize(
    "table_key",
    ("metric_definitions_data_quality", "theme_subgenre_fit"),
)
def test_validator_rejects_reversed_record_order(table_key: str) -> None:
    projection = build_feishu_v2_business_projection(_sources())
    records = _table(projection, table_key).records
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_business_projection(
            _replace_table_records(projection, table_key, tuple(reversed(records)))
        )


@pytest.mark.parametrize("table_key", ("theme_decision_overview", "theme_monthly_history"))
def test_validator_rejects_shuffled_multi_month_record_order(table_key: str) -> None:
    projection = build_feishu_v2_business_projection(_two_month_sources())
    records = _table(projection, table_key).records
    assert len(records) == 2
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_business_projection(
            _replace_table_records(projection, table_key, tuple(reversed(records)))
        )


def test_managed_key_rejects_unknown_or_cross_table_identity_specs() -> None:
    identity = (SCOPE, "monthly", START, END, THEME)
    invalid_calls = (
        (
            "theme_subgenre_fit",
            "category_fit",
            MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS,
            ("migration_hypothesis", *identity, "source", "target"),
        ),
        (
            "theme_subgenre_fit",
            "migration_hypothesis",
            CATEGORY_FIT_RECORD_IDENTITY_FIELDS,
            ("category_fit", *identity, "source"),
        ),
        (
            "metric_definitions_data_quality",
            "metric_definition",
            DATA_QUALITY_STATUS_IDENTITY_FIELDS,
            ("data_quality_status", SCOPE, "monthly", START, "metadata_coverage"),
        ),
        (
            "theme_decision_overview",
            None,
            METRIC_DEFINITION_IDENTITY_FIELDS,
            ("metric_definition", "recommendation", "FEISHU004_V1"),
        ),
        (
            "unknown_table",
            None,
            ("scope_name", "cadence", "period_start", "period_end", "game_theme"),
            identity,
        ),
        (
            "theme_subgenre_fit",
            "unknown",
            CATEGORY_FIT_RECORD_IDENTITY_FIELDS,
            ("unknown", *identity, "source"),
        ),
        (
            "theme_subgenre_fit",
            "category_fit",
            CATEGORY_FIT_RECORD_IDENTITY_FIELDS,
            ("migration_hypothesis", *identity, "source"),
        ),
    )
    for table_key, record_type, identity_fields, identity_values in invalid_calls:
        with pytest.raises(FeishuSourceValidationError):
            feishu_v2_managed_key_for_identity(
                table_key,
                record_type,
                identity_fields,
                identity_values,
            )


@pytest.mark.parametrize(
    ("table_key", "record_type", "field_name", "value"),
    (
        ("theme_decision_overview", None, "game_theme", "Other Theme"),
        ("theme_decision_overview", None, "period_start", _epoch_date(date(2026, 6, 1))),
        ("representative_game_evidence", None, "evidence_type", "revenue_leader"),
        ("representative_game_evidence", None, "evidence_rank", 2),
        ("theme_subgenre_fit", "category_fit", "game_subgenre", "other"),
        (
            "theme_subgenre_fit",
            "migration_hypothesis",
            "validated_source_game_subgenre",
            "other source",
        ),
        ("metric_definitions_data_quality", "metric_definition", "metric_code", "confidence"),
        (
            "metric_definitions_data_quality",
            "data_quality_status",
            "quality_code",
            "metadata_coverage",
        ),
    ),
)
def test_validator_requires_identity_values_to_match_projected_fields(
    table_key: str,
    record_type: str | None,
    field_name: str,
    value: object,
) -> None:
    projection = build_feishu_v2_business_projection(_sources())
    record = next(
        item
        for item in _table(projection, table_key).records
        if item.record_type == record_type and field_name in item.fields
    )
    mutated = _replace_record_fields(record, **{field_name: value})
    records = tuple(
        mutated if item is record else item
        for item in _table(projection, table_key).records
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_business_projection(
            _replace_table_records(projection, table_key, records)
        )


@pytest.mark.parametrize(
    ("table_key", "record_type", "field_name"),
    (
        ("theme_decision_overview", None, "scope_name"),
        ("theme_decision_overview", None, "recommendation"),
        ("theme_decision_overview", None, "confidence"),
        ("theme_subgenre_fit", "category_fit", "record_type"),
        ("representative_game_evidence", None, "evidence_type"),
        ("representative_game_evidence", None, "evidence_rank"),
    ),
)
def test_validator_rejects_null_for_non_nullable_projected_fields(
    table_key: str,
    record_type: str | None,
    field_name: str,
) -> None:
    projection = build_feishu_v2_business_projection(_sources())
    record = next(
        item
        for item in _table(projection, table_key).records
        if item.record_type == record_type and field_name in item.fields
    )
    mutated = _replace_record_fields(record, **{field_name: None})
    records = tuple(
        mutated if item is record else item
        for item in _table(projection, table_key).records
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_business_projection(
            _replace_table_records(projection, table_key, records)
        )


def test_tuple_serializer_accepts_only_ordered_text_tuples_and_lists() -> None:
    assert serialize_feishu_v2_tuple_text(()) == "[]"
    assert serialize_feishu_v2_tuple_text([]) == "[]"
    assert serialize_feishu_v2_tuple_text(("a", "b")) == '["a","b"]'
    assert serialize_feishu_v2_tuple_text(["a", "题材"]) == '["a","题材"]'
    assert serialize_feishu_v2_tuple_text((DecisionConfidence.HIGH,)) == '["high"]'
    invalid_values = (
        "text",
        b"text",
        {"value": "text"},
        (value for value in ("text",)),
        (1,),
        (True,),
    )
    for value in invalid_values:
        with pytest.raises(FeishuSourceValidationError):
            serialize_feishu_v2_tuple_text(value)  # type: ignore[arg-type]


def test_projection_models_reject_malformed_direct_construction() -> None:
    identity_fields = ("scope_name", "cadence", "period_start", "period_end", "game_theme")
    identity_values = (SCOPE, "monthly", START, END, THEME)
    managed_key = feishu_v2_managed_key_for_identity(
        "theme_decision_overview", None, identity_fields, identity_values
    )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2ProjectedRecord(
            table_key="theme_decision_overview",
            record_type=None,
            source_identity=None,  # type: ignore[arg-type]
            managed_key=managed_key,
            fields={},
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2ProjectedRecord(
            table_key="theme_decision_overview",
            record_type=None,
            source_identity=identity_values,
            managed_key=managed_key,
            fields=[],  # type: ignore[arg-type]
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2TableProjection(
            table_key="",
            table_name="Theme Decision Overview",
            records=(),
            logical_field_count=0,
            non_primary_field_count=0,
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2TableProjection(
            table_key="theme_decision_overview",
            table_name="",
            records=(),
            logical_field_count=0,
            non_primary_field_count=0,
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2TableProjection(
            table_key="theme_decision_overview",
            table_name="Theme Decision Overview",
            records=None,  # type: ignore[arg-type]
            logical_field_count=0,
            non_primary_field_count=0,
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2TableProjection(
            table_key="theme_decision_overview",
            table_name="Theme Decision Overview",
            records=(),
            logical_field_count=True,  # type: ignore[arg-type]
            non_primary_field_count=0,
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2BusinessProjection(tables=(object(),) * 5)  # type: ignore[arg-type]


def test_top_level_projection_build_uses_one_contract_and_schema_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract_calls = 0
    schema_plan_calls = 0
    original_contract_builder = projection_module.build_feishu_business_delivery_contract
    original_schema_plan_builder = projection_module.build_feishu_v2_schema_plan

    def counted_contract_builder() -> object:
        nonlocal contract_calls
        contract_calls += 1
        return original_contract_builder()

    def counted_schema_plan_builder(*, contract: object | None = None) -> object:
        nonlocal schema_plan_calls
        schema_plan_calls += 1
        return original_schema_plan_builder(contract=contract)  # type: ignore[arg-type]

    monkeypatch.setattr(
        projection_module,
        "build_feishu_business_delivery_contract",
        counted_contract_builder,
    )
    monkeypatch.setattr(
        schema_module,
        "build_feishu_business_delivery_contract",
        counted_contract_builder,
    )
    monkeypatch.setattr(
        projection_module,
        "build_feishu_v2_schema_plan",
        counted_schema_plan_builder,
    )

    build_feishu_v2_business_projection(_sources())

    assert contract_calls == 1
    assert schema_plan_calls == 1


def test_public_projection_validator_uses_one_contract_and_schema_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    projection = build_feishu_v2_business_projection(_sources())
    contract_calls = 0
    schema_plan_calls = 0
    original_contract_builder = projection_module.build_feishu_business_delivery_contract
    original_schema_plan_builder = projection_module.build_feishu_v2_schema_plan

    def counted_contract_builder() -> object:
        nonlocal contract_calls
        contract_calls += 1
        return original_contract_builder()

    def counted_schema_plan_builder(*, contract: object | None = None) -> object:
        nonlocal schema_plan_calls
        schema_plan_calls += 1
        return original_schema_plan_builder(contract=contract)  # type: ignore[arg-type]

    monkeypatch.setattr(
        projection_module,
        "build_feishu_business_delivery_contract",
        counted_contract_builder,
    )
    monkeypatch.setattr(
        schema_module,
        "build_feishu_business_delivery_contract",
        counted_contract_builder,
    )
    monkeypatch.setattr(
        projection_module,
        "build_feishu_v2_schema_plan",
        counted_schema_plan_builder,
    )

    assert validate_feishu_v2_business_projection(projection) == projection
    assert contract_calls == 1
    assert schema_plan_calls == 1


def test_managed_key_validation_requires_canonical_and_expected_table_key() -> None:
    identity_fields = ("scope_name", "cadence", "period_start", "period_end", "game_theme")
    identity = (SCOPE, "monthly", START, END, THEME)
    key = feishu_v2_managed_key_for_identity(
        "theme_decision_overview", None, identity_fields, identity
    )
    unknown_key = f"{FEISHU_V2_MANAGED_KEY_VERSION}:unknown_table:{'0' * 64}"

    assert is_valid_feishu_v2_managed_key(key)
    assert is_valid_feishu_v2_managed_key(
        key,
        expected_table_key="theme_decision_overview",
    )
    assert not is_valid_feishu_v2_managed_key(
        key,
        expected_table_key="theme_monthly_history",
    )
    assert not is_valid_feishu_v2_managed_key(
        key,
        expected_table_key="unknown_table",
    )
    assert FEISHU_V2_MANAGED_KEY_PATTERN.fullmatch(unknown_key) is None
    assert not is_valid_feishu_v2_managed_key(unknown_key)
    with pytest.raises(FeishuSourceValidationError):
        canonical_feishu_v2_identity_document(
            "unknown_table",
            None,
            identity_fields,
            identity,
        )


def test_projection_managed_keys_remain_byte_stable() -> None:
    def key_snapshot(
        projection: FeishuV2BusinessProjection,
    ) -> tuple[tuple[str, str | None, tuple[object, ...], str], ...]:
        return tuple(
            (
                table.table_key,
                record.record_type,
                record.source_identity,
                record.managed_key,
            )
            for table in projection.tables
            for record in table.records
        )

    first = build_feishu_v2_business_projection(_sources())
    second = build_feishu_v2_business_projection(_sources())
    assert key_snapshot(first) == key_snapshot(second)

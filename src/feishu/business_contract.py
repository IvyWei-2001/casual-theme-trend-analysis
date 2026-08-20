"""Immutable FEISHU-004 V2 business-delivery contract.

This module is a contract artifact only.  It deliberately has no configuration,
database, filesystem, HTTP, or Feishu-payload dependency.  The registry names
accepted typed outputs and presentation rules; later delivery work may use it
without changing the analytical source boundary.
"""

# Contract descriptions intentionally keep exact presentation wording; the
# registry's long immutable literals are not executable logic.
# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import fields as dataclass_fields
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Literal

from ..analysis.decision_models import (
    ThemeCategoryFitAssessment,
    ThemeDecisionRisk,
    ThemeDecisionSummary,
    ThemeLaunchWindowAssessment,
    ThemeMigrationHypothesis,
)
from ..analysis.model_v2_models import ThemeModelSummary
from ..analysis.models import MonthlyMarketTotal, ThemeMonthlyMetric
from ..analysis.monetization_models import ThemeMonetizationObservabilityMetric
from ..analysis.opportunity_models import (
    ThemeDimensionMonthlyMetric,
    ThemeGrowthSourceMetric,
    ThemeMarketStructureMetric,
    ThemeRepresentativeGame,
)
from ..analysis.trend_models import ThemeTrendScore
from .field_schema import (
    FEISHU_DATE_TIME_FORMATTER,
    FEISHU_MONTH_DATE_FORMATTER,
    FEISHU_NUMBER_FORMATTERS,
)

FEISHU_BUSINESS_CONTRACT_VERSION = "FEISHU004_V1"
FEISHU_DASHBOARD_SETUP_STATUS = "manual_setup_until_verified_api_contract"
FEISHU_NOTIFICATION_CARD_STATUS = "reference_pattern_not_yet_implemented"
FEISHU_OPERATIONAL_WRITE_BATCH_SIZE = 100

type FeishuLogicalType = Literal["text", "number", "date", "date-time", "checkbox"]
type FeishuConfigurationSensitivity = Literal[
    "secret",
    "sensitive_identifier",
    "non_secret_configuration",
]
type FeishuSortDirection = Literal["ascending", "descending"]
type FeishuNullPlacement = Literal["first", "last", "not_applicable"]
type FeishuSortValueDomain = Literal[
    "native",
    "record_type",
    "recommendation",
    "confidence",
    "risk_severity",
    "launch_horizon",
    "category_fit_state",
    "list_text",
]
type FeishuParameterValue = str | int | bool
type FeishuJoinType = Literal["left"]

FEISHU_COUNT_FORMATTER = "0"
FEISHU_ORDINARY_NUMBER_FORMATTER = "0.00"
FEISHU_DOWNLOADS_FORMATTER = "1,000.00"
FEISHU_RATIO_FORMATTER = "0.00%"
FEISHU_OBSERVABLE_REVENUE_FORMATTER = "$0.00"
FEISHU_DATE_FORMATTER = FEISHU_MONTH_DATE_FORMATTER
FEISHU_DATE_TIME_DISPLAY_FORMATTER = FEISHU_DATE_TIME_FORMATTER

RECOMMENDATION_DISPLAY_ORDER: tuple[str, ...] = (
    "prioritize_validation",
    "selective_validation",
    "small_experiment",
    "monitor",
    "deprioritize",
)
CONFIDENCE_DISPLAY_ORDER: tuple[str, ...] = ("low", "medium", "high")
RISK_SEVERITY_DISPLAY_ORDER: tuple[str, ...] = ("high", "medium", "low")
LAUNCH_HORIZON_DISPLAY_ORDER: tuple[int, ...] = (1, 2, 3)
CATEGORY_FIT_STATE_DISPLAY_ORDER: tuple[str, ...] = (
    "validated_fit",
    "observed_fit",
    "insufficient_evidence",
)
SUBGENRE_RECORD_TYPE_DISPLAY_ORDER: tuple[str, ...] = (
    "category_fit",
    "migration_hypothesis",
)
QUALITY_RECORD_TYPE_DISPLAY_ORDER: tuple[str, ...] = (
    "metric_definition",
    "data_quality_status",
)
NATIVE_VALUE_ORDER = "native_value_order"
SUBGENRE_RECORD_TYPE_ORDER_REFERENCE = "subgenre_record_type_display_order"
QUALITY_RECORD_TYPE_ORDER_REFERENCE = "quality_record_type_display_order"

FEISHU_RECOMMENDATION_DISPLAY_ORDER = RECOMMENDATION_DISPLAY_ORDER
FEISHU_CONFIDENCE_DISPLAY_ORDER = CONFIDENCE_DISPLAY_ORDER
FEISHU_RISK_SEVERITY_DISPLAY_ORDER = RISK_SEVERITY_DISPLAY_ORDER
FEISHU_LAUNCH_HORIZON_DISPLAY_ORDER = LAUNCH_HORIZON_DISPLAY_ORDER
FEISHU_CATEGORY_FIT_STATE_DISPLAY_ORDER = CATEGORY_FIT_STATE_DISPLAY_ORDER
FEISHU_SUBGENRE_RECORD_TYPE_DISPLAY_ORDER = SUBGENRE_RECORD_TYPE_DISPLAY_ORDER
FEISHU_QUALITY_RECORD_TYPE_DISPLAY_ORDER = QUALITY_RECORD_TYPE_DISPLAY_ORDER
FEISHU_NATIVE_VALUE_ORDER = NATIVE_VALUE_ORDER

FEISHU_PRESENTATION_METADATA_SOURCE_TABLE = "feishu_metric_definition_registry"
FEISHU_PRESENTATION_CONFIGURATION_SOURCE_TABLE = "feishu_presentation_configuration"

# These are the only accepted persisted typed tables that the Phase A business
# projection may reference.  Raw Sensor Tower tables and API response shapes
# are intentionally absent.
ALLOWED_FEISHU_SOURCE_TABLES: tuple[str, ...] = (
    "monthly_market_totals",
    "theme_monthly_metrics",
    "theme_market_structure_metrics",
    "theme_growth_source_metrics",
    "theme_model_summaries",
    "theme_trend_scores",
    "theme_monetization_observability_metrics",
    "theme_dimension_monthly_metrics",
    "theme_representative_games",
    "theme_decision_summaries",
    "theme_launch_window_assessments",
    "theme_decision_risks",
    "theme_category_fit_assessments",
    "theme_migration_hypotheses",
    FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
)

_TYPED_SOURCE_MODELS: tuple[tuple[str, type[Any]], ...] = (
    ("monthly_market_totals", MonthlyMarketTotal),
    ("theme_monthly_metrics", ThemeMonthlyMetric),
    ("theme_market_structure_metrics", ThemeMarketStructureMetric),
    ("theme_growth_source_metrics", ThemeGrowthSourceMetric),
    ("theme_dimension_monthly_metrics", ThemeDimensionMonthlyMetric),
    ("theme_representative_games", ThemeRepresentativeGame),
    ("theme_model_summaries", ThemeModelSummary),
    ("theme_trend_scores", ThemeTrendScore),
    ("theme_monetization_observability_metrics", ThemeMonetizationObservabilityMetric),
    ("theme_decision_summaries", ThemeDecisionSummary),
    ("theme_launch_window_assessments", ThemeLaunchWindowAssessment),
    ("theme_decision_risks", ThemeDecisionRisk),
    ("theme_category_fit_assessments", ThemeCategoryFitAssessment),
    ("theme_migration_hypotheses", ThemeMigrationHypothesis),
)

FEISHU_TYPED_SOURCE_MODEL_REGISTRY: Mapping[str, type[Any]] = MappingProxyType(
    dict(_TYPED_SOURCE_MODELS)
)
FEISHU_TYPED_SOURCE_FIELD_REGISTRY: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        source_table: frozenset(field.name for field in dataclass_fields(model))
        for source_table, model in _TYPED_SOURCE_MODELS
    }
)
FEISHU_SOURCE_MODEL_NAMES_BY_TABLE: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        source_table: (model.__name__,)
        for source_table, model in _TYPED_SOURCE_MODELS
    }
    | {
        FEISHU_PRESENTATION_METADATA_SOURCE_TABLE: ("FeishuMetricDefinitionSpec",),
    }
)

CANONICAL_BUSINESS_TABLES: tuple[tuple[str, str], ...] = (
    ("theme_decision_overview", "Theme Decision Overview"),
    ("theme_monthly_history", "Theme Monthly History"),
    ("theme_subgenre_fit", "Theme x Sub-genre Fit"),
    ("representative_game_evidence", "Representative Game Evidence"),
    ("metric_definitions_data_quality", "Metric Definitions and Data Quality"),
)

CANONICAL_DASHBOARD_NAMES: tuple[str, ...] = (
    "Theme Opportunity Overview",
    "Market Trend Analysis",
    "Theme x Category Opportunity",
    "Project and Launch Window",
)

CANONICAL_ROLE_KEYS: tuple[str, ...] = (
    "executive_publishing",
    "market_intelligence",
    "product_rd",
    "operations",
    "analyst",
)

CANONICAL_NOTIFICATION_CARD_KEY = "monthly_theme_opportunity_summary"

THEME_MONTHLY_HISTORY_IDENTITY_FIELDS: tuple[str, ...] = (
    "scope_name",
    "cadence",
    "period_start",
    "period_end",
    "game_theme",
)
THEME_DECISION_OVERVIEW_IDENTITY_FIELDS = THEME_MONTHLY_HISTORY_IDENTITY_FIELDS
REPRESENTATIVE_GAME_MANAGED_KEY_FIELDS: tuple[str, ...] = (
    *THEME_MONTHLY_HISTORY_IDENTITY_FIELDS,
    "evidence_type",
    "evidence_rank",
)
CATEGORY_FIT_IDENTITY_FIELDS: tuple[str, ...] = (
    *THEME_MONTHLY_HISTORY_IDENTITY_FIELDS,
    "game_subgenre",
)
MIGRATION_HYPOTHESIS_IDENTITY_FIELDS: tuple[str, ...] = (
    *THEME_MONTHLY_HISTORY_IDENTITY_FIELDS,
    "validated_source_game_subgenre",
    "target_observed_game_subgenre",
)
CATEGORY_FIT_RECORD_IDENTITY_FIELDS: tuple[str, ...] = (
    "record_type",
    *CATEGORY_FIT_IDENTITY_FIELDS,
)
MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS: tuple[str, ...] = (
    "record_type",
    *MIGRATION_HYPOTHESIS_IDENTITY_FIELDS,
)
METRIC_DEFINITION_IDENTITY_FIELDS: tuple[str, ...] = (
    "record_type",
    "metric_code",
    "policy_or_contract_version",
)
DATA_QUALITY_STATUS_IDENTITY_FIELDS: tuple[str, ...] = (
    "record_type",
    "scope_name",
    "cadence",
    "covered_month_or_range",
    "quality_code",
)
FEISHU_RECORD_TYPE_SOURCE_TABLES: Mapping[
    str, tuple[tuple[str, str], ...]
] = MappingProxyType(
    {
        "theme_subgenre_fit": (
            ("category_fit", "theme_category_fit_assessments"),
            ("migration_hypothesis", "theme_migration_hypotheses"),
        ),
        "metric_definitions_data_quality": (
            ("metric_definition", FEISHU_PRESENTATION_METADATA_SOURCE_TABLE),
            ("data_quality_status", "monthly_market_totals"),
        ),
    }
)

API_SUPPORT_MATRIX: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "already_verified_current_repository": (
            "tenant-token authentication",
            "paginated field listing",
            "paginated table-level record listing",
            "field creation for current verified types",
            "batch record creation",
            "batch record update",
        ),
        "reference_observed_not_yet_accepted": (
            "interactive message sending",
            "multiple chat recipients",
            "multi-select record values",
            "hyperlink record values",
            "field-option color updates",
        ),
        "manual_or_deferred_until_verified_contract": (
            "view creation",
            "dashboard creation",
            "dashboard component creation",
            "automated color updates",
            "record deletion",
            "stale-record deletion",
        ),
    }
)

_BANNED_RAW_SOURCE_TOKENS = (
    "sensor tower",
    "sensor_tower",
    "raw json",
    "raw_json",
    "custom_fields",
    "custom_tags",
    "entities[",
    "/v1/",
)

FEISHU_ALLOWED_ORDER_REFERENCES: frozenset[str] = frozenset(
    {
        NATIVE_VALUE_ORDER,
        SUBGENRE_RECORD_TYPE_ORDER_REFERENCE,
        QUALITY_RECORD_TYPE_ORDER_REFERENCE,
        "recommendation_display_order",
        "confidence_display_order",
        "risk_severity_display_order",
        "launch_horizon_display_order",
        "category_fit_state_display_order",
    }
)

_DERIVATION_CODES_BY_FIELD: Mapping[str, str] = MappingProxyType(
    {
        "technical_key": "technical_key_from_frozen_identity",
        "market_scope_statement": "fixed_market_scope_statement",
        "t_plus_1_evidence_state": "launch_window_evidence_state_by_horizon",
        "t_plus_1_confidence": "launch_window_confidence_by_horizon",
        "t_plus_1_reason": "launch_window_reason_by_horizon",
        "t_plus_2_evidence_state": "launch_window_evidence_state_by_horizon",
        "t_plus_2_confidence": "launch_window_confidence_by_horizon",
        "t_plus_2_reason": "launch_window_reason_by_horizon",
        "t_plus_3_evidence_state": "launch_window_evidence_state_by_horizon",
        "t_plus_3_confidence": "launch_window_confidence_by_horizon",
        "t_plus_3_reason": "launch_window_reason_by_horizon",
        "risk_codes": "risk_code_tuple_serialization",
        "risk_severities": "risk_severity_tuple_serialization",
        "highest_risk_severity": "highest_risk_severity_from_child_risks",
        "high_severity_risk_count": "high_severity_risk_count_from_child_risks",
        "source_policy_references": "source_policy_reference_tuple_serialization",
        "is_latest_month": "latest_month_flag_from_period_identity",
        "record_type": "frozen_record_type_literal",
        "evidence_limitations": "category_fit_limitation_tuple_serialization",
        "supporting_evidence_codes": "migration_evidence_code_tuple_serialization",
        "risk_limitation_codes": "migration_risk_limitation_tuple_serialization",
        "store_url": "store_url_unavailable_in_accepted_model",
        "source_metadata_limitation": "typed_row_metadata_limitation",
        "metric_code": "metric_definition_metadata_registry",
        "business_label": "metric_definition_metadata_registry",
        "technical_source_field": "metric_definition_metadata_registry",
        "definition": "metric_definition_metadata_registry",
        "unit": "metric_definition_metadata_registry",
        "source_table_name": "metric_definition_metadata_registry",
        "policy_or_contract_version": "metric_definition_metadata_registry",
        "null_meaning": "metric_definition_metadata_registry",
        "known_limitation": "metric_definition_metadata_registry",
        "role_visibility": "metric_definition_metadata_registry",
        "covered_month_or_range": "quality_period_identity_derivation",
        "quality_code": "quality_code_from_monthly_totals",
        "status": "quality_status_from_counts",
        "affected_source_or_metric": "quality_source_reference",
        "expected_count": "quality_expected_count_from_snapshot",
        "observed_count": "quality_observed_count_from_monthly_total",
        "coverage": "quality_coverage_ratio_from_counts",
        "limitation": "quality_limitation_from_source_contract",
        "inspected_at": "quality_timestamp_from_monthly_total",
        "calculated_at": "record_type_timestamp",
        "monetization_observability_status": "observable_revenue_candidate_status",
    }
)
FEISHU_ALLOWED_PRESENTATION_DERIVATION_CODES: frozenset[str] = frozenset(
    _DERIVATION_CODES_BY_FIELD.values()
)


@dataclass(frozen=True, slots=True, repr=False)
class FeishuBusinessFieldSourceSpec:
    """One exact field/derivation mapping for an applicable record type."""

    source_table: str
    record_type: str | None = None
    source_field: str | None = None
    derivation_code: str | None = None
    derivation_description: str | None = None
    source_fields: tuple[str, ...] = ()
    parameters: tuple[tuple[str, FeishuParameterValue], ...] = ()

    @property
    def source_definition(self) -> str:
        """Return the typed source field or stable derivation code."""

        return self.source_field or self.derivation_code or ""

    def __repr__(self) -> str:
        return (
            "FeishuBusinessFieldSourceSpec("
            f"source_table={self.source_table!r}, record_type={self.record_type!r}, "
            f"source_definition={self.source_definition!r})"
        )


@dataclass(frozen=True, slots=True)
class FeishuSortSpec:
    """One deterministic field plus its frozen order reference."""

    field_name: str
    order_reference: str = NATIVE_VALUE_ORDER
    direction: FeishuSortDirection = "ascending"
    null_placement: FeishuNullPlacement = "not_applicable"


@dataclass(frozen=True, slots=True)
class FeishuSourceJoinSpec:
    """One machine-readable source join in a business-table population."""

    source_table: str
    join_identity_fields: tuple[str, ...]
    join_type: FeishuJoinType = "left"
    optional_evidence: bool = True


@dataclass(frozen=True, slots=True)
class FeishuSourceTimestampSpec:
    """Timestamp provenance for one joined source family."""

    source_family: str
    source_table: str
    timestamp_field: str


@dataclass(frozen=True, slots=True)
class FeishuMetricDefinitionSpec:
    """One immutable presentation-metadata registry entry."""

    metric_code: str
    business_label: str
    technical_source_table: str
    technical_source_fields: tuple[str, ...]
    policy_or_contract_version: str
    unit: str
    null_meaning: str
    known_limitation: str
    definition: str
    role_visibility: tuple[str, ...]

    @property
    def source_table(self) -> str:
        """Return the exact typed source table."""

        return self.technical_source_table

    @property
    def source_fields(self) -> tuple[str, ...]:
        """Return the exact typed source fields."""

        return self.technical_source_fields


FEISHU_PRESENTATION_METADATA_FIELD_REGISTRY: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        FEISHU_PRESENTATION_METADATA_SOURCE_TABLE: frozenset(
            field.name for field in dataclass_fields(FeishuMetricDefinitionSpec)
        )
    }
)
FEISHU_SOURCE_FIELD_REGISTRY: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        **dict(FEISHU_TYPED_SOURCE_FIELD_REGISTRY),
        **dict(FEISHU_PRESENTATION_METADATA_FIELD_REGISTRY),
    }
)
FEISHU_SOURCE_MODEL_REGISTRY: Mapping[str, type[Any]] = MappingProxyType(
    {
        **dict(FEISHU_TYPED_SOURCE_MODEL_REGISTRY),
        FEISHU_PRESENTATION_METADATA_SOURCE_TABLE: FeishuMetricDefinitionSpec,
    }
)


@dataclass(frozen=True, slots=True)
class FeishuQualityStatusRuleSpec:
    """One machine-readable status predicate for stored quality evidence."""

    status: str
    predicate: str


@dataclass(frozen=True, slots=True)
class FeishuDataQualityStatusSpec:
    """One exact deterministic monthly data-quality status specification."""

    quality_code: str
    source_table: str
    source_fields: tuple[str, ...]
    affected_source_or_metric: str
    expected_count_source_field: str
    observed_count_source_field: str
    count_bounds_rule: str
    coverage_rule: str
    status_rules: tuple[FeishuQualityStatusRuleSpec, ...]
    coverage_derivation_code: str
    status_derivation_code: str
    inspected_timestamp_source_field: str
    limitation: str

    @property
    def expected_count_derivation(self) -> str:
        """Return the exact expected-count source expression."""

        return self.expected_count_source_field

    @property
    def observed_count_derivation(self) -> str:
        """Return the exact observed-count source expression."""

        return self.observed_count_source_field

    @property
    def allowed_status_values(self) -> tuple[str, ...]:
        """Return the only non-threshold status values."""

        return FEISHU_DATA_QUALITY_STATUS_VALUES


@dataclass(frozen=True, slots=True)
class FeishuRecordIdentitySpec:
    """One exact identity for a table or one of its record types."""

    identity_fields: tuple[str, ...]
    record_type: str | None = None

    @property
    def fields(self) -> tuple[str, ...]:
        """Compatibility alias for the exact identity field tuple."""

        return self.identity_fields


def _metric_definition(
    metric_code: str,
    business_label: str,
    technical_source_table: str,
    technical_source_fields: tuple[str, ...],
    unit: str,
    definition: str,
    role_visibility: tuple[str, ...],
    null_meaning: str = "NULL means the accepted source evidence is unavailable.",
    known_limitation: str = "The metric is descriptive evidence and not a forecast or investment score.",
) -> FeishuMetricDefinitionSpec:
    return FeishuMetricDefinitionSpec(
        metric_code=metric_code,
        business_label=business_label,
        technical_source_table=technical_source_table,
        technical_source_fields=technical_source_fields,
        policy_or_contract_version=FEISHU_BUSINESS_CONTRACT_VERSION,
        unit=unit,
        null_meaning=null_meaning,
        known_limitation=known_limitation,
        definition=definition,
        role_visibility=role_visibility,
    )


FEISHU_REQUIRED_METRIC_CODES: tuple[str, ...] = (
    "recommendation",
    "confidence",
    "market_size_band",
    "growth_quality_state",
    "competitive_structure_risk_band",
    "category_fit_summary",
    "launch_window_evidence_state",
    "risk_code",
    "risk_severity",
    "product_count",
    "product_share",
    "downloads_sum",
    "downloads_share",
    "observable_revenue_usd_sum",
    "observable_revenue_share",
    "downloads_product_hhi",
    "observable_revenue_product_hhi",
    "publisher_product_hhi",
    "market_new_entry_share",
    "top_500_turnover_rate",
    "downloads_top_10_positive_contribution_share",
    "observable_revenue_top_10_positive_contribution_share",
    "lifecycle_stage",
    "stability_band_12m",
    "downloads_seasonality_amplitude",
    "observable_revenue_seasonality_amplitude",
    "legacy_6m_momentum_score",
    "snapshot_count",
    "theme_present_count",
    "metadata_coverage_count",
    "units_absolute_coverage_count",
    "revenue_absolute_coverage_count",
)

FEISHU_METRIC_DEFINITION_SPECS: tuple[FeishuMetricDefinitionSpec, ...] = (
    _metric_definition("recommendation", "Recommendation", "theme_decision_summaries", ("recommendation",), "enum", "Stored DECISION-001 recommendation label.", ("executive_publishing", "operations")),
    _metric_definition("confidence", "Confidence", "theme_decision_summaries", ("confidence",), "enum", "Stored DECISION-001 confidence label.", ("executive_publishing", "operations", "analyst")),
    _metric_definition("market_size_band", "Market size band", "theme_decision_summaries", ("market_size_band",), "enum", "Stored market-size evidence band.", ("executive_publishing", "analyst")),
    _metric_definition("growth_quality_state", "Growth quality state", "theme_decision_summaries", ("growth_quality_state",), "enum", "Stored growth-quality evidence state.", ("executive_publishing", "market_intelligence", "analyst")),
    _metric_definition("competitive_structure_risk_band", "Competitive structure risk band", "theme_decision_summaries", ("competitive_structure_risk_band",), "enum", "Stored competitive-structure risk band.", ("executive_publishing", "operations", "analyst")),
    _metric_definition("category_fit_summary", "Category fit summary", "theme_decision_summaries", ("category_fit_summary",), "text", "Stored category-fit summary from accepted decision evidence.", ("executive_publishing", "product_rd", "analyst")),
    _metric_definition("launch_window_evidence_state", "Launch-window evidence state", "theme_launch_window_assessments", ("evidence_state",), "enum", "Stored non-forecast evidence state for an accepted horizon row.", ("executive_publishing", "operations")),
    _metric_definition("risk_code", "Risk code", "theme_decision_risks", ("risk_code",), "enum", "Stored normalized theme/month risk code.", ("executive_publishing", "operations", "analyst")),
    _metric_definition("risk_severity", "Risk severity", "theme_decision_risks", ("severity",), "enum", "Stored normalized theme/month risk severity.", ("executive_publishing", "operations", "analyst")),
    _metric_definition("product_count", "Product count", "theme_monthly_metrics", ("product_count",), "count", "Count of products in the accepted theme/month population.", ("market_intelligence", "executive_publishing")),
    _metric_definition("product_share", "Product share", "theme_monthly_metrics", ("product_share",), "ratio", "Theme product count divided by the accepted monthly sample count.", ("market_intelligence", "executive_publishing")),
    _metric_definition("downloads_sum", "Downloads", "theme_market_structure_metrics", ("downloads_sum",), "Downloads", "Sum of covered units_absolute values, business-labeled Downloads.", ("market_intelligence", "executive_publishing")),
    _metric_definition("downloads_share", "Downloads share", "theme_market_structure_metrics", ("downloads_share",), "ratio", "Theme Downloads divided by the compatible monthly Downloads total.", ("market_intelligence", "executive_publishing")),
    _metric_definition("observable_revenue_usd_sum", "Observable Revenue (USD)", "theme_market_structure_metrics", ("revenue_usd_sum",), "USD", "Sum of covered revenue_usd values, labeled observable Revenue (USD).", ("market_intelligence", "executive_publishing"), known_limitation="Incomplete third-party-platform observable Revenue evidence; not total revenue."),
    _metric_definition("observable_revenue_share", "Observable Revenue share", "theme_market_structure_metrics", ("revenue_usd_share",), "ratio", "Theme observable Revenue divided by the compatible monthly observable-Revenue total.", ("market_intelligence", "executive_publishing"), known_limitation="Not a total-revenue or monetization-type share."),
    _metric_definition("downloads_product_hhi", "Downloads product HHI", "theme_market_structure_metrics", ("downloads_product_hhi",), "ratio", "Herfindahl-Hirschman concentration measure over product Downloads shares.", ("market_intelligence", "analyst")),
    _metric_definition("observable_revenue_product_hhi", "Observable Revenue product HHI", "theme_market_structure_metrics", ("revenue_usd_product_hhi",), "ratio", "Herfindahl-Hirschman concentration measure over product observable-Revenue shares.", ("market_intelligence", "analyst")),
    _metric_definition("publisher_product_hhi", "Publisher product HHI", "theme_market_structure_metrics", ("publisher_product_hhi",), "ratio", "Herfindahl-Hirschman concentration measure over publisher product shares.", ("market_intelligence", "analyst")),
    _metric_definition("market_new_entry_share", "Market new-entry share", "theme_growth_source_metrics", ("market_new_entry_share",), "ratio", "Share of current theme products that entered the stored market population.", ("market_intelligence", "analyst")),
    _metric_definition("top_500_turnover_rate", "Top-500 turnover rate", "theme_growth_source_metrics", ("top_500_turnover_rate",), "ratio", "Turnover rate for the accepted Top-500 evidence window.", ("market_intelligence", "analyst")),
    _metric_definition("downloads_top_10_positive_contribution_share", "Downloads Top-10 positive contribution share", "theme_growth_source_metrics", ("downloads_top_10_positive_contribution_share",), "ratio", "Positive Downloads contribution attributable to the top ten positive contributors.", ("market_intelligence", "analyst")),
    _metric_definition("observable_revenue_top_10_positive_contribution_share", "Observable Revenue Top-10 positive contribution share", "theme_growth_source_metrics", ("revenue_usd_top_10_positive_contribution_share",), "ratio", "Positive observable-Revenue contribution attributable to the top ten positive contributors.", ("market_intelligence", "analyst")),
    _metric_definition("lifecycle_stage", "Lifecycle stage", "theme_model_summaries", ("lifecycle_stage",), "enum", "Stored descriptive lifecycle label.", ("market_intelligence", "executive_publishing")),
    _metric_definition("stability_band_12m", "12-month stability band", "theme_model_summaries", ("stability_band_12m",), "enum", "Stored descriptive 12-month stability label.", ("market_intelligence", "executive_publishing")),
    _metric_definition("downloads_seasonality_amplitude", "Downloads seasonality amplitude", "theme_model_summaries", ("downloads_seasonality_amplitude",), "ratio", "Stored Downloads seasonality amplitude evidence.", ("market_intelligence", "analyst")),
    _metric_definition("observable_revenue_seasonality_amplitude", "Observable Revenue seasonality amplitude", "theme_model_summaries", ("revenue_usd_seasonality_amplitude",), "ratio", "Stored observable-Revenue seasonality amplitude evidence.", ("market_intelligence", "analyst")),
    _metric_definition("legacy_6m_momentum_score", "Legacy 6M Momentum", "theme_trend_scores", ("trend_score",), "number", "Stored legacy six-month momentum baseline; not a V2 investment score.", ("market_intelligence", "analyst"), known_limitation="Baseline evidence only; no V2 recommendation or forecast."),
    _metric_definition("snapshot_count", "Monthly selected sample count", "monthly_market_totals", ("snapshot_count",), "count", "Actual stored monthly selected-sample row count.", ("analyst", "market_intelligence"), known_limitation="The selected sample may contain fewer than the 1000-row cap."),
    _metric_definition("theme_present_count", "Theme classification coverage count", "monthly_market_totals", ("theme_present_count",), "count", "Count of monthly rows with a non-NULL Game Theme.", ("analyst", "market_intelligence")),
    _metric_definition("metadata_coverage_count", "Metadata coverage count", "monthly_market_totals", ("metadata_coverage_count",), "count", "Accepted monthly metadata coverage count.", ("analyst", "market_intelligence")),
    _metric_definition("units_absolute_coverage_count", "Downloads coverage count", "monthly_market_totals", ("units_absolute_coverage_count",), "count", "Count of monthly rows with covered units_absolute Downloads evidence.", ("analyst", "market_intelligence")),
    _metric_definition("revenue_absolute_coverage_count", "Observable Revenue (USD) coverage count", "monthly_market_totals", ("revenue_absolute_coverage_count",), "count", "Count of monthly rows with covered revenue_absolute observable-Revenue evidence.", ("analyst", "market_intelligence"), known_limitation="Incomplete third-party-platform observable Revenue evidence."),
)

FEISHU_QUALITY_STATUS_RULES: tuple[FeishuQualityStatusRuleSpec, ...] = (
    FeishuQualityStatusRuleSpec(
        "complete", "expected_count > 0 and observed_count == expected_count"
    ),
    FeishuQualityStatusRuleSpec(
        "partial", "expected_count > 0 and 0 < observed_count < expected_count"
    ),
    FeishuQualityStatusRuleSpec("unavailable", "observed_count == 0"),
)
FEISHU_DATA_QUALITY_STATUS_VALUES: tuple[str, ...] = tuple(
    rule.status for rule in FEISHU_QUALITY_STATUS_RULES
)
FEISHU_QUALITY_COUNT_BOUNDS_RULE = "0 <= observed_count <= expected_count"
FEISHU_QUALITY_COVERAGE_RULE = "NULL when expected_count == 0; observed_count / expected_count otherwise"

FEISHU_DATA_QUALITY_STATUS_SPECS: tuple[FeishuDataQualityStatusSpec, ...] = (
    FeishuDataQualityStatusSpec(
        quality_code="theme_classification_coverage",
        source_table="monthly_market_totals",
        source_fields=("snapshot_count", "theme_present_count"),
        affected_source_or_metric="theme_classification",
        expected_count_source_field="snapshot_count",
        observed_count_source_field="theme_present_count",
        count_bounds_rule=FEISHU_QUALITY_COUNT_BOUNDS_RULE,
        coverage_rule=FEISHU_QUALITY_COVERAGE_RULE,
        status_rules=FEISHU_QUALITY_STATUS_RULES,
        coverage_derivation_code="quality_coverage_ratio_from_counts",
        status_derivation_code="quality_status_from_counts",
        inspected_timestamp_source_field="calculated_at",
        limitation="Coverage uses the actual stored snapshot_count; the 1000 sample cap is not the denominator.",
    ),
    FeishuDataQualityStatusSpec(
        quality_code="metadata_coverage",
        source_table="monthly_market_totals",
        source_fields=("snapshot_count", "metadata_coverage_count"),
        affected_source_or_metric="metadata",
        expected_count_source_field="snapshot_count",
        observed_count_source_field="metadata_coverage_count",
        count_bounds_rule=FEISHU_QUALITY_COUNT_BOUNDS_RULE,
        coverage_rule=FEISHU_QUALITY_COVERAGE_RULE,
        status_rules=FEISHU_QUALITY_STATUS_RULES,
        coverage_derivation_code="quality_coverage_ratio_from_counts",
        status_derivation_code="quality_status_from_counts",
        inspected_timestamp_source_field="calculated_at",
        limitation="Coverage uses the actual stored snapshot_count and the accepted metadata coverage count; the 1000 sample cap is not the denominator.",
    ),
    FeishuDataQualityStatusSpec(
        quality_code="downloads_coverage",
        source_table="monthly_market_totals",
        source_fields=("snapshot_count", "units_absolute_coverage_count"),
        affected_source_or_metric="Downloads",
        expected_count_source_field="snapshot_count",
        observed_count_source_field="units_absolute_coverage_count",
        count_bounds_rule=FEISHU_QUALITY_COUNT_BOUNDS_RULE,
        coverage_rule=FEISHU_QUALITY_COVERAGE_RULE,
        status_rules=FEISHU_QUALITY_STATUS_RULES,
        coverage_derivation_code="quality_coverage_ratio_from_counts",
        status_derivation_code="quality_status_from_counts",
        inspected_timestamp_source_field="calculated_at",
        limitation="Downloads coverage uses the accepted units_absolute source measure; the 1000 sample cap is not the denominator.",
    ),
    FeishuDataQualityStatusSpec(
        quality_code="observable_revenue_coverage",
        source_table="monthly_market_totals",
        source_fields=("snapshot_count", "revenue_absolute_coverage_count"),
        affected_source_or_metric="observable Revenue (USD)",
        expected_count_source_field="snapshot_count",
        observed_count_source_field="revenue_absolute_coverage_count",
        count_bounds_rule=FEISHU_QUALITY_COUNT_BOUNDS_RULE,
        coverage_rule=FEISHU_QUALITY_COVERAGE_RULE,
        status_rules=FEISHU_QUALITY_STATUS_RULES,
        coverage_derivation_code="quality_coverage_ratio_from_counts",
        status_derivation_code="quality_status_from_counts",
        inspected_timestamp_source_field="calculated_at",
        limitation="Observable Revenue coverage is incomplete third-party-platform evidence, not total revenue coverage; the 1000 sample cap is not the denominator.",
    ),
)

FEISHU_DATA_QUALITY_CODES: tuple[str, ...] = tuple(
    spec.quality_code for spec in FEISHU_DATA_QUALITY_STATUS_SPECS
)


class FeishuConfigurationKeyKind(StrEnum):
    """Sensitivity classification for a future presentation setting."""

    SECRET = "secret"
    SENSITIVE_IDENTIFIER = "sensitive_identifier"
    NON_SECRET_CONFIGURATION = "non_secret_configuration"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuBusinessFieldSpec:
    """One immutable field in a canonical presentation table."""

    name: str
    display_order: int
    logical_type: FeishuLogicalType
    source_table: str
    null_semantics: str
    source_field: str | None = None
    derivation: str | None = None
    formatter: str | None = None
    is_primary_technical_key: bool = False
    record_types: tuple[str, ...] = ()
    derivation_code: str | None = None
    source_specs: tuple[FeishuBusinessFieldSourceSpec, ...] = ()
    nullable: bool = True
    sort_domain: FeishuSortValueDomain = "native"

    @property
    def field_name(self) -> str:
        """Compatibility alias for callers that use the Feishu term."""

        return self.name

    @property
    def source_definition(self) -> str:
        """Return the exact typed field or explicit presentation derivation."""

        return self.source_field if self.source_field is not None else self.derivation or ""

    def __repr__(self) -> str:
        return (
            "FeishuBusinessFieldSpec("
            f"name={self.name!r}, display_order={self.display_order}, "
            f"logical_type={self.logical_type!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuBusinessTableSpec:
    """One canonical Feishu business table presentation contract."""

    key: str
    name: str
    purpose: str
    source_models: tuple[str, ...]
    source_tables: tuple[str, ...]
    record_identity: str
    technical_key_strategy: str
    fields: tuple[FeishuBusinessFieldSpec, ...]
    owning_roles: tuple[str, ...]
    synchronization_population: str
    stable_sort_order: str
    latest_month_behavior: str
    traceability_fields: tuple[str, ...]
    known_limitations: tuple[str, ...]
    record_types: tuple[str, ...] = ()
    stable_sort_fields: tuple[str, ...] = ()
    stable_sort_specs: tuple[FeishuSortSpec, ...] = ()
    latest_month_fields: tuple[str, ...] = ()
    population_anchor: str | None = None
    population_anchor_source_table: str | None = None
    join_contracts: tuple[FeishuSourceJoinSpec, ...] = ()
    source_timestamp_provenance: tuple[FeishuSourceTimestampSpec, ...] = ()
    identity_specs: tuple[FeishuRecordIdentitySpec, ...] = ()
    stale_record_policy: str = "fail_before_write"

    @property
    def internal_key(self) -> str:
        """Return the stable internal key."""

        return self.key

    @property
    def canonical_name(self) -> str:
        """Return the frozen English display name."""

        return self.name

    @property
    def field_specs(self) -> tuple[FeishuBusinessFieldSpec, ...]:
        """Compatibility alias for the complete field list."""

        return self.fields

    @property
    def stable_sort_field_refs(self) -> tuple[str, ...]:
        """Return exact stable-sort field references."""

        return self.stable_sort_fields

    @property
    def latest_month_field_refs(self) -> tuple[str, ...]:
        """Return exact latest-month field references."""

        return self.latest_month_fields

    @property
    def source_joins(self) -> tuple[FeishuSourceJoinSpec, ...]:
        """Return the machine-readable join contract."""

        return self.join_contracts

    @property
    def source_timestamp_specs(self) -> tuple[FeishuSourceTimestampSpec, ...]:
        """Return source-family timestamp provenance."""

        return self.source_timestamp_provenance

    def __repr__(self) -> str:
        return (
            "FeishuBusinessTableSpec("
            f"key={self.key!r}, name={self.name!r}, field_count={len(self.fields)})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuRoleViewSpec:
    """One role-specific presentation view contract."""

    key: str
    source_table: str
    visible_fields: tuple[str, ...]
    required_filters: tuple[str, ...]
    required_sort: tuple[str, ...]
    groupings: tuple[str, ...]
    expected_drill_down_path: tuple[str, ...]
    hidden_technical_fields: tuple[str, ...]
    interpretation_limitations: tuple[str, ...]
    sort_specs: tuple[FeishuSortSpec, ...] = ()

    @property
    def sort_order(self) -> tuple[FeishuSortSpec, ...]:
        """Return exact role-view sort fields and order references."""

        return self.sort_specs

    def __repr__(self) -> str:
        return f"FeishuRoleViewSpec(key={self.key!r}, source_table={self.source_table!r})"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuDashboardSpec:
    """One dashboard entry-point contract with no API implementation claim."""

    key: str
    name: str
    primary_audience: str
    source_business_tables: tuple[str, ...]
    required_headline_metrics: tuple[str, ...]
    required_filters: tuple[str, ...]
    required_charts_or_grouped_summaries: tuple[str, ...]
    drill_down_target: tuple[str, ...]
    prohibited_interpretation: tuple[str, ...]
    setup_status: str = FEISHU_DASHBOARD_SETUP_STATUS

    def __repr__(self) -> str:
        return f"FeishuDashboardSpec(name={self.name!r}, setup_status={self.setup_status!r})"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuNotificationCardSpec:
    """The frozen monthly notification-card presentation contract."""

    key: str
    source_table: str
    required_fields: tuple[str, ...]
    attention_list_sort: tuple[str, ...]
    presentation_url_configuration_key: str
    implementation_status: str = FEISHU_NOTIFICATION_CARD_STATUS
    generated_timestamp_field: str = "generated_at"
    limitations: tuple[str, ...] = ()
    attention_list_inclusion_rule: str = ""
    attention_list_max_items: int = 0
    attention_list_sort_specs: tuple[FeishuSortSpec, ...] = ()
    field_specs: tuple[FeishuNotificationCardFieldSpec, ...] = ()

    @property
    def card_key(self) -> str:
        """Return the stable notification-card key."""

        return self.key

    def __repr__(self) -> str:
        return (
            "FeishuNotificationCardSpec("
            f"key={self.key!r}, implementation_status={self.implementation_status!r})"
        )


@dataclass(frozen=True, slots=True)
class FeishuNotificationCardFieldSpec:
    """One immutable source and aggregation contract for a card field."""

    field_name: str
    source_table: str
    source_fields: tuple[str, ...]
    aggregation_or_derivation: str
    null_behavior: str


@dataclass(frozen=True, slots=True, repr=False)
class FeishuConfigurationKeySpec:
    """One future configuration name without storing its runtime value."""

    name: str
    purpose: str
    sensitivity: FeishuConfigurationSensitivity
    default_value: int | None = None
    optional: bool = False

    @property
    def key(self) -> str:
        """Return the environment-variable name."""

        return self.name

    @property
    def kind(self) -> FeishuConfigurationSensitivity:
        """Return the sensitivity classification."""

        return self.sensitivity

    def __repr__(self) -> str:
        return f"FeishuConfigurationKeySpec(name={self.name!r}, sensitivity={self.sensitivity!r})"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuBusinessDeliveryContract:
    """Complete immutable FEISHU-004 Phase A registry."""

    contract_version: str
    tables: tuple[FeishuBusinessTableSpec, ...]
    dashboards: tuple[FeishuDashboardSpec, ...]
    role_views: tuple[FeishuRoleViewSpec, ...]
    notification_card: FeishuNotificationCardSpec
    configuration_keys: tuple[FeishuConfigurationKeySpec, ...]
    api_support_matrix: Mapping[str, tuple[str, ...]]
    interpretation_guardrails: tuple[str, ...]

    @property
    def version(self) -> str:
        """Return the frozen contract version."""

        return self.contract_version

    @property
    def table_specs(self) -> tuple[FeishuBusinessTableSpec, ...]:
        return self.tables

    @property
    def dashboard_specs(self) -> tuple[FeishuDashboardSpec, ...]:
        return self.dashboards

    @property
    def role_specs(self) -> tuple[FeishuRoleViewSpec, ...]:
        return self.role_views

    @property
    def notification_cards(self) -> tuple[FeishuNotificationCardSpec, ...]:
        return (self.notification_card,)

    @property
    def metric_definition_specs(self) -> tuple[FeishuMetricDefinitionSpec, ...]:
        """Return the immutable metric-definition metadata registry."""

        return FEISHU_METRIC_DEFINITION_SPECS

    @property
    def data_quality_status_specs(self) -> tuple[FeishuDataQualityStatusSpec, ...]:
        """Return the immutable monthly quality registry."""

        return FEISHU_DATA_QUALITY_STATUS_SPECS

    @property
    def configuration_key_specs(self) -> tuple[FeishuConfigurationKeySpec, ...]:
        return self.configuration_keys

    @property
    def prohibited_interpretations(self) -> tuple[str, ...]:
        return self.interpretation_guardrails

    def __repr__(self) -> str:
        return (
            "FeishuBusinessDeliveryContract("
            f"version={self.contract_version!r}, tables={len(self.tables)}, "
            f"dashboards={len(self.dashboards)}, roles={len(self.role_views)}, "
            f"notification_card={self.notification_card.key!r})"
        )


_NON_NULLABLE_PRESENTATION_FIELDS: frozenset[str] = frozenset(
    {
        "technical_key",
        "record_type",
        "scope_name",
        "cadence",
        "period_start",
        "period_end",
        "game_theme",
        "evidence_type",
        "evidence_rank",
        "recommendation",
        "confidence",
    }
)
_SORT_DOMAIN_BY_FIELD: Mapping[str, FeishuSortValueDomain] = MappingProxyType(
    {
        "record_type": "record_type",
        "recommendation": "recommendation",
        "confidence": "confidence",
        "fit_state": "category_fit_state",
        "highest_risk_severity": "risk_severity",
        "risk_codes": "list_text",
        "risk_severities": "list_text",
        "source_policy_references": "list_text",
        "evidence_limitations": "list_text",
        "supporting_evidence_codes": "list_text",
        "risk_limitation_codes": "list_text",
    }
)
_DERIVATION_SOURCE_FIELDS_BY_FIELD: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "record_type": (),
        "market_scope_statement": (),
        "t_plus_1_evidence_state": ("evidence_state",),
        "t_plus_1_confidence": ("confidence",),
        "t_plus_1_reason": ("reason_code",),
        "t_plus_2_evidence_state": ("evidence_state",),
        "t_plus_2_confidence": ("confidence",),
        "t_plus_2_reason": ("reason_code",),
        "t_plus_3_evidence_state": ("evidence_state",),
        "t_plus_3_confidence": ("confidence",),
        "t_plus_3_reason": ("reason_code",),
        "risk_codes": ("risk_code",),
        "risk_severities": ("severity",),
        "highest_risk_severity": ("severity",),
        "high_severity_risk_count": ("severity",),
        "source_policy_references": ("source_policy_references",),
        "is_latest_month": ("period_start",),
        "evidence_limitations": ("evidence_limitations",),
        "supporting_evidence_codes": ("supporting_evidence_codes",),
        "risk_limitation_codes": ("risk_limitation_codes",),
        "store_url": (),
        "source_metadata_limitation": (),
        "covered_month_or_range": ("period_start", "period_end"),
        "quality_code": ("snapshot_count",),
        "status": ("snapshot_count",),
        "affected_source_or_metric": ("snapshot_count",),
        "expected_count": ("snapshot_count",),
        "observed_count": (
            "theme_present_count",
            "metadata_coverage_count",
            "units_absolute_coverage_count",
            "revenue_absolute_coverage_count",
        ),
        "coverage": (
            "snapshot_count",
            "theme_present_count",
            "metadata_coverage_count",
            "units_absolute_coverage_count",
            "revenue_absolute_coverage_count",
        ),
        "limitation": ("snapshot_count",),
        "inspected_at": ("calculated_at",),
        "monetization_observability_status": (
            "observable_revenue_usd_coverage_count",
            "product_count",
            "iaa_candidate_product_count",
            "iap_or_hybrid_candidate_product_count",
            "unknown_product_count",
        ),
        "metric_code": ("metric_code",),
        "business_label": ("business_label",),
        "technical_source_field": ("technical_source_fields",),
        "definition": ("definition",),
        "unit": ("unit",),
        "source_table_name": ("technical_source_table",),
        "policy_or_contract_version": ("policy_or_contract_version",),
        "null_meaning": ("null_meaning",),
        "known_limitation": ("known_limitation",),
        "role_visibility": ("role_visibility",),
    }
)
_DERIVATION_PARAMETERS_BY_FIELD: Mapping[
    str, tuple[tuple[str, FeishuParameterValue], ...]
] = MappingProxyType(
    {
        "record_type": (("literal_source", "table_record_types"),),
        "market_scope_statement": (("scope_statement", "WW Puzzle/Tabletop selected Top-N sample (cap 1000)"),),
        "t_plus_1_evidence_state": (("horizon_months", 1),),
        "t_plus_1_confidence": (("horizon_months", 1),),
        "t_plus_1_reason": (("horizon_months", 1),),
        "t_plus_2_evidence_state": (("horizon_months", 2),),
        "t_plus_2_confidence": (("horizon_months", 2),),
        "t_plus_2_reason": (("horizon_months", 2),),
        "t_plus_3_evidence_state": (("horizon_months", 3),),
        "t_plus_3_confidence": (("horizon_months", 3),),
        "t_plus_3_reason": (("horizon_months", 3),),
        "risk_codes": (("identity_order", "ThemeDecisionRisk.identity"),),
        "risk_severities": (("identity_order", "ThemeDecisionRisk.identity"),),
        "highest_risk_severity": (("severity_order", "risk_severity_display_order"),),
        "high_severity_risk_count": (("target_severity", "high"),),
        "source_policy_references": (("identity_order", "ThemeDecisionSummary.identity"),),
        "is_latest_month": (("latest_period_rule", "max_accepted_period_start"),),
        "evidence_limitations": (("serialization", "ThemeCategoryFitAssessment.evidence_limitations"),),
        "supporting_evidence_codes": (("serialization", "ThemeMigrationHypothesis.supporting_evidence_codes"),),
        "risk_limitation_codes": (("serialization", "ThemeMigrationHypothesis.risk_limitation_codes"),),
        "store_url": (("availability", "unavailable_in_accepted_model"),),
        "source_metadata_limitation": (("metadata_boundary", "typed_row_only"),),
        "covered_month_or_range": (("range_rule", "stored_period_identity"),),
        "quality_code": (("quality_registry", "FEISHU_DATA_QUALITY_STATUS_SPECS"),),
        "status": (("quality_status_rule", "complete_partial_unavailable"),),
        "affected_source_or_metric": (("quality_registry", "affected_source_or_metric"),),
        "expected_count": (("quality_rule", "expected_count_source_field"),),
        "observed_count": (("quality_rule", "observed_count_source_field"),),
        "coverage": (("quality_rule", "NULL_if_expected_zero_else_ratio"),),
        "limitation": (("quality_registry", "limitation"),),
        "inspected_at": (("quality_registry", "inspected_timestamp_source_field"),),
        "monetization_observability_status": (("policy", "MONETIZATION001_OBSERVABLE_REVENUE_PROXY_V1"),),
        "metric_code": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "business_label": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "technical_source_field": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "definition": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "unit": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "source_table_name": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "policy_or_contract_version": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "null_meaning": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "known_limitation": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
        "role_visibility": (("registry", "FEISHU_METRIC_DEFINITION_SPECS"),),
    }
)

_DERIVATION_SOURCE_TABLES_BY_FIELD: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "record_type": (),
        "market_scope_statement": ("theme_decision_summaries",),
        "t_plus_1_evidence_state": ("theme_launch_window_assessments",),
        "t_plus_1_confidence": ("theme_launch_window_assessments",),
        "t_plus_1_reason": ("theme_launch_window_assessments",),
        "t_plus_2_evidence_state": ("theme_launch_window_assessments",),
        "t_plus_2_confidence": ("theme_launch_window_assessments",),
        "t_plus_2_reason": ("theme_launch_window_assessments",),
        "t_plus_3_evidence_state": ("theme_launch_window_assessments",),
        "t_plus_3_confidence": ("theme_launch_window_assessments",),
        "t_plus_3_reason": ("theme_launch_window_assessments",),
        "risk_codes": ("theme_decision_risks",),
        "risk_severities": ("theme_decision_risks",),
        "highest_risk_severity": ("theme_decision_risks",),
        "high_severity_risk_count": ("theme_decision_risks",),
        "source_policy_references": ("theme_decision_summaries",),
        "is_latest_month": ("theme_decision_summaries",),
        "evidence_limitations": ("theme_category_fit_assessments",),
        "supporting_evidence_codes": ("theme_migration_hypotheses",),
        "risk_limitation_codes": ("theme_migration_hypotheses",),
        "store_url": ("theme_representative_games",),
        "source_metadata_limitation": ("theme_representative_games",),
        "covered_month_or_range": ("monthly_market_totals",),
        "quality_code": ("monthly_market_totals",),
        "status": ("monthly_market_totals",),
        "affected_source_or_metric": ("monthly_market_totals",),
        "expected_count": ("monthly_market_totals",),
        "observed_count": ("monthly_market_totals",),
        "coverage": ("monthly_market_totals",),
        "limitation": ("monthly_market_totals",),
        "inspected_at": ("monthly_market_totals",),
        "monetization_observability_status": (
            "theme_monetization_observability_metrics",
        ),
        "metric_code": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "business_label": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "technical_source_field": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "definition": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "unit": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "source_table_name": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "policy_or_contract_version": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "null_meaning": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "known_limitation": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
        "role_visibility": (FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,),
    }
)


def _field(
    name: str,
    display_order: int,
    logical_type: FeishuLogicalType,
    source_table: str,
    *,
    source_field: str | None = None,
    derivation: str | None = None,
    null_semantics: str = "NULL means unavailable; observed zero remains zero.",
    formatter: str | None = None,
    primary: bool = False,
    record_types: tuple[str, ...] = (),
    derivation_code: str | None = None,
    record_type_source_tables: tuple[tuple[str, str], ...] = (),
    derivation_source_fields: tuple[str, ...] | None = None,
    derivation_parameters: tuple[tuple[str, FeishuParameterValue], ...] | None = None,
    record_type_derivation_source_fields: tuple[tuple[str, tuple[str, ...]], ...] = (),
    nullable: bool | None = None,
    sort_domain: FeishuSortValueDomain | None = None,
) -> FeishuBusinessFieldSpec:
    if derivation is not None and derivation_code is None:
        derivation_code = _DERIVATION_CODES_BY_FIELD.get(name)
    source_table_by_record_type = dict(record_type_source_tables)
    applicable_record_types: tuple[str | None, ...] = record_types or (None,)
    if derivation_source_fields is None:
        derivation_source_fields = _DERIVATION_SOURCE_FIELDS_BY_FIELD.get(name, ())
    if derivation_parameters is None:
        derivation_parameters = _DERIVATION_PARAMETERS_BY_FIELD.get(name, ())
    if nullable is None:
        nullable = name not in _NON_NULLABLE_PRESENTATION_FIELDS
    if sort_domain is None:
        sort_domain = _SORT_DOMAIN_BY_FIELD.get(name, "native")
    source_specs = tuple(
        FeishuBusinessFieldSourceSpec(
            source_table=(
                source_table_by_record_type.get(record_type, source_table)
                if record_type is not None
                else source_table
            ),
            record_type=record_type,
            source_field=source_field,
            derivation_code=derivation_code,
            derivation_description=derivation,
            source_fields=(
                (source_field,)
                if source_field is not None
                else dict(record_type_derivation_source_fields).get(
                    record_type or "", derivation_source_fields
                )
            ),
            parameters=() if source_field is not None else derivation_parameters,
        )
        for record_type in applicable_record_types
    )
    return FeishuBusinessFieldSpec(
        name=name,
        display_order=display_order,
        logical_type=logical_type,
        source_table=source_table,
        null_semantics=null_semantics,
        source_field=source_field,
        derivation=derivation,
        formatter=formatter,
        is_primary_technical_key=primary,
        record_types=record_types,
        derivation_code=derivation_code,
        source_specs=source_specs,
        nullable=nullable,
        sort_domain=sort_domain,
    )


def _decision_fields() -> tuple[FeishuBusinessFieldSpec, ...]:
    return (
        _field(
            "technical_key",
            1,
            "text",
            "theme_decision_summaries",
            derivation="Deterministic key from the accepted decision identity; generated only by a later delivery adapter.",
            null_semantics="Required for a managed record; it is not an analytical value.",
            primary=True,
            derivation_source_fields=THEME_DECISION_OVERVIEW_IDENTITY_FIELDS,
            derivation_parameters=(("identity_source", "theme_decision_overview"),),
        ),
        _field("scope_name", 2, "text", "theme_decision_summaries", source_field="scope_name"),
        _field("cadence", 3, "text", "theme_decision_summaries", source_field="cadence"),
        _field(
            "period_start",
            4,
            "date",
            "theme_decision_summaries",
            source_field="period_start",
            formatter=FEISHU_DATE_FORMATTER,
        ),
        _field(
            "period_end",
            5,
            "date",
            "theme_decision_summaries",
            source_field="period_end",
            formatter=FEISHU_DATE_FORMATTER,
        ),
        _field("game_theme", 6, "text", "theme_decision_summaries", source_field="game_theme"),
        _field(
            "market_scope_statement",
            7,
            "text",
            "theme_decision_summaries",
            derivation="Fixed visible wording: WW Puzzle/Tabletop selected Top-N sample (cap 1000).",
            null_semantics="Always present for this contract.",
        ),
        _field(
            "decision_policy_version",
            8,
            "text",
            "theme_decision_summaries",
            source_field="decision_policy_version",
        ),
        _field(
            "recommendation", 9, "text", "theme_decision_summaries", source_field="recommendation"
        ),
        _field(
            "primary_reason_code",
            10,
            "text",
            "theme_decision_summaries",
            source_field="primary_reason_code",
        ),
        _field(
            "next_validation_action_code",
            11,
            "text",
            "theme_decision_summaries",
            source_field="next_validation_action_code",
        ),
        _field("confidence", 12, "text", "theme_decision_summaries", source_field="confidence"),
        _field(
            "market_size_band",
            13,
            "text",
            "theme_decision_summaries",
            source_field="market_size_band",
        ),
        _field(
            "growth_quality_state",
            14,
            "text",
            "theme_decision_summaries",
            source_field="growth_quality_state",
        ),
        _field(
            "competitive_structure_risk_band",
            15,
            "text",
            "theme_decision_summaries",
            source_field="competitive_structure_risk_band",
        ),
        _field(
            "category_fit_summary",
            16,
            "text",
            "theme_decision_summaries",
            source_field="category_fit_summary",
        ),
        _field(
            "t_plus_1_evidence_state",
            17,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=1 launch-window row; no forecast is calculated.",
        ),
        _field(
            "t_plus_1_confidence",
            18,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=1 confidence value.",
        ),
        _field(
            "t_plus_1_reason",
            19,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=1 reason code.",
        ),
        _field(
            "t_plus_2_evidence_state",
            20,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=2 launch-window row; no forecast is calculated.",
        ),
        _field(
            "t_plus_2_confidence",
            21,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=2 confidence value.",
        ),
        _field(
            "t_plus_2_reason",
            22,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=2 reason code.",
        ),
        _field(
            "t_plus_3_evidence_state",
            23,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=3 launch-window row; no forecast is calculated.",
        ),
        _field(
            "t_plus_3_confidence",
            24,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=3 confidence value.",
        ),
        _field(
            "t_plus_3_reason",
            25,
            "text",
            "theme_launch_window_assessments",
            derivation="Read the accepted horizon_months=3 reason code.",
        ),
        _field(
            "risk_codes",
            26,
            "text",
            "theme_decision_risks",
            derivation="Deterministic text serialization of normalized risk codes in identity order.",
        ),
        _field(
            "risk_severities",
            27,
            "text",
            "theme_decision_risks",
            derivation="Deterministic text serialization of normalized risk severities in identity order.",
        ),
        _field(
            "source_policy_references",
            28,
            "text",
            "theme_decision_summaries",
            derivation="Deterministic text serialization of ThemeDecisionSummary.source_policy_references.",
        ),
        _field(
            "calculated_at",
            29,
            "date-time",
            "theme_decision_summaries",
            source_field="calculated_at",
            formatter=FEISHU_DATE_TIME_DISPLAY_FORMATTER,
        ),
        _field(
            "is_latest_month",
            30,
            "checkbox",
            "theme_decision_summaries",
            derivation="Compare period_start with the maximum accepted period_start in the synchronized decision population.",
            null_semantics="Always boolean; it is presentation state, not a decision calculation.",
        ),
        _field(
            "highest_risk_severity",
            31,
            "text",
            "theme_decision_risks",
            derivation="Scalar highest child-risk severity using high, medium, low precedence; NULL when no child risks exist.",
            null_semantics="NULL when no compatible child risk evidence exists; it is not inferred from a launch horizon.",
        ),
        _field(
            "high_severity_risk_count",
            32,
            "number",
            "theme_decision_risks",
            derivation="Count of child ThemeDecisionRisk rows whose severity is high; zero when risks exist without a high severity.",
            null_semantics="NULL only when compatible risk evidence cannot be read; observed zero remains zero.",
            formatter=FEISHU_COUNT_FORMATTER,
        ),
    )


def _history_fields() -> tuple[FeishuBusinessFieldSpec, ...]:
    return (
        _field(
            "technical_key",
            1,
            "text",
            "theme_monthly_metrics",
            derivation="Deterministic key from scope, cadence, month, and theme; generated only by a later delivery adapter.",
            null_semantics="Required for a managed record; it is not an analytical value.",
            primary=True,
            derivation_source_fields=THEME_MONTHLY_HISTORY_IDENTITY_FIELDS,
            derivation_parameters=(("identity_source", "theme_monthly_history"),),
        ),
        _field("scope_name", 2, "text", "theme_monthly_metrics", source_field="scope_name"),
        _field("cadence", 3, "text", "theme_monthly_metrics", source_field="cadence"),
        _field(
            "period_start",
            4,
            "date",
            "theme_monthly_metrics",
            source_field="period_start",
            formatter=FEISHU_DATE_FORMATTER,
        ),
        _field(
            "period_end",
            5,
            "date",
            "theme_monthly_metrics",
            source_field="period_end",
            formatter=FEISHU_DATE_FORMATTER,
        ),
        _field("game_theme", 6, "text", "theme_monthly_metrics", source_field="game_theme"),
        _field(
            "product_count",
            7,
            "number",
            "theme_monthly_metrics",
            source_field="product_count",
            formatter="0",
        ),
        _field(
            "product_share",
            8,
            "number",
            "theme_monthly_metrics",
            source_field="product_share",
            formatter="0.00%",
        ),
        _field(
            "top_100_count",
            9,
            "number",
            "theme_monthly_metrics",
            source_field="top_100_count",
            formatter="0",
        ),
        _field(
            "top_500_count",
            10,
            "number",
            "theme_monthly_metrics",
            source_field="top_500_count",
            formatter="0",
        ),
        _field(
            "average_rank",
            11,
            "number",
            "theme_monthly_metrics",
            source_field="average_rank",
            formatter="0.00",
        ),
        _field(
            "median_rank",
            12,
            "number",
            "theme_monthly_metrics",
            source_field="median_rank",
            formatter="0.00",
        ),
        _field(
            "downloads_coverage_count",
            13,
            "number",
            "theme_market_structure_metrics",
            source_field="downloads_coverage_count",
            formatter="0",
        ),
        _field(
            "downloads_sum",
            14,
            "number",
            "theme_market_structure_metrics",
            source_field="downloads_sum",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
        ),
        _field(
            "downloads_share",
            15,
            "number",
            "theme_market_structure_metrics",
            source_field="downloads_share",
            formatter="0.00%",
        ),
        _field(
            "observable_revenue_coverage_count",
            16,
            "number",
            "theme_market_structure_metrics",
            source_field="revenue_usd_coverage_count",
            formatter="0",
        ),
        _field(
            "observable_revenue_usd_sum",
            17,
            "number",
            "theme_market_structure_metrics",
            source_field="revenue_usd_sum",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        ),
        _field(
            "observable_revenue_share",
            18,
            "number",
            "theme_market_structure_metrics",
            source_field="revenue_usd_share",
            formatter="0.00%",
        ),
        _field(
            "publisher_coverage_count",
            19,
            "number",
            "theme_market_structure_metrics",
            source_field="publisher_coverage_count",
            formatter="0",
        ),
        _field(
            "publisher_count",
            20,
            "number",
            "theme_market_structure_metrics",
            source_field="publisher_count",
            formatter="0",
        ),
        _field(
            "top_1_publisher_product_share",
            21,
            "number",
            "theme_market_structure_metrics",
            source_field="top_1_publisher_product_share",
            formatter="0.00%",
        ),
        _field(
            "has_previous_month",
            22,
            "checkbox",
            "theme_growth_source_metrics",
            source_field="has_previous_month",
        ),
        _field(
            "market_new_entry_count",
            23,
            "number",
            "theme_growth_source_metrics",
            source_field="market_new_entry_count",
            formatter="0",
        ),
        _field(
            "market_new_entry_share",
            24,
            "number",
            "theme_growth_source_metrics",
            source_field="market_new_entry_share",
            formatter="0.00%",
        ),
        _field(
            "theme_entry_count",
            25,
            "number",
            "theme_growth_source_metrics",
            source_field="theme_entry_count",
            formatter="0",
        ),
        _field(
            "theme_exit_count",
            26,
            "number",
            "theme_growth_source_metrics",
            source_field="theme_exit_count",
            formatter="0",
        ),
        _field(
            "continuing_theme_product_count",
            27,
            "number",
            "theme_growth_source_metrics",
            source_field="continuing_theme_product_count",
            formatter="0",
        ),
        _field(
            "top_100_turnover_rate",
            28,
            "number",
            "theme_growth_source_metrics",
            source_field="top_100_turnover_rate",
            formatter="0.00%",
        ),
        _field(
            "top_500_turnover_rate",
            29,
            "number",
            "theme_growth_source_metrics",
            source_field="top_500_turnover_rate",
            formatter="0.00%",
        ),
        _field(
            "downloads_current_coverage_count",
            30,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_current_coverage_count",
            formatter="0",
        ),
        _field(
            "downloads_current_sum",
            31,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_current_sum",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
        ),
        _field(
            "downloads_mom_growth_rate",
            32,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_mom_growth_rate",
            formatter="0.00%",
        ),
        _field(
            "downloads_market_new_entry_share_of_current",
            33,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_market_new_entry_share_of_current",
            formatter="0.00%",
        ),
        _field(
            "downloads_continuing_contribution",
            34,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_continuing_contribution",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
        ),
        _field(
            "downloads_theme_entry_contribution",
            35,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_theme_entry_contribution",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
        ),
        _field(
            "downloads_theme_exit_contribution",
            36,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_theme_exit_contribution",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
        ),
        _field(
            "observable_revenue_current_coverage_count",
            37,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_current_coverage_count",
            formatter="0",
        ),
        _field(
            "observable_revenue_current_sum",
            38,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_current_sum",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        ),
        _field(
            "observable_revenue_mom_growth_rate",
            39,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_mom_growth_rate",
            formatter="0.00%",
        ),
        _field(
            "observable_revenue_market_new_entry_share_of_current",
            40,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_market_new_entry_share_of_current",
            formatter="0.00%",
        ),
        _field(
            "observable_revenue_continuing_contribution",
            41,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_continuing_contribution",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        ),
        _field(
            "observable_revenue_theme_entry_contribution",
            42,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_theme_entry_contribution",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        ),
        _field(
            "observable_revenue_theme_exit_contribution",
            43,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_theme_exit_contribution",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        ),
        _field(
            "lifecycle_stage", 44, "text", "theme_model_summaries", source_field="lifecycle_stage"
        ),
        _field("direction_6m", 45, "text", "theme_model_summaries", source_field="direction_6m"),
        _field("direction_12m", 46, "text", "theme_model_summaries", source_field="direction_12m"),
        _field("direction_36m", 47, "text", "theme_model_summaries", source_field="direction_36m"),
        _field(
            "median_normalized_slope_6m",
            48,
            "number",
            "theme_model_summaries",
            source_field="median_normalized_slope_6m",
            formatter="0.0000",
        ),
        _field(
            "median_normalized_slope_12m",
            49,
            "number",
            "theme_model_summaries",
            source_field="median_normalized_slope_12m",
            formatter="0.0000",
        ),
        _field(
            "median_normalized_slope_36m",
            50,
            "number",
            "theme_model_summaries",
            source_field="median_normalized_slope_36m",
            formatter="0.0000",
        ),
        _field(
            "stability_band_6m",
            51,
            "text",
            "theme_model_summaries",
            source_field="stability_band_6m",
        ),
        _field(
            "stability_band_12m",
            52,
            "text",
            "theme_model_summaries",
            source_field="stability_band_12m",
        ),
        _field(
            "stability_band_36m",
            53,
            "text",
            "theme_model_summaries",
            source_field="stability_band_36m",
        ),
        _field(
            "seasonality_history_month_count",
            54,
            "number",
            "theme_model_summaries",
            source_field="seasonality_history_month_count",
            formatter="0",
        ),
        _field(
            "seasonality_complete_year_count",
            55,
            "number",
            "theme_model_summaries",
            source_field="seasonality_complete_year_count",
            formatter="0",
        ),
        _field(
            "downloads_peak_calendar_month",
            56,
            "number",
            "theme_model_summaries",
            source_field="downloads_peak_calendar_month",
            formatter="0",
        ),
        _field(
            "downloads_trough_calendar_month",
            57,
            "number",
            "theme_model_summaries",
            source_field="downloads_trough_calendar_month",
            formatter="0",
        ),
        _field(
            "downloads_seasonality_amplitude",
            58,
            "number",
            "theme_model_summaries",
            source_field="downloads_seasonality_amplitude",
            formatter="0.00%",
        ),
        _field(
            "observable_revenue_peak_calendar_month",
            59,
            "number",
            "theme_model_summaries",
            source_field="revenue_usd_peak_calendar_month",
            formatter="0",
        ),
        _field(
            "observable_revenue_trough_calendar_month",
            60,
            "number",
            "theme_model_summaries",
            source_field="revenue_usd_trough_calendar_month",
            formatter="0",
        ),
        _field(
            "observable_revenue_seasonality_amplitude",
            61,
            "number",
            "theme_model_summaries",
            source_field="revenue_usd_seasonality_amplitude",
            formatter="0.00%",
        ),
        _field(
            "legacy_6m_momentum_score",
            62,
            "number",
            "theme_trend_scores",
            source_field="trend_score",
            formatter="0.00",
        ),
        _field(
            "monetization_observability_status",
            63,
            "text",
            "theme_monetization_observability_metrics",
            derivation="Deterministic status from stored observable-Revenue coverage and candidate distributions; not a monetization type.",
        ),
        _field(
            "model_policy_version",
            64,
            "text",
            "theme_model_summaries",
            source_field="model_policy_version",
        ),
        _field(
            "monetization_policy_version",
            65,
            "text",
            "theme_monetization_observability_metrics",
            source_field="monetization_policy_version",
        ),
        _field(
            "calculated_at",
            66,
            "date-time",
            "theme_monthly_metrics",
            source_field="calculated_at",
            formatter=FEISHU_DATE_TIME_DISPLAY_FORMATTER,
        ),
        _field(
            "downloads_top_10_product_share",
            67,
            "number",
            "theme_market_structure_metrics",
            source_field="downloads_top_10_product_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
        _field(
            "downloads_product_hhi",
            68,
            "number",
            "theme_market_structure_metrics",
            source_field="downloads_product_hhi",
            formatter="0.0000",
        ),
        _field(
            "observable_revenue_top_10_product_share",
            69,
            "number",
            "theme_market_structure_metrics",
            source_field="revenue_usd_top_10_product_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
        _field(
            "observable_revenue_product_hhi",
            70,
            "number",
            "theme_market_structure_metrics",
            source_field="revenue_usd_product_hhi",
            formatter="0.0000",
        ),
        _field(
            "top_3_publisher_product_share",
            71,
            "number",
            "theme_market_structure_metrics",
            source_field="top_3_publisher_product_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
        _field(
            "publisher_product_hhi",
            72,
            "number",
            "theme_market_structure_metrics",
            source_field="publisher_product_hhi",
            formatter="0.0000",
        ),
        _field(
            "downloads_decomposition_complete",
            73,
            "checkbox",
            "theme_growth_source_metrics",
            source_field="downloads_decomposition_complete",
        ),
        _field(
            "observable_revenue_decomposition_complete",
            74,
            "checkbox",
            "theme_growth_source_metrics",
            source_field="revenue_usd_decomposition_complete",
        ),
        _field(
            "downloads_market_new_entry_positive_contribution_share",
            75,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_market_new_entry_positive_contribution_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
        _field(
            "downloads_continuing_positive_contribution_share",
            76,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_continuing_positive_contribution_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
        _field(
            "downloads_top_10_positive_contribution_share",
            77,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_top_10_positive_contribution_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
        _field(
            "observable_revenue_market_new_entry_positive_contribution_share",
            78,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_market_new_entry_positive_contribution_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
        _field(
            "observable_revenue_continuing_positive_contribution_share",
            79,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_continuing_positive_contribution_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
        _field(
            "observable_revenue_top_10_positive_contribution_share",
            80,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_top_10_positive_contribution_share",
            formatter=FEISHU_RATIO_FORMATTER,
        ),
    )


def _subgenre_fields() -> tuple[FeishuBusinessFieldSpec, ...]:
    record_types = ("category_fit", "migration_hypothesis")
    record_type_source_tables = (
        ("category_fit", "theme_category_fit_assessments"),
        ("migration_hypothesis", "theme_migration_hypotheses"),
    )
    return (
        _field(
            "technical_key",
            1,
            "text",
            "theme_category_fit_assessments",
            derivation="Deterministic key from the record-type-specific accepted identity; generated only by a later delivery adapter.",
            null_semantics="Required for a managed record; it is not an analytical value.",
            primary=True,
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
            derivation_parameters=(("identity_source", "theme_subgenre_fit.identity_specs"),),
            record_type_derivation_source_fields=(
                ("category_fit", CATEGORY_FIT_RECORD_IDENTITY_FIELDS),
                ("migration_hypothesis", MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS),
            ),
        ),
        _field(
            "record_type",
            2,
            "text",
            "theme_category_fit_assessments",
            derivation="Exactly category_fit or migration_hypothesis; required to distinguish the two identities.",
            null_semantics="Always one of the two frozen record types.",
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
        _field(
            "scope_name",
            3,
            "text",
            "theme_category_fit_assessments",
            source_field="scope_name",
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
        _field(
            "cadence",
            4,
            "text",
            "theme_category_fit_assessments",
            source_field="cadence",
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
        _field(
            "period_start",
            5,
            "date",
            "theme_category_fit_assessments",
            source_field="period_start",
            formatter=FEISHU_DATE_FORMATTER,
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
        _field(
            "period_end",
            6,
            "date",
            "theme_category_fit_assessments",
            source_field="period_end",
            formatter=FEISHU_DATE_FORMATTER,
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
        _field(
            "game_theme",
            7,
            "text",
            "theme_category_fit_assessments",
            source_field="game_theme",
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
        _field(
            "game_subgenre",
            8,
            "text",
            "theme_category_fit_assessments",
            source_field="game_subgenre",
            null_semantics="NULL for migration records; it is not a target-row substitute.",
            record_types=("category_fit",),
        ),
        _field(
            "fit_state",
            9,
            "text",
            "theme_category_fit_assessments",
            source_field="fit_state",
            null_semantics="NULL for migration records; category-fit state is not inferred for migration.",
            record_types=("category_fit",),
        ),
        _field(
            "observation_month_count",
            10,
            "number",
            "theme_category_fit_assessments",
            source_field="observation_month_count",
            formatter="0",
            record_types=("category_fit",),
        ),
        _field(
            "target_month_product_count",
            11,
            "number",
            "theme_category_fit_assessments",
            source_field="target_month_product_count",
            formatter="0",
            record_types=("category_fit",),
        ),
        _field(
            "target_month_downloads_coverage_count",
            12,
            "number",
            "theme_category_fit_assessments",
            source_field="target_month_downloads_coverage_count",
            formatter="0",
            record_types=("category_fit",),
        ),
        _field(
            "target_month_downloads_sum",
            13,
            "number",
            "theme_category_fit_assessments",
            source_field="target_month_downloads_sum",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
            record_types=("category_fit",),
        ),
        _field(
            "target_month_observable_revenue_coverage_count",
            14,
            "number",
            "theme_category_fit_assessments",
            source_field="target_month_observable_revenue_coverage_count",
            formatter="0",
            record_types=("category_fit",),
        ),
        _field(
            "target_month_observable_revenue_usd_sum",
            15,
            "number",
            "theme_category_fit_assessments",
            source_field="target_month_observable_revenue_usd_sum",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
            record_types=("category_fit",),
        ),
        _field(
            "supporting_representative_product_count",
            16,
            "number",
            "theme_category_fit_assessments",
            source_field="supporting_representative_product_count",
            formatter="0",
            record_types=("category_fit",),
        ),
        _field(
            "evidence_limitations",
            17,
            "text",
            "theme_category_fit_assessments",
            derivation="Deterministic text serialization of ThemeCategoryFitAssessment.evidence_limitations.",
            null_semantics="NULL only when the typed tuple is unavailable; deterministic text is presentation-only.",
            record_types=("category_fit",),
        ),
        _field(
            "validated_source_game_subgenre",
            18,
            "text",
            "theme_migration_hypotheses",
            source_field="validated_source_game_subgenre",
            null_semantics="NULL for category-fit records; the source category remains distinct from the observed target.",
            record_types=("migration_hypothesis",),
        ),
        _field(
            "target_observed_game_subgenre",
            19,
            "text",
            "theme_migration_hypotheses",
            source_field="target_observed_game_subgenre",
            null_semantics="NULL for category-fit records; this is an observed hypothesis target, not proven fit.",
            record_types=("migration_hypothesis",),
        ),
        _field(
            "hypothesis_status",
            20,
            "text",
            "theme_migration_hypotheses",
            source_field="hypothesis_status",
            record_types=("migration_hypothesis",),
        ),
        _field(
            "supporting_evidence_codes",
            21,
            "text",
            "theme_migration_hypotheses",
            derivation="Deterministic text serialization of ThemeMigrationHypothesis.supporting_evidence_codes.",
            null_semantics="NULL only when the typed tuple is unavailable; deterministic text is presentation-only.",
            record_types=("migration_hypothesis",),
        ),
        _field(
            "risk_limitation_codes",
            22,
            "text",
            "theme_migration_hypotheses",
            derivation="Deterministic text serialization of ThemeMigrationHypothesis.risk_limitation_codes.",
            null_semantics="NULL only when the typed tuple is unavailable; deterministic text is presentation-only.",
            record_types=("migration_hypothesis",),
        ),
        _field(
            "is_validated_fit",
            23,
            "checkbox",
            "theme_migration_hypotheses",
            source_field="is_validated_fit",
            null_semantics="Always false for migration_hypothesis; migration is not proven fit.",
            record_types=("migration_hypothesis",),
        ),
        _field(
            "requires_product_validation",
            24,
            "checkbox",
            "theme_migration_hypotheses",
            source_field="requires_product_validation",
            null_semantics="Always true for migration_hypothesis.",
            record_types=("migration_hypothesis",),
        ),
        _field(
            "decision_policy_version",
            25,
            "text",
            "theme_category_fit_assessments",
            source_field="decision_policy_version",
            null_semantics="Required for both record types and remains visible for policy traceability.",
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
        _field(
            "calculated_at",
            26,
            "date-time",
            "theme_category_fit_assessments",
            source_field="calculated_at",
            formatter=FEISHU_DATE_TIME_DISPLAY_FORMATTER,
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
    )


def _representative_fields() -> tuple[FeishuBusinessFieldSpec, ...]:
    return (
        _field(
            "technical_key",
            1,
            "text",
            "theme_representative_games",
            derivation="Deterministic key from ThemeRepresentativeGame identity; generated only by a later delivery adapter.",
            null_semantics="Required for a managed record; it is not an analytical value.",
            primary=True,
            derivation_source_fields=REPRESENTATIVE_GAME_MANAGED_KEY_FIELDS,
            derivation_parameters=(("identity_source", "representative_game_evidence"),),
        ),
        _field("scope_name", 2, "text", "theme_representative_games", source_field="scope_name"),
        _field("cadence", 3, "text", "theme_representative_games", source_field="cadence"),
        _field(
            "period_start",
            4,
            "date",
            "theme_representative_games",
            source_field="period_start",
            formatter=FEISHU_DATE_FORMATTER,
        ),
        _field(
            "period_end",
            5,
            "date",
            "theme_representative_games",
            source_field="period_end",
            formatter=FEISHU_DATE_FORMATTER,
        ),
        _field("game_theme", 6, "text", "theme_representative_games", source_field="game_theme"),
        _field(
            "evidence_type", 7, "text", "theme_representative_games", source_field="evidence_type"
        ),
        _field(
            "evidence_rank",
            8,
            "number",
            "theme_representative_games",
            source_field="evidence_rank",
            formatter="0",
        ),
        _field(
            "source_app_id",
            9,
            "text",
            "theme_representative_games",
            source_field="source_app_id",
            null_semantics="NULL is unavailable; the identifier is retained only for traceability and is not printed in cards.",
        ),
        _field(
            "unified_app_id",
            10,
            "text",
            "theme_representative_games",
            source_field="unified_app_id",
            null_semantics="NULL is unavailable; the identifier is retained only for traceability and is not printed in cards.",
        ),
        _field("game_name", 11, "text", "theme_representative_games", source_field="game_name"),
        _field(
            "publisher_display_name",
            12,
            "text",
            "theme_representative_games",
            source_field="publisher_display_name",
        ),
        _field(
            "game_subgenre", 13, "text", "theme_representative_games", source_field="game_subgenre"
        ),
        _field(
            "game_product_model",
            14,
            "text",
            "theme_representative_games",
            source_field="game_product_model",
        ),
        _field(
            "game_art_style",
            15,
            "text",
            "theme_representative_games",
            source_field="game_art_style",
        ),
        _field(
            "game_setting", 16, "text", "theme_representative_games", source_field="game_setting"
        ),
        _field(
            "release_date_ww",
            17,
            "date",
            "theme_representative_games",
            source_field="release_date_ww",
            formatter=FEISHU_DATE_FORMATTER,
        ),
        _field(
            "rank_position",
            18,
            "number",
            "theme_representative_games",
            source_field="rank_position",
            formatter="0",
        ),
        _field(
            "previous_rank_position",
            19,
            "number",
            "theme_representative_games",
            source_field="previous_rank_position",
            formatter="0",
        ),
        _field(
            "downloads",
            20,
            "number",
            "theme_representative_games",
            source_field="downloads",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
        ),
        _field(
            "previous_downloads",
            21,
            "number",
            "theme_representative_games",
            source_field="previous_downloads",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
        ),
        _field(
            "downloads_change",
            22,
            "number",
            "theme_representative_games",
            source_field="downloads_change",
            formatter=FEISHU_DOWNLOADS_FORMATTER,
        ),
        _field(
            "observable_revenue_usd",
            23,
            "number",
            "theme_representative_games",
            source_field="revenue_usd",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        ),
        _field(
            "previous_observable_revenue_usd",
            24,
            "number",
            "theme_representative_games",
            source_field="previous_revenue_usd",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        ),
        _field(
            "observable_revenue_usd_change",
            25,
            "number",
            "theme_representative_games",
            source_field="revenue_usd_change",
            formatter=FEISHU_OBSERVABLE_REVENUE_FORMATTER,
        ),
        _field(
            "is_market_new_entry",
            26,
            "checkbox",
            "theme_representative_games",
            source_field="is_market_new_entry",
        ),
        _field(
            "is_theme_entry",
            27,
            "checkbox",
            "theme_representative_games",
            source_field="is_theme_entry",
        ),
        _field(
            "store_url",
            28,
            "text",
            "theme_representative_games",
            derivation="Unavailable in the accepted ThemeRepresentativeGame model; remains NULL in Phase A and is not joined from raw API data.",
            null_semantics="Always unavailable in Phase A; NULL is not an empty or zero URL.",
        ),
        _field(
            "source_metadata_limitation",
            29,
            "text",
            "theme_representative_games",
            derivation="Presentation note that only typed row metadata is available; no raw metadata join is allowed.",
            null_semantics="Always present for the contract.",
        ),
        _field(
            "calculated_at",
            30,
            "date-time",
            "theme_representative_games",
            source_field="calculated_at",
            formatter=FEISHU_DATE_TIME_DISPLAY_FORMATTER,
        ),
    )


def _metric_quality_fields() -> tuple[FeishuBusinessFieldSpec, ...]:
    record_types = ("metric_definition", "data_quality_status")
    record_type_source_tables = (
        ("metric_definition", FEISHU_PRESENTATION_METADATA_SOURCE_TABLE),
        ("data_quality_status", "monthly_market_totals"),
    )
    return (
        _field(
            "technical_key",
            1,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Deterministic key from record type, metric or quality code, and covered scope; generated only by a later delivery adapter.",
            null_semantics="Required for a managed record; it is not an analytical value.",
            primary=True,
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
            derivation_parameters=(
                ("identity_source", "metric_definitions_data_quality.identity_specs"),
            ),
            record_type_derivation_source_fields=(
                ("metric_definition", METRIC_DEFINITION_IDENTITY_FIELDS),
                ("data_quality_status", DATA_QUALITY_STATUS_IDENTITY_FIELDS),
            ),
        ),
        _field(
            "record_type",
            2,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Exactly metric_definition or data_quality_status.",
            null_semantics="Always one of the two frozen record types.",
            record_types=record_types,
            record_type_source_tables=record_type_source_tables,
        ),
        _field(
            "metric_code",
            3,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Stable code from accepted project metric contracts; no new calculation.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "business_label",
            4,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Accepted business label such as Downloads or observable Revenue (USD).",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "technical_source_field",
            5,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Exact stored typed field name retained for traceability.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "definition",
            6,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Presentation metadata from accepted project contracts; it does not calculate a metric.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "unit",
            7,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Accepted unit from project contracts.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "source_table_name",
            8,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Accepted DuckDB typed source-table name or an explicit presentation-only contract source.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "policy_or_contract_version",
            9,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Accepted policy or contract identifier.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "null_meaning",
            10,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Explicit NULL meaning from the accepted source contract; observed zero remains distinct.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "known_limitation",
            11,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Known limitation from the accepted project contract.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "role_visibility",
            12,
            "text",
            FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
            derivation="Deterministic role list for presentation metadata.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "scope_name",
            13,
            "text",
            "monthly_market_totals",
            source_field="scope_name",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
            nullable=True,
        ),
        _field(
            "cadence",
            14,
            "text",
            "monthly_market_totals",
            source_field="cadence",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
            nullable=True,
        ),
        _field(
            "covered_month_or_range",
            15,
            "date",
            "monthly_market_totals",
            derivation="Stored period_start or an explicit inclusive covered-range boundary.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            formatter=FEISHU_DATE_FORMATTER,
            record_types=("data_quality_status",),
        ),
        _field(
            "quality_code",
            16,
            "text",
            "monthly_market_totals",
            derivation="Stable code from accepted stored coverage or quality evidence.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "status",
            17,
            "text",
            "monthly_market_totals",
            derivation="Observed quality status from stored evidence; no new quality calculation.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "affected_source_or_metric",
            18,
            "text",
            "monthly_market_totals",
            derivation="Accepted source table or metric name affected by the quality row.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "expected_count",
            19,
            "number",
            "monthly_market_totals",
            derivation="Expected count from accepted stored quality evidence when available.",
            null_semantics="NULL when no expected denominator is accepted; never converted to zero.",
            formatter="0",
            record_types=("data_quality_status",),
        ),
        _field(
            "observed_count",
            20,
            "number",
            "monthly_market_totals",
            derivation="Observed count from accepted stored quality evidence.",
            null_semantics="NULL when not observed; never converted to zero.",
            formatter="0",
            record_types=("data_quality_status",),
        ),
        _field(
            "coverage",
            21,
            "number",
            "monthly_market_totals",
            derivation="Stored coverage ratio or explicitly accepted coverage evidence.",
            null_semantics="NULL when no compatible denominator exists; never converted to zero.",
            formatter="0.00%",
            record_types=("data_quality_status",),
        ),
        _field(
            "limitation",
            22,
            "text",
            "monthly_market_totals",
            derivation="Stored or contract-defined limitation for the quality status.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "inspected_at",
            23,
            "date-time",
            "monthly_market_totals",
            derivation="Timestamp from accepted quality inspection evidence.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            formatter=FEISHU_DATE_TIME_DISPLAY_FORMATTER,
            record_types=("data_quality_status",),
        ),
    )


def _build_tables() -> tuple[FeishuBusinessTableSpec, ...]:
    return (
        FeishuBusinessTableSpec(
            key="theme_decision_overview",
            name="Theme Decision Overview",
            purpose="One explainable current-month decision projection for theme exploration and validation.",
            source_models=(
                "ThemeDecisionSummary",
                "ThemeLaunchWindowAssessment",
                "ThemeDecisionRisk",
            ),
            source_tables=(
                "theme_decision_summaries",
                "theme_launch_window_assessments",
                "theme_decision_risks",
            ),
            record_identity="ThemeDecisionSummary.identity = (scope_name, cadence, period_start, period_end, game_theme).",
            technical_key_strategy="The managed key is exactly ThemeDecisionSummary.identity; launch-window and risk child identities are not key components.",
            fields=_decision_fields(),
            owning_roles=("executive_publishing", "market_intelligence", "operations", "analyst"),
            synchronization_population="Accepted DECISION-001 output rows for one configured scope and complete target-month population.",
            stable_sort_order="scope_name ASC, period_start DESC, recommendation ASC by recommendation_display_order, game_theme ASC; NULL placement is not applicable for these non-NULL identity fields.",
            latest_month_behavior="Latest month is the maximum accepted period_start; older rows remain historical evidence.",
            traceability_fields=(
                "technical_key",
                "scope_name",
                "cadence",
                "period_start",
                "period_end",
                "game_theme",
                "decision_policy_version",
                "source_policy_references",
            ),
            known_limitations=(
                "T+1/T+2/T+3 are evidence windows, not forecasts.",
                "Category Fit is read from stored decision summary values and is not recomputed here.",
                "List-valued risks and policy references are deterministic text in Phase A.",
            ),
            stable_sort_fields=("scope_name", "period_start", "recommendation", "game_theme"),
            stable_sort_specs=(
                FeishuSortSpec("scope_name", null_placement="not_applicable"),
                FeishuSortSpec("period_start", direction="descending", null_placement="not_applicable"),
                FeishuSortSpec(
                    "recommendation",
                    order_reference="recommendation_display_order",
                    null_placement="not_applicable",
                ),
                FeishuSortSpec("game_theme", null_placement="not_applicable"),
            ),
            latest_month_fields=("is_latest_month", "period_start"),
            identity_specs=(FeishuRecordIdentitySpec(THEME_DECISION_OVERVIEW_IDENTITY_FIELDS),),
            stale_record_policy="fail_before_write",
        ),
        FeishuBusinessTableSpec(
            key="theme_monthly_history",
            name="Theme Monthly History",
            purpose="Longitudinal Downloads, observable Revenue, market-structure, growth-source, lifecycle, and seasonality evidence.",
            source_models=(
                "MonthlyMarketTotal",
                "ThemeMonthlyMetric",
                "ThemeMarketStructureMetric",
                "ThemeGrowthSourceMetric",
                "ThemeModelSummary",
                "ThemeTrendScore",
                "ThemeMonetizationObservabilityMetric",
            ),
            source_tables=(
                "monthly_market_totals",
                "theme_monthly_metrics",
                "theme_market_structure_metrics",
                "theme_growth_source_metrics",
                "theme_model_summaries",
                "theme_trend_scores",
                "theme_monetization_observability_metrics",
            ),
            record_identity="ThemeMonthlyMetric.identity = (scope_name, cadence, period_start, period_end, game_theme).",
            technical_key_strategy="Stable record key derived from scope, cadence, period_start, period_end, and game_theme.",
            fields=_history_fields(),
            owning_roles=("market_intelligence", "executive_publishing", "operations", "analyst"),
            synchronization_population="theme_metrics is the population anchor; every accepted theme_metrics row produces one history row, and every other source is a left join on the declared identity.",
            stable_sort_order="scope_name ASC, period_start DESC, game_theme ASC, cadence ASC.",
            latest_month_behavior="Latest month is flagged from the synchronized accepted range; all prior months remain visible.",
            traceability_fields=(
                "technical_key",
                "scope_name",
                "cadence",
                "period_start",
                "period_end",
                "game_theme",
                "model_policy_version",
                "monetization_policy_version",
            ),
            known_limitations=(
                "No new composite score is exposed.",
                "trend_score is shown only as the clearly labeled legacy 6M Momentum baseline.",
                "Publisher fields use the current accepted metadata boundary and are not historically versioned.",
            ),
            stable_sort_fields=("scope_name", "period_start", "game_theme", "cadence"),
            stable_sort_specs=(
                FeishuSortSpec("scope_name", null_placement="not_applicable"),
                FeishuSortSpec("period_start", direction="descending", null_placement="not_applicable"),
                FeishuSortSpec("game_theme", null_placement="not_applicable"),
                FeishuSortSpec("cadence", null_placement="not_applicable"),
            ),
            latest_month_fields=("period_start",),
            population_anchor="theme_metrics",
            population_anchor_source_table="theme_monthly_metrics",
            join_contracts=(
                FeishuSourceJoinSpec(
                    "theme_market_structure_metrics",
                    ("scope_name", "cadence", "period_start", "period_end", "game_theme"),
                ),
                FeishuSourceJoinSpec(
                    "theme_growth_source_metrics",
                    ("scope_name", "cadence", "period_start", "period_end", "game_theme"),
                ),
                FeishuSourceJoinSpec(
                    "theme_model_summaries",
                    ("scope_name", "cadence", "period_start", "period_end", "game_theme"),
                ),
                FeishuSourceJoinSpec(
                    "theme_trend_scores",
                    ("scope_name", "cadence", "period_start", "period_end", "game_theme"),
                ),
                FeishuSourceJoinSpec(
                    "theme_monetization_observability_metrics",
                    ("scope_name", "cadence", "period_start", "period_end", "game_theme"),
                ),
                FeishuSourceJoinSpec(
                    "monthly_market_totals",
                    ("scope_name", "cadence", "period_start", "period_end"),
                ),
            ),
            source_timestamp_provenance=(
                FeishuSourceTimestampSpec("theme_metrics", "theme_monthly_metrics", "calculated_at"),
                FeishuSourceTimestampSpec("monthly_market_totals", "monthly_market_totals", "calculated_at"),
                FeishuSourceTimestampSpec("market_structure", "theme_market_structure_metrics", "calculated_at"),
                FeishuSourceTimestampSpec("growth_source", "theme_growth_source_metrics", "calculated_at"),
                FeishuSourceTimestampSpec("model_summary", "theme_model_summaries", "calculated_at"),
                FeishuSourceTimestampSpec("trend_score", "theme_trend_scores", "calculated_at"),
                FeishuSourceTimestampSpec("monetization_observability", "theme_monetization_observability_metrics", "calculated_at"),
            ),
            identity_specs=(FeishuRecordIdentitySpec(THEME_MONTHLY_HISTORY_IDENTITY_FIELDS),),
            stale_record_policy="fail_before_write",
        ),
        FeishuBusinessTableSpec(
            key="theme_subgenre_fit",
            name="Theme x Sub-genre Fit",
            purpose="Separate accepted category-fit evidence from explicitly unvalidated source-to-target migration hypotheses.",
            source_models=("ThemeCategoryFitAssessment", "ThemeMigrationHypothesis"),
            source_tables=("theme_category_fit_assessments", "theme_migration_hypotheses"),
            record_identity="category_fit = (record_type, *ThemeCategoryFitAssessment.identity); migration_hypothesis = (record_type, *ThemeMigrationHypothesis.identity).",
            technical_key_strategy="The managed key is the record_type-prefixed exact identity for the applicable typed model; the two identities are never merged.",
            fields=_subgenre_fields(),
            owning_roles=("product_rd", "market_intelligence", "analyst"),
            synchronization_population="Both accepted DECISION-001 child row populations, with record_type required on every record.",
            stable_sort_order="scope_name ASC, period_start DESC, game_theme ASC, record_type ASC by subgenre_record_type_display_order, fit_state ASC by category_fit_state_display_order; NULL values sort last.",
            latest_month_behavior="Latest target month is the maximum accepted period_start; older observations remain evidence.",
            traceability_fields=(
                "technical_key",
                "record_type",
                "scope_name",
                "cadence",
                "period_start",
                "period_end",
                "game_theme",
                "decision_policy_version",
            ),
            known_limitations=(
                "Migration is not proven fit and always requires product validation.",
                "The two identity shapes are never flattened into one target row.",
                "List-valued evidence is deterministic text until a verified multi-select contract exists.",
            ),
            record_types=("category_fit", "migration_hypothesis"),
            stable_sort_fields=("scope_name", "period_start", "game_theme", "record_type", "fit_state"),
            stable_sort_specs=(
                FeishuSortSpec("scope_name", null_placement="not_applicable"),
                FeishuSortSpec("period_start", direction="descending", null_placement="not_applicable"),
                FeishuSortSpec("game_theme", null_placement="not_applicable"),
                FeishuSortSpec(
                    "record_type",
                    order_reference=SUBGENRE_RECORD_TYPE_ORDER_REFERENCE,
                    null_placement="not_applicable",
                ),
                FeishuSortSpec(
                    "fit_state",
                    order_reference="category_fit_state_display_order",
                    null_placement="last",
                ),
            ),
            latest_month_fields=("period_start",),
            identity_specs=(
                FeishuRecordIdentitySpec(
                    CATEGORY_FIT_RECORD_IDENTITY_FIELDS, "category_fit"
                ),
                FeishuRecordIdentitySpec(
                    MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS, "migration_hypothesis"
                ),
            ),
            stale_record_policy="fail_before_write",
        ),
        FeishuBusinessTableSpec(
            key="representative_game_evidence",
            name="Representative Game Evidence",
            purpose="Traceable representative product evidence selected by accepted typed aggregation rules.",
            source_models=("ThemeRepresentativeGame",),
            source_tables=("theme_representative_games",),
            record_identity="(scope_name, cadence, period_start, period_end, game_theme, evidence_type, evidence_rank), exactly matching the storage primary key.",
            technical_key_strategy="The managed key uses only the seven storage identity fields; app identifiers remain traceability/display fields only.",
            fields=_representative_fields(),
            owning_roles=("market_intelligence", "product_rd", "executive_publishing", "analyst"),
            synchronization_population="Accepted stored representative-game rows only; no raw Sensor Tower or metadata API join.",
            stable_sort_order="scope_name ASC, period_start DESC, game_theme ASC, evidence_type ASC, evidence_rank ASC.",
            latest_month_behavior="Latest month is presentation-filterable; historical representative evidence is retained.",
            traceability_fields=(
                "technical_key",
                "scope_name",
                "period_start",
                "game_theme",
                "evidence_type",
                "evidence_rank",
                "unified_app_id",
            ),
            known_limitations=(
                "Store URL is unavailable from the accepted typed row and remains NULL in Phase A.",
                "Only typed row metadata is displayed; no raw metadata enrichment is added.",
                "Complete app-ID lists are not printed in logs or notification cards.",
            ),
            stable_sort_fields=("scope_name", "period_start", "game_theme", "evidence_type", "evidence_rank"),
            stable_sort_specs=(
                FeishuSortSpec("scope_name", null_placement="not_applicable"),
                FeishuSortSpec("period_start", direction="descending", null_placement="not_applicable"),
                FeishuSortSpec("game_theme", null_placement="not_applicable"),
                FeishuSortSpec("evidence_type", null_placement="not_applicable"),
                FeishuSortSpec("evidence_rank", null_placement="not_applicable"),
            ),
            latest_month_fields=("period_start",),
            identity_specs=(FeishuRecordIdentitySpec(REPRESENTATIVE_GAME_MANAGED_KEY_FIELDS),),
            stale_record_policy="fail_before_write",
        ),
        FeishuBusinessTableSpec(
            key="metric_definitions_data_quality",
            name="Metric Definitions and Data Quality",
            purpose="Make metric meaning, source traceability, NULL semantics, and accepted stored coverage quality visible.",
            source_models=(
                "FeishuMetricDefinitionSpec",
                "MonthlyMarketTotal",
            ),
            source_tables=(
                FEISHU_PRESENTATION_METADATA_SOURCE_TABLE,
                "monthly_market_totals",
            ),
            record_identity="metric_definition = (record_type, metric_code, policy_or_contract_version); data_quality_status = (record_type, scope_name, cadence, period/range identity, quality_code).",
            technical_key_strategy="The managed key is record-type-prefixed and contains the complete frozen identity for its record type.",
            fields=_metric_quality_fields(),
            owning_roles=(
                "analyst",
                "market_intelligence",
                "executive_publishing",
                "operations",
                "product_rd",
            ),
            synchronization_population="Metric-definition presentation metadata plus accepted stored quality and coverage evidence; no new DuckDB table.",
            stable_sort_order="record_type ASC, metric_code or quality_code ASC, scope ASC, covered_month_or_range ASC.",
            latest_month_behavior="Quality rows identify their covered month/range; definitions are not month-specific unless their source contract says so.",
            traceability_fields=(
                "technical_key",
                "record_type",
                "metric_code",
                "technical_source_field",
                "source_table_name",
                "scope_name",
                "cadence",
                "covered_month_or_range",
                "inspected_at",
            ),
            known_limitations=(
                "Metric definitions are presentation metadata, not a calculation table.",
                "Only accepted stored quality and coverage evidence may populate data-quality rows.",
                "No new DuckDB table is introduced in Phase A.",
            ),
            record_types=("metric_definition", "data_quality_status"),
            stable_sort_fields=("record_type", "metric_code", "quality_code", "scope_name", "covered_month_or_range"),
            stable_sort_specs=(
                FeishuSortSpec(
                    "record_type",
                    order_reference=QUALITY_RECORD_TYPE_ORDER_REFERENCE,
                    null_placement="not_applicable",
                ),
                FeishuSortSpec("metric_code", null_placement="last"),
                FeishuSortSpec("quality_code", null_placement="last"),
                FeishuSortSpec("scope_name", null_placement="last"),
                FeishuSortSpec("covered_month_or_range", null_placement="last"),
            ),
            latest_month_fields=("covered_month_or_range",),
            identity_specs=(
                FeishuRecordIdentitySpec(METRIC_DEFINITION_IDENTITY_FIELDS, "metric_definition"),
                FeishuRecordIdentitySpec(
                    DATA_QUALITY_STATUS_IDENTITY_FIELDS, "data_quality_status"
                ),
            ),
            stale_record_policy="fail_before_write",
        ),
    )


def _build_dashboards() -> tuple[FeishuDashboardSpec, ...]:
    return (
        FeishuDashboardSpec(
            key="theme_opportunity_overview",
            name="Theme Opportunity Overview",
            primary_audience="Executive and publishing leadership",
            source_business_tables=("theme_decision_overview", "theme_monthly_history"),
            required_headline_metrics=(
                "theme count",
                "recommendation distribution",
                "confidence distribution",
                "high-severity risk count",
            ),
            required_filters=("target month", "scope", "recommendation", "confidence"),
            required_charts_or_grouped_summaries=(
                "recommendation distribution",
                "confidence distribution",
                "risk-severity distribution",
            ),
            drill_down_target=(
                "theme_decision_overview",
                "theme_monthly_history",
                "representative_game_evidence",
            ),
            prohibited_interpretation=(
                "Not Product Greenlight.",
                "Not a forecast or a new investment score.",
            ),
        ),
        FeishuDashboardSpec(
            key="market_trend_analysis",
            name="Market Trend Analysis",
            primary_audience="Market intelligence and analysts",
            source_business_tables=("theme_monthly_history", "metric_definitions_data_quality"),
            required_headline_metrics=(
                "Downloads",
                "observable Revenue (USD)",
                "coverage",
                "concentration",
                "lifecycle and seasonality evidence",
            ),
            required_filters=("scope", "month range", "theme", "evidence coverage"),
            required_charts_or_grouped_summaries=(
                "monthly Downloads and observable Revenue",
                "growth-source decomposition",
                "product/publisher concentration",
                "lifecycle and seasonality",
            ),
            drill_down_target=(
                "theme_monthly_history",
                "representative_game_evidence",
                "metric_definitions_data_quality",
            ),
            prohibited_interpretation=(
                "Do not relabel the legacy 6M Momentum baseline as a V2 investment score.",
                "Do not treat evidence as a forecast.",
            ),
        ),
        FeishuDashboardSpec(
            key="theme_category_opportunity",
            name="Theme x Category Opportunity",
            primary_audience="Product and R&D",
            source_business_tables=("theme_subgenre_fit", "representative_game_evidence"),
            required_headline_metrics=(
                "validated fit count",
                "migration hypothesis count",
                "Downloads coverage",
                "observable Revenue (USD) coverage",
            ),
            required_filters=(
                "target month",
                "theme",
                "Game Sub-genre",
                "record type",
                "fit state",
            ),
            required_charts_or_grouped_summaries=(
                "category-fit states",
                "source-to-target migration hypotheses",
                "evidence limitation distribution",
            ),
            drill_down_target=("theme_subgenre_fit", "representative_game_evidence"),
            prohibited_interpretation=(
                "Migration hypotheses are not proven fit.",
                "Category evidence does not approve a product for publishing.",
            ),
        ),
        FeishuDashboardSpec(
            key="project_launch_window",
            name="Project and Launch Window",
            primary_audience="Operations, product, and publishing",
            source_business_tables=("theme_decision_overview", "theme_monthly_history"),
            required_headline_metrics=(
                "T+1 evidence state",
                "T+2 evidence state",
                "T+3 evidence state",
                "confidence",
                "primary reason",
            ),
            required_filters=("target month", "scope", "theme", "recommendation", "confidence"),
            required_charts_or_grouped_summaries=(
                "T+1/T+2/T+3 evidence states",
                "reason distribution",
                "risk severity distribution by theme/month",
            ),
            drill_down_target=(
                "theme_decision_overview",
                "theme_monthly_history",
                "metric_definitions_data_quality",
            ),
            prohibited_interpretation=(
                "T+1/T+2/T+3 are non-forecast evidence windows.",
                "The dashboard is not a Product Greenlight gate.",
            ),
        ),
    )


def _build_role_views() -> tuple[FeishuRoleViewSpec, ...]:
    return (
        FeishuRoleViewSpec(
            key="executive_publishing",
            source_table="theme_decision_overview",
            visible_fields=(
                "period_start",
                "game_theme",
                "recommendation",
                "primary_reason_code",
                "next_validation_action_code",
                "confidence",
                "market_size_band",
                "growth_quality_state",
                "competitive_structure_risk_band",
                "category_fit_summary",
                "highest_risk_severity",
                "high_severity_risk_count",
                "t_plus_1_evidence_state",
                "t_plus_2_evidence_state",
                "t_plus_3_evidence_state",
            ),
            required_filters=("is_latest_month", "scope_name", "recommendation"),
            required_sort=("recommendation", "confidence", "game_theme"),
            groupings=("recommendation", "confidence", "highest_risk_severity"),
            expected_drill_down_path=(
                "theme_decision_overview",
                "theme_monthly_history",
                "representative_game_evidence",
            ),
            hidden_technical_fields=(
                "technical_key",
                "source_policy_references",
                "decision_policy_version",
                "scope_name",
                "cadence",
                "period_end",
            ),
            interpretation_limitations=(
                "Theme exploration only; no Product Greenlight claim.",
                "Launch-window states are non-forecast evidence.",
            ),
            sort_specs=(
                FeishuSortSpec(
                    "recommendation",
                    order_reference="recommendation_display_order",
                    null_placement="not_applicable",
                ),
                FeishuSortSpec(
                    "confidence",
                    order_reference="confidence_display_order",
                    direction="descending",
                    null_placement="not_applicable",
                ),
                FeishuSortSpec("game_theme", null_placement="not_applicable"),
            ),
        ),
        FeishuRoleViewSpec(
            key="market_intelligence",
            source_table="theme_monthly_history",
            visible_fields=(
                "period_start",
                "game_theme",
                "product_count",
                "product_share",
                "downloads_sum",
                "downloads_share",
                "observable_revenue_usd_sum",
                "observable_revenue_share",
                "has_previous_month",
                "market_new_entry_count",
                "market_new_entry_share",
                "theme_entry_count",
                "theme_exit_count",
                "continuing_theme_product_count",
                "top_100_turnover_rate",
                "top_500_turnover_rate",
                "downloads_current_coverage_count",
                "downloads_current_sum",
                "downloads_mom_growth_rate",
                "downloads_market_new_entry_share_of_current",
                "downloads_continuing_contribution",
                "downloads_theme_entry_contribution",
                "downloads_theme_exit_contribution",
                "observable_revenue_current_coverage_count",
                "observable_revenue_current_sum",
                "observable_revenue_mom_growth_rate",
                "observable_revenue_market_new_entry_share_of_current",
                "observable_revenue_continuing_contribution",
                "observable_revenue_theme_entry_contribution",
                "observable_revenue_theme_exit_contribution",
                "lifecycle_stage",
                "direction_6m",
                "direction_12m",
                "direction_36m",
                "stability_band_6m",
                "stability_band_12m",
                "stability_band_36m",
                "seasonality_history_month_count",
                "seasonality_complete_year_count",
                "downloads_peak_calendar_month",
                "downloads_trough_calendar_month",
                "downloads_seasonality_amplitude",
                "observable_revenue_peak_calendar_month",
                "observable_revenue_trough_calendar_month",
                "observable_revenue_seasonality_amplitude",
                "legacy_6m_momentum_score",
            ),
            required_filters=("scope_name", "period_start", "game_theme"),
            required_sort=("period_start", "game_theme"),
            groupings=("period_start", "game_theme", "lifecycle_stage"),
            expected_drill_down_path=(
                "theme_monthly_history",
                "representative_game_evidence",
                "metric_definitions_data_quality",
            ),
            hidden_technical_fields=(
                "technical_key",
                "cadence",
                "period_end",
                "model_policy_version",
                "monetization_policy_version",
            ),
            interpretation_limitations=(
                "Legacy 6M Momentum is a baseline, not a V2 investment score.",
                "NULL is unavailable and is not zero.",
            ),
            sort_specs=(
                FeishuSortSpec("period_start", direction="descending", null_placement="not_applicable"),
                FeishuSortSpec("game_theme", null_placement="not_applicable"),
            ),
        ),
        FeishuRoleViewSpec(
            key="product_rd",
            source_table="theme_subgenre_fit",
            visible_fields=(
                "period_start",
                "game_theme",
                "record_type",
                "game_subgenre",
                "fit_state",
                "observation_month_count",
                "target_month_product_count",
                "validated_source_game_subgenre",
                "target_observed_game_subgenre",
                "hypothesis_status",
                "supporting_evidence_codes",
                "risk_limitation_codes",
                "requires_product_validation",
            ),
            required_filters=("period_start", "game_theme", "record_type", "game_subgenre"),
            required_sort=(
                "record_type",
                "fit_state",
                "game_theme",
                "game_subgenre",
                "validated_source_game_subgenre",
                "target_observed_game_subgenre",
            ),
            groupings=("record_type", "fit_state", "hypothesis_status"),
            expected_drill_down_path=(
                "theme_subgenre_fit",
                "representative_game_evidence",
                "theme_monthly_history",
            ),
            hidden_technical_fields=(
                "technical_key",
                "scope_name",
                "cadence",
                "period_end",
                "decision_policy_version",
            ),
            interpretation_limitations=(
                "Migration is a hypothesis and requires product validation.",
                "No row is a Product Greenlight decision.",
            ),
            sort_specs=(
                FeishuSortSpec(
                    "record_type",
                    order_reference=SUBGENRE_RECORD_TYPE_ORDER_REFERENCE,
                    null_placement="not_applicable",
                ),
                FeishuSortSpec(
                    "fit_state",
                    order_reference="category_fit_state_display_order",
                    null_placement="last",
                ),
                FeishuSortSpec("game_theme", null_placement="not_applicable"),
                FeishuSortSpec("game_subgenre", null_placement="last"),
                FeishuSortSpec("validated_source_game_subgenre", null_placement="last"),
                FeishuSortSpec("target_observed_game_subgenre", null_placement="last"),
            ),
        ),
        FeishuRoleViewSpec(
            key="operations",
            source_table="theme_decision_overview",
            visible_fields=(
                "period_start",
                "game_theme",
                "recommendation",
                "next_validation_action_code",
                "confidence",
                "t_plus_1_evidence_state",
                "t_plus_1_confidence",
                "t_plus_2_evidence_state",
                "t_plus_2_confidence",
                "t_plus_3_evidence_state",
                "t_plus_3_confidence",
                "risk_codes",
                "highest_risk_severity",
                "high_severity_risk_count",
            ),
            required_filters=("is_latest_month", "scope_name", "confidence", "highest_risk_severity"),
            required_sort=("period_start", "highest_risk_severity", "game_theme"),
            groupings=("t_plus_1_evidence_state", "t_plus_2_evidence_state", "t_plus_3_evidence_state", "highest_risk_severity"),
            expected_drill_down_path=(
                "theme_decision_overview",
                "theme_monthly_history",
                "metric_definitions_data_quality",
            ),
            hidden_technical_fields=(
                "technical_key",
                "source_policy_references",
                "decision_policy_version",
                "cadence",
                "period_end",
            ),
            interpretation_limitations=(
                "Evidence windows are not forecasts.",
                "The view does not decide launch timing or Product Greenlight.",
            ),
            sort_specs=(
                FeishuSortSpec("period_start", direction="descending", null_placement="not_applicable"),
                FeishuSortSpec(
                    "highest_risk_severity",
                    order_reference="risk_severity_display_order",
                    null_placement="last",
                ),
                FeishuSortSpec("game_theme", null_placement="not_applicable"),
            ),
        ),
        FeishuRoleViewSpec(
            key="analyst",
            source_table="metric_definitions_data_quality",
            visible_fields=(
                "record_type",
                "metric_code",
                "business_label",
                "technical_source_field",
                "definition",
                "unit",
                "source_table_name",
                "policy_or_contract_version",
                "null_meaning",
                "known_limitation",
                "role_visibility",
                "scope_name",
                "cadence",
                "covered_month_or_range",
                "quality_code",
                "status",
                "expected_count",
                "observed_count",
                "coverage",
                "inspected_at",
            ),
            required_filters=("record_type", "scope_name", "covered_month_or_range", "status"),
            required_sort=("record_type", "metric_code", "quality_code", "covered_month_or_range"),
            groupings=("record_type", "source_table_name", "status"),
            expected_drill_down_path=(
                "metric_definitions_data_quality",
                "theme_monthly_history",
                "theme_decision_overview",
            ),
            hidden_technical_fields=("technical_key",),
            interpretation_limitations=(
                "This is traceability and quality evidence, not a recalculation surface.",
                "Technical source fields remain visible for audit.",
            ),
            sort_specs=(
                FeishuSortSpec(
                    "record_type",
                    order_reference=QUALITY_RECORD_TYPE_ORDER_REFERENCE,
                    null_placement="not_applicable",
                ),
                FeishuSortSpec("metric_code", null_placement="last"),
                FeishuSortSpec("quality_code", null_placement="last"),
                FeishuSortSpec("covered_month_or_range", null_placement="last"),
            ),
        ),
    )


def _build_notification_card() -> FeishuNotificationCardSpec:
    return FeishuNotificationCardSpec(
        key=CANONICAL_NOTIFICATION_CARD_KEY,
        source_table="theme_decision_overview",
        required_fields=(
            "target_month",
            "scope_statement",
            "total_theme_count",
            "recommendation_distribution",
            "confidence_distribution",
            "prioritize_validation_count",
            "deprioritized_count",
            "high_severity_risk_theme_count",
            "attention_items",
            "presentation_url",
            "generated_at",
        ),
        attention_list_sort=(
            "recommendation",
            "confidence",
            "highest_risk_severity",
            "game_theme",
        ),
        presentation_url_configuration_key="APP_FEISHU_V2_PRESENTATION_URL",
        limitations=(
            "Attention items use only existing DECISION-001 fields and no new score.",
            "The URL is an explicit presentation configuration value and is never built from or logged with a secret token.",
            "The interactive card is a reference pattern only and is not implemented in Phase A.",
        ),
        attention_list_inclusion_rule=(
            "Latest accepted period_start AND (recommendation is prioritize_validation, "
            "selective_validation, or small_experiment OR high_severity_risk_count > 0)."
        ),
        attention_list_max_items=5,
        attention_list_sort_specs=(
            FeishuSortSpec(
                "recommendation",
                order_reference="recommendation_display_order",
                null_placement="not_applicable",
            ),
            FeishuSortSpec(
                "confidence",
                order_reference="confidence_display_order",
                direction="descending",
                null_placement="not_applicable",
            ),
            FeishuSortSpec(
                "highest_risk_severity",
                order_reference="risk_severity_display_order",
                null_placement="last",
            ),
            FeishuSortSpec("game_theme", null_placement="not_applicable"),
        ),
        field_specs=(
            FeishuNotificationCardFieldSpec(
                "target_month",
                "theme_decision_overview",
                ("period_start",),
                "latest accepted period_start",
                "NULL when no accepted overview row exists",
            ),
            FeishuNotificationCardFieldSpec(
                "scope_statement",
                "theme_decision_overview",
                ("market_scope_statement",),
                "fixed configured scope statement from the latest accepted row",
                "NULL when no accepted overview row exists",
            ),
            FeishuNotificationCardFieldSpec(
                "total_theme_count",
                "theme_decision_overview",
                ("game_theme",),
                "count distinct game_theme in the latest accepted period",
                "NULL when the latest accepted period cannot be read",
            ),
            FeishuNotificationCardFieldSpec(
                "recommendation_distribution",
                "theme_decision_overview",
                ("recommendation",),
                "count latest-period rows by recommendation label",
                "NULL when the latest accepted period cannot be read",
            ),
            FeishuNotificationCardFieldSpec(
                "confidence_distribution",
                "theme_decision_overview",
                ("confidence",),
                "count latest-period rows by confidence label",
                "NULL when the latest accepted period cannot be read",
            ),
            FeishuNotificationCardFieldSpec(
                "prioritize_validation_count",
                "theme_decision_overview",
                ("recommendation",),
                "count latest-period rows where recommendation equals prioritize_validation",
                "NULL when the latest accepted period cannot be read",
            ),
            FeishuNotificationCardFieldSpec(
                "deprioritized_count",
                "theme_decision_overview",
                ("recommendation",),
                "count latest-period rows where recommendation equals deprioritize",
                "NULL when the latest accepted period cannot be read",
            ),
            FeishuNotificationCardFieldSpec(
                "high_severity_risk_theme_count",
                "theme_decision_overview",
                ("game_theme", "high_severity_risk_count"),
                "count distinct latest-period themes where high_severity_risk_count > 0",
                "NULL when compatible risk evidence cannot be read",
            ),
            FeishuNotificationCardFieldSpec(
                "attention_items",
                "theme_decision_overview",
                (
                    "recommendation",
                    "confidence",
                    "highest_risk_severity",
                    "game_theme",
                ),
                "filter latest accepted period by the inclusion rule, sort by the frozen attention order, and keep at most five rows",
                "NULL when the latest accepted period cannot be read",
            ),
            FeishuNotificationCardFieldSpec(
                "presentation_url",
                FEISHU_PRESENTATION_CONFIGURATION_SOURCE_TABLE,
                ("APP_FEISHU_V2_PRESENTATION_URL",),
                "read the explicit non-secret presentation URL configuration key",
                "NULL when configuration is absent",
            ),
            FeishuNotificationCardFieldSpec(
                "generated_at",
                "theme_decision_overview",
                ("calculated_at",),
                "latest accepted overview calculated_at timestamp",
                "NULL when no accepted overview row exists",
            ),
        ),
    )


def _build_configuration_keys() -> tuple[FeishuConfigurationKeySpec, ...]:
    return (
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_DECISION_TABLE_ID",
            "Decision Overview Bitable table identifier.",
            "sensitive_identifier",
        ),
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_MONTHLY_HISTORY_TABLE_ID",
            "Monthly History Bitable table identifier.",
            "sensitive_identifier",
        ),
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_SUBGENRE_FIT_TABLE_ID",
            "Theme x Sub-genre Fit Bitable table identifier.",
            "sensitive_identifier",
        ),
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_REPRESENTATIVE_GAME_TABLE_ID",
            "Representative Game Evidence Bitable table identifier.",
            "sensitive_identifier",
        ),
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_METRIC_DATA_QUALITY_TABLE_ID",
            "Metric Definitions and Data Quality Bitable table identifier.",
            "sensitive_identifier",
        ),
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_ROLE_VIEW_IDS",
            "Optional structured role-view identifiers; no value is required until view APIs are verified.",
            "sensitive_identifier",
            optional=True,
        ),
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_PRESENTATION_URL",
            "Configured business-surface URL used by navigation cards.",
            "non_secret_configuration",
            optional=True,
        ),
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_CHAT_IDS",
            "Comma-separated or structured recipient chat identifiers.",
            "sensitive_identifier",
            optional=True,
        ),
        FeishuConfigurationKeySpec(
            "APP_FEISHU_V2_WRITE_BATCH_SIZE",
            "Operational record-write batch size for future delivery work.",
            "non_secret_configuration",
            default_value=FEISHU_OPERATIONAL_WRITE_BATCH_SIZE,
        ),
    )


def _build_api_support_matrix() -> Mapping[str, tuple[str, ...]]:
    return MappingProxyType({key: tuple(values) for key, values in API_SUPPORT_MATRIX.items()})


def _require_non_empty(value: str, *, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be non-empty")


def _require_unique(values: tuple[str, ...], *, label: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{label} must be unique")


_ABSOLUTE_DOWNLOAD_FIELDS: frozenset[str] = frozenset(
    {
        "downloads_sum",
        "downloads_current_sum",
        "downloads_continuing_contribution",
        "downloads_theme_entry_contribution",
        "downloads_theme_exit_contribution",
        "target_month_downloads_sum",
        "downloads",
        "previous_downloads",
        "downloads_change",
    }
)
_ABSOLUTE_REVENUE_FIELDS: frozenset[str] = frozenset(
    {
        "observable_revenue_usd_sum",
        "observable_revenue_current_sum",
        "observable_revenue_continuing_contribution",
        "observable_revenue_theme_entry_contribution",
        "observable_revenue_theme_exit_contribution",
        "target_month_observable_revenue_usd_sum",
        "observable_revenue_usd",
        "previous_observable_revenue_usd",
        "observable_revenue_usd_change",
    }
)
_COUNT_FIELDS: frozenset[str] = frozenset(
    {
        "evidence_rank",
        "rank_position",
        "previous_rank_position",
        "downloads_peak_calendar_month",
        "downloads_trough_calendar_month",
        "observable_revenue_peak_calendar_month",
        "observable_revenue_trough_calendar_month",
    }
)
_RATIO_FIELDS: frozenset[str] = frozenset({"coverage"})
_FOUR_DECIMAL_FIELDS: frozenset[str] = frozenset(
    {
        "median_normalized_slope_6m",
        "median_normalized_slope_12m",
        "median_normalized_slope_36m",
        "downloads_product_hhi",
        "observable_revenue_product_hhi",
        "publisher_product_hhi",
    }
)


def _expected_number_formatter(field_name: str) -> str:
    if field_name in _ABSOLUTE_DOWNLOAD_FIELDS:
        return FEISHU_DOWNLOADS_FORMATTER
    if field_name in _ABSOLUTE_REVENUE_FIELDS:
        return FEISHU_OBSERVABLE_REVENUE_FORMATTER
    if field_name in _FOUR_DECIMAL_FIELDS:
        return "0.0000"
    if field_name.endswith("_count") or field_name in _COUNT_FIELDS:
        return FEISHU_COUNT_FORMATTER
    if field_name in _RATIO_FIELDS or any(
        token in field_name for token in ("share", "rate", "ratio", "amplitude")
    ):
        return FEISHU_RATIO_FORMATTER
    return FEISHU_ORDINARY_NUMBER_FORMATTER


_TECHNICAL_KEY_PARAMETER_BY_TABLE: Mapping[str, tuple[tuple[str, FeishuParameterValue], ...]] = MappingProxyType(
    {
        "theme_decision_overview": (("identity_source", "theme_decision_overview"),),
        "theme_monthly_history": (("identity_source", "theme_monthly_history"),),
        "theme_subgenre_fit": (("identity_source", "theme_subgenre_fit.identity_specs"),),
        "representative_game_evidence": (("identity_source", "representative_game_evidence"),),
        "metric_definitions_data_quality": (
            ("identity_source", "metric_definitions_data_quality.identity_specs"),
        ),
    }
)


def _expected_source_fields(
    field: FeishuBusinessFieldSpec,
    table: FeishuBusinessTableSpec,
    record_type: str | None,
) -> tuple[str, ...]:
    if field.source_field is not None:
        return (field.source_field,)
    if field.name == "technical_key":
        matching_identities = tuple(
            identity
            for identity in table.identity_specs
            if identity.record_type == record_type
        )
        if len(matching_identities) != 1:
            raise ValueError(
                f"field {field.name} has no exact identity source for {record_type}"
            )
        return matching_identities[0].identity_fields
    return _DERIVATION_SOURCE_FIELDS_BY_FIELD.get(field.name, ())


def _expected_source_parameters(
    field: FeishuBusinessFieldSpec,
    table: FeishuBusinessTableSpec,
) -> tuple[tuple[str, FeishuParameterValue], ...]:
    if field.source_field is not None:
        return ()
    if field.name == "technical_key":
        return _TECHNICAL_KEY_PARAMETER_BY_TABLE[table.key]
    return _DERIVATION_PARAMETERS_BY_FIELD.get(field.name, ())


def _validate_parameter_tuple(
    parameters: tuple[tuple[str, FeishuParameterValue], ...],
    *,
    field_name: str,
) -> None:
    if not isinstance(parameters, tuple):
        raise ValueError(f"field {field_name} derivation parameters must be a tuple")
    parameter_names: list[str] = []
    for parameter in parameters:
        if not isinstance(parameter, tuple) or len(parameter) != 2:
            raise ValueError(f"field {field_name} derivation parameters must be key/value tuples")
        parameter_name, parameter_value = parameter
        if not isinstance(parameter_name, str) or not parameter_name.strip():
            raise ValueError(f"field {field_name} derivation parameter name is invalid")
        if not isinstance(parameter_value, (str, int, bool)):
            raise ValueError(f"field {field_name} derivation parameter value is invalid")
        parameter_names.append(parameter_name)
    _require_unique(tuple(parameter_names), label=f"derivation parameters for {field_name}")


def _validate_source_spec(
    spec: FeishuBusinessFieldSourceSpec,
    field: FeishuBusinessFieldSpec,
    table: FeishuBusinessTableSpec,
) -> None:
    if spec.source_table not in table.source_tables:
        raise ValueError(
            f"field {field.name} source table is not declared by table {table.key}: "
            f"{spec.source_table}"
        )
    if spec.source_table not in ALLOWED_FEISHU_SOURCE_TABLES:
        raise ValueError(f"field {field.name} source table is not allowed: {spec.source_table}")
    has_source_field = spec.source_field is not None
    has_derivation = spec.derivation_code is not None
    if has_source_field == has_derivation:
        raise ValueError(f"field {field.name} source spec must have exactly one definition")
    expected_record_types = field.record_types or (None,)
    if spec.record_type not in expected_record_types:
        raise ValueError(f"field {field.name} source spec has an unexpected record type")
    expected_source_table = (
        dict(FEISHU_RECORD_TYPE_SOURCE_TABLES.get(table.key, ())).get(spec.record_type)
        if spec.record_type is not None
        else field.source_table
    )
    if field.name == "technical_key" and spec.record_type is not None:
        expected_source_table = dict(FEISHU_RECORD_TYPE_SOURCE_TABLES[table.key])[spec.record_type]
    if expected_source_table is not None and spec.source_table != expected_source_table:
        raise ValueError(
            f"field {field.name} source table is wrong for record type {spec.record_type}"
        )
    expected_derivation_tables = _DERIVATION_SOURCE_TABLES_BY_FIELD.get(field.name, ())
    if (
        has_derivation
        and field.name != "technical_key"
        and field.name != "record_type"
        and expected_derivation_tables
        and spec.source_table not in expected_derivation_tables
    ):
        raise ValueError(f"field {field.name} derivation source table is wrong")
    _validate_parameter_tuple(spec.parameters, field_name=field.name)
    if spec.source_field is not None:
        if spec.source_table not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY:
            raise ValueError(
                f"field {field.name} cannot use a typed source field from "
                f"{spec.source_table}"
            )
        if spec.source_field not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY[spec.source_table]:
            raise ValueError(
                f"field {field.name} uses an unsupported source field "
                f"{spec.source_table}.{spec.source_field}"
            )
    expected_source_fields = _expected_source_fields(field, table, spec.record_type)
    if not isinstance(spec.source_fields, tuple):
        raise ValueError(f"field {field.name} derivation source fields must be a tuple")
    if len(spec.source_fields) != len(set(spec.source_fields)):
        raise ValueError(f"field {field.name} derivation source fields must be unique")
    if spec.source_fields != expected_source_fields:
        raise ValueError(f"field {field.name} derivation source fields are not frozen")
    expected_parameters = _expected_source_parameters(field, table)
    if spec.parameters != expected_parameters:
        raise ValueError(f"field {field.name} derivation parameters are not frozen")
    if spec.source_field is not None:
        _require_non_empty(spec.source_field, label=f"source field for {field.name}")
        if spec.source_table not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY:
            raise ValueError(
                f"field {field.name} cannot use a typed source field from "
                f"{spec.source_table}"
            )
        if spec.source_field not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY[spec.source_table]:
            raise ValueError(
                f"field {field.name} uses an unsupported source field "
                f"{spec.source_table}.{spec.source_field}"
            )
        lowered = spec.source_field.lower()
        if any(token in lowered for token in _BANNED_RAW_SOURCE_TOKENS):
            raise ValueError(f"raw Sensor Tower/API field is not an accepted source: {field.name}")
    if spec.derivation_code is not None:
        if spec.derivation_code not in FEISHU_ALLOWED_PRESENTATION_DERIVATION_CODES:
            raise ValueError(f"field {field.name} uses an unsupported derivation code")
        _require_non_empty(
            spec.derivation_description or "",
            label=f"derivation description for {field.name}",
        )
        if (
            spec.source_fields
            and field.name != "technical_key"
            and spec.source_table in FEISHU_SOURCE_FIELD_REGISTRY
        ):
            typed_fields = FEISHU_SOURCE_FIELD_REGISTRY[spec.source_table]
            if any(source_field not in typed_fields for source_field in spec.source_fields):
                raise ValueError(f"field {field.name} uses an unsupported derivation source field")


def _validate_field(field: FeishuBusinessFieldSpec, table: FeishuBusinessTableSpec) -> None:
    _require_non_empty(field.name, label="field name")
    if type(field.display_order) is not int or field.display_order < 1:
        raise ValueError("field display_order must be a positive integer")
    if field.logical_type not in {"text", "number", "date", "date-time", "checkbox"}:
        raise ValueError("field logical type is not supported")
    if type(field.nullable) is not bool:
        raise ValueError(f"field {field.name} nullable flag must be boolean")
    if field.sort_domain not in {
        "native",
        "record_type",
        "recommendation",
        "confidence",
        "risk_severity",
        "launch_horizon",
        "category_fit_state",
        "list_text",
    }:
        raise ValueError(f"field {field.name} sort domain is not supported")
    if field.is_primary_technical_key and field.nullable:
        raise ValueError(f"field {field.name} technical key cannot be nullable")
    if field.source_table not in table.source_tables:
        raise ValueError(
            f"field {field.name} source table is not declared by table {table.key}: "
            f"{field.source_table}"
        )
    if field.source_table not in ALLOWED_FEISHU_SOURCE_TABLES:
        raise ValueError(f"field source table is not allowed: {field.source_table}")
    has_source_field = field.source_field is not None
    has_derivation = field.derivation is not None
    if has_source_field == has_derivation:
        raise ValueError(f"field {field.name} must have exactly one source definition")
    _require_non_empty(field.null_semantics, label=f"NULL semantics for {field.name}")
    if field.source_field is not None:
        _require_non_empty(field.source_field, label=f"source field for {field.name}")
    if field.derivation is not None:
        _require_non_empty(field.derivation, label=f"derivation for {field.name}")
        if field.derivation_code not in FEISHU_ALLOWED_PRESENTATION_DERIVATION_CODES:
            raise ValueError(f"field {field.name} must use an allowed derivation code")
    elif field.derivation_code is not None:
        raise ValueError(f"field {field.name} cannot define a derivation code without a derivation")
    if field.formatter is not None:
        _require_non_empty(field.formatter, label=f"formatter for {field.name}")
    if field.logical_type in {"text", "checkbox"} and field.formatter is not None:
        raise ValueError(f"field {field.name} has an incompatible formatter")
    if field.logical_type == "date" and field.formatter != FEISHU_DATE_FORMATTER:
        raise ValueError(f"field {field.name} must use {FEISHU_DATE_FORMATTER}")
    if field.logical_type == "date-time" and field.formatter != FEISHU_DATE_TIME_DISPLAY_FORMATTER:
        raise ValueError(f"field {field.name} must use {FEISHU_DATE_TIME_DISPLAY_FORMATTER}")
    if field.logical_type == "number":
        if field.formatter not in FEISHU_NUMBER_FORMATTERS:
            raise ValueError(f"field {field.name} uses an unsupported number formatter")
        expected_formatter = _expected_number_formatter(field.name)
        if field.formatter != expected_formatter:
            raise ValueError(
                f"field {field.name} formatter {field.formatter!r} is incompatible; "
                f"expected {expected_formatter!r}"
            )
    if field.record_types:
        _require_unique(field.record_types, label=f"record types for {field.name}")
        if not set(field.record_types).issubset(table.record_types):
            raise ValueError(f"field {field.name} uses an undeclared record type")
    expected_source_specs = field.record_types or (None,)
    if tuple(spec.record_type for spec in field.source_specs) != expected_source_specs:
        raise ValueError(f"field {field.name} must map every applicable record type exactly once")
    if not field.source_specs:
        raise ValueError(f"field {field.name} must define source specs")
    if field.source_specs[0].source_table != field.source_table:
        raise ValueError(f"field {field.name} source table and source specs are inconsistent")
    for spec in field.source_specs:
        _validate_source_spec(spec, field, table)
        if field.source_field is not None:
            if spec.source_field != field.source_field or spec.derivation_code is not None:
                raise ValueError(f"field {field.name} source field mapping is inconsistent")
        if field.derivation is not None:
            if spec.derivation_code != field.derivation_code or spec.derivation_description != field.derivation:
                raise ValueError(f"field {field.name} derivation mapping is inconsistent")


def _validate_sort_spec(
    sort_spec: FeishuSortSpec,
    fields_by_name: Mapping[str, FeishuBusinessFieldSpec],
    *,
    label: str,
    table_key: str | None = None,
) -> None:
    field = fields_by_name.get(sort_spec.field_name)
    if field is None:
        raise ValueError(f"{label} references a missing field: {sort_spec.field_name}")
    if sort_spec.order_reference not in FEISHU_ALLOWED_ORDER_REFERENCES:
        raise ValueError(f"{label} uses an unsupported order reference")
    if sort_spec.direction not in {"ascending", "descending"}:
        raise ValueError(f"{label} uses an unsupported direction")
    if sort_spec.null_placement not in {"first", "last", "not_applicable"}:
        raise ValueError(f"{label} uses an unsupported NULL placement")
    expected_null_placement = "last" if field.nullable else "not_applicable"
    if sort_spec.null_placement != expected_null_placement:
        raise ValueError(f"{label} has incorrect NULL placement for {field.name}")
    order_domains: Mapping[str, FeishuSortValueDomain] = MappingProxyType(
        {
            NATIVE_VALUE_ORDER: "native",
            SUBGENRE_RECORD_TYPE_ORDER_REFERENCE: "record_type",
            QUALITY_RECORD_TYPE_ORDER_REFERENCE: "record_type",
            "recommendation_display_order": "recommendation",
            "confidence_display_order": "confidence",
            "risk_severity_display_order": "risk_severity",
            "launch_horizon_display_order": "launch_horizon",
            "category_fit_state_display_order": "category_fit_state",
        }
    )
    expected_domain = order_domains[sort_spec.order_reference]
    if field.sort_domain == "list_text":
        raise ValueError(f"{label} cannot sort a list-valued text field")
    if expected_domain != field.sort_domain:
        raise ValueError(f"{label} order reference is incompatible with {field.name}")
    if sort_spec.order_reference == SUBGENRE_RECORD_TYPE_ORDER_REFERENCE and table_key != "theme_subgenre_fit":
        raise ValueError(f"{label} uses the subgenre record-type order on another table")
    if sort_spec.order_reference == QUALITY_RECORD_TYPE_ORDER_REFERENCE and table_key != "metric_definitions_data_quality":
        raise ValueError(f"{label} uses the quality record-type order on another table")


def _validate_metric_definition_specs() -> None:
    if not FEISHU_METRIC_DEFINITION_SPECS:
        raise ValueError("metric-definition registry must not be empty")
    metric_codes = tuple(spec.metric_code for spec in FEISHU_METRIC_DEFINITION_SPECS)
    _require_unique(metric_codes, label="metric-definition codes")
    if set(metric_codes) != set(FEISHU_REQUIRED_METRIC_CODES):
        raise ValueError("metric-definition code set is not frozen")
    if len(metric_codes) != len(FEISHU_REQUIRED_METRIC_CODES):
        raise ValueError("metric-definition code count is not frozen")
    for spec in FEISHU_METRIC_DEFINITION_SPECS:
        _require_non_empty(spec.metric_code, label="metric-definition code")
        _require_non_empty(spec.business_label, label=f"business label for {spec.metric_code}")
        _require_non_empty(spec.policy_or_contract_version, label=f"policy version for {spec.metric_code}")
        if spec.policy_or_contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
            raise ValueError(f"metric definition policy version is not FEISHU004_V1: {spec.metric_code}")
        for label, value in (
            ("definition", spec.definition),
            ("unit", spec.unit),
            ("NULL meaning", spec.null_meaning),
            ("known limitation", spec.known_limitation),
        ):
            _require_non_empty(value, label=f"{label} for {spec.metric_code}")
        if not isinstance(spec.role_visibility, tuple) or not spec.role_visibility:
            raise ValueError(f"metric definition role visibility is not frozen: {spec.metric_code}")
        _require_unique(spec.role_visibility, label=f"role visibility for {spec.metric_code}")
        if any(role not in CANONICAL_ROLE_KEYS for role in spec.role_visibility):
            raise ValueError(f"metric definition uses an unknown role: {spec.metric_code}")
        if any(token in spec.metric_code.lower() for token in ("investment", "composite")):
            raise ValueError(f"metric definition introduces a prohibited score: {spec.metric_code}")
        if spec.technical_source_table not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY:
            raise ValueError(f"metric definition uses an unknown typed source table: {spec.metric_code}")
        if not isinstance(spec.technical_source_fields, tuple) or not spec.technical_source_fields:
            raise ValueError(f"metric definition has no source fields: {spec.metric_code}")
        for field_name in spec.technical_source_fields:
            if field_name not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY[spec.technical_source_table]:
                raise ValueError(
                    f"metric definition uses an unsupported source field: {spec.metric_code}"
                )


def _validate_data_quality_specs() -> None:
    expected_codes = (
        "theme_classification_coverage",
        "metadata_coverage",
        "downloads_coverage",
        "observable_revenue_coverage",
    )
    actual_codes = tuple(spec.quality_code for spec in FEISHU_DATA_QUALITY_STATUS_SPECS)
    if actual_codes != expected_codes:
        raise ValueError("data-quality code set is not frozen")
    if FEISHU_DATA_QUALITY_STATUS_VALUES != ("complete", "partial", "unavailable"):
        raise ValueError("data-quality statuses must exclude not_applicable")
    expected_rules = FEISHU_QUALITY_STATUS_RULES
    for spec in FEISHU_DATA_QUALITY_STATUS_SPECS:
        if spec.source_table not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY:
            raise ValueError(f"data-quality source table is not typed: {spec.quality_code}")
        source_fields = FEISHU_TYPED_SOURCE_FIELD_REGISTRY[spec.source_table]
        if any(field_name not in source_fields for field_name in spec.source_fields):
            raise ValueError(f"data-quality source field is not typed: {spec.quality_code}")
        if spec.expected_count_source_field not in source_fields:
            raise ValueError(f"data-quality expected-count source is invalid: {spec.quality_code}")
        if spec.observed_count_source_field not in source_fields:
            raise ValueError(f"data-quality observed-count source is invalid: {spec.quality_code}")
        if spec.inspected_timestamp_source_field not in source_fields:
            raise ValueError(f"data-quality timestamp source is invalid: {spec.quality_code}")
        _require_non_empty(
            spec.affected_source_or_metric,
            label=f"affected source or metric for {spec.quality_code}",
        )
        if spec.count_bounds_rule != FEISHU_QUALITY_COUNT_BOUNDS_RULE:
            raise ValueError(f"data-quality count bounds are not frozen: {spec.quality_code}")
        if spec.coverage_rule != FEISHU_QUALITY_COVERAGE_RULE:
            raise ValueError(f"data-quality coverage rule is not frozen: {spec.quality_code}")
        if spec.status_rules != expected_rules:
            raise ValueError(f"data-quality status rules are not frozen: {spec.quality_code}")
        if any(rule.status == "not_applicable" for rule in spec.status_rules):
            raise ValueError(f"data-quality status uses not_applicable: {spec.quality_code}")
        if any(
            token in rule.predicate.lower()
            for rule in spec.status_rules
            for token in ("1000", "sample cap")
        ):
            raise ValueError(f"data-quality status rule uses a sample-cap denominator: {spec.quality_code}")
        if spec.coverage_derivation_code != "quality_coverage_ratio_from_counts":
            raise ValueError(f"data-quality coverage derivation is not frozen: {spec.quality_code}")
        if spec.status_derivation_code != "quality_status_from_counts":
            raise ValueError(f"data-quality status derivation is not frozen: {spec.quality_code}")
        _require_non_empty(spec.limitation, label=f"limitation for {spec.quality_code}")


def _expected_identity_specs(table_key: str) -> tuple[FeishuRecordIdentitySpec, ...]:
    expected: Mapping[str, tuple[FeishuRecordIdentitySpec, ...]] = MappingProxyType(
        {
            "theme_decision_overview": (
                FeishuRecordIdentitySpec(THEME_DECISION_OVERVIEW_IDENTITY_FIELDS),
            ),
            "theme_monthly_history": (
                FeishuRecordIdentitySpec(THEME_MONTHLY_HISTORY_IDENTITY_FIELDS),
            ),
            "theme_subgenre_fit": (
                FeishuRecordIdentitySpec(CATEGORY_FIT_RECORD_IDENTITY_FIELDS, "category_fit"),
                FeishuRecordIdentitySpec(
                    MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS,
                    "migration_hypothesis",
                ),
            ),
            "representative_game_evidence": (
                FeishuRecordIdentitySpec(REPRESENTATIVE_GAME_MANAGED_KEY_FIELDS),
            ),
            "metric_definitions_data_quality": (
                FeishuRecordIdentitySpec(METRIC_DEFINITION_IDENTITY_FIELDS, "metric_definition"),
                FeishuRecordIdentitySpec(
                    DATA_QUALITY_STATUS_IDENTITY_FIELDS,
                    "data_quality_status",
                ),
            ),
        }
    )
    return expected[table_key]


def _validate_identity_specs(
    table: FeishuBusinessTableSpec,
    field_names: tuple[str, ...],
) -> None:
    if not isinstance(table.identity_specs, tuple) or not table.identity_specs:
        raise ValueError(f"table {table.key} must define identity specs")
    if table.identity_specs != _expected_identity_specs(table.key):
        raise ValueError(f"table {table.key} identity specs are not frozen")
    for identity in table.identity_specs:
        if not isinstance(identity.identity_fields, tuple) or not identity.identity_fields:
            raise ValueError(f"table {table.key} identity fields must be a non-empty tuple")
        _require_unique(identity.identity_fields, label=f"identity fields for {table.key}")
        if any(field_name not in field_names for field_name in identity.identity_fields):
            raise ValueError(f"table {table.key} identity field does not exist")
        if table.record_types:
            if identity.record_type not in table.record_types:
                raise ValueError(f"table {table.key} identity record type is not declared")
            if "record_type" not in identity.identity_fields:
                raise ValueError(f"table {table.key} typed identity must include record_type")
        elif identity.record_type is not None:
            raise ValueError(f"table {table.key} single identity must not define record_type")
    if table.record_types:
        identity_record_types = tuple(identity.record_type for identity in table.identity_specs)
        if identity_record_types != table.record_types:
            raise ValueError(f"table {table.key} must define exactly one identity per record type")
    elif len(table.identity_specs) != 1:
        raise ValueError(f"table {table.key} must define exactly one identity")


def _validate_table(table: FeishuBusinessTableSpec) -> None:
    _require_non_empty(table.key, label="table key")
    _require_non_empty(table.name, label=f"name for table {table.key}")
    for label, value in (
        ("purpose", table.purpose),
        ("record_identity", table.record_identity),
        ("technical_key_strategy", table.technical_key_strategy),
        ("synchronization_population", table.synchronization_population),
        ("stable_sort_order", table.stable_sort_order),
        ("latest_month_behavior", table.latest_month_behavior),
    ):
        _require_non_empty(value, label=f"{label} for table {table.key}")
    if not table.source_models or not table.source_tables:
        raise ValueError(f"table {table.key} must define typed models and source tables")
    if table.stale_record_policy != "fail_before_write":
        raise ValueError(f"table {table.key} stale-record policy must be fail_before_write")
    _require_unique(table.source_tables, label=f"source tables for {table.key}")
    if any(source not in ALLOWED_FEISHU_SOURCE_TABLES for source in table.source_tables):
        raise ValueError(f"table {table.key} contains an unaccepted source table")
    expected_source_models = tuple(
        model_name
        for source_table in table.source_tables
        for model_name in FEISHU_SOURCE_MODEL_NAMES_BY_TABLE.get(source_table, ())
    )
    if table.source_models != expected_source_models:
        raise ValueError(f"table {table.key} source models do not exactly match source tables")
    if not table.fields:
        raise ValueError(f"table {table.key} must define fields")
    field_names = tuple(field.name for field in table.fields)
    _require_unique(field_names, label=f"field names for {table.key}")
    _validate_identity_specs(table, field_names)
    for field in table.fields:
        _validate_field(field, table)
    orders = tuple(sorted(field.display_order for field in table.fields))
    if orders != tuple(range(1, len(table.fields) + 1)):
        raise ValueError(f"field display orders for {table.key} must be contiguous")
    if sum(field.is_primary_technical_key for field in table.fields) != 1:
        raise ValueError(f"table {table.key} must have exactly one primary technical-key field")
    if not table.stable_sort_fields or not table.stable_sort_specs:
        raise ValueError(f"table {table.key} must define exact stable-sort fields")
    if tuple(spec.field_name for spec in table.stable_sort_specs) != table.stable_sort_fields:
        raise ValueError(f"table {table.key} stable-sort fields and order specs disagree")
    if len(set(table.stable_sort_fields)) != len(table.stable_sort_fields):
        raise ValueError(f"table {table.key} stable-sort fields must be unique")
    if any(field_name not in field_names for field_name in table.stable_sort_fields):
        raise ValueError(f"table {table.key} stable-sort field does not exist")
    if not table.latest_month_fields or any(
        field_name not in field_names for field_name in table.latest_month_fields
    ):
        raise ValueError(f"table {table.key} latest-month field does not exist")
    fields_by_name = {field.name: field for field in table.fields}
    for sort_spec in table.stable_sort_specs:
        _validate_sort_spec(
            sort_spec,
            fields_by_name,
            label=f"stable sort for {table.key}",
            table_key=table.key,
        )
    _require_unique(table.owning_roles, label=f"owning roles for {table.key}")
    if not table.owning_roles:
        raise ValueError(f"table {table.key} must define owning roles")
    if not table.traceability_fields or not table.known_limitations:
        raise ValueError(f"table {table.key} must define traceability and limitations")
    if any(field_name not in field_names for field_name in table.traceability_fields):
        raise ValueError(f"table {table.key} traceability field does not exist")
    if table.population_anchor is not None:
        if table.population_anchor_source_table not in table.source_tables:
            raise ValueError(f"table {table.key} population anchor source is not declared")
        if table.key != "theme_monthly_history" or table.population_anchor != "theme_metrics":
            raise ValueError(f"table {table.key} has an unsupported population anchor")
    elif table.join_contracts or table.source_timestamp_provenance:
        raise ValueError(f"table {table.key} cannot define joins without a population anchor")
    join_tables = tuple(join.source_table for join in table.join_contracts)
    if len(join_tables) != len(set(join_tables)):
        raise ValueError(f"table {table.key} join sources must be unique")
    for join in table.join_contracts:
        if join.source_table not in table.source_tables:
            raise ValueError(f"table {table.key} join source is not declared")
        if join.join_type != "left":
            raise ValueError(f"table {table.key} joins must be left joins")
        if not join.join_identity_fields:
            raise ValueError(f"table {table.key} join identity must not be empty")
        for field_name in join.join_identity_fields:
            if field_name not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY.get(join.source_table, ()):
                raise ValueError(f"table {table.key} join identity field is not a typed source field")
    timestamp_families = tuple(
        timestamp.source_family for timestamp in table.source_timestamp_provenance
    )
    if len(timestamp_families) != len(set(timestamp_families)):
        raise ValueError(f"table {table.key} timestamp source families must be unique")
    for timestamp in table.source_timestamp_provenance:
        if timestamp.source_table not in table.source_tables:
            raise ValueError(f"table {table.key} timestamp source is not declared")
        if timestamp.timestamp_field not in FEISHU_TYPED_SOURCE_FIELD_REGISTRY.get(
            timestamp.source_table, ()
        ):
            raise ValueError(f"table {table.key} timestamp field is not a typed source field")
    if table.record_types:
        _require_unique(table.record_types, label=f"record types for {table.key}")
        if "record_type" not in field_names:
            raise ValueError(f"table {table.key} record types require a record_type field")
        if table.key == "theme_subgenre_fit" and table.record_types != (
            "category_fit",
            "migration_hypothesis",
        ):
            raise ValueError("Theme x Sub-genre Fit record types are not frozen")
        if table.key == "metric_definitions_data_quality" and table.record_types != (
            "metric_definition",
            "data_quality_status",
        ):
            raise ValueError("Metric Definitions and Data Quality record types are not frozen")


def _validate_dashboard(dashboard: FeishuDashboardSpec, table_keys: set[str]) -> None:
    for label, value in (
        ("dashboard key", dashboard.key),
        ("dashboard name", dashboard.name),
        ("primary audience", dashboard.primary_audience),
        ("setup status", dashboard.setup_status),
    ):
        _require_non_empty(value, label=label)
    if dashboard.setup_status != FEISHU_DASHBOARD_SETUP_STATUS:
        raise ValueError("dashboard setup status must remain manual/deferred")
    if not dashboard.source_business_tables or any(
        table not in table_keys for table in dashboard.source_business_tables
    ):
        raise ValueError(f"dashboard {dashboard.name} must use canonical business tables")
    for label, values in (
        ("headline metrics", dashboard.required_headline_metrics),
        ("filters", dashboard.required_filters),
        ("charts", dashboard.required_charts_or_grouped_summaries),
        ("drill-down target", dashboard.drill_down_target),
        ("prohibited interpretations", dashboard.prohibited_interpretation),
    ):
        if not values or any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError(f"dashboard {dashboard.name} must define {label}")
    if any(
        "risk severity by horizon" in value.lower()
        for value in dashboard.required_charts_or_grouped_summaries
    ):
        raise ValueError("risk severity must not be attributed to a launch horizon")


def _validate_role_view(
    role: FeishuRoleViewSpec,
    table_specs: Mapping[str, FeishuBusinessTableSpec],
) -> None:
    _require_non_empty(role.key, label="role key")
    if role.source_table not in table_specs:
        raise ValueError(f"role {role.key} must use a canonical business table")
    table_field_specs = {
        field.name: field for field in table_specs[role.source_table].fields
    }
    table_field_names = set(table_field_specs)
    for label, values in (
        ("visible fields", role.visible_fields),
        ("required filters", role.required_filters),
        ("required sort", role.required_sort),
        ("groupings", role.groupings),
        ("drill-down path", role.expected_drill_down_path),
        ("hidden technical fields", role.hidden_technical_fields),
        ("interpretation limitations", role.interpretation_limitations),
    ):
        if not values or any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError(f"role {role.key} must define {label}")
    for label, values in (
        ("visible fields", role.visible_fields),
        ("required filter fields", role.required_filters),
        ("required sort fields", role.required_sort),
        ("grouping fields", role.groupings),
        ("hidden technical fields", role.hidden_technical_fields),
    ):
        if any(value not in table_field_names for value in values):
            raise ValueError(f"role {role.key} {label} reference a missing field")
    if any(path not in table_specs for path in role.expected_drill_down_path):
        raise ValueError(f"role {role.key} drill-down path references a missing table")
    for label, values in (
        ("required filter fields", role.required_filters),
        ("grouping fields", role.groupings),
    ):
        if any(table_field_specs[value].sort_domain == "list_text" for value in values):
            raise ValueError(f"role {role.key} {label} cannot use list-valued text fields")
    if tuple(sort_spec.field_name for sort_spec in role.sort_specs) != role.required_sort:
        raise ValueError(f"role {role.key} sort fields and order specs disagree")
    for sort_spec in role.sort_specs:
        _validate_sort_spec(
            sort_spec,
            table_field_specs,
            label=f"role {role.key} sort",
            table_key=role.source_table,
        )


def _validate_notification_card(
    card: FeishuNotificationCardSpec,
    table_specs: Mapping[str, FeishuBusinessTableSpec],
    configuration_names: set[str],
) -> None:
    if card.key != CANONICAL_NOTIFICATION_CARD_KEY:
        raise ValueError("notification-card key is not frozen")
    if card.source_table not in table_specs:
        raise ValueError("notification card must use a canonical business table")
    if not card.required_fields or not card.attention_list_sort or not card.limitations:
        raise ValueError("notification card must define fields, sorting, and limitations")
    if card.implementation_status != FEISHU_NOTIFICATION_CARD_STATUS:
        raise ValueError("notification card status must remain reference-only")
    if card.presentation_url_configuration_key not in configuration_names:
        raise ValueError("notification card URL must use a frozen configuration key")
    expected_required_fields = (
        "target_month",
        "scope_statement",
        "total_theme_count",
        "recommendation_distribution",
        "confidence_distribution",
        "prioritize_validation_count",
        "deprioritized_count",
        "high_severity_risk_theme_count",
        "attention_items",
        "presentation_url",
        "generated_at",
    )
    if card.required_fields != expected_required_fields:
        raise ValueError("notification card field registry is not frozen")
    if card.attention_list_max_items != 5:
        raise ValueError("notification card attention-list maximum must remain five")
    expected_sort_fields = (
        "recommendation",
        "confidence",
        "highest_risk_severity",
        "game_theme",
    )
    if card.attention_list_sort != expected_sort_fields:
        raise ValueError("notification card attention-list fields are not frozen")
    if tuple(spec.field_name for spec in card.attention_list_sort_specs) != expected_sort_fields:
        raise ValueError("notification card attention-list sort specs are not frozen")
    expected_attention_sort_specs = (
        FeishuSortSpec(
            "recommendation",
            order_reference="recommendation_display_order",
            null_placement="not_applicable",
        ),
        FeishuSortSpec(
            "confidence",
            order_reference="confidence_display_order",
            direction="descending",
            null_placement="not_applicable",
        ),
        FeishuSortSpec(
            "highest_risk_severity",
            order_reference="risk_severity_display_order",
            null_placement="last",
        ),
        FeishuSortSpec("game_theme", null_placement="not_applicable"),
    )
    if card.attention_list_sort_specs != expected_attention_sort_specs:
        raise ValueError("notification card attention-list order is not frozen")
    overview_field_specs = {
        field.name: field for field in table_specs[card.source_table].fields
    }
    for sort_spec in card.attention_list_sort_specs:
        _validate_sort_spec(
            sort_spec,
            overview_field_specs,
            label="notification card attention list",
            table_key=card.source_table,
        )
    expected_card_sources: Mapping[str, tuple[str, tuple[str, ...]]] = MappingProxyType(
        {
            "target_month": ("theme_decision_overview", ("period_start",)),
            "scope_statement": ("theme_decision_overview", ("market_scope_statement",)),
            "total_theme_count": ("theme_decision_overview", ("game_theme",)),
            "recommendation_distribution": (
                "theme_decision_overview",
                ("recommendation",),
            ),
            "confidence_distribution": ("theme_decision_overview", ("confidence",)),
            "prioritize_validation_count": (
                "theme_decision_overview",
                ("recommendation",),
            ),
            "deprioritized_count": ("theme_decision_overview", ("recommendation",)),
            "high_severity_risk_theme_count": (
                "theme_decision_overview",
                ("game_theme", "high_severity_risk_count"),
            ),
            "attention_items": (
                "theme_decision_overview",
                ("recommendation", "confidence", "highest_risk_severity", "game_theme"),
            ),
            "presentation_url": (
                FEISHU_PRESENTATION_CONFIGURATION_SOURCE_TABLE,
                ("APP_FEISHU_V2_PRESENTATION_URL",),
            ),
            "generated_at": ("theme_decision_overview", ("calculated_at",)),
        }
    )
    if tuple(field.field_name for field in card.field_specs) != expected_required_fields:
        raise ValueError("notification card source-field registry is not frozen")
    for field_spec in card.field_specs:
        expected_source = expected_card_sources[field_spec.field_name]
        if (field_spec.source_table, field_spec.source_fields) != expected_source:
            raise ValueError(
                f"notification card source mapping is not frozen: {field_spec.field_name}"
            )
        if not isinstance(field_spec.source_fields, tuple) or not field_spec.source_fields:
            raise ValueError(f"notification card source fields are missing: {field_spec.field_name}")
        _require_non_empty(
            field_spec.aggregation_or_derivation,
            label=f"notification card derivation for {field_spec.field_name}",
        )
        _require_non_empty(
            field_spec.null_behavior,
            label=f"notification card NULL behavior for {field_spec.field_name}",
        )
        if field_spec.source_table == card.source_table:
            if any(source_field not in overview_field_specs for source_field in field_spec.source_fields):
                raise ValueError(
                    f"notification card uses an unknown overview source field: {field_spec.field_name}"
                )
        elif field_spec.source_table != FEISHU_PRESENTATION_CONFIGURATION_SOURCE_TABLE:
            raise ValueError(f"notification card uses an unsupported source table: {field_spec.field_name}")
    _require_non_empty(card.attention_list_inclusion_rule, label="notification card inclusion rule")
    inclusion_rule = card.attention_list_inclusion_rule.lower()
    for required_term in ("period_start", "recommendation", "high_severity_risk_count"):
        if required_term not in inclusion_rule:
            raise ValueError("notification card inclusion rule must use existing scalar decision fields")
    if "risk_severities" in inclusion_rule or "risk_codes" in inclusion_rule:
        raise ValueError("notification card must not use serialized risk fields for filtering")
    if "new score" not in " ".join(card.limitations).lower():
        raise ValueError("notification card must prohibit a new score")


def _validate_configuration_keys(keys: tuple[FeishuConfigurationKeySpec, ...]) -> None:
    expected = (
        "APP_FEISHU_V2_DECISION_TABLE_ID",
        "APP_FEISHU_V2_MONTHLY_HISTORY_TABLE_ID",
        "APP_FEISHU_V2_SUBGENRE_FIT_TABLE_ID",
        "APP_FEISHU_V2_REPRESENTATIVE_GAME_TABLE_ID",
        "APP_FEISHU_V2_METRIC_DATA_QUALITY_TABLE_ID",
        "APP_FEISHU_V2_ROLE_VIEW_IDS",
        "APP_FEISHU_V2_PRESENTATION_URL",
        "APP_FEISHU_V2_CHAT_IDS",
        "APP_FEISHU_V2_WRITE_BATCH_SIZE",
    )
    names = tuple(key.name for key in keys)
    if names != expected:
        raise ValueError("future FEISHU-004 configuration-key order or names changed")
    for key in keys:
        _require_non_empty(key.name, label="configuration key name")
        _require_non_empty(key.purpose, label=f"purpose for {key.name}")
        if not key.name.startswith("APP_FEISHU_V2_"):
            raise ValueError("future configuration keys must use APP_FEISHU_V2_ prefix")
        if key.sensitivity not in {
            "secret",
            "sensitive_identifier",
            "non_secret_configuration",
        }:
            raise ValueError(f"unsupported configuration sensitivity for {key.name}")
    batch = keys[-1]
    if batch.default_value != FEISHU_OPERATIONAL_WRITE_BATCH_SIZE:
        raise ValueError("operational write batch default must remain 100")


def validate_feishu_business_delivery_contract(
    contract: FeishuBusinessDeliveryContract,
) -> FeishuBusinessDeliveryContract:
    """Validate and return an immutable FEISHU-004 registry.

    Validation is intentionally structural and local.  It never loads runtime
    settings, opens DuckDB, reads files, or constructs an HTTP client.
    """

    if not isinstance(contract, FeishuBusinessDeliveryContract):
        raise ValueError("contract must be a FeishuBusinessDeliveryContract")
    if contract.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        raise ValueError("contract version is not FEISHU004_V1")
    if len(contract.tables) != 5:
        raise ValueError("FEISHU004_V1 must contain exactly five business tables")
    table_pairs = tuple((table.key, table.name) for table in contract.tables)
    if table_pairs != CANONICAL_BUSINESS_TABLES:
        raise ValueError("canonical business table keys or names changed")
    _require_unique(tuple(table.key for table in contract.tables), label="business table keys")
    for table in contract.tables:
        _validate_table(table)
    table_keys = {table.key for table in contract.tables}
    table_specs = {table.key: table for table in contract.tables}
    _validate_metric_definition_specs()
    _validate_data_quality_specs()

    if len(contract.dashboards) != 4:
        raise ValueError("FEISHU004_V1 must contain exactly four dashboards")
    dashboard_names = tuple(dashboard.name for dashboard in contract.dashboards)
    if dashboard_names != CANONICAL_DASHBOARD_NAMES:
        raise ValueError("canonical dashboard names changed")
    _require_unique(
        tuple(dashboard.key for dashboard in contract.dashboards), label="dashboard keys"
    )
    for dashboard in contract.dashboards:
        _validate_dashboard(dashboard, table_keys)

    if len(contract.role_views) != 5:
        raise ValueError("FEISHU004_V1 must contain exactly five role views")
    role_keys = tuple(role.key for role in contract.role_views)
    if role_keys != CANONICAL_ROLE_KEYS:
        raise ValueError("canonical role keys changed")
    _require_unique(role_keys, label="role keys")
    for role in contract.role_views:
        _validate_role_view(role, table_specs)

    configuration_names = {key.name for key in contract.configuration_keys}
    _validate_configuration_keys(contract.configuration_keys)
    _validate_notification_card(contract.notification_card, table_specs, configuration_names)

    if dict(contract.api_support_matrix) != dict(API_SUPPORT_MATRIX):
        raise ValueError("API-support matrix changed")
    if not isinstance(contract.api_support_matrix, MappingProxyType):
        raise ValueError("API-support matrix must be immutable")
    if not contract.interpretation_guardrails:
        raise ValueError("interpretation guardrails must not be empty")
    guardrails = " ".join(contract.interpretation_guardrails).lower()
    for phrase in (
        "product greenlight",
        "non-forecast",
        "null",
        "observed zero",
        "observable revenue",
        "opaque score",
    ):
        if phrase not in guardrails:
            raise ValueError(f"missing interpretation guardrail: {phrase}")
    return contract


def build_feishu_business_delivery_contract() -> FeishuBusinessDeliveryContract:
    """Build the deterministic immutable FEISHU-004 Phase A registry."""

    contract = FeishuBusinessDeliveryContract(
        contract_version=FEISHU_BUSINESS_CONTRACT_VERSION,
        tables=_build_tables(),
        dashboards=_build_dashboards(),
        role_views=_build_role_views(),
        notification_card=_build_notification_card(),
        configuration_keys=_build_configuration_keys(),
        api_support_matrix=_build_api_support_matrix(),
        interpretation_guardrails=(
            "Feishu does not claim Product Greenlight.",
            "T+1, T+2, and T+3 remain non-forecast evidence windows.",
            "NULL remains distinct from observed zero.",
            "Observable Revenue (USD) is incomplete third-party-platform observable revenue, not total monetization.",
            "FEISHU004_V1 defines no new opaque score.",
        ),
    )
    return validate_feishu_business_delivery_contract(contract)


__all__ = [
    "ALLOWED_FEISHU_SOURCE_TABLES",
    "API_SUPPORT_MATRIX",
    "CATEGORY_FIT_STATE_DISPLAY_ORDER",
    "CANONICAL_BUSINESS_TABLES",
    "CANONICAL_DASHBOARD_NAMES",
    "CANONICAL_NOTIFICATION_CARD_KEY",
    "CANONICAL_ROLE_KEYS",
    "CATEGORY_FIT_IDENTITY_FIELDS",
    "CATEGORY_FIT_RECORD_IDENTITY_FIELDS",
    "DATA_QUALITY_STATUS_IDENTITY_FIELDS",
    "FEISHU_BUSINESS_CONTRACT_VERSION",
    "FEISHU_ALLOWED_ORDER_REFERENCES",
    "FEISHU_ALLOWED_PRESENTATION_DERIVATION_CODES",
    "FEISHU_CATEGORY_FIT_STATE_DISPLAY_ORDER",
    "FEISHU_CONFIDENCE_DISPLAY_ORDER",
    "FEISHU_COUNT_FORMATTER",
    "FEISHU_DATE_FORMATTER",
    "FEISHU_DATE_TIME_DISPLAY_FORMATTER",
    "FEISHU_DATA_QUALITY_CODES",
    "FEISHU_DATA_QUALITY_STATUS_SPECS",
    "FEISHU_DATA_QUALITY_STATUS_VALUES",
    "FEISHU_QUALITY_COUNT_BOUNDS_RULE",
    "FEISHU_QUALITY_COVERAGE_RULE",
    "FEISHU_QUALITY_RECORD_TYPE_DISPLAY_ORDER",
    "FEISHU_QUALITY_STATUS_RULES",
    "FEISHU_DOWNLOADS_FORMATTER",
    "FEISHU_DASHBOARD_SETUP_STATUS",
    "FEISHU_LAUNCH_HORIZON_DISPLAY_ORDER",
    "FEISHU_OBSERVABLE_REVENUE_FORMATTER",
    "FEISHU_NOTIFICATION_CARD_STATUS",
    "FEISHU_OPERATIONAL_WRITE_BATCH_SIZE",
    "FEISHU_ORDINARY_NUMBER_FORMATTER",
    "FEISHU_PRESENTATION_CONFIGURATION_SOURCE_TABLE",
    "FEISHU_REQUIRED_METRIC_CODES",
    "FEISHU_NATIVE_VALUE_ORDER",
    "FEISHU_PRESENTATION_METADATA_SOURCE_TABLE",
    "FEISHU_RATIO_FORMATTER",
    "FEISHU_RECOMMENDATION_DISPLAY_ORDER",
    "FEISHU_RISK_SEVERITY_DISPLAY_ORDER",
    "FEISHU_SUBGENRE_RECORD_TYPE_DISPLAY_ORDER",
    "FEISHU_SOURCE_FIELD_REGISTRY",
    "FEISHU_SOURCE_MODEL_NAMES_BY_TABLE",
    "FEISHU_TYPED_SOURCE_FIELD_REGISTRY",
    "FEISHU_TYPED_SOURCE_MODEL_REGISTRY",
    "METRIC_DEFINITION_IDENTITY_FIELDS",
    "MIGRATION_HYPOTHESIS_IDENTITY_FIELDS",
    "MIGRATION_HYPOTHESIS_RECORD_IDENTITY_FIELDS",
    "REPRESENTATIVE_GAME_MANAGED_KEY_FIELDS",
    "THEME_DECISION_OVERVIEW_IDENTITY_FIELDS",
    "THEME_MONTHLY_HISTORY_IDENTITY_FIELDS",
    "FEISHU_METRIC_DEFINITION_SPECS",
    "NATIVE_VALUE_ORDER",
    "QUALITY_RECORD_TYPE_DISPLAY_ORDER",
    "QUALITY_RECORD_TYPE_ORDER_REFERENCE",
    "CONFIDENCE_DISPLAY_ORDER",
    "LAUNCH_HORIZON_DISPLAY_ORDER",
    "RECOMMENDATION_DISPLAY_ORDER",
    "RISK_SEVERITY_DISPLAY_ORDER",
    "SUBGENRE_RECORD_TYPE_DISPLAY_ORDER",
    "SUBGENRE_RECORD_TYPE_ORDER_REFERENCE",
    "FeishuBusinessDeliveryContract",
    "FeishuBusinessFieldSpec",
    "FeishuBusinessFieldSourceSpec",
    "FeishuBusinessTableSpec",
    "FeishuConfigurationKeyKind",
    "FeishuConfigurationKeySpec",
    "FeishuDashboardSpec",
    "FeishuDataQualityStatusSpec",
    "FeishuNotificationCardFieldSpec",
    "FeishuMetricDefinitionSpec",
    "FeishuQualityStatusRuleSpec",
    "FeishuRecordIdentitySpec",
    "FeishuNotificationCardSpec",
    "FeishuRoleViewSpec",
    "FeishuSortSpec",
    "FeishuSourceJoinSpec",
    "FeishuSourceTimestampSpec",
    "build_feishu_business_delivery_contract",
    "validate_feishu_business_delivery_contract",
]

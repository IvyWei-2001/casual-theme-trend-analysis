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
from enum import StrEnum
from types import MappingProxyType
from typing import Literal

FEISHU_BUSINESS_CONTRACT_VERSION = "FEISHU004_V1"
FEISHU_DASHBOARD_SETUP_STATUS = "manual_setup_until_verified_api_contract"
FEISHU_NOTIFICATION_CARD_STATUS = "reference_pattern_not_yet_implemented"
FEISHU_OPERATIONAL_WRITE_BATCH_SIZE = 100

type FeishuLogicalType = Literal["text", "number", "date", "datetime", "checkbox"]
type FeishuConfigurationSensitivity = Literal[
    "secret",
    "sensitive_identifier",
    "non_secret_configuration",
]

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

    @property
    def card_key(self) -> str:
        """Return the stable notification-card key."""

        return self.key

    def __repr__(self) -> str:
        return (
            "FeishuNotificationCardSpec("
            f"key={self.key!r}, implementation_status={self.implementation_status!r})"
        )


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
) -> FeishuBusinessFieldSpec:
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
        ),
        _field("scope_name", 2, "text", "theme_decision_summaries", source_field="scope_name"),
        _field("cadence", 3, "text", "theme_decision_summaries", source_field="cadence"),
        _field(
            "period_start",
            4,
            "date",
            "theme_decision_summaries",
            source_field="period_start",
            formatter="yyyy-MM-dd",
        ),
        _field(
            "period_end",
            5,
            "date",
            "theme_decision_summaries",
            source_field="period_end",
            formatter="yyyy-MM-dd",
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
            "datetime",
            "theme_decision_summaries",
            source_field="calculated_at",
            formatter="yyyy-MM-dd HH:mm:ss",
        ),
        _field(
            "is_latest_month",
            30,
            "checkbox",
            "theme_decision_summaries",
            derivation="Compare period_start with the maximum accepted period_start in the synchronized decision population.",
            null_semantics="Always boolean; it is presentation state, not a decision calculation.",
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
        ),
        _field("scope_name", 2, "text", "theme_monthly_metrics", source_field="scope_name"),
        _field("cadence", 3, "text", "theme_monthly_metrics", source_field="cadence"),
        _field(
            "period_start",
            4,
            "date",
            "theme_monthly_metrics",
            source_field="period_start",
            formatter="yyyy-MM-dd",
        ),
        _field(
            "period_end",
            5,
            "date",
            "theme_monthly_metrics",
            source_field="period_end",
            formatter="yyyy-MM-dd",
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
            formatter="0.00",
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
            formatter="0.00",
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
            formatter="0.00",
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
            formatter="0.00%",
        ),
        _field(
            "downloads_theme_entry_contribution",
            35,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_theme_entry_contribution",
            formatter="0.00%",
        ),
        _field(
            "downloads_theme_exit_contribution",
            36,
            "number",
            "theme_growth_source_metrics",
            source_field="downloads_theme_exit_contribution",
            formatter="0.00%",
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
            formatter="0.00",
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
            formatter="0.00%",
        ),
        _field(
            "observable_revenue_theme_entry_contribution",
            42,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_theme_entry_contribution",
            formatter="0.00%",
        ),
        _field(
            "observable_revenue_theme_exit_contribution",
            43,
            "number",
            "theme_growth_source_metrics",
            source_field="revenue_usd_theme_exit_contribution",
            formatter="0.00%",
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
            "datetime",
            "theme_monthly_metrics",
            source_field="calculated_at",
            formatter="yyyy-MM-dd HH:mm:ss",
        ),
    )


def _subgenre_fields() -> tuple[FeishuBusinessFieldSpec, ...]:
    record_types = ("category_fit", "migration_hypothesis")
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
        ),
        _field(
            "record_type",
            2,
            "text",
            "theme_category_fit_assessments",
            derivation="Exactly category_fit or migration_hypothesis; required to distinguish the two identities.",
            null_semantics="Always one of the two frozen record types.",
            record_types=record_types,
        ),
        _field(
            "scope_name",
            3,
            "text",
            "theme_category_fit_assessments",
            source_field="scope_name",
            record_types=record_types,
        ),
        _field(
            "cadence",
            4,
            "text",
            "theme_category_fit_assessments",
            source_field="cadence",
            record_types=record_types,
        ),
        _field(
            "period_start",
            5,
            "date",
            "theme_category_fit_assessments",
            source_field="period_start",
            formatter="yyyy-MM-dd",
            record_types=record_types,
        ),
        _field(
            "period_end",
            6,
            "date",
            "theme_category_fit_assessments",
            source_field="period_end",
            formatter="yyyy-MM-dd",
            record_types=record_types,
        ),
        _field(
            "game_theme",
            7,
            "text",
            "theme_category_fit_assessments",
            source_field="game_theme",
            record_types=record_types,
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
            formatter="0.00",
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
            formatter="0.00",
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
            "calculated_at",
            25,
            "datetime",
            "theme_category_fit_assessments",
            derivation="Use the record-type-specific accepted calculated_at field.",
            formatter="yyyy-MM-dd HH:mm:ss",
            record_types=record_types,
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
        ),
        _field("scope_name", 2, "text", "theme_representative_games", source_field="scope_name"),
        _field("cadence", 3, "text", "theme_representative_games", source_field="cadence"),
        _field(
            "period_start",
            4,
            "date",
            "theme_representative_games",
            source_field="period_start",
            formatter="yyyy-MM-dd",
        ),
        _field(
            "period_end",
            5,
            "date",
            "theme_representative_games",
            source_field="period_end",
            formatter="yyyy-MM-dd",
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
            formatter="yyyy-MM-dd",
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
            formatter="0.00",
        ),
        _field(
            "previous_downloads",
            21,
            "number",
            "theme_representative_games",
            source_field="previous_downloads",
            formatter="0.00",
        ),
        _field(
            "downloads_change",
            22,
            "number",
            "theme_representative_games",
            source_field="downloads_change",
            formatter="0.00",
        ),
        _field(
            "observable_revenue_usd",
            23,
            "number",
            "theme_representative_games",
            source_field="revenue_usd",
            formatter="0.00",
        ),
        _field(
            "previous_observable_revenue_usd",
            24,
            "number",
            "theme_representative_games",
            source_field="previous_revenue_usd",
            formatter="0.00",
        ),
        _field(
            "observable_revenue_usd_change",
            25,
            "number",
            "theme_representative_games",
            source_field="revenue_usd_change",
            formatter="0.00",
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
            "datetime",
            "theme_representative_games",
            source_field="calculated_at",
            formatter="yyyy-MM-dd HH:mm:ss",
        ),
    )


def _metric_quality_fields() -> tuple[FeishuBusinessFieldSpec, ...]:
    record_types = ("metric_definition", "data_quality_status")
    return (
        _field(
            "technical_key",
            1,
            "text",
            "theme_monthly_metrics",
            derivation="Deterministic key from record type, metric or quality code, and covered scope; generated only by a later delivery adapter.",
            null_semantics="Required for a managed record; it is not an analytical value.",
            primary=True,
            record_types=record_types,
        ),
        _field(
            "record_type",
            2,
            "text",
            "theme_monthly_metrics",
            derivation="Exactly metric_definition or data_quality_status.",
            null_semantics="Always one of the two frozen record types.",
            record_types=record_types,
        ),
        _field(
            "metric_code",
            3,
            "text",
            "theme_monthly_metrics",
            derivation="Stable code from accepted project metric contracts; no new calculation.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "business_label",
            4,
            "text",
            "theme_monthly_metrics",
            derivation="Accepted business label such as Downloads or observable Revenue (USD).",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "technical_source_field",
            5,
            "text",
            "theme_monthly_metrics",
            derivation="Exact stored typed field name retained for traceability.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "definition",
            6,
            "text",
            "theme_monthly_metrics",
            derivation="Presentation metadata from accepted project contracts; it does not calculate a metric.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "unit",
            7,
            "text",
            "theme_monthly_metrics",
            derivation="Accepted unit from project contracts.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "source_table_name",
            8,
            "text",
            "theme_monthly_metrics",
            derivation="Accepted DuckDB typed source-table name or an explicit presentation-only contract source.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "policy_or_contract_version",
            9,
            "text",
            "theme_monthly_metrics",
            derivation="Accepted policy or contract identifier.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "null_meaning",
            10,
            "text",
            "theme_monthly_metrics",
            derivation="Explicit NULL meaning from the accepted source contract; observed zero remains distinct.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "known_limitation",
            11,
            "text",
            "theme_monthly_metrics",
            derivation="Known limitation from the accepted project contract.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "role_visibility",
            12,
            "text",
            "theme_monthly_metrics",
            derivation="Deterministic role list for presentation metadata.",
            null_semantics="Required for metric_definition; NULL for data_quality_status.",
            record_types=("metric_definition",),
        ),
        _field(
            "scope",
            13,
            "text",
            "monthly_market_totals",
            source_field="scope_name",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "covered_month_or_range",
            14,
            "date",
            "monthly_market_totals",
            derivation="Stored period_start or an explicit inclusive covered-range boundary.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            formatter="yyyy-MM-dd",
            record_types=("data_quality_status",),
        ),
        _field(
            "quality_code",
            15,
            "text",
            "monthly_market_totals",
            derivation="Stable code from accepted stored coverage or quality evidence.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "status",
            16,
            "text",
            "monthly_market_totals",
            derivation="Observed quality status from stored evidence; no new quality calculation.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "affected_source_or_metric",
            17,
            "text",
            "monthly_market_totals",
            derivation="Accepted source table or metric name affected by the quality row.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "expected_count",
            18,
            "number",
            "monthly_market_totals",
            derivation="Expected count from accepted stored quality evidence when available.",
            null_semantics="NULL when no expected denominator is accepted; never converted to zero.",
            formatter="0",
            record_types=("data_quality_status",),
        ),
        _field(
            "observed_count",
            19,
            "number",
            "monthly_market_totals",
            derivation="Observed count from accepted stored quality evidence.",
            null_semantics="NULL when not observed; never converted to zero.",
            formatter="0",
            record_types=("data_quality_status",),
        ),
        _field(
            "coverage",
            20,
            "number",
            "monthly_market_totals",
            derivation="Stored coverage ratio or explicitly accepted coverage evidence.",
            null_semantics="NULL when no compatible denominator exists; never converted to zero.",
            formatter="0.00%",
            record_types=("data_quality_status",),
        ),
        _field(
            "limitation",
            21,
            "text",
            "monthly_market_totals",
            derivation="Stored or contract-defined limitation for the quality status.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            record_types=("data_quality_status",),
        ),
        _field(
            "inspected_at",
            22,
            "datetime",
            "monthly_market_totals",
            derivation="Timestamp from accepted quality inspection evidence.",
            null_semantics="Required for data_quality_status; NULL for metric_definition.",
            formatter="yyyy-MM-dd HH:mm:ss",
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
            record_identity="ThemeDecisionSummary.identity plus the accepted T+1/T+2/T+3 and normalized-risk child identities.",
            technical_key_strategy="Stable record key derived from the complete accepted scope, cadence, month, and game-theme identity.",
            fields=_decision_fields(),
            owning_roles=("executive_publishing", "market_intelligence", "operations", "analyst"),
            synchronization_population="Accepted DECISION-001 output rows for one configured scope and complete target-month population.",
            stable_sort_order="scope_name, period_start, recommendation policy order, game_theme.",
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
            record_identity="The accepted month-and-theme identity shared by the stored monthly typed rows.",
            technical_key_strategy="Stable record key derived from scope, cadence, period_start, period_end, and game_theme.",
            fields=_history_fields(),
            owning_roles=("market_intelligence", "executive_publishing", "operations", "analyst"),
            synchronization_population="Accepted stored monthly typed rows joined only on their exact shared identity; no raw snapshot join.",
            stable_sort_order="scope_name, period_start, game_theme, cadence.",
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
        ),
        FeishuBusinessTableSpec(
            key="theme_subgenre_fit",
            name="Theme x Sub-genre Fit",
            purpose="Separate accepted category-fit evidence from explicitly unvalidated source-to-target migration hypotheses.",
            source_models=("ThemeCategoryFitAssessment", "ThemeMigrationHypothesis"),
            source_tables=("theme_category_fit_assessments", "theme_migration_hypotheses"),
            record_identity="category_fit uses ThemeCategoryFitAssessment.identity; migration_hypothesis uses ThemeMigrationHypothesis.identity.",
            technical_key_strategy="Record-type-prefixed stable key from the complete accepted category-fit or migration identity.",
            fields=_subgenre_fields(),
            owning_roles=("product_rd", "market_intelligence", "analyst"),
            synchronization_population="Both accepted DECISION-001 child row populations, with record_type required on every record.",
            stable_sort_order="scope_name, period_start, game_theme, record_type, source/target sub-genre.",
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
        ),
        FeishuBusinessTableSpec(
            key="representative_game_evidence",
            name="Representative Game Evidence",
            purpose="Traceable representative product evidence selected by accepted typed aggregation rules.",
            source_models=("ThemeRepresentativeGame",),
            source_tables=("theme_representative_games",),
            record_identity="ThemeRepresentativeGame.identity: month, theme, evidence type, evidence rank, and unified app identity.",
            technical_key_strategy="Stable key derived from the exact ThemeRepresentativeGame identity without exposing complete app-ID lists in cards.",
            fields=_representative_fields(),
            owning_roles=("market_intelligence", "product_rd", "executive_publishing", "analyst"),
            synchronization_population="Accepted stored representative-game rows only; no raw Sensor Tower or metadata API join.",
            stable_sort_order="scope_name, period_start, game_theme, evidence_type, evidence_rank, unified_app_id.",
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
        ),
        FeishuBusinessTableSpec(
            key="metric_definitions_data_quality",
            name="Metric Definitions and Data Quality",
            purpose="Make metric meaning, source traceability, NULL semantics, and accepted stored coverage quality visible.",
            source_models=(
                "MonthlyMarketTotal",
                "ThemeMonthlyMetric",
                "ThemeMonetizationObservabilityMetric",
            ),
            source_tables=(
                "monthly_market_totals",
                "theme_monthly_metrics",
                "theme_monetization_observability_metrics",
            ),
            record_identity="metric_definition uses metric_code; data_quality_status uses scope, covered range, quality_code, and affected source/metric.",
            technical_key_strategy="Record-type-prefixed stable key from the metric-definition code or quality-status identity.",
            fields=_metric_quality_fields(),
            owning_roles=(
                "analyst",
                "market_intelligence",
                "executive_publishing",
                "operations",
                "product_rd",
            ),
            synchronization_population="Metric-definition presentation metadata plus accepted stored quality and coverage evidence; no new DuckDB table.",
            stable_sort_order="record_type, metric_code or quality_code, scope, covered_month_or_range.",
            latest_month_behavior="Quality rows identify their covered month/range; definitions are not month-specific unless their source contract says so.",
            traceability_fields=(
                "technical_key",
                "record_type",
                "metric_code",
                "technical_source_field",
                "source_table_name",
                "scope",
                "covered_month_or_range",
                "inspected_at",
            ),
            known_limitations=(
                "Metric definitions are presentation metadata, not a calculation table.",
                "Only accepted stored quality and coverage evidence may populate data-quality rows.",
                "No new DuckDB table is introduced in Phase A.",
            ),
            record_types=("metric_definition", "data_quality_status"),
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
                "risk severity by horizon",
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
    common_hidden = ("technical_key", "source_policy_references", "decision_policy_version")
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
                "t_plus_1_evidence_state",
                "t_plus_2_evidence_state",
                "t_plus_3_evidence_state",
            ),
            required_filters=("latest accepted month", "scope", "recommendation"),
            required_sort=(
                "recommendation policy order",
                "confidence descending",
                "game_theme ascending",
            ),
            groupings=("recommendation", "confidence", "risk severity"),
            expected_drill_down_path=(
                "theme_decision_overview",
                "theme_monthly_history",
                "representative_game_evidence",
            ),
            hidden_technical_fields=common_hidden + ("scope_name", "cadence", "period_end"),
            interpretation_limitations=(
                "Theme exploration only; no Product Greenlight claim.",
                "Launch-window states are non-forecast evidence.",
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
                "growth-source fields",
                "lifecycle_stage",
                "stability fields",
                "seasonality fields",
                "legacy_6m_momentum_score",
            ),
            required_filters=("scope", "month range", "theme"),
            required_sort=("period_start descending", "game_theme ascending"),
            groupings=("month", "theme", "lifecycle_stage"),
            expected_drill_down_path=(
                "theme_monthly_history",
                "representative_game_evidence",
                "metric_definitions_data_quality",
            ),
            hidden_technical_fields=common_hidden + ("cadence", "period_end"),
            interpretation_limitations=(
                "Legacy 6M Momentum is a baseline, not a V2 investment score.",
                "NULL is unavailable and is not zero.",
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
            required_filters=("latest accepted month", "theme", "record_type", "Game Sub-genre"),
            required_sort=(
                "record_type",
                "game_theme ascending",
                "source/target Game Sub-genre ascending",
            ),
            groupings=("record_type", "fit state", "hypothesis status"),
            expected_drill_down_path=(
                "theme_subgenre_fit",
                "representative_game_evidence",
                "theme_monthly_history",
            ),
            hidden_technical_fields=common_hidden + ("scope_name", "cadence", "period_end"),
            interpretation_limitations=(
                "Migration is a hypothesis and requires product validation.",
                "No row is a Product Greenlight decision.",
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
                "risk_severities",
            ),
            required_filters=("latest accepted month", "scope", "confidence", "risk severity"),
            required_sort=(
                "period_start descending",
                "risk severity descending",
                "game_theme ascending",
            ),
            groupings=("launch horizon", "risk severity", "next validation action"),
            expected_drill_down_path=(
                "theme_decision_overview",
                "theme_monthly_history",
                "metric_definitions_data_quality",
            ),
            hidden_technical_fields=common_hidden + ("cadence", "period_end"),
            interpretation_limitations=(
                "Evidence windows are not forecasts.",
                "The view does not decide launch timing or Product Greenlight.",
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
                "scope",
                "covered_month_or_range",
                "quality_code",
                "status",
                "expected_count",
                "observed_count",
                "coverage",
                "inspected_at",
            ),
            required_filters=("record_type", "scope", "covered month/range", "quality status"),
            required_sort=("record_type", "metric or quality code", "covered month/range"),
            groupings=("record type", "source table", "quality status"),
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
            "prioritize_validation_theme_count",
            "deprioritized_theme_count",
            "high_severity_risk_theme_count",
            "attention_items",
            "presentation_url_button",
            "generated_at",
        ),
        attention_list_sort=(
            "recommendation policy order",
            "confidence ascending",
            "highest existing risk severity descending",
            "game_theme ascending",
        ),
        presentation_url_configuration_key="APP_FEISHU_V2_PRESENTATION_URL",
        limitations=(
            "Attention items use only existing DECISION-001 fields and no new score.",
            "The URL is an explicit presentation configuration value and is never built from or logged with a secret token.",
            "The interactive card is a reference pattern only and is not implemented in Phase A.",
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


def _validate_field(field: FeishuBusinessFieldSpec) -> None:
    _require_non_empty(field.name, label="field name")
    if type(field.display_order) is not int or field.display_order < 1:
        raise ValueError("field display_order must be a positive integer")
    if field.logical_type not in {"text", "number", "date", "datetime", "checkbox"}:
        raise ValueError("field logical_type is not supported")
    if field.source_table not in ALLOWED_FEISHU_SOURCE_TABLES:
        raise ValueError(f"field source table is not allowed: {field.source_table}")
    has_source_field = field.source_field is not None
    has_derivation = field.derivation is not None
    if has_source_field == has_derivation:
        raise ValueError(f"field {field.name} must have exactly one source definition")
    _require_non_empty(field.null_semantics, label=f"NULL semantics for {field.name}")
    if field.source_field is not None:
        _require_non_empty(field.source_field, label=f"source field for {field.name}")
        lowered = field.source_field.lower()
        if any(token in lowered for token in _BANNED_RAW_SOURCE_TOKENS):
            raise ValueError(f"raw Sensor Tower/API field is not an accepted source: {field.name}")
    if field.derivation is not None:
        _require_non_empty(field.derivation, label=f"derivation for {field.name}")
    if field.formatter is not None:
        _require_non_empty(field.formatter, label=f"formatter for {field.name}")
    if field.record_types:
        _require_unique(field.record_types, label=f"record types for {field.name}")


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
    _require_unique(table.source_tables, label=f"source tables for {table.key}")
    if any(source not in ALLOWED_FEISHU_SOURCE_TABLES for source in table.source_tables):
        raise ValueError(f"table {table.key} contains an unaccepted source table")
    if not table.fields:
        raise ValueError(f"table {table.key} must define fields")
    field_names = tuple(field.name for field in table.fields)
    _require_unique(field_names, label=f"field names for {table.key}")
    for field in table.fields:
        _validate_field(field)
    orders = tuple(sorted(field.display_order for field in table.fields))
    if orders != tuple(range(1, len(table.fields) + 1)):
        raise ValueError(f"field display orders for {table.key} must be contiguous")
    if sum(field.is_primary_technical_key for field in table.fields) != 1:
        raise ValueError(f"table {table.key} must have exactly one primary technical-key field")
    _require_unique(table.owning_roles, label=f"owning roles for {table.key}")
    if not table.owning_roles:
        raise ValueError(f"table {table.key} must define owning roles")
    if not table.traceability_fields or not table.known_limitations:
        raise ValueError(f"table {table.key} must define traceability and limitations")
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


def _validate_role_view(role: FeishuRoleViewSpec, table_keys: set[str]) -> None:
    _require_non_empty(role.key, label="role key")
    if role.source_table not in table_keys:
        raise ValueError(f"role {role.key} must use a canonical business table")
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


def _validate_notification_card(
    card: FeishuNotificationCardSpec,
    table_keys: set[str],
    configuration_names: set[str],
) -> None:
    if card.key != CANONICAL_NOTIFICATION_CARD_KEY:
        raise ValueError("notification-card key is not frozen")
    if card.source_table not in table_keys:
        raise ValueError("notification card must use a canonical business table")
    if not card.required_fields or not card.attention_list_sort or not card.limitations:
        raise ValueError("notification card must define fields, sorting, and limitations")
    if card.implementation_status != FEISHU_NOTIFICATION_CARD_STATUS:
        raise ValueError("notification card status must remain reference-only")
    if card.presentation_url_configuration_key not in configuration_names:
        raise ValueError("notification card URL must use a frozen configuration key")
    if "generated_at" not in card.required_fields:
        raise ValueError("notification card must include generated timestamp")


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
        _validate_role_view(role, table_keys)

    configuration_names = {key.name for key in contract.configuration_keys}
    _validate_configuration_keys(contract.configuration_keys)
    _validate_notification_card(contract.notification_card, table_keys, configuration_names)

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
    "CANONICAL_BUSINESS_TABLES",
    "CANONICAL_DASHBOARD_NAMES",
    "CANONICAL_NOTIFICATION_CARD_KEY",
    "CANONICAL_ROLE_KEYS",
    "FEISHU_BUSINESS_CONTRACT_VERSION",
    "FEISHU_DASHBOARD_SETUP_STATUS",
    "FEISHU_NOTIFICATION_CARD_STATUS",
    "FEISHU_OPERATIONAL_WRITE_BATCH_SIZE",
    "FeishuBusinessDeliveryContract",
    "FeishuBusinessFieldSpec",
    "FeishuBusinessTableSpec",
    "FeishuConfigurationKeyKind",
    "FeishuConfigurationKeySpec",
    "FeishuDashboardSpec",
    "FeishuNotificationCardSpec",
    "FeishuRoleViewSpec",
    "build_feishu_business_delivery_contract",
    "validate_feishu_business_delivery_contract",
]

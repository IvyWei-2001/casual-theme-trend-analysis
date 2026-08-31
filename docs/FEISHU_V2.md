# FEISHU-004 V2 Feishu business-delivery contract

Contract version: `FEISHU004_V1`

Status: Phase A contract freeze accepted and complete; Phase B typed runtime
configuration and pure schema planning are accepted and complete; Phase C1
projection, Phase C2 existing-record reconciliation planning, Phase D1
stored-evidence loading, Phase D2A live read-only acceptance, Phase D3A2
real production field provisioning, Phase D3B2 real production business-record
synchronization, and Phase D4C readable Primary Text migration are accepted at
their recorded boundaries. Post-rename migration and normal synchronization
no-op checks also passed. Five Chinese business role views and four business
dashboards are present. Final dashboard business-readability refinement and the
monthly group/notification card remain pending; record deletion is unsupported
and AUTOMATION-001 remains paused.
This document and
`src/feishu/business_contract.py` are the authoritative delivery contract.
The registry, schema plan, projection, reconciliation plan, and D2A result are
immutable and deterministic.  D3A1 reuses the separately verified field
payload contract only inside its explicitly gated field-apply path; no record
payload is built.

## 1. Product and safety boundary

DuckDB is the analytical source of truth.  Parquet remains a deterministic
export/archive boundary.  Feishu tables are presentation and collaboration
surfaces.  Feishu views and dashboards are presentation configuration.  Group
cards are notification and navigation surfaces.  No calculation or policy
decision occurs inside Feishu.

The Phase A boundary is explicit:

- Feishu is not a database.
- Feishu does not recalculate `DECISION001_V1`.
- Feishu does not read Sensor Tower directly.
- Feishu does not reinterpret `NULL` as zero.
- Feishu does not convert observable Revenue into total monetization.
- Feishu does not claim Product Greenlight.
- T+1, T+2, and T+3 remain non-forecast evidence windows.
- Technical source field names remain available for traceability.
- Business-facing wording uses Downloads and observable Revenue (USD).
- The visible scope statement is exactly:

  `WW Puzzle/Tabletop selected Top-N sample (cap 1000)`

The business product asks whether a theme deserves exploration or product
validation.  It does not approve a specific game for publishing.  `NULL`
means unavailable; observed zero remains zero and remains different from
`NULL`.
Observable Revenue (USD) is incomplete third-party-platform observable
Revenue; it is not complete total revenue and does not establish monetization
type.

Phase A does not authenticate to Feishu, inspect or write fields or records,
create views or dashboards, send group messages, access Sensor Tower or
metadata, access DuckDB or Parquet, or make any HTTP request.

## 2. Common table contract

Every target business table must already have exactly one primary Text field,
created by Feishu.  The frozen `FEISHU004_V1` logical contract identifies each
record through `technical_key`; its original binding to the existing primary
field is a historical provisioning boundary.  D4C preserves that logical
contract while using the existing Primary Text field for a readable title and a
normal non-primary `technical_key` field for the full managed key.  The live
field name and field ID are discovered dynamically and are never hard-coded by
FEISHU-004.  Phase B reports one required existing-primary binding per table
and excludes the logical `technical_key` from its original non-primary create
set.  The primary field is never created or switched through an API; D4C
updates existing records in place.  The registry rejects duplicate field names,
duplicate display orders, missing source definitions, missing `NULL` semantics,
and source tables outside its explicit accepted set.

For every field, the registry records the Feishu logical type, source typed
table, exact stored typed field or explicit presentation-only derivation,
`NULL` behavior, and numeric/date formatter.  No field maps directly from raw
Sensor Tower JSON.

Unless a row below states otherwise, `NULL` means unavailable and an observed
zero remains zero.  Text serialization of a typed tuple is deterministic and
does not claim multi-select provisioning support.

The accepted source-table set is:

`monthly_market_totals`, `theme_monthly_metrics`,
`theme_market_structure_metrics`, `theme_growth_source_metrics`,
`theme_model_summaries`, `theme_trend_scores`,
`theme_monetization_observability_metrics`, `theme_dimension_monthly_metrics`,
`theme_representative_games`, `theme_decision_summaries`,
`theme_launch_window_assessments`, `theme_decision_risks`,
`theme_category_fit_assessments`, and `theme_migration_hypotheses`.

## 3. Canonical business tables

The five canonical English names and stable internal keys are frozen exactly:

| Internal key | Canonical name |
| --- | --- |
| `theme_decision_overview` | Theme Decision Overview |
| `theme_monthly_history` | Theme Monthly History |
| `theme_subgenre_fit` | Theme x Sub-genre Fit |
| `representative_game_evidence` | Representative Game Evidence |
| `metric_definitions_data_quality` | Metric Definitions and Data Quality |

### 3.1 Theme Decision Overview

Purpose: present accepted DECISION-001 recommendations and their explainable
evidence for one target-month population.

Source typed models and DuckDB tables are exactly `ThemeDecisionSummary`,
`ThemeLaunchWindowAssessment`, and `ThemeDecisionRisk` from
`theme_decision_summaries`, `theme_launch_window_assessments`, and
`theme_decision_risks`.  Category Fit is read from the stored summary value;
it is not recomputed.  The managed identity and technical key are exactly
`ThemeDecisionSummary.identity` (`scope_name`, `cadence`, `period_start`,
`period_end`, `game_theme`).  T+1/T+2/T+3 and normalized-risk child identities
are not part of the Overview managed key.  Synchronization population is the
complete accepted DECISION-001 target-month set for one scope.

The field order is frozen below.  `D` means an explicit deterministic
presentation derivation; otherwise the named source is the exact typed field.

| Order | Field | Type | Source | NULL / formatter |
| ---: | --- | --- | --- | --- |
| 1 | `technical_key` | text | D: accepted decision identity | required / plain |
| 2-6 | `scope_name`, `cadence`, `period_start`, `period_end`, `game_theme` | text, text, date, date, text | `ThemeDecisionSummary` identity fields | unavailable stays NULL / dates `yyyy/MM/dd` |
| 7 | `market_scope_statement` | text | D: fixed visible scope wording | always present / plain |
| 8-16 | `decision_policy_version`, `recommendation`, `primary_reason_code`, `next_validation_action_code`, `confidence`, `market_size_band`, `growth_quality_state`, `competitive_structure_risk_band`, `category_fit_summary` | text | `ThemeDecisionSummary` exact fields | unavailable stays NULL / plain |
| 17-19 | `t_plus_1_evidence_state`, `t_plus_1_confidence`, `t_plus_1_reason` | text | D: accepted launch row with `horizon_months=1` | unavailable stays NULL / plain |
| 20-22 | `t_plus_2_evidence_state`, `t_plus_2_confidence`, `t_plus_2_reason` | text | D: accepted launch row with `horizon_months=2` | unavailable stays NULL / plain |
| 23-25 | `t_plus_3_evidence_state`, `t_plus_3_confidence`, `t_plus_3_reason` | text | D: accepted launch row with `horizon_months=3` | unavailable stays NULL / plain |
| 26-27 | `risk_codes`, `risk_severities` | text | D: normalized `ThemeDecisionRisk` tuples in identity order | unavailable stays NULL / deterministic text |
| 28 | `source_policy_references` | text | `ThemeDecisionSummary.source_policy_references` | unavailable stays NULL / deterministic text |
| 29 | `calculated_at` | date-time | `ThemeDecisionSummary.calculated_at` | unavailable stays NULL / `yyyy-MM-dd HH:mm` |
| 30 | `is_latest_month` | checkbox | D: maximum accepted `period_start` | always boolean / checkbox |
| 31 | `highest_risk_severity` | text | D: highest child-risk severity using high > medium > low | NULL when no compatible child risk evidence exists / plain |
| 32 | `high_severity_risk_count` | number | D: count of child risks with severity `high` | NULL when risk evidence is unreadable; zero when risks exist without a high risk / `0` |

Stable sort is `scope_name ASC, period_start DESC, recommendation ASC by
`recommendation_display_order`, `game_theme` ASC`; these non-NULL identity
fields use `not_applicable` NULL placement.  `highest_risk_severity` and
`high_severity_risk_count` are scalar presentation fields for filters,
groupings, and attention cards; serialized `risk_severities` is not a sort or
filter field.  The latest month is the maximum accepted `period_start`; older
rows remain historical evidence.  Owning roles are executive publishing,
market intelligence, operations, and analysts.  Traceability fields are the
technical key, scope and period identity, theme, decision policy version, and
source policy references.

Known limitations: list-valued risks and policy references are deterministic
text in Phase A; no multi-select capability is claimed.  T+1/T+2/T+3 rows are
evidence-only and never forecast values.

### 3.2 Theme Monthly History

Purpose: present the accepted longitudinal evidence for market size, growth
quality, competition, lifecycle, stability, seasonality, and monetization
observability.

Source typed models and DuckDB tables are `MonthlyMarketTotal`,
`ThemeMonthlyMetric`, `ThemeMarketStructureMetric`, `ThemeGrowthSourceMetric`,
`ThemeModelSummary`, `ThemeTrendScore`, and
`ThemeMonetizationObservabilityMetric` from the corresponding accepted tables
listed in the registry.  Rows join only on their exact shared month-and-theme
identity.  `theme_monthly_metrics` (`theme_metrics`) is the population anchor:
every accepted anchor row produces one history row.  The other source families
are exact-identity left joins, so missing optional evidence remains NULL and
never removes the anchor row.  Each source family keeps its own `calculated_at`
timestamp provenance; the anchor timestamp is not reused for other workflows.

The field order is frozen.  Technical `revenue_usd_*` source fields are shown
with the business-facing label observable Revenue (USD).  The existing
technical `trend_score` is exposed only as `legacy_6m_momentum_score`; it is
not a V2 investment score and no new composite score is exposed.

| Order | Field | Type | Source / derivation | NULL / formatter |
| ---: | --- | --- | --- | --- |
| 1 | `technical_key` | text | D: month-and-theme identity | required / plain |
| 2-6 | `scope_name`, `cadence`, `period_start`, `period_end`, `game_theme` | text, text, date, date, text | `ThemeMonthlyMetric` identity | unavailable stays NULL / dates `yyyy/MM/dd` |
| 7-12 | `product_count`, `product_share`, `top_100_count`, `top_500_count`, `average_rank`, `median_rank` | number | `ThemeMonthlyMetric` | unavailable stays NULL / count `0`, ratio `0.00%`, rank `0.00` |
| 13-15 | `downloads_coverage_count`, `downloads_sum`, `downloads_share` | number | `ThemeMarketStructureMetric` Downloads fields | NULL remains unavailable / count `0`, amount `1,000.00`, share `0.00%` |
| 16-18 | `observable_revenue_coverage_count`, `observable_revenue_usd_sum`, `observable_revenue_share` | number | `ThemeMarketStructureMetric.revenue_usd_*` | NULL remains unavailable / count `0`, USD `$0.00`, share `0.00%` |
| 19-21 | `publisher_coverage_count`, `publisher_count`, `top_1_publisher_product_share` | number | `ThemeMarketStructureMetric` | NULL remains unavailable / count `0`, share `0.00%` |
| 22-29 | `has_previous_month`, `market_new_entry_count`, `market_new_entry_share`, `theme_entry_count`, `theme_exit_count`, `continuing_theme_product_count`, `top_100_turnover_rate`, `top_500_turnover_rate` | checkbox, number, number, number, number, number, number, number | `ThemeGrowthSourceMetric` membership and turnover fields | missing prior month stays NULL except boolean / counts `0`, rates `0.00%` |
| 30-36 | `downloads_current_coverage_count`, `downloads_current_sum`, `downloads_mom_growth_rate`, `downloads_market_new_entry_share_of_current`, `downloads_continuing_contribution`, `downloads_theme_entry_contribution`, `downloads_theme_exit_contribution` | number | `ThemeGrowthSourceMetric.downloads_*` | NULL remains unavailable / counts `0`, absolute Downloads `1,000.00`, ratios `0.00%` |
| 37-43 | `observable_revenue_current_coverage_count`, `observable_revenue_current_sum`, `observable_revenue_mom_growth_rate`, `observable_revenue_market_new_entry_share_of_current`, `observable_revenue_continuing_contribution`, `observable_revenue_theme_entry_contribution`, `observable_revenue_theme_exit_contribution` | number | `ThemeGrowthSourceMetric.revenue_usd_*` | NULL remains unavailable / counts `0`, absolute USD `$0.00`, ratios `0.00%` |
| 44-47 | `lifecycle_stage`, `direction_6m`, `direction_12m`, `direction_36m` | text | `ThemeModelSummary` | unavailable stays NULL / plain |
| 48-50 | `median_normalized_slope_6m`, `median_normalized_slope_12m`, `median_normalized_slope_36m` | number | `ThemeModelSummary` | unavailable stays NULL / `0.0000` |
| 51-53 | `stability_band_6m`, `stability_band_12m`, `stability_band_36m` | text | `ThemeModelSummary` | unavailable stays NULL / plain |
| 54-61 | `seasonality_history_month_count`, `seasonality_complete_year_count`, `downloads_peak_calendar_month`, `downloads_trough_calendar_month`, `downloads_seasonality_amplitude`, `observable_revenue_peak_calendar_month`, `observable_revenue_trough_calendar_month`, `observable_revenue_seasonality_amplitude` | number | `ThemeModelSummary` seasonality fields | unavailable stays NULL / counts and months `0`, amplitudes `0.00%` |
| 62 | `legacy_6m_momentum_score` | number | `ThemeTrendScore.trend_score` as a labeled baseline | NULL remains unavailable / `0.00` |
| 63 | `monetization_observability_status` | text | D: stored candidate distribution and observable-Revenue coverage | unavailable stays NULL / plain |
| 64-65 | `model_policy_version`, `monetization_policy_version` | text | accepted model and monetization typed rows | unavailable stays NULL / plain |
| 66 | `calculated_at` | date-time | accepted monthly typed row timestamp | unavailable stays NULL / `yyyy-MM-dd HH:mm` |
| 67 | `downloads_top_10_product_share` | number | `ThemeMarketStructureMetric.downloads_top_10_product_share` | NULL remains unavailable / `0.00%` |
| 68 | `downloads_product_hhi` | number | `ThemeMarketStructureMetric.downloads_product_hhi` | NULL remains unavailable / `0.0000` |
| 69 | `observable_revenue_top_10_product_share` | number | `ThemeMarketStructureMetric.revenue_usd_top_10_product_share` | NULL remains unavailable / `0.00%` |
| 70 | `observable_revenue_product_hhi` | number | `ThemeMarketStructureMetric.revenue_usd_product_hhi` | NULL remains unavailable / `0.0000` |
| 71 | `top_3_publisher_product_share` | number | `ThemeMarketStructureMetric.top_3_publisher_product_share` | NULL remains unavailable / `0.00%` |
| 72 | `publisher_product_hhi` | number | `ThemeMarketStructureMetric.publisher_product_hhi` | NULL remains unavailable / `0.0000` |
| 73-74 | `downloads_decomposition_complete`, `observable_revenue_decomposition_complete` | checkbox | `ThemeGrowthSourceMetric.downloads_decomposition_complete`, `revenue_usd_decomposition_complete` | NULL remains unavailable / checkbox |
| 75-77 | `downloads_market_new_entry_positive_contribution_share`, `downloads_continuing_positive_contribution_share`, `downloads_top_10_positive_contribution_share` | number | exact `ThemeGrowthSourceMetric` positive-contribution shares | NULL remains unavailable / `0.00%` |
| 78-80 | `observable_revenue_market_new_entry_positive_contribution_share`, `observable_revenue_continuing_positive_contribution_share`, `observable_revenue_top_10_positive_contribution_share` | number | exact `ThemeGrowthSourceMetric.revenue_usd_*_positive_contribution_share` fields | NULL remains unavailable / `0.00%` |

Owning roles are market intelligence, executive publishing, operations, and
analysts.  Stable sort is `scope_name, period_start, game_theme, cadence`.
The latest month is presentation state over the accepted synchronized range;
all prior months remain visible.  Traceability fields include the complete
month-and-theme identity, technical key, model policy version, and
monetization policy version.

Known limitations: publisher fields use the current accepted metadata boundary
and are not historically versioned.  Observable-Revenue candidate labels are
not observed monetization types.  No field is a V2 investment score.

### 3.3 Theme x Sub-genre Fit

Purpose: provide category-fit evidence and migration hypotheses in one table
without confusing the two record identities.  Every record has a required
`record_type` of exactly `category_fit` or `migration_hypothesis`.

Category-fit rows use exactly `ThemeCategoryFitAssessment.identity` from
`theme_category_fit_assessments`; migration rows use exactly
`ThemeMigrationHypothesis.identity` from `theme_migration_hypotheses`.
The `record_type` prefix keeps the two identity shapes separate: category fit
uses `game_subgenre`, while migration uses
`validated_source_game_subgenre` plus `target_observed_game_subgenre`.
Synchronization includes both populations.  Stable sort is
`scope_name ASC, period_start DESC, game_theme ASC, record_type ASC by
subgenre_record_type_display_order, fit_state ASC by
category_fit_state_display_order`; nullable fields sort last.  The
`category_fit_state_display_order` reference applies only to `fit_state`, not
to `record_type`.

| Order | Field | Type | Source / derivation | NULL / formatter |
| ---: | --- | --- | --- | --- |
| 1 | `technical_key` | text | D: record-type-specific accepted identity | required / plain |
| 2 | `record_type` | text | D: category_fit or migration_hypothesis | required / plain |
| 3-7 | `scope_name`, `cadence`, `period_start`, `period_end`, `game_theme` | text, text, date, date, text | accepted child-row identity | unavailable stays NULL / dates `yyyy/MM/dd` |
| 8-17 | `game_subgenre`, `fit_state`, `observation_month_count`, `target_month_product_count`, `target_month_downloads_coverage_count`, `target_month_downloads_sum`, `target_month_observable_revenue_coverage_count`, `target_month_observable_revenue_usd_sum`, `supporting_representative_product_count`, `evidence_limitations` | mixed | exact `ThemeCategoryFitAssessment` fields | NULL remains unavailable / counts `0`, Downloads `1,000.00`, USD `$0.00`, limitations deterministic text |
| 18-24 | `validated_source_game_subgenre`, `target_observed_game_subgenre`, `hypothesis_status`, `supporting_evidence_codes`, `risk_limitation_codes`, `is_validated_fit`, `requires_product_validation` | mixed | exact `ThemeMigrationHypothesis` fields | NULL for category-fit fields; codes deterministic text; booleans remain boolean |
| 25 | `decision_policy_version` | text | exact record-type-specific policy field | unavailable stays NULL / plain |
| 26 | `calculated_at` | date-time | exact record-type-specific child-row timestamp | unavailable stays NULL / `yyyy-MM-dd HH:mm` |

Category-fit ownership is product/R&D, market intelligence, and analysts.
The table also belongs in analyst traceability views.  The latest target month
is the maximum accepted `period_start`; older observations remain evidence.
Migration rows are never described as proven fit.  Multiple source-to-target
hypotheses remain separate rows.

### 3.4 Representative Game Evidence

Purpose: show traceable representative products selected by accepted typed
aggregation rules.  The sole source is `ThemeRepresentativeGame` from
`theme_representative_games`; no raw Sensor Tower JSON or metadata API join is
allowed.

| Order | Field | Type | Source / derivation | NULL / formatter |
| ---: | --- | --- | --- | --- |
| 1 | `technical_key` | text | D: exact `ThemeRepresentativeGame` identity | required / plain |
| 2-8 | `scope_name`, `cadence`, `period_start`, `period_end`, `game_theme`, `evidence_type`, `evidence_rank` | mixed | exact typed identity and evidence fields; this is the managed storage key | unavailable stays NULL / dates `yyyy/MM/dd`, rank `0` |
| 9-10 | `source_app_id`, `unified_app_id` | text | exact typed identifiers for traceability | NULL remains unavailable; not printed in cards / plain |
| 11-16 | `game_name`, `publisher_display_name`, `game_subgenre`, `game_product_model`, `game_art_style`, `game_setting` | text | exact accepted typed metadata on the row | unavailable stays NULL / plain |
| 17-19 | `release_date_ww`, `rank_position`, `previous_rank_position` | date, number, number | exact typed fields | unavailable stays NULL / date `yyyy/MM/dd`, count `0` |
| 20-22 | `downloads`, `previous_downloads`, `downloads_change` | number | exact typed Downloads evidence fields | NULL remains unavailable / `1,000.00` |
| 23-25 | `observable_revenue_usd`, `previous_observable_revenue_usd`, `observable_revenue_usd_change` | number | exact typed `revenue_usd` evidence with business label | NULL remains unavailable / `$0.00` |
| 26-27 | `is_market_new_entry`, `is_theme_entry` | checkbox | exact typed evidence flags | NULL remains unavailable / checkbox |
| 28 | `store_url` | text | D: unavailable; no accepted typed source exposes a store URL | always NULL in Phase A / plain |
| 29 | `source_metadata_limitation` | text | D: typed-row-only metadata limitation | always present / plain |
| 30 | `calculated_at` | date-time | exact typed timestamp | unavailable stays NULL / `yyyy-MM-dd HH:mm` |

Owning roles are market intelligence, product/R&D, executive publishing, and
analysts.  Stable sort is `scope_name ASC, period_start DESC, game_theme ASC,
evidence_type ASC, evidence_rank ASC`.  The latest month can be filtered while
historical evidence remains available.  Complete app-ID lists are never
printed or exposed in logs or notification cards.

The managed key excludes `source_app_id` and `unified_app_id`; those fields are
traceability/display fields only and cannot create duplicate storage identities.

App title, publisher, and dimensions are included only because the accepted
typed row exposes them.  Store URL is explicitly unavailable rather than
joined from a raw API or invented source.

### 3.5 Metric Definitions and Data Quality

Purpose: make business definitions, technical provenance, `NULL` semantics,
and accepted stored coverage evidence visible.  The table has two explicit
record types: `metric_definition` and `data_quality_status`.

`metric_definition` rows are presentation metadata backed by accepted project
contracts.  `data_quality_status` rows derive only from accepted stored quality
and coverage evidence.  Phase A does not invent a DuckDB table.

| Order | Field | Type | Source / derivation | NULL / formatter |
| ---: | --- | --- | --- | --- |
| 1 | `technical_key` | text | D: record-type-specific definition/quality identity | required / plain |
| 2 | `record_type` | text | D: metric_definition or data_quality_status | required / plain |
| 3-12 | `metric_code`, `business_label`, `technical_source_field`, `definition`, `unit`, `source_table_name`, `policy_or_contract_version`, `null_meaning`, `known_limitation`, `role_visibility` | text | `FeishuMetricDefinitionSpec` registry | required for metric_definition; NULL for quality rows / plain |
| 13 | `scope_name` | text | `MonthlyMarketTotal.scope_name` | required for quality rows; NULL for definitions / plain |
| 14 | `cadence` | text | `MonthlyMarketTotal.cadence` | required for quality rows; NULL for definitions / plain |
| 15 | `covered_month_or_range` | date | D: accepted stored period boundary | required when observed; NULL when not observed / `yyyy/MM/dd` |
| 16-18 | `quality_code`, `status`, `affected_source_or_metric` | text | `FEISHU_DATA_QUALITY_STATUS_SPECS` and accepted stored evidence | required for quality rows; NULL for definitions / plain |
| 19-21 | `expected_count`, `observed_count`, `coverage` | number | exact quality formulas from `MonthlyMarketTotal` | NULL is not zero / counts `0`, coverage `0.00%` |
| 22 | `limitation` | text | exact quality specification limitation | required for quality rows; NULL for definitions / plain |
| 23 | `inspected_at` | date-time | `MonthlyMarketTotal.calculated_at` | required when inspected; NULL otherwise / `yyyy-MM-dd HH:mm` |

Owning roles are analysts, market intelligence, executive publishing,
operations, and product/R&D.  Metric-definition identity is exactly
`(record_type, metric_code, policy_or_contract_version)`.  Data-quality
identity is exactly `(record_type, scope_name, cadence,
covered_month_or_range, quality_code)`.  Stable sort is
`record_type ASC, metric_code ASC, quality_code ASC, scope_name ASC,
covered_month_or_range ASC`.  Definitions are not month calculations.
Quality rows expose actual observed coverage and do not imply a fixed
denominator when stored sample counts differ.

## 4. Dashboard contracts

All four dashboards have setup status
`manual_setup_until_verified_api_contract`.  No view-creation, dashboard-
creation, or dashboard-component API is claimed or implemented.

| Dashboard | Audience | Source tables/views | Headline metrics | Required filters | Charts/grouped summaries | Drill-down | Prohibited interpretation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Theme Opportunity Overview | Executive and publishing leadership | Theme Decision Overview; Theme Monthly History | theme count, recommendation and confidence distributions, high-severity risks | month, scope, recommendation, confidence | recommendation, confidence, risk severity | decision -> history -> representative evidence | not Product Greenlight, forecast, or new investment score |
| Market Trend Analysis | Market intelligence and analysts | Theme Monthly History; Metric Definitions and Data Quality | Downloads, observable Revenue (USD), coverage, concentration, lifecycle, seasonality | scope, month range, theme, coverage | monthly metrics, growth-source decomposition, concentration, lifecycle/seasonality | history -> evidence -> definitions/quality | legacy 6M Momentum is not a V2 investment score or forecast |
| Theme x Category Opportunity | Product and R&D | Theme x Sub-genre Fit; Representative Game Evidence | fit counts, migration hypothesis count, Downloads and observable-Revenue coverage | month, theme, Game Sub-genre, record type, fit state | fit states, source-to-target hypotheses, limitations | fit -> representative evidence | migration is not proven fit or Product Greenlight |
| Project and Launch Window | Operations, product, and publishing | Theme Decision Overview; Theme Monthly History | T+1/T+2/T+3 evidence state, confidence, reason, risk | month, scope, theme, recommendation, confidence | horizon states, reasons, risk severity by theme/month | decision -> history -> definitions/quality | T+1/T+2/T+3 are not forecasts or a launch approval |

## 5. Role-view contracts

A role view is a presentation contract, not a new data calculation.  Hidden
technical fields may remain available to analysts for traceability but are not
required in business-facing role views.

| Role key | Source table | Visible fields | Required filters | Required sort | Groupings | Drill-down path | Hidden technical fields | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `executive_publishing` | Theme Decision Overview | `period_start`, `game_theme`, `recommendation`, `primary_reason_code`, `next_validation_action_code`, `confidence`, `market_size_band`, `growth_quality_state`, `competitive_structure_risk_band`, `category_fit_summary`, `highest_risk_severity`, `high_severity_risk_count`, `t_plus_1_evidence_state`, `t_plus_2_evidence_state`, `t_plus_3_evidence_state` | `is_latest_month`, `scope_name`, `recommendation` | `recommendation` ASC by `recommendation_display_order`, `confidence` DESC by `confidence_display_order`, `game_theme` ASC | `recommendation`, `confidence`, `highest_risk_severity` | overview -> history -> representative evidence | `technical_key`, `source_policy_references`, `decision_policy_version`, `scope_name`, `cadence`, `period_end` | theme exploration only; no Product Greenlight or forecast |
| `market_intelligence` | Theme Monthly History | `period_start`, `game_theme`, `product_count`, `product_share`, `downloads_sum`, `downloads_share`, `observable_revenue_usd_sum`, `observable_revenue_share`, `has_previous_month`, `market_new_entry_count`, `market_new_entry_share`, `theme_entry_count`, `theme_exit_count`, `continuing_theme_product_count`, `top_100_turnover_rate`, `top_500_turnover_rate`, `downloads_current_coverage_count`, `downloads_current_sum`, `downloads_mom_growth_rate`, `downloads_market_new_entry_share_of_current`, `downloads_continuing_contribution`, `downloads_theme_entry_contribution`, `downloads_theme_exit_contribution`, `observable_revenue_current_coverage_count`, `observable_revenue_current_sum`, `observable_revenue_mom_growth_rate`, `observable_revenue_market_new_entry_share_of_current`, `observable_revenue_continuing_contribution`, `observable_revenue_theme_entry_contribution`, `observable_revenue_theme_exit_contribution`, `lifecycle_stage`, `direction_6m`, `direction_12m`, `direction_36m`, `stability_band_6m`, `stability_band_12m`, `stability_band_36m`, `seasonality_history_month_count`, `seasonality_complete_year_count`, `downloads_peak_calendar_month`, `downloads_trough_calendar_month`, `downloads_seasonality_amplitude`, `observable_revenue_peak_calendar_month`, `observable_revenue_trough_calendar_month`, `observable_revenue_seasonality_amplitude`, `legacy_6m_momentum_score` | `scope_name`, `period_start`, `game_theme` | `period_start` DESC, `game_theme` ASC | `period_start`, `game_theme`, `lifecycle_stage` | history -> evidence -> metric/quality | `technical_key`, `cadence`, `period_end`, `model_policy_version`, `monetization_policy_version` | legacy 6M Momentum is baseline; NULL is not zero |
| `product_rd` | Theme x Sub-genre Fit | `period_start`, `game_theme`, `record_type`, `game_subgenre`, `fit_state`, `observation_month_count`, `target_month_product_count`, `validated_source_game_subgenre`, `target_observed_game_subgenre`, `hypothesis_status`, `supporting_evidence_codes`, `risk_limitation_codes`, `requires_product_validation` | `period_start`, `game_theme`, `record_type`, `game_subgenre` | `record_type` ASC by `subgenre_record_type_display_order`, `fit_state` ASC by `category_fit_state_display_order`, `game_theme` ASC, `game_subgenre` ASC, `validated_source_game_subgenre` ASC, `target_observed_game_subgenre` ASC; NULL last | `record_type`, `fit_state`, `hypothesis_status` | fit -> representative evidence -> history | `technical_key`, `scope_name`, `cadence`, `period_end`, `decision_policy_version` | migration requires product validation |
| `operations` | Theme Decision Overview | `period_start`, `game_theme`, `recommendation`, `next_validation_action_code`, `confidence`, `t_plus_1_evidence_state`, `t_plus_1_confidence`, `t_plus_2_evidence_state`, `t_plus_2_confidence`, `t_plus_3_evidence_state`, `t_plus_3_confidence`, `risk_codes`, `highest_risk_severity`, `high_severity_risk_count` | `is_latest_month`, `scope_name`, `confidence`, `highest_risk_severity` | `period_start` DESC, `highest_risk_severity` ASC by `risk_severity_display_order`, `game_theme` ASC; NULL last for risk severity | `t_plus_1_evidence_state`, `t_plus_2_evidence_state`, `t_plus_3_evidence_state`, `highest_risk_severity` | overview -> history -> metric/quality | `technical_key`, `source_policy_references`, `decision_policy_version`, `cadence`, `period_end` | evidence does not decide launch timing or Greenlight |
| `analyst` | Metric Definitions and Data Quality | `record_type`, `metric_code`, `business_label`, `technical_source_field`, `definition`, `unit`, `source_table_name`, `policy_or_contract_version`, `null_meaning`, `known_limitation`, `role_visibility`, `scope_name`, `cadence`, `covered_month_or_range`, `quality_code`, `status`, `expected_count`, `observed_count`, `coverage`, `inspected_at` | `record_type`, `scope_name`, `covered_month_or_range`, `status` | `record_type` ASC, `metric_code` ASC, `quality_code` ASC, `covered_month_or_range` ASC | `record_type`, `source_table_name`, `status` | definitions/quality -> history -> decision | `technical_key` | traceability and quality evidence is not recalculation |

## 6. Monthly notification-card contract

The delivery pattern is one interactive summary card sent to multiple
configured chat IDs, with a summary section, distributions, selected bounded
attention items, and one button linking to the configured business surface.
This contract freezes the product pattern only; the card implementation status
is `reference_pattern_not_yet_implemented`.

The single card key is `monthly_theme_opportunity_summary`.  Its source is
Theme Decision Overview.  The card contains:

- target month;
- `WW Puzzle/Tabletop selected Top-N sample (cap 1000)` scope statement;
- total theme count;
- recommendation distribution;
- confidence distribution;
- `prioritize_validation_count`;
- `deprioritized_count`;
- count of themes with high-severity risks;
- a bounded deterministic attention list built only from existing DECISION-001
  fields;
- one button using the configured presentation URL; and
- generated timestamp.

Attention items are included only when the row is from the latest accepted
`period_start` and its existing `recommendation` is
`prioritize_validation`, `selective_validation`, or `small_experiment`, or
its scalar `high_severity_risk_count` is greater than zero.  The list is
capped at five items.  Sorting is exactly `recommendation` ASC by
`recommendation_display_order`, `confidence` DESC by `confidence_display_order`
(high first), `highest_risk_severity` ASC by `risk_severity_display_order`, and
`game_theme` ASC.  Serialized `risk_severities` is not used for filtering or
sorting.  No new score selects attention items.  The URL comes from
`APP_FEISHU_V2_PRESENTATION_URL`; it is never constructed from or logged with
a secret app token.

## 7. Future multi-table configuration contract

Phase B adds nine raw optional `AppConfig` inputs for these names and a
dedicated typed, config-aware builder for future live/dry-run delivery
operations.  General bootstrap remains valid with all V2 values absent.  The
credential-free
`plan-feishu-v2 --plan-only` path does not instantiate `AppConfig`, read `.env`,
YAML, environment values, credentials, identifiers, URLs, or chat IDs.

| Configuration key | Purpose | Classification |
| --- | --- | --- |
| `APP_FEISHU_V2_DECISION_TABLE_ID` | Decision Overview table ID | sensitive identifier |
| `APP_FEISHU_V2_MONTHLY_HISTORY_TABLE_ID` | Monthly History table ID | sensitive identifier |
| `APP_FEISHU_V2_SUBGENRE_FIT_TABLE_ID` | Theme x Sub-genre Fit table ID | sensitive identifier |
| `APP_FEISHU_V2_REPRESENTATIVE_GAME_TABLE_ID` | Representative Game Evidence table ID | sensitive identifier |
| `APP_FEISHU_V2_METRIC_DATA_QUALITY_TABLE_ID` | Metric Definitions and Data Quality table ID | sensitive identifier |
| `APP_FEISHU_V2_ROLE_VIEW_IDS` | Optional structured role-view IDs | sensitive identifier |
| `APP_FEISHU_V2_PRESENTATION_URL` | Business-surface URL for navigation | non-secret configuration |
| `APP_FEISHU_V2_CHAT_IDS` | Comma-separated or structured multiple chat IDs | sensitive identifier |
| `APP_FEISHU_V2_WRITE_BATCH_SIZE` | Operational record-write batch size | non-secret configuration; default `100` |

Existing shared Feishu credentials and the existing Bitable app token remain
the credential boundary.  They are reused and not duplicated or replaced by
Phase B.  Table IDs are required only by the config-aware builder, are
`tbl`-prefixed, and are absent from representations and diagnostics.  Role
views accept an exact JSON object with the five frozen role keys and
`vew`-prefixed supplied values, while YAML/direct structured mappings are
accepted at the dedicated builder.  Duplicate keys are rejected at every
supported public JSON entrypoint.  Chat IDs are optional comma-separated or
structured sequence values that are trimmed, de-duplicated only by rejection,
and kept in first-seen order.  Presentation URLs are optional absolute
`https` URLs without userinfo or the configured Bitable token.
Secrets, sensitive identifiers, and URLs are never printed in logs.  The
operational default `100` is a project batch size; an omitted or explicit
`NULL` batch value uses that default.  It is not claimed to be a Feishu API
maximum.

## 8. API-support matrix

The registry freezes capability status without inventing deferred endpoints or
payloads.

| Status | Capability |
| --- | --- |
| Already verified in the current repository | tenant-token authentication; paginated field listing; paginated table-level record listing; field creation for current verified types; batch record creation; batch record update |
| Observed delivery pattern but not yet accepted here | interactive message sending; multiple chat recipients; multi-select record values; hyperlink record values; field-option color updates |
| Manual configuration or API-deferred | view creation; dashboard creation; dashboard component creation; automated color updates; record deletion; stale-record deletion |

The current typed, secret-safe Feishu client and deterministic reconciliation
contracts remain authoritative.  This matrix describes API support and does not
state that the accepted manual role-view or dashboard configuration is absent;
the current presentation state is recorded in the D3B2/D4C section below. No
deferred capability is represented as an implemented Phase A operation.

## 9. Reference-pattern boundary and Phase A status

The supplied `daily-newgames-fetcher` reference informed only delivery
patterns: shared tenant-token authentication, paginated Bitable reads,
100-record batch creation, multiple chat IDs, one interactive summary card,
summary/distribution sections, a business-surface button, separate option
initialization, and secret naming through workflow configuration.

The contract explicitly rejects raw requests inside business logic, broad or
silent exception handling, secrets or tokens in URLs or logs, one-table-only
assumptions, direct Sensor Tower-to-Feishu synchronization, application-ID
cache files, keyword classification, ghost-application filtering, automatic
option mutation in the main workflow, scheduling, and local JSON persistence.

FEISHU-004 Phase A is accepted and complete: it freezes the V2
business-delivery contract and pure immutable registry.  Phase B adds the
immutable `FeishuV2TableTargets`, `FeishuV2RoleViewTargets`, and
`FeishuV2DeliveryConfig` models plus the pure
`build_feishu_v2_schema_plan()` / `validate_feishu_v2_schema_plan()` boundary.
All public V2 construction paths convert structured validation failures into a
generic `FeishuConfigurationError`; identifiers, credentials, URLs, chat IDs,
and supplied values are absent from exception strings, representations, and
serializations.  The five physical table targets must be pairwise distinct.
Role-view JSON may be absent or empty, but an explicitly present role value must
be a non-empty `vew...` string.  Presentation URLs require absolute HTTPS
without userinfo, a valid urllib port, and bounded percent-decoding checks for
the shared Bitable token.  V2 environment values are retained as raw optional
settings during ordinary `AppConfig` bootstrap and validated only by the
dedicated delivery builder; the default write batch size remains `100`.

The plan is deterministic metadata only: it reports 191 logical fields, 5
required existing-primary Text bindings, 186 non-primary fields, 186 supported
non-primary fields, and zero unsupported schema fields across the five tables.
Each table also carries the exact Phase A immutable identity-spec tuple and
`fail_before_write` stale-record policy.  Unsupported capability codes are
derived from a machine-readable, exactly-once coverage of the Phase A
`api_support_matrix`, rather than from a second capability list.  The plan
preserves the exact dashboard status
`manual_setup_until_verified_api_contract` and notification-card status
`reference_pattern_not_yet_implemented`, and plan-only output includes sanitized
per-table counts, capability count, stale-policy summary, and those statuses.
It has no request payloads, records, IDs, tokens, URLs, timestamps, or file,
database, network, credential, or configuration access.  The only Phase B CLI
operation is `python -m src plan-feishu-v2 --plan-only`; without the flag, live
V2 operations fail with a sanitized not-implemented message.

The Phase B capability statements above describe the Phase B boundary: role
views and dashboards were manual/deferred there, and field-option colors,
multi-select values, hyperlinks, interactive cards, synchronization, and
automation were outside that phase.  The accepted D3B2/D4C production and
presentation state is recorded below.  Record deletion and stale-record
deletion remain unsupported with stable deferred capability codes.  No live
Feishu request occurs in Phase B; existing FEISHU-001 through FEISHU-003
behavior and this contract remain unchanged.  The stable Phase B capability
codes are `role_views`, `dashboards`, `interactive_cards`,
`field_option_colors`, `multi_select_values`, `hyperlink_values`,
`record_deletion`, and `stale_record_deletion`.
AUTOMATION-001 remains paused.

## FEISHU-004 Phase C1 pure business-record projection

Phase B is accepted and complete.  Phase C1 adds the pure
`FeishuV2ProjectionSources` typed source bundle and projects accepted stored
typed rows into exactly the five canonical `FEISHU004_V1` business-record
populations, in registry/schema-plan order.  It does not create fields, read
or write Feishu records, build HTTP payloads, reconcile current records, load
configuration, access environment/YAML/`.env`, access DuckDB or Parquet, make
network requests, or instantiate a Feishu client.  Phase C2 is the pure
existing-record reconciliation stage; live delivery is still deferred and
AUTOMATION-001 remains paused.

The managed-key contract is frozen at version `ctta:v2` with the exact shape
`ctta:v2:<canonical_table_key>:<64-lowercase-hex-sha256>`.  The digest covers a
compact UTF-8 JSON identity document containing `FEISHU004_V1`, the canonical
table key, the applicable record type or `null`, the exact identity-field names
in frozen order, and type-tagged normalized identity values.  JSON uses
`ensure_ascii=False` and compact separators.  Identity strings and raw labels
remain exact; `StrEnum` values use `.value`, dates use ISO `YYYY-MM-DD`,
integers retain exact decimal values, booleans remain JSON booleans, and NULL
identity values are rejected.  Input tuple order cannot change record order or
keys; non-identity evidence cannot change keys.

Projected fields use the Phase A logical types `text`, `number`, `date`,
`date-time`, and `checkbox`.  None remains None, zero and false remain their
observed values, dates become UTC-midnight epoch milliseconds, and aware
date-times become exact-instant epoch milliseconds.  Tuple/list presentation
fields use compact UTF-8 JSON-array text with accepted order preserved unless
the registry requires child-identity ordering; unavailable evidence is NULL,
not `[]`.  Monetization observability is a compact JSON object with the frozen
stored-count key order and makes no observed monetization-type claim.

Theme Monthly History is anchored by `ThemeMonthlyMetric`: every anchor row is
preserved, optional market-structure, growth, model, legacy-score, and
monetization rows are exact-identity left joins, and missing optional evidence
remains NULL.  Monthly totals must exactly cover the anchor periods.  The
metric/data-quality table emits exactly 32 metric-definition rows plus four
quality rows per supplied `MonthlyMarketTotal`; quality coverage is NULL for a
zero expected count and otherwise uses observed divided by expected with the
frozen complete/partial/unavailable statuses.  The projection consumes the
authoritative business registry and Phase B schema plan and does not reproduce
the 191-field list.

## FEISHU-004 Phase C2 pure existing-record reconciliation planning

Phase C2 consumes one immutable `FeishuV2ExistingTableSnapshot` per canonical
table.  Each snapshot carries the observed primary Text binding and already
supplied typed `FeishuSyncRecord` objects; it does not parse raw HTTP
responses.  The primary value is normalized first with the accepted shared
Text normalizer.  Blank primary values are preserved and counted as
`unmanaged_blank`; nonblank values outside the `ctta:v2:` namespace, including
legacy `ctta:v1` values, are preserved and counted as `unmanaged_nonblank`.
Only an exact current-table `ctta:v2` key is managed.  Invalid V2 namespace
values and valid V2 keys for another canonical table fail with sanitized
integrity errors.

Managed records normalize every canonical Phase B non-primary field in schema
order.  The existing FEISHU-003 normalizers remain authoritative: numeric
strings such as `"1"` and `"1.50"` compare compatibly with canonical numbers,
text response shapes remain supported, NULL stays NULL, and zero and false
remain observed values.  Extra manual fields on an existing record are
ignored.  A missing desired managed key produces a create action; one exact
match with equal normalized fields is unchanged; and a differing canonical
field produces an update action in desired-record order.  Update mappings
contain only changed canonical fields in Phase B order, exclude
`technical_key`, and retain an explicit `None` when a non-NULL observed value
must be cleared.

Current-table duplicate managed keys and stale managed records are counted and
block the table under the exact `fail_before_write` policy.  The plan never
deletes stale rows, and unmanaged rows remain outside managed accounting.
`require_feishu_v2_reconciliation_safe_to_apply()` is a pure aggregate safety
gate that rejects duplicate or stale blockers before any future write.  The
complete plan accepts snapshots in any response order, emits the five table
plans in canonical order, and reports deterministic desired/current/managed,
unmanaged, duplicate, stale, create, update, unchanged, changed-field, and
blocked-table counts.

Phase C2 performs no payload serialization, network request, configuration or
environment access, live record read, Feishu write, field creation, DuckDB or
Parquet access, deletion, view/dashboard/card setup, or automation.  The next
phase remains live field/record preflight followed by explicitly authorized
synchronization; AUTOMATION-001 remains paused.

## FEISHU-004 Phase D1 read-only stored-evidence projection

Phase C2 is accepted and complete.  Phase D1 adds the typed
`FeishuV2StoredProjectionRequest` boundary and a read-only stored-evidence
workflow for the five canonical business tables.  The request requires an
explicit non-empty analytical scope, inclusive completed natural-month history
boundaries, an in-range completed decision month, and a database path only for
non-plan execution.  Existing month/range validation helpers remain the
authoritative calendar boundary.

Plan-only execution is deterministic and access-free: it validates the
request, reports contract version `FEISHU004_V1`, managed-key version
`ctta:v2`, configured-scope state, history range/count, decision month, and
the five canonical table keys, and reports configuration, credentials,
database, network, and file writes as unused.  It does not load `AppConfig`,
environment/YAML/`.env`, check a database path, construct a repository, or
access Feishu.

Read-only execution requires an existing schema-v9 DuckDB file, opens it only
through `DuckDBRepository.open_read_only()`, verifies the schema without
initialization or migration, and reads only the thirteen accepted typed
families.  History loading accepts MonthlyMarketTotal,
ThemeMonthlyMetric, ThemeMarketStructureMetric, ThemeGrowthSourceMetric,
ThemeModelSummary, ThemeTrendScore,
ThemeMonetizationObservabilityMetric, and ThemeRepresentativeGame rows across
the requested range.  Decision loading accepts ThemeDecisionSummary,
ThemeLaunchWindowAssessment, ThemeDecisionRisk, ThemeCategoryFitAssessment,
and ThemeMigrationHypothesis rows for the exact decision month.  Raw
snapshots, ThemeDimensionMonthlyMetric, metadata, future expansion, and
recalculation are excluded.  Scope, monthly cadence, natural-month range,
duplicate typed identities, anchor-period matching, and decision-child
boundaries are validated before C1 projection.

The workflow constructs one `FeishuV2ProjectionSources` bundle and delegates
all five-table projection and validation to Phase C1.  It preserves typed
NULL/zero/false values, optional C1 left joins, and all in-range
representative evidence.  D1 writes no DuckDB, schema, Parquet, file,
payload, reconciliation, Feishu field, or Feishu record state.  Result
representations expose only versions, month counts, source-family counts,
five projected-table counts, total records, schema/verification state, and
read-only state.  D1 is accepted and complete; the next live step is the
explicitly authorized D2A read-only Feishu field/record-count preflight.  No
payload or synchronization operation is included, and AUTOMATION-001 remains
paused.

## FEISHU-004 Phase D2A live read-only field and record-count acceptance

The D2A live read-only acceptance passed on 2026-08-24.  All five canonical
tables were accessible, each had exactly one valid primary Text field, and
the sanitized aggregate state was `desired_non_primary_field_count=186`,
`compatible_existing_count=0`, `missing_field_count=186`,
`incompatible_field_count=0`, `safe_for_provisioning=true`, and
`write_operations=0`.  Five unmanaged blank default rows existed in each
table, for 25 rows total; they remain outside D3A1 and were not modified.

The local D2A implementation and its focused mock/regression tests remain
part of the repository.  No credentials, target identifiers, record IDs,
managed keys, or raw values are recorded here.

The implementation provides `python -m src inspect-feishu-v2 --read-only`.
It uses the validated `FeishuV2DeliveryConfig` table targets in Phase A order,
builds the Phase B schema plan once, authenticates one Feishu client once, and
performs one logical field-list GET and one logical record-list GET for each
of the five canonical tables when live configuration is available.  Pagination
is handled by the existing client: only the authentication request is POST,
all Bitable inspection operations are GET-only, and the workflow performs
zero writes.

For each table D2A discovers the existing primary field from the live field
list and requires exactly one primary with Text API type `1`.  Its live name
is retained only for the subsequent count-only record inspection; the primary
is never created, renamed, or updated.  The live non-primary fields are
compared with the Phase B table plan through the existing pure schema-plan
helper.  Missing and incompatible fields are reported as counts without
mutation, and the full missing list is not printed.

The record reader discards cell values immediately.  No primary values,
managed keys, themes, categories, record IDs, reconciliation plan, or
record-write payload appears in the D2A result or normal summary.  Public
output contains only canonical table keys, field/schema counts, primary and
readiness states, record/page counts, primary-value presence counts, and
sanitized blocker/provisioning state including `write_operations=0`.  Phase
D3A1 may perform only the separate local/mock field-provisioning workflow
described below.  The D3B2 and D4C accepted production delivery is described
below; Phase D2A itself remained read-only, while deletion and the monthly card
remain deferred and AUTOMATION-001 remains paused.

## FEISHU-004 Phase D3A1 local five-table field provisioning

D3A1 adds a dedicated `python -m src provision-feishu-v2` boundary for
field-schema planning and explicitly gated apply behavior.  The workflow
builds the Phase B plan once, authenticates one client once, performs the
complete five-table field preflight in canonical order, reuses the verified
FEISHU-002 field compatibility and payload contracts, and never creates the
existing primary field or the logical technical key.  Dry-run performs five
logical field-list operations and zero writes.  Apply requires an exact
`--expected-missing-field-count` confirmation after preflight, creates only
currently missing fields in Phase B display order, uses the operational
0.5-second default delay only between successful creates, and rereads all
five tables before reporting success.

The public plan/result models and normal CLI output contain only canonical
keys, sanitized counts, readiness/blocker state, and operation counts.  A
partial apply stops immediately with successful-count/current-table metadata
and instructs the caller to rerun dry-run before a later apply.  No rollback,
record read/write, reconciliation, payload generation, deletion, view,
dashboard, card, option-color, or automation operation is included.  D3A1 is
a local implementation validated with injected mock transports; D3A2 records
the separately authorized live field-provisioning acceptance below.
AUTOMATION-001 remains paused.

## FEISHU-004 Phase D3A2 real production field-provisioning acceptance

The authorized D3A2 field-provisioning acceptance passed on 2026-08-25 under
`FEISHU004_V1`. All five canonical business tables were accessible and all five
Primary Text bindings were valid. Apply started with 5 live fields, targeted
186 non-primary fields, created 186 fields, and ended with 191 live fields.
Final reconciliation reported `compatible=186`, `missing=0`, and
`incompatible=0`; all 5 tables were schema-ready and 0 were blocked. Apply
reported `write_operations=186` and `record_operations=0`. The post-apply
read-only dry-run reported `create_operations=0`, `record_operations=0`, and
exit code `0`.

At the historical D3A2 boundary, the logical `technical_key` continued to bind
the existing Primary Text field in each table and was not created as a normal
field. Field provisioning did not modify DuckDB or Parquet, and the local
worktree was clean after Apply and verification. No business-record
synchronization was part of the D3A2 acceptance; the subsequent D3B2 and D4C
production acceptance is recorded below. This records execution status only
and does not change the `FEISHU004_V1` field contract.

## FEISHU-004 Phase D3B2 real production business-record synchronization acceptance

The real production Apply completed successfully for the five canonical
`FEISHU004_V1` business tables. It created 24,659 managed records using 249
record-write requests. Final reconciliation reported `Create=0`, `Update=0`,
`Unchanged=24,659`, stale managed records 0, duplicate managed keys 0, blocked
tables 0, and delete operations 0. The DuckDB SHA remained unchanged, no WAL
remained, and the worktree remained clean.

The accepted managed-record populations are 59 for
`theme_decision_overview`, 2,153 for `theme_monthly_history`, 743 for
`theme_subgenre_fit`, 21,528 for `representative_game_evidence`, and 176 for
`metric_definitions_data_quality`, totaling 24,659. The current live state has
0 unmanaged blank records and 0 unmanaged nonblank records. Twenty-five
unmanaged blank records were observed at the D3B2 record-Apply acceptance
boundary; the later D4C pre-migration live read reported 0 unmanaged blank
records. No FEISHU-004 workflow reported a delete operation, and no delete
support exists.

## FEISHU-004 Phase D4C readable Primary Text migration acceptance

Migration/storage-layout version is `FEISHU004_PRIMARY_DISPLAY_V1`; the
analytical/business contract remains `FEISHU004_V1`. The managed-key format
remains `ctta:v2:<canonical_table_key>:<64-character lowercase SHA-256>`.
The unique live Primary Text field is dynamically detected, is named `记录名称`,
and stores a deterministic business-readable record name. The normal
non-primary Text field `technical_key` stores the full managed key. No
Primary-field switching API was used; existing Record IDs were updated in
place.

The current physical layout has 191 FEISHU004_V1 logical fields, 186 normal
business non-primary fields from the frozen contract, five additional physical
`technical_key` storage fields, and 196 physical fields across the five tables.
The migration production Apply created 5 normal `technical_key` fields and
updated 24,659 existing records in place using 249 record-write requests. It
created 0 business records and deleted 0 records. Final legacy managed count
was 0, migrated managed count was 24,659, copied-key/title-pending count was 0,
title drift was 0, invalid was 0, conflict was 0, and duplicate managed-key
count was 0. Final planned field creates and record updates were both 0, final
unchanged was 24,659, and the safety gate passed.

### Post-migration and post-rename no-op acceptance

Both real read-only checks completed successfully after the Primary Text field
was renamed to `记录名称`. The migration no-op Dry-run exited 0 with 5 Primary
Text fields, 5 compatible `technical_key` fields, 0 missing fields, 24,659
migrated managed records, 0 legacy managed records, 0 title drift, 0 planned
field creates, 0 planned record updates, 24,659 unchanged, 0 field writes, 0
record writes, 0 deletes, and a passed safety gate.

The normal `sync-feishu-v2 --dry-run` exited 0 with desired/current/managed
counts of 24,659, `Create=0`, `Update=0`, `Unchanged=24,659`, unmanaged
blank/nonblank counts of 0/0, invalid keys 0, stale managed records 0,
duplicate managed keys 0, blocked tables 0, field writes 0, record writes 0,
deletes 0, and a passed safety gate.

### Feishu presentation state and remaining scope

Five Chinese business role views are configured and four business dashboards
are present. The five Primary Text fields are named `记录名称`.
`technical_key` remains visible in the five default Grid maintenance views and
is hidden from all accepted non-Grid role views and dashboard table views. The
accepted exported Base snapshot contained 196 physical fields and 24,659
records.

Final dashboard business-readability refinement remains pending, as does the
monthly group/notification card. AUTOMATION-001 remains paused. FEISHU-004 is
not yet the completed 8/9 milestone; formal merged milestones remain 7/9 and
practical implementation progress is approximately 99%. Final PR acceptance
and merge remain.

### D4C1A validation history

D4C1A integrated code validation recorded `python -m pytest -q`: 1,020 passed,
3 warnings, exit 0; Ruff exit 0; mypy exit 0; compileall exit 0; migration CLI
help exit 0; normal sync CLI help exit 0; and diff-check exit 0. No real Feishu
operation occurred during development validation. Real production operations
and read-only acceptance happened later in ordinary Windows PowerShell. The
full test suite was not rerun for this documentation-only task.

Local fact verification recorded an unchanged DuckDB SHA, no WAL, and a clean
final worktree. A temporary untracked local artifact was kept outside the
repository and is not part of this documentation.

## 10. FEISHU-004 Phase A acceptance-correction freeze

The acceptance-correction contract version is `FEISHU004_V1`.  The only
logical types are `text`, `number`, `date`, `date-time`, and `checkbox`.
`datetime` is not a contract type.  Date values use `yyyy/MM/dd`; date-time
values use `yyyy-MM-dd HH:mm`.  Presentation formatters are the existing
`field_schema` constants and have these exact business meanings:

| Business value | Formatter |
| --- | --- |
| Counts and ranks | `0` |
| Ordinary numeric values | `0.00` |
| Absolute Downloads | `1,000.00` |
| Ratios and shares | `0.00%` |
| Absolute observable Revenue (USD) | `$0.00` |

The six contribution fields are absolute amounts, not percentages:
Downloads contributions use `1,000.00`, and observable-Revenue contributions
use `$0.00`.  Only fields explicitly named as shares, rates, ratios, or
coverage use `0.00%`.

### 10.1 Traceability and source registries

Every presentation field has an immutable record-type-aware source
specification.  A source specification is either an exact field from the
declared typed source table or a named stable derivation code.  The pure-memory
source registry is generated from `dataclasses.fields` for every typed source
model, and includes the presentation metadata registry as its separate source
family.  A field source is rejected when its table, field, model, record-type
mapping, or derivation code is not declared by the contract.  Raw Sensor Tower,
metadata, HTTP, and invented foreign-model fields are never valid sources.

Stable sort fields, latest-month fields, visible fields, hidden technical
fields, required filters, groupings, drill-down targets, and notification
attention fields are all validated against their owning table schemas.  Sort
orders use `native_value_order`, `subgenre_record_type_display_order`,
`quality_record_type_display_order`, `recommendation_display_order`,
`confidence_display_order`, `risk_severity_display_order`,
`launch_horizon_display_order`, and `category_fit_state_display_order` only
where the field domain permits them.  Every sort has explicit
`null_placement`; non-NULL identity fields use `not_applicable`, and nullable
dual-type fields use `last`.  A list-valued text serialization cannot use a
scalar enum order.

Every derivation source specification also freezes tuple-valued
`source_fields` and key/value `parameters`.  The validator rejects missing or
wrong fields, unsupported parameters, wrong source tables, wrong record types,
and wrong launch horizons.  T+1, T+2, and T+3 fields use
`horizon_months=1`, `2`, and `3` respectively.  Technical keys use the exact
identity fields; risk serialization, scalar risk fields, latest flags, source
policy references, monetization status, and quality counts/coverage/status
each declare their exact typed inputs.

### 10.2 Identity and history invariants

The Overview identity is exactly `ThemeDecisionSummary.identity`:
`(scope_name, cadence, period_start, period_end, game_theme)`.  Launch-window
and normalized-risk child identities are not appended to that managed key.
Representative evidence uses exactly the seven storage identity fields
`(scope_name, cadence, period_start, period_end, game_theme, evidence_type,
evidence_rank)`; source and unified app IDs are traceability fields only.
Category-fit and migration rows remain separate record types with identities
`(record_type, scope_name, cadence, period_start, period_end, game_theme,
game_subgenre)` and `(record_type, scope_name, cadence, period_start,
period_end, game_theme, validated_source_game_subgenre,
target_observed_game_subgenre)`.  Metric-definition identity is
`(record_type, metric_code, policy_or_contract_version)`.  Data-quality identity
is `(record_type, scope_name, cadence, covered_month_or_range, quality_code)`.

`theme_metrics` from `theme_monthly_metrics` is the Theme Monthly History
population anchor.  Every accepted anchor row produces one history row.  The
other accepted source families are exact-identity left joins; missing optional
evidence remains NULL and does not remove the anchor row.  Each source family
retains separate `calculated_at` timestamp provenance.

### 10.3 Metric-definition registry

`FEISHU_METRIC_DEFINITION_SPECS` contains exactly 32 stable metric codes.  Each
entry has a business label, exact definition, typed source table and source
fields, unit, `FEISHU004_V1` policy version, NULL meaning, known limitation,
and an immutable `role_visibility` tuple.  The frozen code set is:

`recommendation`, `confidence`, `market_size_band`,
`growth_quality_state`, `competitive_structure_risk_band`,
`category_fit_summary`, `launch_window_evidence_state`, `risk_code`,
`risk_severity`, `product_count`, `product_share`, `downloads_sum`,
`downloads_share`, `observable_revenue_usd_sum`, `observable_revenue_share`,
`downloads_product_hhi`, `observable_revenue_product_hhi`,
`publisher_product_hhi`, `market_new_entry_share`, `top_500_turnover_rate`,
`downloads_top_10_positive_contribution_share`,
`observable_revenue_top_10_positive_contribution_share`, `lifecycle_stage`,
`stability_band_12m`, `downloads_seasonality_amplitude`,
`observable_revenue_seasonality_amplitude`, `legacy_6m_momentum_score`,
`snapshot_count`, `theme_present_count`, `metadata_coverage_count`,
`units_absolute_coverage_count`, and `revenue_absolute_coverage_count`.

The registry has no composite investment score.  `legacy_6m_momentum_score`
is only the clearly labeled historical `ThemeTrendScore.trend_score` baseline.

### 10.4 Quality and decision-display invariants

The four quality codes and their stored-count formulas are fixed:

| Quality code | Expected count | Observed count |
| --- | --- | --- |
| `theme_classification_coverage` | `MonthlyMarketTotal.snapshot_count` | `theme_present_count` |
| `metadata_coverage` | `MonthlyMarketTotal.snapshot_count` | `metadata_coverage_count` |
| `downloads_coverage` | `MonthlyMarketTotal.snapshot_count` | `units_absolute_coverage_count` |
| `observable_revenue_coverage` | `MonthlyMarketTotal.snapshot_count` | `revenue_absolute_coverage_count` |

Counts must satisfy `0 <= observed_count <= expected_count`.  Coverage is
NULL when `expected_count == 0`, otherwise it is
`observed_count / expected_count`.  Status rules are exact: `complete` means
`expected_count > 0 and observed_count == expected_count`; `partial` means
`expected_count > 0 and 0 < observed_count < expected_count`; and
`unavailable` means `observed_count == 0`.  `not_applicable` is not an
emitted status.  The selected Top-N cap of `1000` is a source-sample
limitation and is never substituted as a coverage denominator.

Risk severity is reported by theme and month.  It is not assigned by launch
horizon.  Launch horizons expose evidence state, confidence, and reason only.
Display orders are deterministic: recommendation policy order, confidence
display order, risk-severity display order, launch-horizon order, and
category-fit-state order, as applicable; no new score is introduced.

The notification card field registry is exact:
`target_month`, `scope_statement`, `total_theme_count`,
`recommendation_distribution`, `confidence_distribution`,
`prioritize_validation_count`, `deprioritized_count`,
`high_severity_risk_theme_count`, `attention_items`, `presentation_url`, and
`generated_at`.  Each field declares its source table, source fields,
aggregation/derivation, and NULL behavior.  The notification attention list
uses only existing decision fields, includes latest-period rows meeting the
frozen recommendation-or-`high_severity_risk_count > 0` rule, is capped at
five items, and uses the frozen recommendation/confidence/highest-risk/theme
sort tuple.  It does not calculate or persist a new ranking score.

All five managed tables use the exact stale-record policy
`fail_before_write`.  A future dry-run must report sanitized stale counts;
apply mode must fail before its first write when stale managed rows exist.
The contract does not authorize silent retain, silent delete, or runtime
stale-row behavior; deletion remains deferred.

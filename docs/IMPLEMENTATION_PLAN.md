# Implementation Plan

This plan describes the completed technical MVP and the accepted V2 delivery
sequence. It is an implementation sequence, not authorization to expand the
scope of the current issue. One issue continues to produce one pull request.

## Completed technical MVP boundary

The original monthly technical MVP is complete enough to begin V2 contract
work. Current behavior includes:

- typed configuration, logging, CLI workflows, validation, and tests;
- verified Sensor Tower market and unified-app metadata request boundaries;
- local candidate filtering for the approved WW Puzzle/Tabletop sample;
- DuckDB persistence and deterministic Parquet exports;
- manual completed-month collection;
- resumable inclusive monthly backfill;
- monthly Game Theme aggregation with explicit coverage and NULL behavior;
- a deterministic six-month momentum baseline; and
- Feishu schema provisioning, read-only field/record inspection, idempotent
  trend synchronization, numeric-string compatibility, and a documented
  manual ranked view.

`units_absolute` is the source-preserving field for Downloads (count), and
`revenue_absolute` is the source-preserving field for observable Revenue (USD), by
project-owner confirmation on 2026-08-12. Missing values remain NULL and
observed zero remains zero. The selected sample is not the complete global
mobile-games market.

The existing score is the **6M Momentum Score**. The technical field
`theme_trend_scores.trend_score` and all existing storage fields retain their
names. The score is not Market Size, not a 12M or 36M score, not an investment
recommendation, and not a forecast.

## V2 issue sequence

### 1. CONTRACT-002 - V2 business and data contract (completed)

Define the authoritative product questions, decision dimensions, source
semantics, market scope, evidence boundaries, role outputs, Product Greenlight
boundary, and V2 non-goals. This issue changes documentation and adds a
documentation consistency test only.

### 2. HIST-002 - 36-month historical backfill and data-quality validation (completed and real-environment accepted)

Add read-only range inspection for at least 36 consecutive completed natural
months, with coverage, continuity, source compatibility, and traceability
checks. Reuse the existing resumable backfill for missing periods; keep future
information out of historical decisions.

Recorded prerequisite evidence: 36 completed months, 35,525 source snapshots,
monthly `snapshot_count` minimum 964 and maximum 1,000,
`structural_issue_count=0`, and `structurally_complete=true`.

### 3. AGG-002 - market size, growth-source, competition, Theme x Sub-genre,
 and representative-game aggregates (completed)

Add raw internal aggregates for market structure, growth-source decomposition,
publisher/product concentration, observed product dimensions, and
representative products without making Feishu the data store. Preserve
compatible sample denominators, explicit unavailable values, current-cache
metadata limitations, and the existing AGG-001/TREND-001 baseline. Scores,
recommendations, and business dashboards remain later-issue work.

### 4. MODEL-002 - 6M, 12M, and 36M trend dimensions, lifecycle, stability, and
seasonality (completed and real-environment accepted)

Add longer-horizon dimensions and lifecycle/stability/seasonality evidence.
The local implementation now uses schema version 5, pure normalized-row
calculation, atomic model-output replacement, deterministic Parquet export,
and the `model-themes` command. Keep the current 6M Momentum Score as a
baseline; do not silently reinterpret existing stored values. The provisional
policy labels remain evidence only and require BACKTEST-001 validation before
any business decision layer.

Sanitized real-environment acceptance evidence is
`schema_version=5`, `history_month_count=36`,
`source_model_summary_row_count=2153`, `legacy_6m_score_row_count=1832`,
`horizon_metric_row_count=20118`, `seasonality_profile_row_count=52584`,
`seasonality_profile_group_count=4382`, and `verification=passed`.

### 5. BACKTEST-001 - leakage-safe T+1, T+2, and T+3 launch-window validation

The local implementation reads accepted AGG-002 and MODEL-002 rows only. It
adds schema-v6 raw outcomes, fixed continuous-feature metrics, and observed
categorical-segment metrics; preserves NULL/zero semantics; validates exact
future-month identities; and atomically replaces/readbacks the three output
tables. The credential-free plan-only path reports the 36-month registry
counts without storage or file access. The accepted project boundary covers
2023-08 through 2026-07 with `outcome_row_count=5147`,
`feature_metric_row_count=228`, `segment_metric_row_count=336`, and
`verification=passed`.

### 6. MONETIZATION-001 - monetization proxy observability (completed and real-environment accepted)

Derive an explicitly labeled candidate heuristic offline from stored
`market_snapshots` only. `revenue_absolute` is third-party-platform observable
Revenue (USD): NULL is `unknown`, zero is `iaa_candidate`, and positive is
`iap_or_hybrid_candidate`. Schema version 8 adds exactly two compact output
tables, covers every requested stored month including 2023-08 through 2026-07,
and atomically replaces only those monetization rows. The issue must not
estimate IAA revenue, treat a candidate as an observed type, map Game Product
Model to monetization, use historical Custom Fields, change BACKTEST-001, add
DECISION-001 scores, create Feishu views, or make a Sensor Tower request.
Future `collect-month` reuses its already selected market rows without a second
request or historical recalculation.

### 7. DECISION-001 - recommendation, risk, confidence, category fit, and
migration evidence (completed and real-environment accepted)

Phase A freezes policy version `DECISION001_V1` and implements the pure typed
calculation layer over existing normalized AGG-002, MODEL-002, BACKTEST-001,
legacy 6M Momentum, and MONETIZATION-001 evidence. Phase B persists its exact
immutable theme decision summaries, exactly three non-forecast launch-window
assessments, normalized risks, Game Sub-genre fit rows, and explicitly
unvalidated migration hypotheses in schema version 9. It adds deterministic
typed readers, atomic target-month replacement, a stored-evidence-only
workflow, the `decide-themes` CLI, and five complete ZSTD Parquet exports. The
authoritative thresholds, rule order, enums,
limitations, and output identities are documented in
[`docs/DECISION_V1.md`](DECISION_V1.md).

The Phase B workflow reads stored evidence only, never reads raw future
launch-window outcomes, and never recalculates upstream results. Plan-only
validates the completed natural month before configuration/logging and makes
no database or file access. `--skip-export` verifies DuckDB and writes no
decision Parquet. Business-facing metric wording for this issue is
`observable Revenue (USD)`; `revenue_absolute` remains the technical source
field. DECISION-001 is now marked completed and real-environment accepted at
the recorded project boundary.

### 8. FEISHU-004 - business tables, role views, and dashboards (Phase A/B/C1/C2/D1/D2A/D3A1/D3A2 field provisioning accepted; D3B1 local Dry-run implemented)

Phase A is accepted and complete: it freezes the `FEISHU004_V1` business-
delivery contract in
[`FEISHU_V2.md`](FEISHU_V2.md) and a pure immutable registry. It defines five
business tables, four dashboard contracts, five role views, one monthly
notification-card contract, future multi-table configuration names, and an
API-support matrix. DuckDB remains the source of truth; Feishu remains a
presentation and collaboration surface.

Phase B adds only the typed V2 runtime configuration boundary and pure schema
planning.  It reuses the shared Feishu credentials, requires all five table
IDs only for a future config-aware live/dry-run operation, preserves the
frozen role-key and batch-size contracts, and reports the existing primary
Text binding separately from 186 non-primary fields across the five tables.
Public V2 validation is sanitized; table targets are pairwise distinct; role
view values and presentation URLs are strictly validated; duplicate JSON keys
are rejected at every supported public JSON entrypoint; and malformed V2
settings do not block unrelated `AppConfig` bootstrap.  YAML/direct structured
role-view and chat inputs remain raw until the dedicated builder.  `python -m src
plan-feishu-v2 --plan-only` validates the Phase A registry and prints
deterministic sanitized aggregates, per-table field counts, stale-policy and
capability summaries, and exact dashboard/card statuses without configuration,
credentials, network, DuckDB, Parquet, or file access.  Its capability mapping
covers each Phase A reference-observed or manual/deferred matrix entry exactly
once, and each plan table carries the exact Phase A identity-spec tuple.  The
logical `technical_key` is never a non-primary create field, and live field
name/ID discovery remains a later field-list preflight.

Phase C1 adds a pure immutable projection from accepted typed source tuples into
the five canonical business-record populations.  It uses the Phase A registry
and Phase B schema plan, the exact `ctta:v2:<canonical_table_key>:<64-lowercase-
hex-sha256>` managed-key contract, compact JSON identity/list serialization,
Theme Monthly History anchor-preserving exact left joins, 32 metric-definition
rows, and four quality rows per supplied monthly total.  It has no
configuration, environment/YAML/`.env`, network, live Feishu record or payload,
reconciliation, DuckDB, or Parquet access.  Phase C2 adds the pure
five-table existing-record normalization and reconciliation boundary.  It
consumes immutable snapshots of typed `FeishuSyncRecord` objects, classifies
blank and nonblank unmanaged rows separately from exact current-table
`ctta:v2` managed rows, reuses the FEISHU-003 Text/Number/date/date-time/
checkbox normalization semantics, and emits deterministic create, update, and
unchanged actions.  Numeric strings compare compatibly, missing values remain
NULL, explicit `None` changes clear observed values, and extra manual fields
are ignored.  Duplicate managed keys and stale managed rows block the exact
`fail_before_write` safety gate; unmanaged rows remain preserved and no delete
action exists.  Snapshot/record response order does not affect counts,
canonical action order, or plan equality.

Phase C2 performs no payload serialization, network, configuration,
environment, live record read/write, field creation, DuckDB, Parquet, view,
dashboard, card, deletion, or automation operation.  The next phase remains
live field/record preflight followed by explicitly authorized synchronization.
Phase C2 is accepted and complete.

Phase D1 adds a read-only stored-evidence loading workflow for the exact
five-table C1 projection.  It validates an explicit scope, inclusive complete
history range, and completed in-range decision month using the existing month
helpers.  Plan-only validates and reports `FEISHU004_V1`, `ctta:v2`, the
history/decision boundaries, five canonical table keys, and disabled
configuration/credentials/database/network/file-write state without loading
configuration, checking a path, constructing a repository, or accessing
Feishu.

Non-plan D1 requires an existing schema-v9 DuckDB file and uses
`DuckDBRepository.open_read_only()`, read-only schema verification, and only
the thirteen accepted typed readers.  The eight history populations are
MonthlyMarketTotal, ThemeMonthlyMetric, ThemeMarketStructureMetric,
ThemeGrowthSourceMetric, ThemeModelSummary, ThemeTrendScore,
ThemeMonetizationObservabilityMetric, and ThemeRepresentativeGame.  The five
decision populations are ThemeDecisionSummary, ThemeLaunchWindowAssessment,
ThemeDecisionRisk, ThemeCategoryFitAssessment, and ThemeMigrationHypothesis.
Raw snapshots, ThemeDimensionMonthlyMetric, metadata enrichment, decision
expansion, recalculation, payloads, reconciliation plans, Feishu calls, and
all database/Parquet/schema/file writes are excluded.  D1 validates typed
identity/range/scope/cadence and anchor relationships, constructs one C1
source bundle, and calls only the existing C1 builder and validator.  D1 is
accepted and complete.

The D2A live read-only acceptance passed on 2026-08-24: all five canonical
tables were accessible, each had exactly one valid primary Text field, desired
non-primary fields totaled 186, compatible existing fields were 0, missing
fields were 186, incompatible fields were 0, `safe_for_provisioning=true`, and
`write_operations=0`.  Five unmanaged blank default rows existed in each
table, 25 total; D3A1 leaves them unchanged and outside scope.

The `python -m src inspect-feishu-v2 --read-only` command uses the validated
five V2 table targets in canonical order, builds the Phase B schema plan once,
authenticates exactly once when live configuration is available, and performs
GET-only field and count-only record inspection for all five tables.  Existing
primary Text fields are discovered from live metadata and are never created or
renamed.  Missing or incompatible non-primary fields are reported without
mutation.  The existing record reader discards cell values immediately, so
D2A returns only sanitized field/schema counts, readiness and blocker states,
record/page counts, primary-value presence counts, and operation state with
zero writes.  It does not build reconciliation plans or write payloads.

D3A1 adds the local/mock-only `provision-feishu-v2` field provisioning
workflow.  It performs a complete five-table preflight, an exact expected
missing-count gate for apply, deterministic missing-field creation using the
existing verified field contract, partial-provisioning stop behavior, and a
complete final reread.  Its normal output is limited to canonical keys and
sanitized counts; it performs no record read/write, payload, reconciliation,
deletion, view, dashboard, card, option-color, or automation operation.

The authorized D3A2 real production acceptance passed on 2026-08-25 under
`FEISHU004_V1`: all five tables were accessible and all Primary Text bindings
were valid; Apply started with 5 live fields, targeted and created 186
non-primary fields, and ended with 191 live fields. Final state was
`compatible=186`, `missing=0`, and `incompatible=0`, with 5 schema-ready
tables and 0 blocked tables. Apply reported `write_operations=186` and
`record_operations=0`; the post-apply read-only dry-run reported
`create_operations=0`, `record_operations=0`, and exit code `0`. The
`technical_key` remained bound to existing Primary Text fields, the 25 default
blank records were not changed, and DuckDB/Parquet were not modified. The
D3B1 read-only record Dry-run is locally implemented and code-reviewed, but no
real Feishu record Dry-run has been executed. Group cards and actual role-view
configuration remain pending, and AUTOMATION-001 remains paused.

#### FEISHU-004 Phase D3B1 local read-only record Dry-run

The explicit command is `python -m src sync-feishu-v2 --dry-run`; `--dry-run`
is required and the command has no `--apply` option or hidden Apply path. It
reuses C1, C2, D1, and D2A, authenticates once, fully checks all five schemas
before record reconciliation, and performs field plus complete paginated
table-level record GETs without a role-view filter. It preserves unmanaged
blank and nonblank records; duplicate or stale managed records fail before
write, invalid current-table V2 keys retain typed-error behavior, and the
workflow reports zero field writes, record writes, and deletes.

Development validation uses synthetic typed data and MockTransport only; no
real Feishu record Dry-run has been executed. FEISHU-004 Record Apply remains
unimplemented and requires separate authorization. The 25 default blank
records remain unchanged. Role views and group cards remain pending, and
AUTOMATION-001 remains paused. FEISHU-004 is not yet a completed 8/9 milestone.

Live record Dry-run execution, managed-record synchronization, Record Apply,
messaging, role-view or dashboard creation, option colors, interactive cards,
record deletion, stale-record deletion, and automation remain unimplemented.
The supplied
daily-newgames-fetcher remains a reference implementation for delivery
patterns only.  AUTOMATION-001 remains intentionally paused.

### 9. AUTOMATION-001 - monthly automated execution after V2 acceptance

Automate the accepted monthly workflow only after FEISHU-004 and
cross-functional acceptance. AUTOMATION-001 remains intentionally paused until
those gates are complete.

## Contract and scope rules

- Sensor Tower remains the only approved market-data source.
- Game Theme / Custom Fields remains the only approved theme-classification
  source; no manual tagging or LLM classification.
- DuckDB remains the source of truth; Feishu is not a database.
- V2 may expose an Investment Priority only when its component dimensions
  remain explainable; one opaque score is not acceptable.
- Product Greenlight is separate from theme opportunity and requires product,
  creative, user-acquisition, retention, monetization, cost, and team evidence
  outside the current theme system.
- Final model weights are not selected in CONTRACT-002.
- Every issue has one pull request, with focused tests, documentation, type
  hints, logging, mocks, and known limitations.

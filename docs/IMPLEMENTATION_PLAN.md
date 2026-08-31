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

### 8. FEISHU-004 - business tables, role views, and dashboards (D3A2 field provisioning, D3B2 business-record synchronization, and D4C readable Primary Text migration accepted)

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

The historical D3A2 real production acceptance passed on 2026-08-25 under
`FEISHU004_V1`: all five tables were accessible and all Primary Text bindings
were valid; Apply started with 5 live fields, targeted and created 186
non-primary fields, and ended with 191 live fields. Final state was
`compatible=186`, `missing=0`, and `incompatible=0`, with 5 schema-ready
tables and 0 blocked tables. Apply reported `write_operations=186` and
`record_operations=0`; the post-apply read-only dry-run reported
`create_operations=0`, `record_operations=0`, and exit code `0`. At that
historical boundary, the logical `technical_key` remained bound to existing
Primary Text fields; D4C later changed the physical storage layout while
preserving the business contract. DuckDB and Parquet were not modified.

#### FEISHU-004 D3B2 real production business-record synchronization

The real production Apply completed successfully for the five canonical
business tables. It created 24,659 managed records using 249 record-write
requests. Final reconciliation reported `Create=0`, `Update=0`,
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

#### FEISHU-004 D4C readable Primary Text migration

Migration/storage-layout version is `FEISHU004_PRIMARY_DISPLAY_V1`; the
analytical/business contract remains `FEISHU004_V1`. The managed-key format
remains `ctta:v2:<canonical_table_key>:<64-character lowercase SHA-256>`.
The unique live Primary Text field is dynamically detected, is named `记录名称`,
and stores a deterministic business-readable record name. The normal
non-primary Text field `technical_key` stores the full managed key. No
Primary-field switching API was used; existing Record IDs were updated in
place.

The current physical layout has 191 FEISHU004_V1 logical fields, 186 normal
business non-primary fields, five additional physical `technical_key` storage
fields, and 196 physical fields across the five tables. The migration created 5
normal `technical_key` fields and updated 24,659 existing records in place using
249 record-write requests. It created 0 business records and deleted 0 records.
Final legacy managed count was 0, migrated managed count was 24,659,
copied-key/title-pending count was 0, title drift was 0, invalid was 0,
conflict was 0, and duplicate managed-key count was 0. Final planned field
creates and record updates were both 0, final unchanged was 24,659, and the
safety gate passed.

##### Post-migration and post-rename no-op acceptance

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

##### Feishu presentation state and remaining scope

Five Chinese business role views are configured and four business dashboards
are present. The five Primary Text fields are named `记录名称`.
`technical_key` remains visible in the five default Grid maintenance views and
is hidden from all accepted non-Grid role views and dashboard table views. The
accepted exported Base snapshot contained 196 physical fields and 24,659
records.

Final dashboard business-readability refinement remains pending, as does the
monthly group/notification card. Record deletion remains unsupported, and
AUTOMATION-001 remains paused. FEISHU-004 is not yet the completed 8/9
milestone; formal merged milestones remain 7/9 and practical implementation
progress is approximately 99%. Final PR acceptance and merge remain.

##### D4C1A validation history

D4C1A integrated code validation recorded `python -m pytest -q`: 1,020 passed,
3 warnings, exit 0; Ruff exit 0; mypy exit 0; compileall exit 0; migration CLI
help exit 0; normal sync CLI help exit 0; and diff-check exit 0. No real Feishu
operation occurred during development validation. Real production operations
and read-only acceptance happened later in ordinary Windows PowerShell. The
full test suite was not rerun for this documentation-only task.

Local fact verification recorded an unchanged DuckDB SHA, no WAL, and a clean
final worktree. A temporary untracked local artifact was kept outside the
repository and is not part of this documentation.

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

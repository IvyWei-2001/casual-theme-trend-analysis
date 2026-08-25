# Current System

This document records the audited state of the repository as of the FEISHU-004
Phase D3A2 real production field-provisioning acceptance and D3B1 local
read-only record Dry-run implementation.
It distinguishes implemented and accepted technical behavior from the
future V2 decision product. The descriptions below are based on the current
merged implementation, not the original scaffold roadmap.

## Current product boundary

Casual Theme Trend Analysis is a typed Python project whose first module is
Theme Trend Analysis. Sensor Tower is the only approved market-data source.
Themes come from Sensor Tower Game Theme / approved theme fields; the project
does not use manual theme tagging, app-name or icon inference, or LLM theme
classification. MONETIZATION-001 does not use monetization Custom Fields.

The current market sample uses category `7012`, country `WW`,
`device_type=total`, Game Genre `Puzzle` or `Tabletop`, and up to 1200 API
candidates. Local eligibility filtering retains at most 1000 selected records:
the `WW Puzzle/Tabletop selected Top-N sample (cap 1000)`. Downloads and
observable Revenue (USD) are measured within this selected sample, not the complete
global mobile-games market. The selected sample may contain fewer than 1000
products; future data-quality output must expose each month's actual
`snapshot_count`.

## Implemented and real-environment accepted

The following capabilities are present in the repository and accepted at the
current MVP boundary:

- typed Python project structure, configuration, logging, validation, and
  executable CLI workflows;
- verified Sensor Tower market and metadata request boundaries, including
  source-preserving parsing, opaque identifiers, local eligibility selection,
  metadata caching, and mock transport coverage;
- DuckDB as the local analytical source of truth and Parquet as the deterministic
  export/archive boundary;
- manual single-month collection and resumable historical monthly backfill;
- monthly Game Theme aggregation with explicit product, source-coverage,
  publisher, entry, rank, and concentration metrics;
- AGG-002 raw opportunity evidence for market structure, growth sources,
  observed product dimensions, and representative products;
- sequential schema migrations through version 7, atomic derived-output
  replacement, mandatory identity/count readback verification, and
  deterministic ZSTD exports;
- the current six-month momentum scoring workflow, stored under the unchanged
  technical `theme_trend_scores` schema and interpreted as 6M Momentum;
- Feishu schema provisioning with a preserved primary field and deterministic
  compatibility checks;
- the FEISHU-004 Phase B typed V2 configuration boundary and pure deterministic
  five-table schema plan;
- the FEISHU-004 Phase C1 pure deterministic projection into the five business
  record populations, with registry-driven logical values and managed keys;
- the credential-free `plan-feishu-v2 --plan-only` command;
- read-only Feishu field and record inspection;
- the FEISHU-004 D3A1 five-table field provisioning workflow with an explicit
  expected-missing-count apply gate and final reread, plus its D3A2 real
  production field-provisioning acceptance;
- the locally implemented and code-reviewed FEISHU-004 D3B1 read-only
  five-table record synchronization Dry-run boundary (local-only; no real
  record Dry-run has been executed);
- idempotent DuckDB-to-Feishu trend synchronization with update-before-create
  batches, stale and duplicate protection, unmanaged-record preservation, and
  final reread verification;
- numeric-string Feishu Number compatibility at the read boundary; and
- the current Feishu view configuration as a documented manual ranked view
  named `最新月度趋势`: `是否最新月份 = true` and `是否可行动 = true` are
  related with AND, and `趋势排名` is sorted ascending. The technical primary
  field `文本` remains visible. The visible analytical fields are `月份`,
  `题材`, `趋势排名`, `趋势分`, `置信度`, `增长分`, `加速度分`, `新产品分`,
  and `集中度惩罚`; other quality-status and explanatory fields remain in the
  table but are hidden from this view. View APIs are not implemented.

The sanitized real-environment acceptance evidence currently recorded is:

- seven scored target months;
- 411 managed trend records;
- five preserved unmanaged blank records; and
- successful zero-create / zero-update idempotency verification.

No credentials, app tokens, table IDs, record IDs, managed keys, or raw
payloads belong in this document or the repository.

## HIST-002 implementation status

The HIST-002 read-only range inspection is implemented and verified with
synthetic rows, fake repositories, and temporary DuckDB files. The recorded
real-environment prerequisite evidence is 36 completed months, 35,525 source
snapshots, monthly `snapshot_count` minimum 964 and maximum 1,000,
`structural_issue_count=0`, and `structurally_complete=true`.

## AGG-002 implementation status

The current local `aggregate-themes` workflow builds AGG-001 and AGG-002 from
internal storage rows only. It adds four V2 tables for market structure,
growth-source decomposition, observed Game Sub-genre / Product Model / Art
Style / Setting values, and fixed-limit representative-game evidence. A
version-3 database migrates sequentially to version 4 without rewriting source,
AGG-001, or trend-score rows. The workflow replaces all six derived output sets
atomically, rereads identities and counts, and exports deterministic ZSTD
Parquet files unless export is skipped. No real Sensor Tower, Feishu, DuckDB,
or Parquet operation is part of development validation.

The sanitized accepted AGG-002 evidence is 36 completed months, 35,525 source
snapshots, 2,153 theme-month evidence rows, 20,880 observed-dimension rows,
21,528 representative-game evidence rows, and `verification=passed`.

## MODEL-002 completed and real-environment accepted

The local `model-themes` workflow reads only stored monthly totals and matching
AGG-001/AGG-002 rows. It validates consecutive history, preserves raw theme
labels, zero-fills absent historical theme rows, keeps present-but-NULL metrics
unavailable, and calculates only prefix-safe target outputs. Schema version 5
adds `theme_horizon_metrics`, `theme_model_summaries`, and
`theme_seasonality_profiles` without changing existing tables or columns.

The workflow recomputes the unchanged `calculate_theme_trend_scores(...)`
baseline, atomically replaces the four model output sets, rereads exact
identities/counts, and exports deterministic ZSTD Parquet unless export is
skipped. Sanitized real-environment acceptance evidence is
`schema_version=5`, `history_month_count=36`,
`source_model_summary_row_count=2153`, `legacy_6m_score_row_count=1832`,
`horizon_metric_row_count=20118`, `seasonality_profile_row_count=52584`,
`seasonality_profile_group_count=4382`, and `verification=passed`.
Automated development validation remains synthetic and uses temporary DuckDB
and Parquet files; no new real operation is part of BACKTEST-001 development.

## BACKTEST-001 implementation status

The local `backtest-themes` workflow is implemented as a pure, typed,
leakage-safe evaluation over stored AGG-002 and MODEL-002 rows. It emits exact
T+1/T+2/T+3 raw outcomes, a fixed 19-feature by four-outcome registry, and
observed categorical-segment metrics. Decision features are read only from
the decision month; future evidence is read only from the exact outcome month.
The calculation never calls the legacy score, AGG-002 aggregation, MODEL-002
calculation, Sensor Tower, or Feishu.

Schema version 6 adds exactly `theme_launch_window_outcomes`,
`theme_backtest_feature_metrics`, and `theme_backtest_segment_metrics` without
altering prior tables or columns. Replacement validates typed rows before
opening the transaction, checks stored source identities and outcome months,
atomically replaces the requested range, rereads identities/counts/timestamps,
and can export three deterministic ZSTD Parquet files.

Development validation uses synthetic rows, fake/mock repository boundaries,
temporary DuckDB, and temporary Parquet only. The plan-only path is
credential-free and side-effect-free. The project-owner-provided accepted
boundary is 2023-08 through 2026-07 with `outcome_row_count=5147`,
`feature_metric_row_count=228`, `segment_metric_row_count=336`, and
`verification=passed`. The first 36-month history emits the 36M feature
registry rows but does not validate 36M predictive value.

## MONETIZATION-001 implementation status

MONETIZATION-001 adds the pure typed modules
`src/analysis/monetization_models.py` and
`src/analysis/monetization_observability.py`, plus the offline
`derive-monetization` range workflow. It reads only stored
`market_snapshots` and uses policy
`MONETIZATION001_OBSERVABLE_REVENUE_PROXY_V1`: NULL observable Revenue is
`unknown`, zero is `iaa_candidate`, and positive is
`iap_or_hybrid_candidate`. These are candidate labels, not observed
monetization types. Zero observable Revenue does not prove zero actual total
revenue or pure IAA; positive observable Revenue does not distinguish IAP from
Hybrid; and no IAA advertising revenue is estimated. Game Product Model is
context only, and historical Custom Fields are not used.

Schema version 8 adds the compact `app_monetization_profiles` and
`theme_monetization_observability_metrics` tables; schema-v1 through v6
tables and rows remain unchanged. The inclusive range command covers
2023-08 through 2026-07 when requested, requires every stored month, makes no
Sensor Tower, metadata, Feishu, or other network request, and atomically
replaces only monetization rows. DuckDB is authoritative; the two outputs are
deterministic atomic ZSTD Parquet exports. Future `collect-month` reuses its
already selected market rows without a second request.

Development validation uses synthetic rows, mocks, temporary DuckDB, and
temporary Parquet only; no real Sensor Tower, Feishu, production database,
backup, or real export operation is included. MONETIZATION-001 does not change
AGG, MODEL-002, or BACKTEST-001 results, and BACKTEST-001 is not described as
controlling for true monetization type.

## DECISION-001 completed and real-environment accepted

DECISION-001 Phase A adds the pure typed modules
`src/analysis/decision_models.py` and `src/analysis/decision_v1.py`, plus the
authoritative [`DECISION_V1.md`](DECISION_V1.md) policy document and focused
synthetic contract tests. Policy version `DECISION001_V1` maps accepted
MODEL-002 lifecycle evidence, current-month cross-theme Market Size and
competitive-risk percentiles, confidence boundaries, category fit, migration
hypotheses, normalized risks, recommendations, and exactly three non-forecast
launch-window rows.

The calculation preserves raw non-NULL theme and Game Sub-genre labels,
requires exact target-population reconciliation, injects one timezone-aware
timestamp, and rejects future or incompatible typed rows. It uses only
normalized project models and has no database, configuration, HTTP, Sensor
Tower, Feishu, CLI, workflow, or export dependency. Business-facing metric
wording is `observable Revenue (USD)`; `revenue_absolute` remains the
technical source field. Observable Revenue limitations remain explicit even
with complete field coverage.

Phase A did not add schema or database tables, repository readers/writers,
Parquet exports, or a CLI. Phase B adds schema version 9 persistence and exactly five
DECISION-001 tables, typed deterministic readers, atomic exact-target-month
replacement, a stored-evidence-only workflow, the `decide-themes` CLI, and
five complete deterministic ZSTD Parquet exports. The Phase B workflow reads
only stored target-month evidence and at most twelve trailing completed
months of category evidence, calls the Phase A calculation once, never reads
raw future launch outcomes, and never recalculates upstream AGG, MODEL,
BACKTEST, or MONETIZATION results.

Plan-only runs before configuration and logging, opens no database, creates no
files, and constructs no external client. `--skip-export` commits and
verifies DuckDB rows but writes no decision Parquet. DuckDB is the source of
truth. Development validation uses synthetic models, fake repositories,
temporary DuckDB, and temporary Parquet only. DECISION-001 is marked completed
and real-environment accepted at the recorded project boundary. FEISHU-004 D3A2
field provisioning was accepted in the real environment on 2026-08-25;
managed-record delivery remains later work, and AUTOMATION-001 remains paused.

## FEISHU-004 Phase A/B/C1/C2/D1/D2A/D3A1/D3A2 field provisioning accepted; D3B1 local Dry-run implemented

FEISHU-004 Phase A is accepted and complete.  It freezes contract version
`FEISHU004_V1` in
[`FEISHU_V2.md`](FEISHU_V2.md) and `src/feishu/business_contract.py`. The
registry covers the five canonical business tables, four manual/deferred
dashboard contracts, five role-view contracts, one reference-only monthly
notification card, future multi-table configuration names, and the verified
versus deferred API-support matrix.

Phase B adds immutable typed models for the five table targets, optional role
view targets, and the complete config-aware delivery settings while reusing
the existing shared Feishu credentials and Bitable app token.  General
bootstrap remains usable without V2 settings, including malformed unused V2
YAML, direct, and environment values; the dedicated builder is the only V2
validation boundary.  Structured YAML/direct role-view and chat inputs remain
raw until that builder, while duplicate JSON object keys are rejected at every
supported public JSON entrypoint.
Public V2 validation errors are sanitized, the five physical table targets are
pairwise distinct, explicit role-view nulls are rejected, and presentation URL
checks include valid ports and bounded percent-decoding token rejection.  Its
pure schema planner is derived only from the Phase A registry and reports 191
logical fields, 186 non-primary fields, 186 supported non-primary fields, zero
unsupported schema fields, and one required existing primary Text binding per
table.  Each plan table retains the exact Phase A identity specs and stale
policy; capability coverage is validated exactly against the Phase A API matrix.
The logical `technical_key` is excluded from non-primary creation metadata; the
live primary name and ID are discovered only by a later field-list preflight.

`python -m src plan-feishu-v2 --plan-only` is the only Phase B command.  It is
credential-free, deterministic, and has no configuration, `.env`/YAML,
network, DuckDB, Parquet, or file-write access.  It prints only sanitized
aggregates, canonical table keys, per-table logical/non-primary counts,
unsupported capability count, stale-policy summary, and exact Phase A
dashboard/card statuses.  Live V2
authentication, table synchronization, views, dashboards, option colors,
interactive cards, record or stale-record deletion, and automation remain
unimplemented.  The no-flag command fails with a sanitized not-implemented
message.  AUTOMATION-001 remains paused.

Phase C1 is a pure local boundary over accepted typed source rows.  It projects
the five canonical table populations in Phase A order, consumes the Phase A
registry and Phase B schema plan rather than duplicating the 191-field list,
and uses the frozen `ctta:v2:<canonical_table_key>:<64-lowercase-hex-sha256>`
managed-key contract.  Identity hashing uses compact UTF-8 JSON with exact
ordered identity fields and type-tagged normalized values.  Tuple/list text is
compact JSON-array text; Theme Monthly History preserves every
`ThemeMonthlyMetric` anchor and left-joins optional evidence by exact identity;
the metric/data-quality table emits 32 metric-definition rows and four quality
rows per monthly total.  Phase C1 has no configuration, environment/YAML/`.env`,
network, live Feishu, Feishu record/payload, reconciliation, DuckDB, or Parquet
access.  Phase C2 is also a pure local boundary: it normalizes supplied typed
existing records, classifies blank/nonblank unmanaged rows versus exact
current-table `ctta:v2` managed rows, and builds deterministic five-table
create/update/unchanged plans.  The shared FEISHU-003 normalizers preserve
numeric-string compatibility, NULL/zero/false semantics, and accepted Text
response shapes.  Explicit `None` values remain update fields for clearing a
non-NULL observed value; extra manual fields are ignored.  Duplicate managed
keys and stale managed records use the exact `fail_before_write` policy and
block the pure apply-safety gate, while unmanaged rows are preserved.

Phase C2 accepts snapshots in any response order but emits canonical table and
desired-action order.  It performs no configuration, environment/YAML/`.env`,
network, live Feishu record read, payload serialization, write, field creation,
DuckDB, Parquet, deletion, view, dashboard, card, or automation operation.
Phase C2 is accepted and complete.

Phase D1 adds read-only stored-evidence loading for the five-table projection.
It validates explicit scope and completed natural-month boundaries with the
existing month helpers, does not load configuration, and has a deterministic
plan-only path with no repository or file access.  Non-plan execution requires
an existing schema-v9 DuckDB file, opens it strictly read-only, verifies the
schema without migration, and uses only the thirteen typed repository readers:
the eight history families are MonthlyMarketTotal, ThemeMonthlyMetric,
ThemeMarketStructureMetric, ThemeGrowthSourceMetric, ThemeModelSummary,
ThemeTrendScore, ThemeMonetizationObservabilityMetric, and
ThemeRepresentativeGame; the five decision families are ThemeDecisionSummary,
ThemeLaunchWindowAssessment, ThemeDecisionRisk, ThemeCategoryFitAssessment,
and ThemeMigrationHypothesis.  It rejects mixed scope/cadence, out-of-range
or duplicate identities, mismatched history anchors, and decision children
outside the exact decision month.  Optional evidence remains optional under
the C1 left-join contract.

D1 constructs one typed C1 source bundle and calls the existing pure C1
projection and validator.  It performs no recalculation, metadata enrichment,
raw snapshot read, ThemeDimensionMonthlyMetric read, Feishu configuration or
network access, Feishu field/record operation, payload or reconciliation
planning, DuckDB/Parquet/schema/file write, deletion, view, dashboard, card,
or automation operation.  D1 is accepted and complete.

The D2A live read-only acceptance passed on 2026-08-24.  All five canonical
tables were accessible, each had exactly one valid primary Text field, and the
sanitized aggregate state was 186 desired non-primary fields, zero compatible
existing fields, 186 missing fields, zero incompatible fields,
`safe_for_provisioning=true`, and `write_operations=0`.  Each table had five
unmanaged blank default rows, 25 rows total; these rows were not modified and
remain outside D3A1.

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

D3A1 is implemented locally and validated with injected mock transports. Its
`provision-feishu-v2` CLI performs sanitized five-table field planning and an
explicit expected-count apply gate. D3A2 field provisioning was then accepted
in the real Feishu environment on 2026-08-25 under `FEISHU004_V1`: all five
tables were accessible, all five Primary Text bindings were valid, Apply began
with 5 live fields, targeted 186 non-primary fields, created 186 fields, and
ended with 191 live fields. Final state was `compatible=186`, `missing=0`, and
`incompatible=0`, with 5 schema-ready tables and 0 blocked tables. Apply
reported `write_operations=186` and `record_operations=0`; the post-apply
read-only dry-run reported `create_operations=0`, `record_operations=0`, and
exit code `0`.

The logical `technical_key` remained bound to each existing Primary Text field
and was not created as a normal field. The 25 existing default blank records
were not deleted or modified, DuckDB and Parquet were not changed, and the
worktree remained clean after Apply and verification. The D3B1 read-only record
Dry-run is locally implemented and code-reviewed, but no real Feishu record
Dry-run has been executed. Group cards and actual role-view configuration
remain pending, deletion remains unsupported, and AUTOMATION-001 remains
paused. FEISHU-004 is not yet complete, so the formal milestone must not be
marked 8/9.

## Confirmed metric terminology

The project owner confirmed on 2026-08-12 that `units_absolute` means
Downloads (count) and `revenue_absolute` means third-party-platform observable
Revenue (USD). The source names remain in adapters and DuckDB for provenance.
NULL remains unavailable and must not become zero; an observed numeric zero
remains zero. This observable Revenue is not complete total revenue.

The existing score is therefore labeled **6M Momentum Score**. It is not
Market Size, a 12M or 36M trend score, an investment recommendation, or a
forecast. The six-month implementation is a technical baseline for V2
backtesting.

## FEISHU-004 Phase D3B1 local read-only record Dry-run

The explicit command is `python -m src sync-feishu-v2 --dry-run`; `--dry-run`
is required and this command has no `--apply` option or hidden Apply path. It
reuses C1, C2, D1, and D2A, authenticates once, fully checks all five schemas
before record reconciliation, and performs field plus complete paginated
table-level record GETs without a role-view filter. It preserves unmanaged
blank and nonblank records; duplicate or stale managed records fail before
write, invalid current-table V2 keys retain typed-error behavior, and the
workflow reports zero field writes, record writes, and deletes.

Development validation uses synthetic typed data and MockTransport only. No
real Feishu record Dry-run has been executed. FEISHU-004 Record Apply remains
unimplemented and separately unauthorized. The 25 default blank records remain
unchanged; role views and group cards remain pending, and AUTOMATION-001
remains paused.

## Not yet implemented

The following V2 capabilities are not yet implemented as live operations:

- FEISHU-004 live D3B1 record Dry-run execution, Record Apply, role views, and
  dashboards (the local D3B1 boundary is implemented and code-reviewed, but
  no real record Dry-run has run; the Phase A contract, C1/C2 pure boundaries,
  D1 stored-evidence loading, D2A live read-only acceptance, and D3A2 field
  provisioning are accepted);
- the monthly notification-card implementation;
- automation.

The current six-month MVP is not the final business product. In particular,
the current score must not be presented as a complete opportunity decision or
as a Product Greenlight.

## Future decision-system boundary

V2 will answer six questions: market size, sustainable growth, competitive
room, T+1/T+2/T+3 launch-window attractiveness, validated category fit versus
migration hypothesis, and action rationale with risk and confidence. The
future output must remain explainable from Market Size, Growth Quality,
Competitive White Space, Launch Window, Category Fit and Migration Potential,
and Risk and Confidence.

Product Greenlight remains a separate decision. Product quality,
marketability, creative performance, CPI / IPM, retention, monetization,
LTV / ROAS, production cost, and team capability are outside the evidence
currently supplied by the theme-opportunity system.

## External-system boundary

DuckDB remains the source of truth. Feishu is a collaboration and dashboard
projection, not the database. Development and automated tests use synthetic
data and `httpx.MockTransport`; no real Sensor Tower or Feishu request is part
of the current implementation task.

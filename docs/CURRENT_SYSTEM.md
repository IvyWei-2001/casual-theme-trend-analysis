# Current System

This document records the audited state of the repository as of the FEISHU-004
D3B2 real production business-record synchronization, D4C readable Primary
Text migration, and post-rename no-op acceptance.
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
- sequential schema migrations through version 9, atomic derived-output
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
- the FEISHU-004 D3B2 real production five-table business-record
  synchronization and its final zero-create / zero-update reconciliation;
- the FEISHU-004 D4C readable Primary Text migration with a separate normal
  `technical_key` field and in-place record updates;
- the post-rename migration and normal synchronization no-op checks;
- the accepted five Chinese business role views and four business dashboards;
- idempotent DuckDB-to-Feishu trend synchronization with update-before-create
  batches, stale and duplicate protection, unmanaged-record preservation, and
  final reread verification;
- numeric-string Feishu Number compatibility at the read boundary; and
- the legacy FEISHU-003 Feishu view configuration as a documented manual ranked
  view named `最新月度趋势`: `是否最新月份 = true` and `是否可行动 = true` are
  related with AND, and `趋势排名` is sorted ascending. The technical primary
  field `文本` remains visible. The visible analytical fields are `月份`,
  `题材`, `趋势排名`, `趋势分`, `置信度`, `增长分`, `加速度分`, `新产品分`,
  and `集中度惩罚`; other quality-status and explanatory fields remain in the
  table but are hidden from this view. View APIs are not implemented.

The sanitized FEISHU-004 real-environment acceptance evidence currently
recorded is:

- five canonical business tables with 24,659 managed records;
- 196 accepted physical fields across those tables;
- 0 unmanaged blank records and 0 unmanaged nonblank records in the current
  live state; and
- successful D3B2 Apply, D4C migration, and post-rename zero-create /
  zero-update verification.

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
field provisioning, D3B2 managed-record delivery, D4C readable Primary Text
migration, and the post-rename no-op checks were accepted in the real
environment. Final presentation refinement and the monthly card remain
pending, and AUTOMATION-001 remains paused.

## FEISHU-004 accepted production delivery and presentation state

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
dashboard/card statuses.  Phase B itself does not perform live V2
authentication, table synchronization, view/dashboard setup, option colors,
interactive cards, record deletion, or automation; the later accepted
production state is recorded below.  The no-flag command fails with a
sanitized not-implemented message.  AUTOMATION-001 remains paused.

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

At the historical D3A2 boundary, the logical `technical_key` remained bound to
each existing Primary Text field and was not created as a normal field. The
D3A2 field-only acceptance did not include business-record synchronization.
DuckDB and Parquet were not changed, and the worktree remained clean after
Apply and verification. The D4C physical storage layout and later presentation
state are recorded below.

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

## FEISHU-004 D3B2/D4C accepted production delivery

The five canonical business tables are live with these accepted managed-record
counts:

| Canonical table | Managed records |
| --- | ---: |
| `theme_decision_overview` | 59 |
| `theme_monthly_history` | 2,153 |
| `theme_subgenre_fit` | 743 |
| `representative_game_evidence` | 21,528 |
| `metric_definitions_data_quality` | 176 |
| **Total** | **24,659** |

The current live state is 24,659 managed records, 0 unmanaged blank records,
and 0 unmanaged nonblank records. At the D3B2 record-Apply acceptance boundary,
25 unmanaged blank records were observed; the later D4C pre-migration live
read reported 0 unmanaged blank records. No FEISHU-004 workflow reported a
delete operation, and no delete support exists.

D3B2 real production Apply completed successfully. It created 24,659 managed
records using 249 record-write requests. Final `Create=0`, `Update=0`,
`Unchanged=24,659`, stale managed records 0, duplicate managed keys 0, blocked
tables 0, and delete operations 0 were reported. The DuckDB SHA remained
unchanged, no WAL remained, and the worktree remained clean.

D4C uses migration/storage-layout version `FEISHU004_PRIMARY_DISPLAY_V1`; the
managed-key format remains
`ctta:v2:<canonical_table_key>:<64-character lowercase SHA-256>`. The unique
live Primary Text field is dynamically detected, is named `记录名称`, and
stores a deterministic business-readable record name. The normal non-primary
Text field `technical_key` stores the full managed key. No Primary-field
switching API was used; existing Record IDs were updated in place.

The current layout has 191 logical `FEISHU004_V1` fields, 186 normal business
non-primary fields, five additional physical `technical_key` storage fields,
and 196 physical fields across the five tables. The migration created 5 normal
`technical_key` fields and updated 24,659 existing records in place using 249
record-write requests. It created 0 business records and deleted 0 records;
legacy managed count was 0, migrated managed count was 24,659, copied-key /
title-pending count was 0, title drift was 0, invalid was 0, conflict was 0,
and duplicate managed-key count was 0. Final planned field creates and record
updates were both 0, final unchanged was 24,659, and the safety gate passed.

After the Primary Text field was renamed to `记录名称`, the migration no-op
Dry-run exited 0 with 5 Primary Text fields, 5 compatible `technical_key`
fields, 0 missing fields, 24,659 migrated managed records, 0 legacy managed
records, 0 title drift, 0 planned field creates, 0 planned record updates,
24,659 unchanged, 0 field writes, 0 record writes, 0 deletes, and a passed
safety gate. The normal `sync-feishu-v2 --dry-run` also exited 0 with
desired/current/managed counts of 24,659, `Create=0`, `Update=0`,
`Unchanged=24,659`, unmanaged blank/nonblank counts of 0/0, invalid keys 0,
stale managed records 0, duplicate managed keys 0, blocked tables 0, field
writes 0, record writes 0, deletes 0, and a passed safety gate.

Five Chinese business role views are configured and four business dashboards
are present. The five Primary Text fields are named `记录名称`.
`technical_key` remains visible in the five default Grid maintenance views and
is hidden from all accepted non-Grid role views and dashboard table views. The
accepted exported Base snapshot contained 196 physical fields and 24,659
records.

Final dashboard business-readability refinement remains pending, as does the
monthly group/notification card. Record deletion remains unsupported, and
AUTOMATION-001 remains paused. FEISHU-004 is not yet the completed 8/9
milestone. Formal merged milestones are 7/9 and practical implementation
progress is approximately 99%; final PR acceptance and merge remain.

## FEISHU-004 validation history

D4C1A integrated code validation recorded `python -m pytest -q`: 1,020 passed,
3 warnings, exit 0; Ruff exit 0; mypy exit 0; compileall exit 0; migration CLI
help exit 0; normal sync CLI help exit 0; and diff-check exit 0. No real Feishu
operation occurred during development validation. Real production operations
and read-only acceptance happened later in ordinary Windows PowerShell. The
full test suite was not rerun for this documentation-only task.

Local fact verification recorded an unchanged DuckDB SHA, no WAL, and a clean
final worktree. A temporary untracked local artifact was kept outside the
repository and is not part of this documentation.

## Remaining FEISHU-004 scope

The following accepted FEISHU-004 work remains:

- final dashboard business-readability refinement;
- the monthly group/notification-card implementation;
- final PR acceptance and merge; and
- AUTOMATION-001, which remains paused.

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
data and `httpx.MockTransport`; no real Feishu operation occurred during D4C1A
development validation. The accepted production operations and read-only
checks happened later in ordinary Windows PowerShell; D4D itself is
documentation-only.

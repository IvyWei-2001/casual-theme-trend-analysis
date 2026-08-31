# Changelog

## Unreleased

- FEISHU-004 D4D records the accepted production delivery and readable Primary
  Text migration. DuckDB remains the analytical source of truth and Feishu the
  presentation/collaboration layer. The five live canonical tables contain
  `theme_decision_overview=59`, `theme_monthly_history=2,153`,
  `theme_subgenre_fit=743`, `representative_game_evidence=21,528`, and
  `metric_definitions_data_quality=176` managed records, totaling 24,659; the
  current live state has 0 unmanaged blank and 0 unmanaged nonblank records,
  with no delete support. Twenty-five unmanaged blank records were
  observed at the D3B2 record-Apply acceptance boundary; the later D4C
  pre-migration live read reported 0, and no FEISHU-004 workflow reported a
  delete operation.
- D3A2 production field provisioning was accepted on 2026-08-25 with 186
  non-primary business fields created, 191 physical live fields, 186 compatible
  fields, 0 missing/incompatible fields, 0 record operations, and unchanged
  DuckDB/Parquet. D3B2 real production Apply created 24,659 managed records in
  249 record-write requests; final Create/Update/Unchanged was 0/0/24,659,
  stale/duplicate/blocked/delete counts were all 0, the DuckDB SHA was
  unchanged, no WAL remained, and the worktree was clean.
- D4C uses `FEISHU004_PRIMARY_DISPLAY_V1` while preserving `FEISHU004_V1` and
  `ctta:v2:<canonical_table_key>:<64-character lowercase SHA-256>`. The
  dynamically detected Primary Text field is named `记录名称` and stores the
  deterministic readable record name; the normal non-primary `technical_key`
  field stores the full managed key. Five normal `technical_key` fields were
  created and 24,659 existing records were updated in place. The current layout
  is 191 logical fields plus five additional physical storage fields, or 196
  physical fields across the five tables. Five Chinese role views and four
  business dashboards are present; `technical_key` is visible in default Grid
  maintenance views and hidden from accepted non-Grid role and dashboard table
  views.
- After the Primary Text rename to `记录名称`, the migration no-op Dry-run and
  normal `sync-feishu-v2 --dry-run` both exited 0. Both reported no planned
  writes, 24,659 unchanged managed records, 0 deletes, and passed safety gates;
  the migration check found 5 compatible `technical_key` fields and 0 legacy,
  drift, or pending-title records. Final dashboard readability refinement and
  the monthly group/notification card remain pending, AUTOMATION-001 remains
  paused, and FEISHU-004 is not the completed 8/9 milestone. Formal merged
  milestones remain 7/9 and practical implementation progress is approximately
  99%.
- D4C1A integrated code validation recorded 1,020 passed tests, 3 warnings,
  exit 0; Ruff, mypy, compileall, migration CLI help, normal sync CLI help,
  and diff-check all exited 0. No real Feishu operation occurred during
  development validation; production operations and read-only acceptance
  happened later in ordinary Windows PowerShell. The full test suite was not
  rerun for this documentation-only task.
- Earlier FEISHU-004 phase notes in the repository describe their historical
  boundaries; the accepted D3B2/D4C state above supersedes any pending-state
  wording from those boundaries.
- Hardened the FEISHU-004 Phase D2A local read-only preflight contract.
  Public request, table-result, and aggregate-result validators now reject
  forged or inconsistent states with value-free errors and representations;
  incompatible schemas expose the stable `incompatible_existing_fields`
  blocker while missing-only schemas remain safe for later provisioning.  The
  CLI prints sanitized blocker/count state and exits non-zero only for an
  incompatible-schema blocker.  Focused mock and existing Feishu regressions
  pass.  Live five-table read-only acceptance is blocked by missing
  configuration; no real Feishu table has yet been inspected.  D2B/D3 remain
  deferred and AUTOMATION-001 remains paused.
- Added FEISHU-004 Phase D1 read-only stored-evidence loading and five-table
  projection workflow.  The explicit scope/month request reuses completed
  natural-month validation, supports a deterministic access-free plan-only
  path, and loads only the eight history and five exact decision typed source
  families through `DuckDBRepository` read-only readers.  It validates scope,
  cadence, range, duplicate identities, matching history anchors, and exact
  decision-month children before constructing one C1 source bundle and calling
  the existing pure C1 builder and validator.  Results expose sanitized
  source/table counts and verification state only.  D1 performs no
  configuration, Feishu/network, metadata, recalculation, payload,
  reconciliation, DuckDB/Parquet/schema/file write, or live record operation;
  the next step is explicitly authorized live Feishu field/record preflight,
  and AUTOMATION-001 remains paused.
- Added FEISHU-004 Phase C2 pure five-table existing-record normalization and
  reconciliation planning.  Immutable snapshots classify blank and nonblank
  unmanaged rows separately from exact current-table `ctta:v2` managed rows,
  reuse FEISHU-003 Text/Number/date/date-time/checkbox normalization and
  numeric-string compatibility, and produce deterministic create, update, and
  unchanged actions with explicit `None` clearing and no technical-key update.
  Duplicate managed keys and stale managed records block the exact
  `fail_before_write` safety gate; unmanaged rows are preserved and no delete
  action exists.  The Phase C2 boundary performs no payload, network,
  configuration, live record read/write, field creation, DuckDB, Parquet,
  view, dashboard, card, deletion, or automation operation.  Live
  field/record preflight and explicitly authorized synchronization remain next;
  AUTOMATION-001 remains paused.
- Added FEISHU-004 Phase C1 pure five-table business-record projection from an
  immutable typed source bundle.  The projection is registry/schema-plan driven,
  preserves NULL/zero/false semantics, emits deterministic `ctta:v2` managed
  keys and compact JSON text, preserves the Theme Monthly History anchor, and
  emits 32 metric-definition rows plus four quality rows per monthly total.
  Phase C1 performs no configuration, environment/YAML/`.env`, network, live
  Feishu record or payload, reconciliation, DuckDB, or Parquet operation;
  Phase C2 now provides the separate pure reconciliation boundary and
  AUTOMATION-001 remains paused.
- Added FEISHU-004 Phase A contract version `FEISHU004_V1`: five canonical
  presentation tables, four manual/deferred dashboard contracts, five role
  views, one reference-only monthly notification-card contract, future
  multi-table configuration names, and an immutable API-support matrix. Phase
  A freezes the delivery contract only; no live Feishu operation, HTTP request,
  storage change, automation, or workflow is implemented. The supplied
  daily-newgames-fetcher is a reference implementation for delivery patterns
  only. DECISION-001 is marked completed and real-environment accepted, and
  AUTOMATION-001 remains paused.
- Completed FEISHU-004 Phase A acceptance and added Phase B's typed V2 runtime
  configuration boundary and pure immutable five-table schema plan.  The plan
  preserves one existing primary Text binding per table, excludes logical
  `technical_key` from non-primary creation metadata, maps all 186 non-primary
  fields through the verified FEISHU-002 types and formatters, and reports
  deterministic sanitized aggregates with zero unsupported schema fields.
  `python -m src plan-feishu-v2 --plan-only` does not load configuration or
  credentials and performs no network, DuckDB, Parquet, or file operation.
  Views, dashboards, option colors, cards, synchronization, deletion, and
  automation remain unimplemented or deferred; AUTOMATION-001 remains paused.
- Hardened the FEISHU-004 Phase B local boundary without adding live delivery:
  public configuration errors are sanitized, physical table targets are
  pairwise distinct, explicit role-view nulls and encoded-token URLs are
  rejected, V2 validation is deferred until the dedicated builder, and the
  schema plan now derives capability coverage, exact Phase A statuses, identity
  specs, stale policy, and sanitized per-table reporting from the Phase A
  registry.
- DECISION-001 trailing dimension and representative evidence now accepts
  structurally valid pre-target rows for historical-only themes without
  expanding the target decision population. Target-month orphan themes,
  malformed, future, out-of-window, mixed-scope, unsupported, and duplicate
  rows remain rejected; schema version 9 and DECISION001_V1 are unchanged.
- Corrected DECISION-001 acceptance boundaries without changing
  `DECISION001_V1`, schema version 9, thresholds, or recommendation order:
  non-actionable gating now uses only the exact raw `game_theme` labels
  `""`, `"Unknown"`, and `"N/A"`; competition confidence counts each
  available structure or growth metric independently; volatile risks record
  the deterministic first volatile MODEL-002 horizon; launch-window rows
  inherit and round-trip parent source-policy references; and migration rows
  require exact same-theme/category-fit relationships with frozen evidence and
  validation invariants.
- Added DECISION-001 Phase B local persistence and execution boundaries:
  schema version 9 adds five typed DuckDB output tables with deterministic
  readers and atomic exact-target-month replacement; the stored-evidence
  `decide-themes` CLI calls the frozen Phase A calculation once and writes
  five complete deterministic ZSTD Parquet exports after commit. Plan-only
  performs no configuration, database, network, or file access, and
  `--skip-export` verifies DuckDB while writing no decision Parquet. Category
  fit, migration, non-forecast T+1/T+2/T+3, and observable Revenue (USD)
  limitations remain explicit. Validation uses synthetic models, fake
  repositories, temporary DuckDB, and temporary Parquet only; FEISHU-004,
  AUTOMATION-001, and real-environment DECISION-001 acceptance remain later
  work.
- Replaced MONETIZATION-001 Custom-Field collection with the schema-v8 offline
  observable-Revenue proxy. Stored `revenue_absolute` maps NULL to `unknown`,
  zero to `iaa_candidate`, and positive values to
  `iap_or_hybrid_candidate`; these are candidates rather than observed
  monetization types. The inclusive `derive-monetization` range workflow
  covers the requested stored months, atomically replaces only monetization
  rows, preserves NULL-versus-zero semantics, rejects negative/non-finite
  values, and writes deterministic ZSTD Parquet exports only after success.
  No Custom Fields are used, no IAA revenue is estimated, Product Model is
  context only, and development uses temporary storage and synthetic data.
- Corrected BACKTEST-001 acceptance boundaries: expected decision identities now
  fail on missing middle-month structure, growth, legacy-score, or model-summary
  evidence; seasonality indices use decision-month absolute Downloads and Revenue
  (USD) profiles; raw replacement clears the complete range by decision-month
  start identity, including the month-start end boundary, and verifies all
  three tables before commit; segment Top-Quintile metrics expose valid-cohort
  denominators; aggregate post-commit readback now uses exact run identities;
  and statistical, migration, stale-row, idempotency, rollback, and monthly
  expansion regressions were added. MODEL-002 status is recorded as completed and
  real-environment accepted using sanitized evidence; BACKTEST-001 remains
  synthetic/temporary-DuckDB verified with real acceptance pending.
- Added BACKTEST-001 leakage-safe T+1/T+2/T+3 launch-window validation. The
  schema-v6 implementation adds exactly three tables for raw outcomes,
  continuous-feature metrics, and categorical-segment metrics; uses a fixed
  19-feature/4-outcome registry; preserves NULL versus zero semantics; and
  atomically replaces/readbacks deterministic ZSTD Parquet exports. Plan-only
  execution is credential-free and development validation uses only synthetic
  rows, mock repositories, temporary DuckDB, and temporary Parquet. No final
  score, forecast, recommendation, Feishu operation, automation, or real-data
  acceptance is included.
- Added MODEL-002 multi-horizon trend, lifecycle, stability, and seasonality
  evidence. Schema version 5 adds `theme_horizon_metrics`,
  `theme_model_summaries`, and `theme_seasonality_profiles` without changing
  prior tables or the legacy 6M Momentum formula. The local `model-themes`
  workflow is prefix-safe, preserves raw labels and NULL/zero semantics,
  validates atomic replacement/readback, and exports deterministic ZSTD
  Parquet. Development coverage uses only synthetic rows, mock repositories,
  temporary DuckDB, and temporary Parquet outputs; recommendations,
  forecasts, backtesting, Feishu, and real-data acceptance remain out of scope.
- Added AGG-002 V2 opportunity evidence aggregation. Schema version 4 adds
  market-structure, growth-source, observed-dimension, and representative-game
  tables while preserving AGG-001 and TREND-001. The implementation keeps
  Downloads and Revenue (USD) source semantics, NULL/zero behavior, actual
  sample denominators, current-cache metadata limitations, atomic six-table
  replacement, readback verification, and deterministic ZSTD Parquet exports.
  It does not calculate scores or recommendations and automated coverage uses
  only synthetic source rows and temporary storage.
- Added HIST-002 read-only 36-month history inspection, structural quality
  evidence, and documented safe resumable backfill acceptance.
- Added CONTRACT-002 as a documentation and contract milestone. It confirms
  Downloads and Revenue (USD), defines the six V2 decision questions, separates
  theme opportunity from Product Greenlight, establishes the 36-month V2
  roadmap, and reclassifies the current score as 6M Momentum. This milestone
  does not change production code, data, Feishu, or external services.
- Added the FEISHU-003B live compatibility hotfix for Feishu Number fields:
  writes continue to send JSON numbers, while list-record responses may return
  finite numeric strings. The synchronization reader now strips whitespace and
  uses strict `decimal.Decimal` parsing, returning integral strings as `int`
  and non-integral strings as `float` while rejecting empty, malformed,
  display-formatted, and non-finite values. Date/DateTime epoch integers,
  Checkbox booleans, NULL, and numeric zero semantics remain unchanged. The
  real acceptance state already contained all 411 managed records and preserved
  five unmanaged blank records; MockTransport now mirrors the numeric-string
  read shape and final reread verification converges without writes.
- Added FEISHU-003B idempotent DuckDB-to-Feishu monthly trend
  synchronization. The complete configured-scope `ThemeTrendScore` set is
  authoritative; the preserved primary Text field is a versioned SHA-256
  managed key, all 21 provisioned fields use exact internal mappings, and
  NULL/zero/false values retain their semantics. The default command is a
  live dry-run and only explicit `--apply` uses sequential `batch_update` and
  `batch_create` requests with a 100-record default batch size, 0.5-second
  pacing between successful writes, complete post-write reread verification,
  stale/duplicate protection, and no-delete handling. The five existing blank
  records and unmanaged nonblank records remain untouched. Automated coverage
  uses only synthetic DuckDB data and `httpx.MockTransport`; no real Feishu or
  Sensor Tower request was made.
- Added FEISHU-003A read-only Feishu Bitable record inspection with complete
  FEISHU-002 schema preflight, table-level paginated records GET, no-view
  filtering, record/page integrity validation, credential-safe count summaries,
  and MockTransport coverage. The command has a credential-free plan-only
  path and never reads DuckDB or creates, updates, or deletes records. Record
  payload mapping, NULL/zero conversion, technical-key decisions, and real
  synchronization remain deferred to FEISHU-003B.
- Added FEISHU-002 idempotent Feishu trend-score field-schema provisioning:
  21 deterministic non-primary fields, preserved primary-field handling,
  verified type/property compatibility checks, credential-free plan-only mode,
  live dry-run mode, explicit `--apply`, sequential request pacing, final
  schema reread/verification, sanitized results and failures, mock-only tests,
  and an explicit no-record-write guarantee. The official date formatter
  contract does not support year-month-only display, so the month field uses
  the supported `yyyy/MM/dd` formatter and stores the first calendar day later.
  Plan-only is routed before configuration loading/logging, and therefore
  remains credential-free with no YAML, `.env`, network, database, or file
  access. Field creation uses a 0.5-second delay only between successful
  creates to reduce same-table Bitable write-conflict risk; it does not sleep
  after the final create or use concurrency. Trend-record synchronization and
  dashboard configuration and real record synchronization remain deferred to
  FEISHU-003B.
- Added FEISHU-001 read-only Feishu Bitable field inspection with sanitized
  tenant-token authentication, optional view scoping, paginated field metadata,
  mock-only coverage, credential-safe output, and an explicit no-write
  guarantee. The attached `daily-newgames-fetcher-main.zip` is documented as
  the verified endpoint reference; its unsafe error-handling patterns were not
  copied. Trend-row synchronization remains deferred to FEISHU-003B.
- Added TREND-001 explainable monthly Game Theme trend scoring. Schema version
  3 adds `theme_trend_scores`; the score uses a six-month rolling grid,
  absent-theme zero filling, share-point gains and acceleration,
  actionable-only average-rank percentiles, explicit MVP component and
  confidence weights, deterministic latest-month ranking, atomic DuckDB
  replacement, and a stable ZSTD Parquet export. The workflow never calls
  Sensor Tower and deliberately defers taxonomy merging, cycle detection,
  forecasting, weekly scoring, Feishu, scheduling, and AI summaries.
- Added AGG-001 deterministic monthly Game Theme aggregation over stored
  DuckDB snapshots and normalized metadata. Schema version 2 now migrates
  sequentially and adds `monthly_market_totals` plus `theme_monthly_metrics`,
  with actual monthly population denominators, raw theme labels, explicit NULL
  source coverage, previous-month membership, current-cache publisher metrics,
  atomic derived replacement, and deterministic Parquet exports. The command
  never calls Sensor Tower. Trend Score, weekly aggregation, lifecycle labels,
  opportunity ranking, Feishu, scheduling, and AI summaries remain deferred.
- Added HIST-001 resumable monthly historical backfill with inclusive UTC
  range validation, plan-only mode, existing-period skipping, refresh and
  fail-fast resume behavior, shared metadata-cache reuse, one final Parquet
  export, and sanitized CLI errors. Scheduling, weekly backfill, Feishu,
  theme aggregation, lifecycle classification, and Trend Score remain
  deferred.
- Added ST-005 storage validation that distinguishes normalized metadata from
  raw Sensor Tower source observations: generated `"Unknown"` and `"N/A"`
  fallbacks remain rejected for normalized metadata, while raw source tags
  preserve those literals and missing values remain SQL `NULL`. No schema
  migration was required.
- Added ST-004 compatibility for the sanitized live Sensor Tower market
  response: opaque string IDs now flow through market parsing, metadata
  enrichment, DuckDB, Parquet, and DB-002; verified optional source metrics
  remain nullable; both the earlier sample and live `entities`/
  `aggregate_tags` custom-tag variants are supported. No metric business
  semantics were inferred, and no schema migration or live test was added.
- Added DB-002 live single-month collection: completed UTC calendar-month
  validation, plan-only CLI mode, cache-aware metadata refresh, atomic monthly
  DuckDB replacement, optional Parquet export, sanitized summaries, and
  mock-only workflow coverage. Historical backfill, scheduling, Feishu, theme
  aggregation, and Trend Score remain deferred.
- Added DB-001 DuckDB snapshot and metadata storage: schema versioning,
  normalized metadata persistence, atomic complete-period replacement, a
  14-day metadata-cache lookup, and deterministic atomic ZSTD Parquet exports.
  Live collection, historical backfill, theme aggregation, Trend Score, and
  Feishu synchronization remain deferred.
- Added ST-003 Sensor Tower unified app metadata enrichment after final local
  market selection, with verified batching, normalization, retry, pacing, and
  sanitized error handling; DB-001 now persists its normalized metadata cache
  locally.
- Added the verified Sensor Tower market request boundary and local candidate
  selection pipeline for ST-002.
- Enforced the fixed MVP custom-field semantics and request/client endpoint
  consistency before network access.

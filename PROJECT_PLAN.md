# Project Plan

Project: Casual Theme Trend Analysis
Status: Active
Current focus: Phase D3B1 five-table business-record synchronization read-only / dry-run implementation, code review, and acceptance preparation

## Development principles

The project is built incrementally. Each issue has one narrow purpose and
each pull request implements one issue only. Every implementation issue must
include tests, documentation, type hints, logging, known limitations, and a
mock boundary for external APIs.

DuckDB is the analytical source of truth and Parquet is the approved
file-oriented export boundary. Feishu is a collaboration and dashboard
projection. Sensor Tower is the only approved market-data source, and themes
must come from Sensor Tower Game Theme / approved theme fields rather than
manual or LLM classification. MONETIZATION-001 does not use monetization
Custom Fields.

## Completed technical MVP

The original monthly technical MVP is complete enough to support the next V2
contract work. The merged implementation includes:

- typed Python configuration, logging, CLI, validation, and tests;
- verified Sensor Tower market and metadata boundaries with local candidate
  selection and metadata caching;
- DuckDB and Parquet persistence;
- manual monthly collection and resumable historical backfill;
- monthly Game Theme aggregation;
- the current six-month momentum scoring baseline; and
- Feishu schema provisioning, read-only inspection, idempotent trend
  synchronization, and the documented manual ranked view.

The current score is a 6M Momentum Score. It is not the V2 opportunity
decision, an investment recommendation, or a forecast.

## V2 issue sequence

Implement the next issues in exactly this order:

1. **CONTRACT-002 - V2 business and data contract (completed)**
2. **HIST-002 - 36-month historical backfill and data-quality validation
   (completed and real-environment accepted)**
3. **AGG-002 - market size, growth-source, competition, Theme x Sub-genre,
   and representative-game aggregates (completed and real-environment
   accepted)**
4. **MODEL-002 - 6M, 12M, and 36M trend dimensions, lifecycle, stability, and
   seasonality (completed and real-environment accepted)**
5. **BACKTEST-001 - leakage-safe T+1, T+2, and T+3 launch-window validation
   (completed and real-environment accepted)**
6. **MONETIZATION-001 - monetization proxy observability (completed and
   real-environment accepted)**
7. **DECISION-001 - recommendation, risk, confidence, category fit, and
   migration evidence (completed and real-environment accepted)**
8. **FEISHU-004 - business tables, role views, and dashboards (current issue;
   Phase A/B/C1/C2/D1/D2A/D3A1/D3A2 field provisioning accepted; D3B1 local
   Dry-run implemented; live record Dry-run pending)**
9. **AUTOMATION-001 - monthly automated execution after V2 acceptance
   (paused)**

Current issue focus (FEISHU-004): Phase D3B1 five-table business-record
synchronization read-only / dry-run implementation, code review, and
acceptance preparation.

CONTRACT-002, HIST-002, AGG-002, MODEL-002, BACKTEST-001, MONETIZATION-001,
and DECISION-001 are completed and real-environment accepted at their recorded
boundaries. FEISHU-004 is accepted through Phase D3A2 field provisioning and
has a locally implemented and code-reviewed D3B1 read-only record Dry-run, but
it is not yet complete; the formal project milestone must not be marked 8/9.
The recorded
HIST-002 evidence is 36 completed months, 35,525 source snapshots, monthly
`snapshot_count` bounds of 964 and 1,000, zero structural issues, and
structural completeness. Sanitized MODEL-002 acceptance evidence is
`schema_version=5`, `history_month_count=36`,
`source_model_summary_row_count=2153`, `legacy_6m_score_row_count=1832`,
`horizon_metric_row_count=20118`, `seasonality_profile_row_count=52584`,
`seasonality_profile_group_count=4382`, and `verification=passed`.
The accepted BACKTEST-001 evidence covers 36 completed months and reports
`outcome_row_count=5147`, `feature_metric_row_count=228`,
`segment_metric_row_count=336`, and `verification=passed`. MONETIZATION-001
does not change those results. Its accepted schema version is 8, with
35,525 monetization app profiles and 2,153 monetization theme metrics; the
proxy distribution is `iaa_candidate=6373`,
`iap_or_hybrid_candidate=29152`, and `unknown=0`. Final model weights are not selected in
CONTRACT-002. AUTOMATION-001 is paused until FEISHU-004 and cross-functional
acceptance. The one-issue/one-PR rule continues throughout this sequence.

## FEISHU-004 Phase D3A2 production field-provisioning acceptance

Phase D3A2 field provisioning was accepted in the real Feishu environment on
2026-08-25 under contract version `FEISHU004_V1`. All five business tables were
accessible and all five existing Primary Text bindings were valid. The
sanitized field-operation evidence was:

- Apply started with 5 live fields, targeted 186 non-primary fields, created
  186 fields, and ended with 191 live fields.
- Final reconciliation reported `compatible=186`, `missing=0`, and
  `incompatible=0`; 5 tables were schema-ready and 0 were blocked.
- Apply reported `write_operations=186` and `record_operations=0`.
- The post-apply read-only dry-run reported `create_operations=0`,
  `record_operations=0`, and exit code `0`.

The logical `technical_key` remained bound to each existing Primary Text field
and was not created as a normal field. The 25 existing Feishu default blank
records were not deleted or modified. Field provisioning did not modify DuckDB
or Parquet, and the local worktree remained clean after apply and verification.
Phase D3A2 is therefore production-accepted; the real D3B1 record Dry-run has
not been executed. Group cards and actual role-view configuration remain
pending, and AUTOMATION-001 remains paused. The current focus is D3B1
read-only / dry-run acceptance preparation.

## FEISHU-004 Phase D3B1 local read-only record Dry-run

Phase D3B1 is locally implemented and code-reviewed. The explicit command is
`python -m src sync-feishu-v2 --dry-run`; it has no `--apply`
option or hidden Apply path. It reuses C1, C2, D1, and D2A, authenticates once,
fully checks all five schemas before record reconciliation, and performs field
plus complete paginated table-level record GETs without a role-view filter.
Reconciliation preserves unmanaged blank and nonblank records; duplicate or
stale managed records fail before write, and invalid current-table V2 keys
retain typed-error behavior. The workflow reports zero field writes, record
writes, and deletes.

Development validation uses synthetic typed data and MockTransport only; no
real Feishu record Dry-run has been executed. FEISHU-004 record Apply remains
unimplemented and requires separate authorization. The 25 default blank
records remain unchanged. Role views and group cards remain pending, and
AUTOMATION-001 remains paused. FEISHU-004 is not yet a completed 8/9 milestone.

## Scope guard

AGG-002 adds only raw evidence aggregates and their local storage/export
workflow. MODEL-002 adds descriptive multi-horizon evidence and provisional
lifecycle/stability/seasonality labels without changing the legacy 6M
Momentum formula. BACKTEST-001 validates launch-window evidence without
claiming control for true monetization type. MONETIZATION-001 derives only the
observable-Revenue candidate heuristic from stored snapshots; it does not
estimate IAA revenue,
re-stratify BACKTEST-001, add forecasting, recommendations, CPI or retention
integration, Feishu fields/records/views/dashboards, GitHub Actions, or
scheduling.

MONETIZATION-001 uses policy version
`MONETIZATION001_OBSERVABLE_REVENUE_PROXY_V1` and covers stored months
2023-08 through 2026-07 when that inclusive range is requested. It is not an
observed monetization type, does not estimate IAA advertising revenue, and
requires no Sensor Tower request.

DECISION-001 Phase A uses policy version `DECISION001_V1`. It freezes the
explainable recommendation, risk, confidence, category-fit, migration, and
non-forecast launch-window contracts. Phase B adds schema version 9, five
DuckDB output tables, validated deterministic readers, atomic exact-month
replacement, a stored-evidence-only workflow, the `decide-themes` CLI, and
complete deterministic ZSTD Parquet exports. It reads no network or future
outcome evidence, and it does not alter upstream AGG, MODEL, BACKTEST, or
MONETIZATION outputs. Development uses only synthetic models, fake
repositories, temporary DuckDB, and temporary Parquet. Real-environment
acceptance remains later work. Business-facing metric wording in this issue is
`observable Revenue (USD)`; `revenue_absolute` remains the technical source
field. Observable Revenue is incomplete third-party-platform observable
Revenue, not actual total revenue; it excludes complete IAA advertising
revenue, and proxy labels are candidates rather than verified monetization
types.

The V2 product must keep theme opportunity separate from Product Greenlight.
The latter additionally requires product quality, marketability, creative
performance, CPI / IPM, retention, monetization, LTV / ROAS, production cost,
and team capability.

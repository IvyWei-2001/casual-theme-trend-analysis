# Project Plan

Project: Casual Theme Trend Analysis
Status: Active
Current focus: FEISHU-004 final dashboard business-readability refinement, monthly group/notification-card delivery, final documentation and PR acceptance; AUTOMATION-001 remains paused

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
   Phase A/B/C1/C2/D1/D2A/D3A1/D3A2 field provisioning, D3B2 business-record
   synchronization, and D4C readable Primary Text migration accepted; post-rename
   no-op checks passed; final presentation refinement remains)**
9. **AUTOMATION-001 - monthly automated execution after V2 acceptance
   (paused)**

Current issue focus (FEISHU-004): final dashboard business-readability
refinement, monthly group/notification-card delivery, final documentation and
PR acceptance. AUTOMATION-001 remains paused.

CONTRACT-002, HIST-002, AGG-002, MODEL-002, BACKTEST-001, MONETIZATION-001,
and DECISION-001 are completed and real-environment accepted at their recorded
boundaries. FEISHU-004 is accepted through the D4C readable Primary Text
migration and post-rename no-op checks, but it is not yet complete; the formal
project milestone must not be marked 8/9.
Formal merged milestones: 7/9. Practical implementation progress is
approximately 99%. The remaining scope is final dashboard readability
refinement, the monthly group/notification card, final PR acceptance and
merge, and the paused AUTOMATION-001 milestone.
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

At the D3A2 field-provisioning boundary, the logical `technical_key` remained
bound to each existing Primary Text field and was not created as a normal field;
the later D4C physical storage layout is recorded below. The D3A2 field-only
acceptance did not include business-record synchronization. Field provisioning
did not modify DuckDB or Parquet, and the local worktree remained clean after
apply and verification.

## FEISHU-004 D3B2/D4C accepted production delivery

### FEISHU004_V1 business delivery

DuckDB remains the analytical source of truth and Feishu remains the
presentation and collaboration layer. Five canonical business tables are live
with the following accepted managed-record populations:

| Canonical table | Managed records |
| --- | ---: |
| `theme_decision_overview` | 59 |
| `theme_monthly_history` | 2,153 |
| `theme_subgenre_fit` | 743 |
| `representative_game_evidence` | 21,528 |
| `metric_definitions_data_quality` | 176 |
| **Total** | **24,659** |

The accepted current live state is 24,659 managed records, 0 unmanaged blank
records, and 0 unmanaged nonblank records. No delete support exists. At the
D3B2 record-Apply acceptance boundary, 25 unmanaged blank records were
observed; the later D4C pre-migration live read reported 0 unmanaged blank
records. No FEISHU-004 workflow reported a delete operation.

### D3B2 business-record synchronization acceptance

Real production Apply completed successfully. It created 24,659 managed
records using 249 record-write requests. Final reconciliation reported
`Create=0`, `Update=0`, `Unchanged=24,659`, `stale_managed=0`,
`duplicate_managed_key=0`, `blocked_tables=0`, and `delete_operations=0`.
The DuckDB SHA remained unchanged, no WAL remained, and the worktree remained
clean.

### D4C readable Primary Text migration acceptance

Migration/storage-layout version is `FEISHU004_PRIMARY_DISPLAY_V1`; the
analytical/business contract remains `FEISHU004_V1`. The managed-key format
remains `ctta:v2:<canonical_table_key>:<64-character lowercase SHA-256>`.

The unique live Primary Text field is dynamically detected, is named `记录名称`,
and stores a deterministic business-readable record name. The normal non-primary
Text field `technical_key` stores the full managed key. No Primary-field
switching API was used; existing Record IDs were updated in place.

The current field counts are 191 FEISHU004_V1 logical fields, 186 normal
business non-primary fields from the frozen contract, five additional physical
`technical_key` storage fields, and 196 physical fields across the five tables.

The production migration Apply created 5 normal `technical_key` fields and
updated 24,659 existing records in place using 249 record-write requests. It
created 0 business records and deleted 0 records. Final counts were
`legacy_managed=0`, `migrated_managed=24,659`, `copied_key_title_pending=0`,
`title_drift=0`, `invalid=0`, `conflict=0`, and `duplicate_managed_key=0`.
The final planned field creates and record updates were both 0, final unchanged
was 24,659, and the safety gate passed.

### Post-migration and post-rename no-op acceptance

After the Primary Text field was renamed to `记录名称`, both real read-only
checks completed successfully. The migration no-op Dry-run exited 0 with
5 Primary Text fields, 5 compatible `technical_key` fields, 0 missing fields,
24,659 migrated managed records, 0 legacy managed records, 0 title drift,
0 planned field creates, 0 planned record updates, 24,659 unchanged, 0 field
writes, 0 record writes, 0 deletes, and a passed safety gate.

The normal `sync-feishu-v2 --dry-run` also exited 0 with desired/current/
managed counts of 24,659, `Create=0`, `Update=0`, `Unchanged=24,659`,
unmanaged blank/nonblank counts of 0/0, invalid keys 0, stale managed records 0,
duplicate managed keys 0, blocked tables 0, field writes 0, record writes 0,
deletes 0, and a passed safety gate.

### Feishu presentation state and remaining scope

Five Chinese business role views are configured and four business dashboards are
present. The five Primary Text fields are named `记录名称`. `technical_key`
remains visible in the five default Grid maintenance views and is hidden from
all accepted non-Grid role views and dashboard table views. The accepted
exported Base snapshot contained 196 physical fields and 24,659 records.

Final dashboard business-readability refinement remains pending, as does the
monthly group/notification card. AUTOMATION-001 remains paused. FEISHU-004 is
not yet the completed 8/9 milestone.

### Validation history

D4C1A integrated code validation recorded `python -m pytest -q`: 1,020 passed,
3 warnings, exit 0; Ruff exit 0; mypy exit 0; compileall exit 0; migration CLI
help exit 0; normal sync CLI help exit 0; and diff-check exit 0. No real Feishu
operation occurred during development validation. Real production operations
and read-only acceptance happened later in ordinary Windows PowerShell. The
full test suite was not rerun for this documentation-only task.

Local fact verification recorded an unchanged DuckDB SHA, no WAL, and a clean
final worktree. A temporary untracked local artifact was kept outside the
repository and is not part of this documentation.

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

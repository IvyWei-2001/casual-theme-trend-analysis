"""Read-only FEISHU-004 Phase D1 stored-evidence projection workflow.

This boundary validates an explicit completed-month scope, loads only the
accepted typed DuckDB rows, and delegates the five-table business projection
to the pure Phase C1 implementation.  It does not load application
configuration, inspect metadata, recalculate evidence, access Feishu, or
write DuckDB, Parquet, payload, or reconciliation artifacts.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, Protocol, cast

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
    ThemeGrowthSourceMetric,
    ThemeMarketStructureMetric,
    ThemeRepresentativeGame,
)
from ..analysis.trend_models import ThemeTrendScore
from ..feishu.business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
)
from ..feishu.business_projection import (
    FEISHU_V2_MANAGED_KEY_VERSION,
    FeishuV2BusinessProjection,
    FeishuV2ProjectionSources,
    build_feishu_v2_business_projection,
    validate_feishu_v2_business_projection,
)
from ..feishu.errors import FeishuSourceValidationError
from ..storage import CURRENT_SCHEMA_VERSION, DuckDBRepository
from .errors import WorkflowError
from .models import BackfillMonthRange, MonthlyPeriod

ProjectionVerification = Literal["not_run", "passed"]
ReadOnlyState = Literal["not_used", "verified"]
_EXPECTED_TABLE_KEYS: tuple[str, ...] = tuple(
    table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
_SOURCE_FIELD_NAMES: tuple[str, ...] = (
    "monthly_market_totals",
    "theme_monthly_metrics",
    "theme_market_structure_metrics",
    "theme_growth_source_metrics",
    "theme_model_summaries",
    "theme_trend_scores",
    "theme_monetization_observability_metrics",
    "theme_decision_summaries",
    "theme_launch_window_assessments",
    "theme_decision_risks",
    "theme_category_fit_assessments",
    "theme_migration_hypotheses",
    "theme_representative_games",
)
class FeishuV2StoredProjectionWorkflowError(WorkflowError):
    """Raised when the read-only stored-evidence boundary cannot complete."""


class FeishuV2StoredProjectionRepository(Protocol):
    """Minimal typed, read-only repository seam used by Phase D1."""

    def open_read_only(self) -> object:
        """Open the existing local store without mutation permissions."""

    def verify_read_only_schema(self) -> None:
        """Verify the existing schema without initialization or migration."""

    def get_schema_version(self) -> int:
        """Read the newest stored migration version."""

    def get_monthly_market_totals(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
    ) -> list[MonthlyMarketTotal]: ...

    def get_theme_monthly_metrics(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
    ) -> list[ThemeMonthlyMetric]: ...

    def get_theme_market_structure_metrics(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
    ) -> list[ThemeMarketStructureMetric]: ...

    def get_theme_growth_source_metrics(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
    ) -> list[ThemeGrowthSourceMetric]: ...

    def get_theme_model_summaries(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
    ) -> list[ThemeModelSummary]: ...

    def get_theme_trend_scores(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
    ) -> list[ThemeTrendScore]: ...

    def get_theme_monetization_observability_metrics(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
    ) -> list[ThemeMonetizationObservabilityMetric]: ...

    def get_theme_decision_summaries(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
        decision_policy_version: str | None = None,
    ) -> list[ThemeDecisionSummary]: ...

    def get_theme_launch_window_assessments(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
        decision_policy_version: str | None = None,
        horizon_months: int | None = None,
    ) -> list[ThemeLaunchWindowAssessment]: ...

    def get_theme_decision_risks(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
        decision_policy_version: str | None = None,
        risk_code: str | None = None,
    ) -> list[ThemeDecisionRisk]: ...

    def get_theme_category_fit_assessments(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
        decision_policy_version: str | None = None,
        game_subgenre: str | None = None,
    ) -> list[ThemeCategoryFitAssessment]: ...

    def get_theme_migration_hypotheses(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
        decision_policy_version: str | None = None,
        validated_source_game_subgenre: str | None = None,
        target_observed_game_subgenre: str | None = None,
    ) -> list[ThemeMigrationHypothesis]: ...

    def get_theme_representative_games(
        self,
        scope_name: str | None = None,
        cadence: str = "monthly",
        period_start: date | None = None,
        period_end: date | None = None,
        game_theme: str | None = None,
        evidence_type: str | None = None,
    ) -> list[ThemeRepresentativeGame]: ...

    def close(self) -> None:
        """Close the read-only connection."""


RepositoryFactory = Callable[[Path], FeishuV2StoredProjectionRepository]
@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2StoredProjectionRequest:
    """Explicit completed-month inputs for one D1 projection operation."""

    scope_name: str
    history_start_month: str
    history_end_month: str
    decision_month: str
    database_path: Path | None = None
    plan_only: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.scope_name, str) or not self.scope_name.strip():
            raise WorkflowError("scope_name must be a non-empty string")
        for field_name in (
            "history_start_month",
            "history_end_month",
            "decision_month",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise WorkflowError(f"{field_name} must be a non-empty string")
        if self.database_path is None:
            if not self.plan_only:
                raise WorkflowError("database_path is required for stored projection")
        elif not isinstance(self.database_path, (Path, str)) or not str(self.database_path).strip():
            raise WorkflowError("database_path must be a non-empty path")
        else:
            object.__setattr__(self, "database_path", Path(self.database_path))
        if not isinstance(self.plan_only, bool):
            raise WorkflowError("plan_only must be a boolean")

    def __repr__(self) -> str:
        return (
            "FeishuV2StoredProjectionRequest("
            f"scope_configured={bool(self.scope_name.strip())!r}, "
            f"history_start_month={self.history_start_month!r}, "
            f"history_end_month={self.history_end_month!r}, "
            f"decision_month={self.decision_month!r}, "
            f"database_configured={self.database_path is not None!r}, "
            f"plan_only={self.plan_only!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2StoredProjectionPlan:
    """Sanitized deterministic plan produced without local-store access."""

    contract_version: str
    managed_key_version: str
    scope_configured: bool
    history_month_count: int
    history_start_month: str
    history_end_month: str
    decision_month: str
    expected_table_keys: tuple[str, ...]
    configuration_accessed: bool = False
    credentials_accessed: bool = False
    database_accessed: bool = False
    network_accessed: bool = False
    file_writes_performed: bool = False

    def __post_init__(self) -> None:
        if self.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
            raise WorkflowError("stored projection contract version is unsupported")
        if self.managed_key_version != FEISHU_V2_MANAGED_KEY_VERSION:
            raise WorkflowError("stored projection managed-key version is unsupported")
        if not isinstance(self.scope_configured, bool) or not self.scope_configured:
            raise WorkflowError("stored projection scope must be configured")
        if isinstance(self.history_month_count, bool) or self.history_month_count < 1:
            raise WorkflowError("stored projection history must contain a month")
        if self.expected_table_keys != _EXPECTED_TABLE_KEYS:
            raise WorkflowError("stored projection table keys are not canonical")
        access_flags = (
            self.configuration_accessed,
            self.credentials_accessed,
            self.database_accessed,
            self.network_accessed,
            self.file_writes_performed,
        )
        if any(flag is not False for flag in access_flags):
            raise WorkflowError("stored projection plan must be access-free")

    def __repr__(self) -> str:
        return (
            "FeishuV2StoredProjectionPlan("
            f"contract_version={self.contract_version!r}, "
            f"managed_key_version={self.managed_key_version!r}, "
            f"scope_configured={self.scope_configured!r}, "
            f"history_month_count={self.history_month_count!r}, "
            f"history_start_month={self.history_start_month!r}, "
            f"history_end_month={self.history_end_month!r}, "
            f"decision_month={self.decision_month!r}, "
            f"expected_table_keys={self.expected_table_keys!r}, "
            "configuration_accessed=False, credentials_accessed=False, "
            "database_accessed=False, network_accessed=False, "
            "file_writes_performed=False)"
        )

    @property
    def configuration(self) -> bool:
        """Return the sanitized plan configuration-access state."""

        return self.configuration_accessed

    @property
    def credentials(self) -> bool:
        """Return the sanitized plan credentials-access state."""

        return self.credentials_accessed

    @property
    def database(self) -> bool:
        """Return the sanitized plan database-access state."""

        return self.database_accessed

    @property
    def network(self) -> bool:
        """Return the sanitized plan network-access state."""

        return self.network_accessed

    @property
    def file_writes(self) -> bool:
        """Return the sanitized plan file-write state."""

        return self.file_writes_performed


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2StoredSourceCounts:
    """Sanitized counts for the thirteen accepted stored source families."""

    monthly_market_totals: int = 0
    theme_monthly_metrics: int = 0
    theme_market_structure_metrics: int = 0
    theme_growth_source_metrics: int = 0
    theme_model_summaries: int = 0
    theme_trend_scores: int = 0
    theme_monetization_observability_metrics: int = 0
    theme_decision_summaries: int = 0
    theme_launch_window_assessments: int = 0
    theme_decision_risks: int = 0
    theme_category_fit_assessments: int = 0
    theme_migration_hypotheses: int = 0
    theme_representative_games: int = 0

    def __post_init__(self) -> None:
        values = tuple(getattr(self, field_name) for field_name in _SOURCE_FIELD_NAMES)
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in values
        ):
            raise WorkflowError("stored projection source counts must be non-negative integers")

    @property
    def as_mapping(self) -> Mapping[str, int]:
        return MappingProxyType(
            {field_name: getattr(self, field_name) for field_name in _SOURCE_FIELD_NAMES}
        )

    def __repr__(self) -> str:
        values = ", ".join(
            f"{field_name}={getattr(self, field_name)!r}" for field_name in _SOURCE_FIELD_NAMES
        )
        return f"FeishuV2StoredSourceCounts({values})"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2ProjectedTableCounts:
    """Sanitized counts for the five canonical projected tables."""

    theme_decision_overview: int = 0
    theme_monthly_history: int = 0
    theme_subgenre_fit: int = 0
    representative_game_evidence: int = 0
    metric_definitions_data_quality: int = 0

    def __post_init__(self) -> None:
        values = tuple(getattr(self, key) for key in _EXPECTED_TABLE_KEYS)
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in values
        ):
            raise WorkflowError("projected table counts must be non-negative integers")

    @property
    def as_mapping(self) -> Mapping[str, int]:
        return MappingProxyType(
            {table_key: getattr(self, table_key) for table_key in _EXPECTED_TABLE_KEYS}
        )

    @property
    def total_record_count(self) -> int:
        return sum(self.as_mapping.values())

    def __repr__(self) -> str:
        values = ", ".join(
            f"{table_key}={getattr(self, table_key)!r}"
            for table_key in _EXPECTED_TABLE_KEYS
        )
        return f"FeishuV2ProjectedTableCounts({values})"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2StoredProjectionResult:
    """Sanitized result with the complete projection retained privately."""

    plan_only: bool
    contract_version: str
    managed_key_version: str
    history_month_count: int
    history_start_month: str
    history_end_month: str
    decision_month: str
    source_counts: FeishuV2StoredSourceCounts
    projected_table_counts: FeishuV2ProjectedTableCounts
    total_projection_records: int
    schema_version: int | None
    verification_state: ProjectionVerification
    read_only_state: ReadOnlyState
    projection: FeishuV2BusinessProjection | None = field(default=None, repr=False)
    plan: FeishuV2StoredProjectionPlan | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.plan_only, bool):
            raise WorkflowError("stored projection result plan_only must be a boolean")
        if self.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
            raise WorkflowError("stored projection result contract version is unsupported")
        if self.managed_key_version != FEISHU_V2_MANAGED_KEY_VERSION:
            raise WorkflowError("stored projection result managed-key version is unsupported")
        if isinstance(self.history_month_count, bool) or self.history_month_count < 1:
            raise WorkflowError("stored projection result history count is invalid")
        if (
            isinstance(self.total_projection_records, bool)
            or not isinstance(self.total_projection_records, int)
            or self.total_projection_records < 0
        ):
            raise WorkflowError("stored projection total record count is invalid")
        if self.total_projection_records != self.projected_table_counts.total_record_count:
            raise WorkflowError("stored projection table counts do not reconcile")
        if self.plan_only:
            if self.schema_version is not None or self.verification_state != "not_run":
                raise WorkflowError("plan-only result cannot report readback verification")
            if (
                self.read_only_state != "not_used"
                or self.projection is not None
                or self.plan is None
            ):
                raise WorkflowError("plan-only result must remain access-free")
        else:
            if self.schema_version != CURRENT_SCHEMA_VERSION:
                raise WorkflowError("stored projection result schema version is invalid")
            if self.verification_state != "passed" or self.read_only_state != "verified":
                raise WorkflowError("stored projection result must be verified")
            if self.projection is None or self.plan is not None:
                raise WorkflowError("read-only result projection state is invalid")

    @property
    def record_counts(self) -> Mapping[str, int]:
        """Return sanitized projected-table counts."""

        return self.projected_table_counts.as_mapping

    def __repr__(self) -> str:
        return (
            "FeishuV2StoredProjectionResult("
            f"plan_only={self.plan_only!r}, "
            f"contract_version={self.contract_version!r}, "
            f"managed_key_version={self.managed_key_version!r}, "
            f"history_month_count={self.history_month_count!r}, "
            f"decision_month={self.decision_month!r}, "
            f"source_counts={self.source_counts!r}, "
            f"projected_table_counts={self.projected_table_counts!r}, "
            f"total_projection_records={self.total_projection_records!r}, "
            f"schema_version={self.schema_version!r}, "
            f"verification_state={self.verification_state!r}, "
            f"read_only_state={self.read_only_state!r})"
        )


def build_feishu_v2_stored_projection_plan(
    request: FeishuV2StoredProjectionRequest,
    *,
    current_utc: datetime | date | None = None,
) -> FeishuV2StoredProjectionPlan:
    """Validate D1 inputs and return a plan without accessing any resources."""

    month_range, decision_period = _validate_request_periods(request, current_utc=current_utc)
    return _build_plan(request, month_range, decision_period)


def run_feishu_v2_stored_projection_workflow(
    request: FeishuV2StoredProjectionRequest,
    *,
    current_utc: datetime | date | None = None,
    repository: FeishuV2StoredProjectionRepository | None = None,
    repository_factory: RepositoryFactory | None = None,
) -> FeishuV2StoredProjectionResult:
    """Load stored evidence read-only and build the pure C1 projection."""

    if not isinstance(request, FeishuV2StoredProjectionRequest):
        raise WorkflowError("stored projection request has an unsupported model")
    if repository is not None and repository_factory is not None:
        raise WorkflowError("provide either repository or repository_factory, not both")

    month_range, decision_period = _validate_request_periods(request, current_utc=current_utc)
    plan = _build_plan(request, month_range, decision_period)
    if request.plan_only:
        return _plan_result(plan)
    if request.database_path is None:
        raise WorkflowError("database_path is required for stored projection")
    if not request.database_path.is_file():
        raise FeishuV2StoredProjectionWorkflowError(
            "stored projection database file must already exist"
        )

    active_repository = repository
    try:
        if active_repository is None:
            factory = DuckDBRepository if repository_factory is None else repository_factory
            active_repository = factory(request.database_path)
        sources, schema_version = _load_sources(
            active_repository,
            request=request,
            month_range=month_range,
            decision_period=decision_period,
        )
        projection = build_feishu_v2_business_projection(sources)
        validated_projection = validate_feishu_v2_business_projection(projection)
        source_counts = _source_counts(sources)
        table_counts = _projected_table_counts(validated_projection)
        return FeishuV2StoredProjectionResult(
            plan_only=False,
            contract_version=FEISHU_BUSINESS_CONTRACT_VERSION,
            managed_key_version=FEISHU_V2_MANAGED_KEY_VERSION,
            history_month_count=len(month_range.periods),
            history_start_month=month_range.start_month,
            history_end_month=month_range.end_month,
            decision_month=decision_period.month,
            source_counts=source_counts,
            projected_table_counts=table_counts,
            total_projection_records=validated_projection.total_record_count,
            schema_version=schema_version,
            verification_state="passed",
            read_only_state="verified",
            projection=validated_projection,
        )
    except FeishuV2StoredProjectionWorkflowError:
        raise
    except (WorkflowError, FeishuSourceValidationError):
        raise
    except Exception as error:
        raise FeishuV2StoredProjectionWorkflowError(
            "stored projection read-only loading failed"
        ) from error
    finally:
        if active_repository is not None:
            try:
                active_repository.close()
            except Exception as error:
                raise FeishuV2StoredProjectionWorkflowError(
                    "stored projection read-only close failed"
                ) from error


def build_feishu_v2_stored_projection(
    request: FeishuV2StoredProjectionRequest,
    *,
    current_utc: datetime | date | None = None,
    repository: FeishuV2StoredProjectionRepository | None = None,
    repository_factory: RepositoryFactory | None = None,
) -> FeishuV2StoredProjectionResult:
    """Compatibility alias for the D1 stored projection workflow."""

    return run_feishu_v2_stored_projection_workflow(
        request,
        current_utc=current_utc,
        repository=repository,
        repository_factory=repository_factory,
    )


def format_feishu_v2_stored_projection_summary(
    summary: FeishuV2StoredProjectionPlan | FeishuV2StoredProjectionResult,
) -> str:
    """Format only deterministic contract, count, and access-state evidence."""

    if isinstance(summary, FeishuV2StoredProjectionResult) and summary.plan_only:
        if summary.plan is None:
            raise WorkflowError("plan-only result is missing its sanitized plan")
        return format_feishu_v2_stored_projection_summary(summary.plan)
    if isinstance(summary, FeishuV2StoredProjectionPlan):
        return "\n".join(
            (
                "FEISHU-004 stored projection plan:",
                "mode=plan-only",
                f"contract_version={summary.contract_version}",
                f"managed_key_version={summary.managed_key_version}",
                f"scope_configured={str(summary.scope_configured).lower()}",
                f"history_month_count={summary.history_month_count}",
                f"history_start_month={summary.history_start_month}",
                f"history_end_month={summary.history_end_month}",
                f"decision_month={summary.decision_month}",
                f"expected_table_keys={','.join(summary.expected_table_keys)}",
                "configuration=false",
                "credentials=false",
                "database=false",
                "network=false",
                "file_writes=false",
            )
        )
    lines = [
        "FEISHU-004 stored projection:",
        f"mode={'plan-only' if summary.plan_only else 'read-only'}",
        f"contract_version={summary.contract_version}",
        f"managed_key_version={summary.managed_key_version}",
        f"history_month_count={summary.history_month_count}",
        f"history_start_month={summary.history_start_month}",
        f"history_end_month={summary.history_end_month}",
        f"decision_month={summary.decision_month}",
        f"schema_version={_display(summary.schema_version)}",
        f"verification_state={summary.verification_state}",
        f"read_only_state={summary.read_only_state}",
    ]
    lines.extend(
        f"{field_name}={getattr(summary.source_counts, field_name)}"
        for field_name in _SOURCE_FIELD_NAMES
    )
    lines.extend(
        f"{table_key}={getattr(summary.projected_table_counts, table_key)}"
        for table_key in _EXPECTED_TABLE_KEYS
    )
    lines.append(f"total_projection_records={summary.total_projection_records}")
    return "\n".join(lines)


def _validate_request_periods(
    request: FeishuV2StoredProjectionRequest,
    *,
    current_utc: datetime | date | None,
) -> tuple[BackfillMonthRange, MonthlyPeriod]:
    if not isinstance(request, FeishuV2StoredProjectionRequest):
        raise WorkflowError("stored projection request has an unsupported model")
    clock_value: datetime | date = datetime.now(UTC) if current_utc is None else current_utc
    if not isinstance(clock_value, (datetime, date)):
        raise WorkflowError("current UTC time must be a date or timezone-aware datetime")
    month_range = BackfillMonthRange.parse(
        request.history_start_month,
        request.history_end_month,
        current_utc=clock_value,
    )
    decision_period = MonthlyPeriod.parse(request.decision_month, current_utc=clock_value)
    if not (
        month_range.periods[0].period_start
        <= decision_period.period_start
        <= month_range.periods[-1].period_start
    ):
        raise WorkflowError("decision month must be inside the history range")
    return month_range, decision_period


def _build_plan(
    request: FeishuV2StoredProjectionRequest,
    month_range: BackfillMonthRange,
    decision_period: MonthlyPeriod,
) -> FeishuV2StoredProjectionPlan:
    return FeishuV2StoredProjectionPlan(
        contract_version=FEISHU_BUSINESS_CONTRACT_VERSION,
        managed_key_version=FEISHU_V2_MANAGED_KEY_VERSION,
        scope_configured=bool(request.scope_name.strip()),
        history_month_count=len(month_range.periods),
        history_start_month=month_range.start_month,
        history_end_month=month_range.end_month,
        decision_month=decision_period.month,
        expected_table_keys=_EXPECTED_TABLE_KEYS,
    )


def _plan_result(plan: FeishuV2StoredProjectionPlan) -> FeishuV2StoredProjectionResult:
    return FeishuV2StoredProjectionResult(
        plan_only=True,
        contract_version=plan.contract_version,
        managed_key_version=plan.managed_key_version,
        history_month_count=plan.history_month_count,
        history_start_month=plan.history_start_month,
        history_end_month=plan.history_end_month,
        decision_month=plan.decision_month,
        source_counts=FeishuV2StoredSourceCounts(),
        projected_table_counts=FeishuV2ProjectedTableCounts(),
        total_projection_records=0,
        schema_version=None,
        verification_state="not_run",
        read_only_state="not_used",
        plan=plan,
    )


def _load_sources(
    repository: FeishuV2StoredProjectionRepository,
    *,
    request: FeishuV2StoredProjectionRequest,
    month_range: BackfillMonthRange,
    decision_period: MonthlyPeriod,
) -> tuple[FeishuV2ProjectionSources, int]:
    try:
        repository.open_read_only()
        repository.verify_read_only_schema()
        schema_version = repository.get_schema_version()
    except Exception as error:
        raise FeishuV2StoredProjectionWorkflowError(
            "stored projection read-only schema verification failed"
        ) from error
    if isinstance(schema_version, bool) or not isinstance(schema_version, int):
        raise FeishuV2StoredProjectionWorkflowError(
            "stored projection read-only schema version is invalid"
        )
    if schema_version != CURRENT_SCHEMA_VERSION:
        raise FeishuV2StoredProjectionWorkflowError(
            "stored projection requires schema version 9"
        )

    history_start = month_range.periods[0]
    history_end = month_range.periods[-1]
    decision_start = decision_period.period_start
    decision_end = decision_period.period_end
    try:
        monthly_market_totals = _load_family(
            repository.get_monthly_market_totals(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=history_start.period_start,
                period_end=history_end.period_end,
            ),
            MonthlyMarketTotal,
            _period_identity,
            scope_name=request.scope_name,
            periods=month_range.periods,
        )
        theme_monthly_metrics = _load_family(
            repository.get_theme_monthly_metrics(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=history_start.period_start,
                period_end=history_end.period_end,
            ),
            ThemeMonthlyMetric,
            _theme_identity,
            scope_name=request.scope_name,
            periods=month_range.periods,
        )
        theme_market_structure_metrics = _load_family(
            repository.get_theme_market_structure_metrics(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=history_start.period_start,
                period_end=history_end.period_end,
            ),
            ThemeMarketStructureMetric,
            _theme_identity,
            scope_name=request.scope_name,
            periods=month_range.periods,
        )
        theme_growth_source_metrics = _load_family(
            repository.get_theme_growth_source_metrics(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=history_start.period_start,
                period_end=history_end.period_end,
            ),
            ThemeGrowthSourceMetric,
            _theme_identity,
            scope_name=request.scope_name,
            periods=month_range.periods,
        )
        theme_model_summaries = _load_family(
            repository.get_theme_model_summaries(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=history_start.period_start,
                period_end=history_end.period_end,
            ),
            ThemeModelSummary,
            _theme_identity,
            scope_name=request.scope_name,
            periods=month_range.periods,
        )
        theme_trend_scores = _load_family(
            repository.get_theme_trend_scores(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=history_start.period_start,
                period_end=history_end.period_end,
            ),
            ThemeTrendScore,
            _theme_identity,
            scope_name=request.scope_name,
            periods=month_range.periods,
        )
        theme_monetization_observability_metrics = _load_family(
            repository.get_theme_monetization_observability_metrics(
                scope_name=request.scope_name,
                cadence="monthly",
            ),
            ThemeMonetizationObservabilityMetric,
            _theme_identity,
            scope_name=request.scope_name,
            periods=month_range.periods,
            allow_out_of_range=True,
        )
        theme_decision_summaries = _load_family(
            repository.get_theme_decision_summaries(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=decision_start,
                period_end=decision_end,
            ),
            ThemeDecisionSummary,
            _decision_identity,
            scope_name=request.scope_name,
            periods=(decision_period,),
        )
        theme_launch_window_assessments = _load_family(
            repository.get_theme_launch_window_assessments(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=decision_start,
                period_end=decision_end,
            ),
            ThemeLaunchWindowAssessment,
            _decision_identity,
            scope_name=request.scope_name,
            periods=(decision_period,),
        )
        theme_decision_risks = _load_family(
            repository.get_theme_decision_risks(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=decision_start,
                period_end=decision_end,
            ),
            ThemeDecisionRisk,
            _decision_identity,
            scope_name=request.scope_name,
            periods=(decision_period,),
        )
        theme_category_fit_assessments = _load_family(
            repository.get_theme_category_fit_assessments(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=decision_start,
                period_end=decision_end,
            ),
            ThemeCategoryFitAssessment,
            _decision_identity,
            scope_name=request.scope_name,
            periods=(decision_period,),
        )
        theme_migration_hypotheses = _load_family(
            repository.get_theme_migration_hypotheses(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=decision_start,
                period_end=decision_end,
            ),
            ThemeMigrationHypothesis,
            _decision_identity,
            scope_name=request.scope_name,
            periods=(decision_period,),
        )
        theme_representative_games = _load_family(
            repository.get_theme_representative_games(
                scope_name=request.scope_name,
                cadence="monthly",
                period_start=history_start.period_start,
                period_end=history_end.period_end,
            ),
            ThemeRepresentativeGame,
            _representative_identity,
            scope_name=request.scope_name,
            periods=month_range.periods,
        )
    except FeishuV2StoredProjectionWorkflowError:
        raise
    except Exception as error:
        raise FeishuV2StoredProjectionWorkflowError(
            "stored projection typed-reader loading failed"
        ) from error

    source_bundle = FeishuV2ProjectionSources(
        scope_name=request.scope_name,
        monthly_market_totals=monthly_market_totals,
        theme_monthly_metrics=theme_monthly_metrics,
        theme_market_structure_metrics=theme_market_structure_metrics,
        theme_growth_source_metrics=theme_growth_source_metrics,
        theme_model_summaries=theme_model_summaries,
        theme_trend_scores=theme_trend_scores,
        theme_monetization_observability_metrics=theme_monetization_observability_metrics,
        theme_decision_summaries=theme_decision_summaries,
        theme_launch_window_assessments=theme_launch_window_assessments,
        theme_decision_risks=theme_decision_risks,
        theme_category_fit_assessments=theme_category_fit_assessments,
        theme_migration_hypotheses=theme_migration_hypotheses,
        theme_representative_games=theme_representative_games,
    )
    _validate_source_relationships(source_bundle)
    return source_bundle, schema_version


def _load_family[StoredRow](
    raw_rows: object,
    model: type[StoredRow],
    identity: Callable[[StoredRow], tuple[object, ...]],
    *,
    scope_name: str,
    periods: Sequence[MonthlyPeriod],
    allow_out_of_range: bool = False,
) -> tuple[StoredRow, ...]:
    if isinstance(raw_rows, (str, bytes)) or not isinstance(raw_rows, Sequence):
        raise FeishuV2StoredProjectionWorkflowError(
            "stored projection typed reader returned an invalid row collection"
        )
    expected_periods = {
        (period.period_start, period.period_end) for period in periods
    }
    rows: list[StoredRow] = []
    identities: set[tuple[object, ...]] = set()
    for row in raw_rows:
        if not isinstance(row, model):
            raise FeishuV2StoredProjectionWorkflowError(
                "stored projection typed reader returned an unexpected model"
            )
        period_identity = _period_identity(row)
        if period_identity[0] != scope_name or period_identity[1] != "monthly":
            raise FeishuV2StoredProjectionWorkflowError(
                "stored projection source row is outside the requested monthly scope"
            )
        if (period_identity[2], period_identity[3]) not in expected_periods:
            if allow_out_of_range:
                continue
            raise FeishuV2StoredProjectionWorkflowError(
                "stored projection source row is outside the requested monthly scope"
            )
        row_identity = identity(row)
        if row_identity in identities:
            raise FeishuV2StoredProjectionWorkflowError(
                "stored projection source contains duplicate typed identity"
            )
        identities.add(row_identity)
        rows.append(row)
    return tuple(sorted(rows, key=lambda row: _identity_sort_key(identity(row))))


def _validate_source_relationships(sources: FeishuV2ProjectionSources) -> None:
    total_periods = {_period_identity(row) for row in sources.monthly_market_totals}
    anchor_periods = {_period_identity(row) for row in sources.theme_monthly_metrics}
    if total_periods != anchor_periods:
        raise FeishuV2StoredProjectionWorkflowError(
            "stored monthly totals and theme metrics do not cover matching periods"
        )
    if len(total_periods) != len(sources.monthly_market_totals):
        raise FeishuV2StoredProjectionWorkflowError(
            "stored monthly totals must contain one row per represented month"
        )
    decision_children = (
        *sources.theme_launch_window_assessments,
        *sources.theme_decision_risks,
        *sources.theme_category_fit_assessments,
        *sources.theme_migration_hypotheses,
    )
    if sources.theme_decision_summaries:
        decision_period = _period_identity(sources.theme_decision_summaries[0])
        if any(_period_identity(row) != decision_period for row in decision_children):
            raise FeishuV2StoredProjectionWorkflowError(
                "stored decision child is outside the decision month"
            )
    elif decision_children:
        raise FeishuV2StoredProjectionWorkflowError(
            "stored decision child has no decision summary"
        )


def _source_counts(sources: FeishuV2ProjectionSources) -> FeishuV2StoredSourceCounts:
    return FeishuV2StoredSourceCounts(
        **{
            field_name: len(getattr(sources, field_name))
            for field_name in _SOURCE_FIELD_NAMES
        }
    )


def _projected_table_counts(
    projection: FeishuV2BusinessProjection,
) -> FeishuV2ProjectedTableCounts:
    counts = projection.record_counts
    if tuple(counts) != _EXPECTED_TABLE_KEYS:
        raise FeishuV2StoredProjectionWorkflowError(
            "stored projection produced non-canonical table order"
        )
    return FeishuV2ProjectedTableCounts(
        **{table_key: counts[table_key] for table_key in _EXPECTED_TABLE_KEYS}
    )


def _period_identity(row: object) -> tuple[str, str, date, date]:
    value = cast(Any, row)
    return (
        cast(str, value.scope_name),
        cast(str, value.cadence),
        cast(date, value.period_start),
        cast(date, value.period_end),
    )


def _theme_identity(row: object) -> tuple[object, ...]:
    value = cast(Any, row)
    return (*_period_identity(row), cast(str, value.game_theme))


def _decision_identity(row: object) -> tuple[object, ...]:
    value = cast(Any, row)
    return tuple(cast(tuple[object, ...], value.identity))


def _representative_identity(row: object) -> tuple[object, ...]:
    value = cast(Any, row)
    return (
        *_period_identity(row),
        value.game_theme,
        value.evidence_type,
        value.evidence_rank,
    )


def _identity_sort_key(identity: tuple[object, ...]) -> str:
    return json.dumps(
        [_sortable_identity_value(value) for value in identity],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _sortable_identity_value(value: object) -> Mapping[str, str]:
    if value is None:
        return {"type": "null", "value": ""}
    if isinstance(value, StrEnum):
        return {"type": "enum", "value": value.value}
    if isinstance(value, datetime):
        return {"type": "datetime", "value": value.astimezone(UTC).isoformat()}
    if isinstance(value, date):
        return {"type": "date", "value": value.isoformat()}
    if isinstance(value, bool):
        return {"type": "bool", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "int", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": str(value)}
    if isinstance(value, str):
        return {"type": "str", "value": value}
    return {"type": type(value).__name__, "value": str(value)}


def _display(value: object) -> str:
    return "" if value is None else str(value)


__all__ = [
    "FeishuV2ProjectedTableCounts",
    "FeishuV2StoredProjectionPlan",
    "FeishuV2StoredProjectionRepository",
    "FeishuV2StoredProjectionRequest",
    "FeishuV2StoredProjectionResult",
    "FeishuV2StoredProjectionWorkflowError",
    "FeishuV2StoredSourceCounts",
    "build_feishu_v2_stored_projection",
    "build_feishu_v2_stored_projection_plan",
    "format_feishu_v2_stored_projection_summary",
    "run_feishu_v2_stored_projection_workflow",
]

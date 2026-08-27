"""Pure FEISHU-004 Phase C1 business-record projection.

The projection boundary consumes only accepted typed analytical and decision
rows.  It does not load configuration, read storage, construct a Feishu
client, make HTTP requests, or build Feishu API payloads.  The Phase A
business registry and Phase B schema plan remain the only sources of field and
identity metadata.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time
from enum import StrEnum
from functools import lru_cache
from hashlib import sha256
from math import isfinite
from types import MappingProxyType
from typing import Any, Final, cast

from ..analysis.decision_models import (
    DECISION_HORIZONS,
    RiskCode,
    RiskSeverity,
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
from .business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
    FEISHU_DATA_QUALITY_STATUS_SPECS,
    FEISHU_METRIC_DEFINITION_SPECS,
    FEISHU_SOURCE_FIELD_REGISTRY,
    FEISHU_SOURCE_MODEL_REGISTRY,
    FeishuBusinessDeliveryContract,
    FeishuBusinessFieldSourceSpec,
    FeishuBusinessFieldSpec,
    FeishuBusinessTableSpec,
    FeishuDataQualityStatusSpec,
    FeishuMetricDefinitionSpec,
    FeishuRecordIdentitySpec,
    build_feishu_business_delivery_contract,
    validate_feishu_business_delivery_contract,
)
from .business_schema import (
    FeishuV2SchemaPlan,
    FeishuV2TableSchemaPlan,
    build_feishu_v2_schema_plan,
    validate_feishu_v2_schema_plan,
)
from .errors import FeishuSourceValidationError

FEISHU_V2_MANAGED_KEY_VERSION: Final[str] = "ctta:v2"
_CANONICAL_TABLE_KEYS: Final[frozenset[str]] = frozenset(
    table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
_CANONICAL_TABLE_KEY_PATTERN: Final[str] = "|".join(
    re.escape(table_key) for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
FEISHU_V2_MANAGED_KEY_PATTERN: Final[re.Pattern[str]] = re.compile(
    rf"^{re.escape(FEISHU_V2_MANAGED_KEY_VERSION)}:"
    rf"(?:{_CANONICAL_TABLE_KEY_PATTERN}):[0-9a-f]{{64}}$"
)
FEISHU_V2_MARKET_SCOPE_STATEMENT: Final[str] = (
    "WW Puzzle/Tabletop selected Top-N sample (cap 1000)"
)
FEISHU_V2_REPRESENTATIVE_SOURCE_METADATA_LIMITATION: Final[str] = (
    "Presentation note that only typed row metadata is available; no raw metadata join is allowed."
)
FEISHU_V2_MIGRATION_SUPPORTING_EVIDENCE_CODES: Final[tuple[str, ...]] = (
    "validated_source_fit",
    "observed_target_fit",
)
FEISHU_V2_MIGRATION_RISK_LIMITATION_CODES: Final[tuple[RiskCode, ...]] = (
    RiskCode.MIGRATION_NOT_VALIDATED,
)

_JSON_KWARGS: Final[dict[str, Any]] = {
    "ensure_ascii": False,
    "separators": (",", ":"),
}
_MISSING: Final[object] = object()
_RISK_SEVERITY_ORDER: Final[Mapping[RiskSeverity, int]] = MappingProxyType(
    {
        RiskSeverity.HIGH: 0,
        RiskSeverity.MEDIUM: 1,
        RiskSeverity.LOW: 2,
    }
)


def _is_canonical_table_key(value: object) -> bool:
    return isinstance(value, str) and value in _CANONICAL_TABLE_KEYS


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2ProjectionSources:
    """Immutable typed source rows accepted by the Phase C1 adapter."""

    scope_name: str
    monthly_market_totals: tuple[MonthlyMarketTotal, ...] = ()
    theme_monthly_metrics: tuple[ThemeMonthlyMetric, ...] = ()
    theme_market_structure_metrics: tuple[ThemeMarketStructureMetric, ...] = ()
    theme_growth_source_metrics: tuple[ThemeGrowthSourceMetric, ...] = ()
    theme_model_summaries: tuple[ThemeModelSummary, ...] = ()
    theme_trend_scores: tuple[ThemeTrendScore, ...] = ()
    theme_monetization_observability_metrics: tuple[
        ThemeMonetizationObservabilityMetric, ...
    ] = ()
    theme_decision_summaries: tuple[ThemeDecisionSummary, ...] = ()
    theme_launch_window_assessments: tuple[ThemeLaunchWindowAssessment, ...] = ()
    theme_decision_risks: tuple[ThemeDecisionRisk, ...] = ()
    theme_category_fit_assessments: tuple[ThemeCategoryFitAssessment, ...] = ()
    theme_migration_hypotheses: tuple[ThemeMigrationHypothesis, ...] = ()
    theme_representative_games: tuple[ThemeRepresentativeGame, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.scope_name, str) or not self.scope_name.strip():
            raise FeishuSourceValidationError(
                "FEISHU-004 projection scope_name must be a non-empty string"
            )
        for field_name, model in _PROJECTION_SOURCE_FIELDS:
            raw_rows = getattr(self, field_name)
            if isinstance(raw_rows, (str, bytes)) or not isinstance(raw_rows, Sequence):
                raise FeishuSourceValidationError(
                    "FEISHU-004 projection sources must contain typed row tuples"
                )
            rows = tuple(raw_rows)
            if any(not isinstance(row, model) for row in rows):
                raise FeishuSourceValidationError(
                    "FEISHU-004 projection sources contain an unsupported typed row"
                )
            if any(row.scope_name != self.scope_name for row in rows):
                raise FeishuSourceValidationError(
                    "FEISHU-004 projection sources contain mixed scopes"
                )
            object.__setattr__(self, field_name, rows)

    @property
    def monthly_totals(self) -> tuple[MonthlyMarketTotal, ...]:
        """Compatibility alias for the stored monthly-total population."""

        return self.monthly_market_totals

    @property
    def theme_metrics(self) -> tuple[ThemeMonthlyMetric, ...]:
        """Compatibility alias for the history anchor population."""

        return self.theme_monthly_metrics

    @property
    def market_structure_metrics(self) -> tuple[ThemeMarketStructureMetric, ...]:
        """Compatibility alias for the market-structure source family."""

        return self.theme_market_structure_metrics

    @property
    def growth_source_metrics(self) -> tuple[ThemeGrowthSourceMetric, ...]:
        """Compatibility alias for the growth-source source family."""

        return self.theme_growth_source_metrics

    @property
    def model_summaries(self) -> tuple[ThemeModelSummary, ...]:
        """Compatibility alias for the model-summary source family."""

        return self.theme_model_summaries

    @property
    def trend_scores(self) -> tuple[ThemeTrendScore, ...]:
        """Compatibility alias for the legacy trend-score source family."""

        return self.theme_trend_scores

    @property
    def monetization_observability_metrics(
        self,
    ) -> tuple[ThemeMonetizationObservabilityMetric, ...]:
        """Compatibility alias for monetization observability rows."""

        return self.theme_monetization_observability_metrics

    @property
    def decision_summaries(self) -> tuple[ThemeDecisionSummary, ...]:
        """Compatibility alias for decision summaries."""

        return self.theme_decision_summaries

    @property
    def launch_window_assessments(self) -> tuple[ThemeLaunchWindowAssessment, ...]:
        """Compatibility alias for launch-window child rows."""

        return self.theme_launch_window_assessments

    @property
    def decision_risks(self) -> tuple[ThemeDecisionRisk, ...]:
        """Compatibility alias for normalized decision risks."""

        return self.theme_decision_risks

    @property
    def category_fit_assessments(self) -> tuple[ThemeCategoryFitAssessment, ...]:
        """Compatibility alias for category-fit rows."""

        return self.theme_category_fit_assessments

    @property
    def migration_hypotheses(self) -> tuple[ThemeMigrationHypothesis, ...]:
        """Compatibility alias for migration-hypothesis rows."""

        return self.theme_migration_hypotheses

    @property
    def representative_games(self) -> tuple[ThemeRepresentativeGame, ...]:
        """Compatibility alias for representative-game rows."""

        return self.theme_representative_games

    def __repr__(self) -> str:
        counts = ", ".join(
            f"{field_name}={len(getattr(self, field_name))!r}"
            for field_name, _model in _PROJECTION_SOURCE_FIELDS
        )
        return f"FeishuV2ProjectionSources(scope_name_configured=True, {counts})"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2ProjectedRecord:
    """One complete logical business row with a private key and display name.

    ``managed_key`` remains the logical identity from ``FEISHU004_V1``.  The
    D4C1 storage adapter writes it to the normal ``technical_key`` field while
    ``record_name`` is written to the dynamically discovered Primary Text
    field.
    """

    table_key: str
    record_type: str | None
    source_identity: tuple[object, ...]
    managed_key: str
    fields: Mapping[str, object]
    record_name: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.table_key, str) or not self.table_key:
            raise FeishuSourceValidationError("projected record table key is invalid")
        if self.record_type is not None and (
            not isinstance(self.record_type, str) or not self.record_type
        ):
            raise FeishuSourceValidationError("projected record type is invalid")
        if not isinstance(self.source_identity, tuple):
            raise FeishuSourceValidationError("projected record identity must be a tuple")
        if not isinstance(self.managed_key, str) or FEISHU_V2_MANAGED_KEY_PATTERN.fullmatch(
            self.managed_key
        ) is None:
            raise FeishuSourceValidationError("projected record managed key is invalid")
        if not isinstance(self.fields, Mapping):
            raise FeishuSourceValidationError("projected record fields are invalid")
        try:
            field_mapping = dict(self.fields)
        except Exception:
            raise FeishuSourceValidationError("projected record fields are invalid") from None
        object.__setattr__(self, "fields", MappingProxyType(field_mapping))
        if not isinstance(self.record_name, str) or not self.record_name.strip():
            raise FeishuSourceValidationError("projected record name is invalid")
        if FEISHU_V2_MANAGED_KEY_VERSION + ":" in self.record_name:
            raise FeishuSourceValidationError("projected record name contains a managed key")
        if self.managed_key in self.record_name:
            raise FeishuSourceValidationError("projected record name contains its managed key")
        object.__setattr__(self, "record_name", self.record_name.strip())

    def __repr__(self) -> str:
        return (
            "FeishuV2ProjectedRecord("
            f"table_key={self.table_key!r}, record_type={self.record_type!r}, "
            f"field_count={len(self.fields)!r}, "
            f"identity_field_count={len(self.source_identity)!r}, "
            "record_name_configured=True)"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableProjection:
    """One canonical table's deterministic projected-record population."""

    table_key: str
    table_name: str
    records: tuple[FeishuV2ProjectedRecord, ...]
    logical_field_count: int
    non_primary_field_count: int

    def __post_init__(self) -> None:
        if not isinstance(self.table_key, str) or not self.table_key.strip():
            raise FeishuSourceValidationError("table projection table key is invalid")
        if not isinstance(self.table_name, str) or not self.table_name.strip():
            raise FeishuSourceValidationError("table projection table name is invalid")
        if not isinstance(self.records, tuple):
            raise FeishuSourceValidationError("table projection records must be a tuple")
        if any(not isinstance(record, FeishuV2ProjectedRecord) for record in self.records):
            raise FeishuSourceValidationError("table projection contains an invalid record")
        if any(
            isinstance(count, bool) or not isinstance(count, int) or count < 0
            for count in (self.logical_field_count, self.non_primary_field_count)
        ):
            raise FeishuSourceValidationError("table projection field counts are invalid")

    @property
    def canonical_table_key(self) -> str:
        """Return the canonical internal table key."""

        return self.table_key

    @property
    def canonical_table_name(self) -> str:
        """Return the canonical business table name."""

        return self.table_name

    @property
    def projected_records(self) -> tuple[FeishuV2ProjectedRecord, ...]:
        """Return projected records in canonical identity order."""

        return self.records

    @property
    def record_count(self) -> int:
        """Return the aggregate record count for this table."""

        return len(self.records)

    def __repr__(self) -> str:
        return (
            "FeishuV2TableProjection("
            f"table_key={self.table_key!r}, record_count={len(self.records)!r}, "
            f"logical_field_count={self.logical_field_count!r}, "
            f"non_primary_field_count={self.non_primary_field_count!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2BusinessProjection:
    """Complete five-table Phase C1 projection in canonical table order."""

    tables: tuple[FeishuV2TableProjection, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.tables, tuple):
            raise FeishuSourceValidationError("business projection tables must be a tuple")
        if len(self.tables) != len(CANONICAL_BUSINESS_TABLES):
            raise FeishuSourceValidationError(
                "business projection must contain exactly five table projections"
            )
        if any(not isinstance(table, FeishuV2TableProjection) for table in self.tables):
            raise FeishuSourceValidationError("business projection contains an invalid table")

    @property
    def table_projections(self) -> tuple[FeishuV2TableProjection, ...]:
        """Return the five canonical table projections."""

        return self.tables

    @property
    def table_count(self) -> int:
        """Return the number of canonical business tables."""

        return len(self.tables)

    @property
    def total_record_count(self) -> int:
        """Return the aggregate projected-record count."""

        return sum(table.record_count for table in self.tables)

    @property
    def record_counts(self) -> Mapping[str, int]:
        """Return sanitized per-table aggregate record counts."""

        return MappingProxyType(
            {table.table_key: table.record_count for table in self.tables}
        )

    def __repr__(self) -> str:
        return (
            "FeishuV2BusinessProjection("
            f"table_count={len(self.tables)!r}, "
            f"total_record_count={self.total_record_count!r}, "
            f"record_counts={dict(self.record_counts)!r})"
        )


_PROJECTION_SOURCE_FIELDS: Final[tuple[tuple[str, type[Any]], ...]] = (
    ("monthly_market_totals", MonthlyMarketTotal),
    ("theme_monthly_metrics", ThemeMonthlyMetric),
    ("theme_market_structure_metrics", ThemeMarketStructureMetric),
    ("theme_growth_source_metrics", ThemeGrowthSourceMetric),
    ("theme_model_summaries", ThemeModelSummary),
    ("theme_trend_scores", ThemeTrendScore),
    ("theme_monetization_observability_metrics", ThemeMonetizationObservabilityMetric),
    ("theme_decision_summaries", ThemeDecisionSummary),
    ("theme_launch_window_assessments", ThemeLaunchWindowAssessment),
    ("theme_decision_risks", ThemeDecisionRisk),
    ("theme_category_fit_assessments", ThemeCategoryFitAssessment),
    ("theme_migration_hypotheses", ThemeMigrationHypothesis),
    ("theme_representative_games", ThemeRepresentativeGame),
)


def _json_text(value: object) -> str:
    try:
        return json.dumps(value, **_JSON_KWARGS)
    except (TypeError, ValueError):
        raise FeishuSourceValidationError(
            "projection text serialization received an unsupported value"
        ) from None


def serialize_feishu_v2_tuple_text(values: tuple[object, ...] | list[object]) -> str:
    """Serialize one accepted tuple/list as compact JSON-array text."""

    if not isinstance(values, (tuple, list)):
        raise FeishuSourceValidationError(
            "projection tuple text requires a tuple or list"
        )
    normalized: list[str] = []
    for value in values:
        if isinstance(value, StrEnum):
            normalized.append(value.value)
        elif isinstance(value, str):
            normalized.append(value)
        else:
            raise FeishuSourceValidationError(
                "projection tuple text contains a non-text value"
            )
    return _json_text(normalized)


def normalize_feishu_v2_logical_value(value: object, logical_type: str) -> object:
    """Normalize one pure logical value at the Phase C1 boundary."""

    if value is None:
        return None
    if logical_type == "text":
        if isinstance(value, StrEnum):
            return value.value
        if not isinstance(value, str):
            raise FeishuSourceValidationError("projection text value is invalid")
        return value
    if logical_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise FeishuSourceValidationError("projection number value is invalid")
        if isinstance(value, float) and not isfinite(value):
            raise FeishuSourceValidationError("projection number value is not finite")
        return value
    if logical_type == "date":
        if type(value) is not date:
            raise FeishuSourceValidationError("projection date value is invalid")
        return _date_to_epoch_milliseconds(value)
    if logical_type == "date-time":
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise FeishuSourceValidationError(
                "projection date-time value must be timezone-aware"
            )
        return _datetime_to_epoch_milliseconds(value)
    if logical_type == "checkbox":
        if not isinstance(value, bool):
            raise FeishuSourceValidationError("projection checkbox value is invalid")
        return value
    raise FeishuSourceValidationError("projection logical type is unsupported")


def normalize_feishu_logical_value(value: object, logical_type: str) -> object:
    """Compatibility alias for the Phase C1 logical-value normalizer."""

    return normalize_feishu_v2_logical_value(value, logical_type)


def _date_to_epoch_milliseconds(value: date) -> int:
    return _datetime_to_epoch_milliseconds(datetime.combine(value, time.min, tzinfo=UTC))


def _datetime_to_epoch_milliseconds(value: datetime) -> int:
    return int(value.astimezone(UTC).timestamp() * 1000)


def _identity_type_and_value(value: object, *, allow_none: bool = False) -> tuple[str, object]:
    if isinstance(value, StrEnum):
        return "string", value.value
    if isinstance(value, str):
        return "string", value
    if type(value) is date:
        return "date", value.isoformat()
    if isinstance(value, bool):
        return "boolean", value
    if isinstance(value, int):
        return "integer", value
    if value is None and allow_none:
        return "null", None
    raise FeishuSourceValidationError("managed-key identity contains an unsupported value")


def canonical_feishu_v2_identity_document(
    canonical_table_key: str,
    record_type: str | None,
    identity_fields: tuple[str, ...],
    identity_values: tuple[object, ...],
    *,
    allow_none_identity_values: bool = False,
) -> str:
    """Return the compact, type-tagged JSON identity document used for hashing."""

    if len(identity_fields) != len(identity_values) or not identity_fields:
        raise FeishuSourceValidationError("managed-key identity shape is invalid")
    if not _is_canonical_table_key(canonical_table_key):
        raise FeishuSourceValidationError("managed-key table key is not canonical")
    normalized_record_type: object
    if record_type is None:
        normalized_record_type = None
    elif isinstance(record_type, StrEnum):
        normalized_record_type = record_type.value
    elif isinstance(record_type, str):
        normalized_record_type = record_type
    else:
        raise FeishuSourceValidationError("managed-key record type is invalid")
    identity_documents: list[Mapping[str, object]] = []
    for field_name, value in zip(identity_fields, identity_values, strict=True):
        if not isinstance(field_name, str) or not field_name:
            raise FeishuSourceValidationError("managed-key identity field is invalid")
        value_type, normalized_value = _identity_type_and_value(
            value,
            allow_none=allow_none_identity_values,
        )
        identity_documents.append(
            {"field": field_name, "type": value_type, "value": normalized_value}
        )
    document = {
        "contract_version": FEISHU_BUSINESS_CONTRACT_VERSION,
        "canonical_table_key": canonical_table_key,
        "record_type": normalized_record_type,
        "identity_fields": list(identity_fields),
        "identity_values": identity_documents,
    }
    return _json_text(document)


def _managed_key_identity_spec(
    canonical_table_key: str,
    record_type: str | None,
    identity_specs: Mapping[tuple[str, str | None], FeishuRecordIdentitySpec],
) -> FeishuRecordIdentitySpec:
    """Resolve one frozen registry identity for managed-key construction."""

    if not _is_canonical_table_key(canonical_table_key):
        raise FeishuSourceValidationError("managed-key table key is not canonical")
    if record_type is not None and not isinstance(record_type, str):
        raise FeishuSourceValidationError("managed-key record type is invalid")
    identity_spec = identity_specs.get((canonical_table_key, record_type))
    if identity_spec is None:
        raise FeishuSourceValidationError("managed-key record type is not frozen")
    return identity_spec


def _managed_key_for_identity_with_specs(
    canonical_table_key: str,
    record_type: str | None,
    identity_fields: tuple[str, ...],
    identity_values: tuple[object, ...],
    identity_specs: Mapping[tuple[str, str | None], FeishuRecordIdentitySpec],
) -> str:
    identity_spec = _managed_key_identity_spec(
        canonical_table_key,
        record_type,
        identity_specs,
    )
    if not isinstance(identity_fields, tuple) or identity_fields != identity_spec.identity_fields:
        raise FeishuSourceValidationError("managed-key identity fields are not frozen")
    if not isinstance(identity_values, tuple):
        raise FeishuSourceValidationError("managed-key identity values must be a tuple")
    if len(identity_values) != len(identity_spec.identity_fields):
        raise FeishuSourceValidationError("managed-key identity shape is invalid")
    if "record_type" in identity_spec.identity_fields:
        record_type_index = identity_spec.identity_fields.index("record_type")
        if identity_values[record_type_index] != record_type:
            raise FeishuSourceValidationError("managed-key record type identity is inconsistent")
    identity_document = canonical_feishu_v2_identity_document(
        canonical_table_key,
        record_type,
        identity_fields,
        identity_values,
    )
    digest = sha256(identity_document.encode("utf-8")).hexdigest()
    managed_key = f"{FEISHU_V2_MANAGED_KEY_VERSION}:{canonical_table_key}:{digest}"
    if FEISHU_V2_MANAGED_KEY_PATTERN.fullmatch(managed_key) is None:
        raise FeishuSourceValidationError("generated projection managed key is invalid")
    return managed_key


@lru_cache(maxsize=1)
def _default_managed_key_identity_specs() -> Mapping[
    tuple[str, str | None], FeishuRecordIdentitySpec
]:
    """Cache only immutable identity metadata for the standalone key helper."""

    contract = build_feishu_business_delivery_contract()
    validate_feishu_business_delivery_contract(contract)
    return MappingProxyType(
        {
            (table.key, identity.record_type): identity
            for table in contract.tables
            for identity in table.identity_specs
        }
    )


def feishu_v2_managed_key_for_identity(
    canonical_table_key: str,
    record_type: str | None,
    identity_fields: tuple[str, ...],
    identity_values: tuple[object, ...],
) -> str:
    """Build and validate one deterministic FEISHU-004 ``ctta:v2`` key."""

    return _managed_key_for_identity_with_specs(
        canonical_table_key,
        record_type,
        identity_fields,
        identity_values,
        _default_managed_key_identity_specs(),
    )


def managed_key_for_identity(
    canonical_table_key: str,
    record_type: str | None,
    identity_fields: tuple[str, ...],
    identity_values: tuple[object, ...],
) -> str:
    """Compatibility alias for the deterministic V2 managed-key builder."""

    return feishu_v2_managed_key_for_identity(
        canonical_table_key,
        record_type,
        identity_fields,
        identity_values,
    )


def is_valid_feishu_v2_managed_key(
    value: object,
    expected_table_key: str | None = None,
) -> bool:
    """Return whether a value matches the exact Phase C1 managed-key contract."""

    if expected_table_key is not None and not _is_canonical_table_key(expected_table_key):
        return False
    if not isinstance(value, str) or FEISHU_V2_MANAGED_KEY_PATTERN.fullmatch(value) is None:
        return False
    if expected_table_key is not None:
        return value.startswith(f"{FEISHU_V2_MANAGED_KEY_VERSION}:{expected_table_key}:")
    return True


def _identity_sort_key(
    table_key: str,
    record_type: str | None,
    identity_fields: tuple[str, ...],
    identity_values: tuple[object, ...],
) -> str:
    return canonical_feishu_v2_identity_document(
        table_key,
        record_type,
        identity_fields,
        identity_values,
        allow_none_identity_values=True,
    )


def _period_identity(row: object) -> tuple[str, str, date, date]:
    row_value = cast(Any, row)
    return (
        cast(str, row_value.scope_name),
        cast(str, row_value.cadence),
        cast(date, row_value.period_start),
        cast(date, row_value.period_end),
    )


def _theme_identity(row: object) -> tuple[str, str, date, date, str]:
    row_value = cast(Any, row)
    return (*_period_identity(row), cast(str, row_value.game_theme))


def _require_unique(values: Iterable[tuple[object, ...]], label: str) -> None:
    identities = tuple(values)
    if len(set(identities)) != len(identities):
        raise FeishuSourceValidationError(
            f"projection source contains duplicate {label} identities"
        )


def _table_spec_map(
    contract: FeishuBusinessDeliveryContract,
) -> Mapping[str, FeishuBusinessTableSpec]:
    return MappingProxyType({table.key: table for table in contract.tables})


def _schema_plan_map(plan: FeishuV2SchemaPlan) -> Mapping[str, FeishuV2TableSchemaPlan]:
    return MappingProxyType({table.key: table for table in plan.tables})


@dataclass(frozen=True, slots=True)
class _FeishuV2ProjectionContext:
    """Immutable metadata shared by one complete projection operation."""

    contract: FeishuBusinessDeliveryContract
    schema_plan: FeishuV2SchemaPlan
    table_specs: Mapping[str, FeishuBusinessTableSpec]
    schema_tables: Mapping[str, FeishuV2TableSchemaPlan]
    identity_specs: Mapping[tuple[str, str | None], FeishuRecordIdentitySpec]

    @classmethod
    def from_parts(
        cls,
        contract: FeishuBusinessDeliveryContract,
        schema_plan: FeishuV2SchemaPlan,
    ) -> _FeishuV2ProjectionContext:
        identity_specs = MappingProxyType(
            {
                (table.key, identity.record_type): identity
                for table in contract.tables
                for identity in table.identity_specs
            }
        )
        return cls(
            contract=contract,
            schema_plan=schema_plan,
            table_specs=_table_spec_map(contract),
            schema_tables=_schema_plan_map(schema_plan),
            identity_specs=identity_specs,
        )

    def table_spec(self, table_key: str) -> FeishuBusinessTableSpec:
        table = self.table_specs.get(table_key)
        if table is None:
            raise FeishuSourceValidationError("projection table is not canonical")
        return table

    def schema_table(self, table_key: str) -> FeishuV2TableSchemaPlan:
        schema_table = self.schema_tables.get(table_key)
        if schema_table is None:
            raise FeishuSourceValidationError("projection schema table is not canonical")
        return schema_table

    def identity_spec(
        self,
        table_key: str,
        record_type: str | None,
    ) -> FeishuRecordIdentitySpec:
        identity_spec = self.identity_specs.get((table_key, record_type))
        if identity_spec is None:
            raise FeishuSourceValidationError(
                "projection record has no unique identity specification"
            )
        return identity_spec


def _record_identity_values(
    identity_spec: FeishuRecordIdentitySpec,
    row: object | None,
    record_type: str | None,
    overrides: Mapping[str, object],
) -> tuple[object, ...]:
    values: list[object] = []
    for field_name in identity_spec.identity_fields:
        if field_name in overrides:
            values.append(overrides[field_name])
        elif field_name == "record_type":
            values.append(record_type)
        elif row is not None:
            values.append(getattr(row, field_name, _MISSING))
        else:
            values.append(_MISSING)
    if any(value is _MISSING or value is None for value in values):
        raise FeishuSourceValidationError("projection record identity contains unavailable values")
    return tuple(values)


def _selected_source_spec(
    field: FeishuBusinessFieldSpec,
    record_type: str | None,
) -> FeishuBusinessFieldSourceSpec:
    if field.record_types and record_type not in field.record_types:
        raise FeishuSourceValidationError(
            "field source was requested for an inapplicable record type"
        )
    matches = tuple(
        spec
        for spec in field.source_specs
        if spec.record_type == record_type
    )
    if not matches:
        matches = tuple(spec for spec in field.source_specs if spec.record_type is None)
    if len(matches) != 1:
        raise FeishuSourceValidationError("field has no unique applicable source specification")
    return matches[0]


def _parameter(spec: FeishuBusinessFieldSourceSpec, name: str) -> object:
    values = dict(spec.parameters)
    if name not in values:
        raise FeishuSourceValidationError("projection derivation parameter is missing")
    return values[name]


def _derive_field_value(
    field: FeishuBusinessFieldSpec,
    source_spec: FeishuBusinessFieldSourceSpec,
    *,
    context: _FeishuV2ProjectionContext,
    canonical_table_key: str,
    record_type: str | None,
    source_rows: Mapping[str, object | None],
    row: object | None,
    identity_values: tuple[object, ...],
    latest_period_start: date | None = None,
    launch_rows: Mapping[int, ThemeLaunchWindowAssessment] | None = None,
    risk_rows: tuple[ThemeDecisionRisk, ...] = (),
    metric_definition: FeishuMetricDefinitionSpec | None = None,
    quality_spec: FeishuDataQualityStatusSpec | None = None,
) -> object:
    code = source_spec.derivation_code
    if code is None:
        raise FeishuSourceValidationError("projection field has no supported derivation")
    if code == "technical_key_from_frozen_identity":
        return _managed_key_for_identity_with_specs(
            canonical_table_key,
            record_type,
            source_spec.source_fields,
            identity_values,
            context.identity_specs,
        )
    if code == "fixed_market_scope_statement":
        return cast(str, _parameter(source_spec, "scope_statement"))
    if code in {
        "launch_window_evidence_state_by_horizon",
        "launch_window_confidence_by_horizon",
        "launch_window_reason_by_horizon",
    }:
        if launch_rows is None:
            raise FeishuSourceValidationError("launch-window evidence is unavailable")
        horizon = _parameter(source_spec, "horizon_months")
        if not isinstance(horizon, int) or horizon not in DECISION_HORIZONS:
            raise FeishuSourceValidationError("launch-window derivation horizon is invalid")
        launch = launch_rows.get(horizon)
        if launch is None:
            raise FeishuSourceValidationError("launch-window evidence is incomplete")
        source_field = source_spec.source_fields[0]
        return getattr(launch, source_field)
    if code in {"risk_code_tuple_serialization", "risk_severity_tuple_serialization"}:
        source_field = source_spec.source_fields[0]
        return serialize_feishu_v2_tuple_text(
            tuple(
                getattr(risk, source_field)
                for risk in sorted(
                    risk_rows,
                    key=lambda item: _identity_sort_key(
                        "theme_decision_overview",
                        None,
                        (
                            "scope_name",
                            "cadence",
                            "period_start",
                            "period_end",
                            "game_theme",
                            "risk_code",
                            "source_metric_name",
                        ),
                        item.identity,
                    ),
                )
            )
        )
    if code == "highest_risk_severity_from_child_risks":
        if not risk_rows:
            return None
        return min(risk_rows, key=lambda risk: _RISK_SEVERITY_ORDER[risk.severity]).severity
    if code == "high_severity_risk_count_from_child_risks":
        return sum(risk.severity is RiskSeverity.HIGH for risk in risk_rows)
    if code == "source_policy_reference_tuple_serialization":
        if row is None:
            raise FeishuSourceValidationError("source-policy parent row is unavailable")
        return serialize_feishu_v2_tuple_text(getattr(row, source_spec.source_fields[0]))
    if code == "latest_month_flag_from_period_identity":
        if row is None or latest_period_start is None:
            raise FeishuSourceValidationError("latest-month derivation context is unavailable")
        return getattr(row, source_spec.source_fields[0]) == latest_period_start
    if code == "frozen_record_type_literal":
        if record_type is None:
            raise FeishuSourceValidationError("record type derivation is unavailable")
        return record_type
    if code == "category_fit_limitation_tuple_serialization":
        if row is None:
            raise FeishuSourceValidationError("category-fit row is unavailable")
        return serialize_feishu_v2_tuple_text(getattr(row, source_spec.source_fields[0]))
    if code == "migration_evidence_code_tuple_serialization":
        if row is None:
            raise FeishuSourceValidationError("migration row is unavailable")
        return serialize_feishu_v2_tuple_text(getattr(row, source_spec.source_fields[0]))
    if code == "migration_risk_limitation_tuple_serialization":
        if row is None:
            raise FeishuSourceValidationError("migration row is unavailable")
        return serialize_feishu_v2_tuple_text(getattr(row, source_spec.source_fields[0]))
    if code == "store_url_unavailable_in_accepted_model":
        return None
    if code == "typed_row_metadata_limitation":
        if source_spec.derivation_description is None:
            raise FeishuSourceValidationError("representative metadata derivation is undefined")
        return source_spec.derivation_description
    if code == "observable_revenue_candidate_status":
        monetization_value = source_rows.get("theme_monetization_observability_metrics")
        if monetization_value is None:
            return None
        monetization = cast(
            ThemeMonetizationObservabilityMetric,
            monetization_value,
        )
        return _json_text(
            {
                "observable_revenue_usd_coverage_count": (
                    monetization.observable_revenue_usd_coverage_count
                ),
                "product_count": monetization.product_count,
                "iaa_candidate_product_count": monetization.iaa_candidate_product_count,
                "iap_or_hybrid_candidate_product_count": (
                    monetization.iap_or_hybrid_candidate_product_count
                ),
                "unknown_product_count": monetization.unknown_product_count,
            }
        )
    if code == "metric_definition_metadata_registry":
        if metric_definition is None:
            raise FeishuSourceValidationError("metric-definition registry row is unavailable")
        source_field = source_spec.source_fields[0]
        value = getattr(metric_definition, source_field)
        if source_field == "technical_source_fields":
            source_fields = cast(tuple[str, ...], value)
            return (
                source_fields[0]
                if len(source_fields) == 1
                else serialize_feishu_v2_tuple_text(source_fields)
            )
        if source_field == "role_visibility":
            return serialize_feishu_v2_tuple_text(cast(tuple[str, ...], value))
        return value
    if code == "quality_period_identity_derivation":
        if row is None:
            raise FeishuSourceValidationError("quality period source row is unavailable")
        return getattr(row, source_spec.source_fields[0])
    if code == "quality_code_from_monthly_totals":
        if quality_spec is None:
            raise FeishuSourceValidationError("quality registry specification is unavailable")
        return quality_spec.quality_code
    if code == "quality_status_from_counts":
        expected, observed = _quality_counts(row, quality_spec)
        return _quality_status(expected, observed)
    if code == "quality_source_reference":
        if quality_spec is None:
            raise FeishuSourceValidationError("quality registry specification is unavailable")
        return quality_spec.affected_source_or_metric
    if code == "quality_expected_count_from_snapshot":
        expected, _observed = _quality_counts(row, quality_spec)
        return expected
    if code == "quality_observed_count_from_monthly_total":
        _expected, observed = _quality_counts(row, quality_spec)
        return observed
    if code == "quality_coverage_ratio_from_counts":
        expected, observed = _quality_counts(row, quality_spec)
        return None if expected == 0 else observed / expected
    if code == "quality_limitation_from_source_contract":
        if quality_spec is None:
            raise FeishuSourceValidationError("quality registry specification is unavailable")
        return quality_spec.limitation
    if code == "quality_timestamp_from_monthly_total":
        if row is None or quality_spec is None:
            raise FeishuSourceValidationError("quality timestamp source row is unavailable")
        return getattr(row, quality_spec.inspected_timestamp_source_field)
    raise FeishuSourceValidationError(f"unsupported projection derivation: {code}")


def _quality_counts(
    row: object | None,
    quality_spec: FeishuDataQualityStatusSpec | None,
) -> tuple[int, int]:
    if row is None or quality_spec is None:
        raise FeishuSourceValidationError("quality count source is unavailable")
    expected = getattr(row, quality_spec.expected_count_source_field)
    observed = getattr(row, quality_spec.observed_count_source_field)
    if (
        isinstance(expected, bool)
        or not isinstance(expected, int)
        or isinstance(observed, bool)
        or not isinstance(observed, int)
        or expected < 0
        or observed < 0
        or observed > expected
    ):
        raise FeishuSourceValidationError("quality counts violate the accepted bounds")
    return expected, observed


def _quality_status(expected: int, observed: int) -> str:
    if observed == 0:
        return "unavailable"
    if expected > 0 and observed == expected:
        return "complete"
    if expected > 0 and observed < expected:
        return "partial"
    raise FeishuSourceValidationError("quality counts have no accepted status")


def _resolve_field_value(
    field: FeishuBusinessFieldSpec,
    source_spec: FeishuBusinessFieldSourceSpec,
    *,
    context: _FeishuV2ProjectionContext,
    canonical_table_key: str,
    record_type: str | None,
    source_rows: Mapping[str, object | None],
    row: object | None,
    identity_values: tuple[object, ...],
    latest_period_start: date | None,
    launch_rows: Mapping[int, ThemeLaunchWindowAssessment] | None,
    risk_rows: tuple[ThemeDecisionRisk, ...],
    metric_definition: FeishuMetricDefinitionSpec | None,
    quality_spec: FeishuDataQualityStatusSpec | None,
) -> object:
    if source_spec.source_field is not None:
        source_row = source_rows.get(source_spec.source_table, _MISSING)
        if source_row is _MISSING:
            raise FeishuSourceValidationError("projection field source family is not declared")
        if source_row is None:
            return None
        value = getattr(source_row, source_spec.source_field, _MISSING)
        if value is _MISSING:
            raise FeishuSourceValidationError("projection field source field is unavailable")
        return value
    return _derive_field_value(
        field,
        source_spec,
        context=context,
        canonical_table_key=canonical_table_key,
        record_type=record_type,
        source_rows=source_rows,
        row=row,
        identity_values=identity_values,
        latest_period_start=latest_period_start,
        launch_rows=launch_rows,
        risk_rows=risk_rows,
        metric_definition=metric_definition,
        quality_spec=quality_spec,
    )


def _project_record(
    table: FeishuBusinessTableSpec,
    *,
    context: _FeishuV2ProjectionContext,
    row: object | None,
    record_type: str | None,
    source_rows: Mapping[str, object | None],
    identity_overrides: Mapping[str, object] = MappingProxyType({}),
    latest_period_start: date | None = None,
    launch_rows: Mapping[int, ThemeLaunchWindowAssessment] | None = None,
    risk_rows: tuple[ThemeDecisionRisk, ...] = (),
    metric_definition: FeishuMetricDefinitionSpec | None = None,
    quality_spec: FeishuDataQualityStatusSpec | None = None,
) -> FeishuV2ProjectedRecord:
    identity_spec = context.identity_spec(table.key, record_type)
    identity_values = _record_identity_values(
        identity_spec,
        row,
        record_type,
        identity_overrides,
    )
    managed_key = _managed_key_for_identity_with_specs(
        table.key,
        record_type,
        identity_spec.identity_fields,
        identity_values,
        context.identity_specs,
    )
    fields: dict[str, object] = {}
    for field in table.fields:
        if field.is_primary_technical_key:
            continue
        if field.record_types and record_type not in field.record_types:
            raw_value = None
        else:
            source_spec = _selected_source_spec(field, record_type)
            raw_value = _resolve_field_value(
                field,
                source_spec,
                context=context,
                canonical_table_key=table.key,
                record_type=record_type,
                source_rows=source_rows,
                row=row,
                identity_values=identity_values,
                latest_period_start=latest_period_start,
                launch_rows=launch_rows,
                risk_rows=risk_rows,
                metric_definition=metric_definition,
                quality_spec=quality_spec,
            )
        fields[field.name] = normalize_feishu_v2_logical_value(raw_value, field.logical_type)
    return FeishuV2ProjectedRecord(
        table_key=table.key,
        record_type=record_type,
        source_identity=identity_values,
        managed_key=managed_key,
        fields=MappingProxyType(fields),
        record_name=_record_name_for_source(
            table.key,
            record_type=record_type,
            row=row,
            metric_definition=metric_definition,
            quality_spec=quality_spec,
        ),
    )


def _required_display_text(value: object, *, fallback: str | None = None) -> str:
    """Return one validated display component without serializing raw cells."""

    if not isinstance(value, str) or not value.strip():
        if fallback is not None:
            return fallback
        raise FeishuSourceValidationError("record-name display input is unavailable")
    return value.strip()


def _display_month_or_range(start: object, end: object | None = None) -> str:
    """Serialize the accepted monthly identity as a stable month or date range."""

    if not isinstance(start, date) or isinstance(start, datetime):
        raise FeishuSourceValidationError("record-name period start is invalid")
    if end is None:
        end = start
    if not isinstance(end, date) or isinstance(end, datetime) or start > end:
        raise FeishuSourceValidationError("record-name period range is invalid")
    if start.year == end.year and start.month == end.month:
        return start.strftime("%Y-%m")
    return f"{start.isoformat()}→{end.isoformat()}"


def _enum_display_text(value: object, *, fallback: str | None = None) -> str:
    if isinstance(value, StrEnum):
        return value.value
    return _required_display_text(value, fallback=fallback)


def _record_name_for_source(
    table_key: str,
    *,
    record_type: str | None,
    row: object | None,
    metric_definition: FeishuMetricDefinitionSpec | None,
    quality_spec: FeishuDataQualityStatusSpec | None,
) -> str:
    """Build the business-readable Primary Text value from typed inputs only."""

    if table_key == "metric_definitions_data_quality":
        if record_type == "metric_definition":
            if metric_definition is None:
                raise FeishuSourceValidationError(
                    "metric-definition record-name source is unavailable"
                )
            return "｜".join(
                (
                    "指标",
                    _required_display_text(metric_definition.metric_code),
                    _required_display_text(metric_definition.business_label),
                )
            )
        if record_type == "data_quality_status":
            if quality_spec is None or row is None:
                raise FeishuSourceValidationError(
                    "quality record-name source is unavailable"
                )
            return "｜".join(
                (
                    "质量",
                    _display_month_or_range(
                        getattr(row, "period_start", None),
                        getattr(row, "period_end", None),
                    ),
                    _required_display_text(quality_spec.quality_code),
                )
            )
        raise FeishuSourceValidationError("quality record-name record type is invalid")

    if row is None:
        raise FeishuSourceValidationError("record-name source row is unavailable")
    period = _display_month_or_range(
        getattr(row, "period_start", None),
        getattr(row, "period_end", None),
    )
    theme = _required_display_text(getattr(row, "game_theme", None))
    if table_key in {"theme_decision_overview", "theme_monthly_history"}:
        return f"{period}｜{theme}"
    if table_key == "theme_subgenre_fit":
        if record_type == "category_fit":
            subgenre = _required_display_text(getattr(row, "game_subgenre", None))
            return f"{period}｜{theme}｜适配｜{subgenre}"
        if record_type == "migration_hypothesis":
            source_subgenre = _required_display_text(
                getattr(row, "validated_source_game_subgenre", None)
            )
            target_subgenre = _required_display_text(
                getattr(row, "target_observed_game_subgenre", None)
            )
            return f"{period}｜{theme}｜迁移｜{source_subgenre}→{target_subgenre}"
        raise FeishuSourceValidationError("subgenre record-name record type is invalid")
    if table_key == "representative_game_evidence":
        evidence_type = _enum_display_text(getattr(row, "evidence_type", None))
        evidence_rank = getattr(row, "evidence_rank", None)
        if (
            isinstance(evidence_rank, bool)
            or not isinstance(evidence_rank, int)
            or evidence_rank < 1
        ):
            raise FeishuSourceValidationError("representative record-name rank is invalid")
        game_name = _required_display_text(
            getattr(row, "game_name", None),
            fallback="未命名产品",
        )
        return f"{period}｜{theme}｜{evidence_type}｜#{evidence_rank}｜{game_name}"
    raise FeishuSourceValidationError("record-name table is unsupported")


def _with_unique_record_names(
    table: FeishuBusinessTableSpec,
    records: tuple[FeishuV2ProjectedRecord, ...],
) -> tuple[FeishuV2ProjectedRecord, ...]:
    """Resolve an unexpected display collision without using live identifiers."""

    by_name: dict[str, list[FeishuV2ProjectedRecord]] = {}
    for record in records:
        by_name.setdefault(record.record_name, []).append(record)
    if all(len(items) == 1 for items in by_name.values()):
        return records

    resolved: list[FeishuV2ProjectedRecord] = []
    used_names: set[str] = set()
    for record in records:
        candidate = record.record_name
        if len(by_name[record.record_name]) != 1 or candidate in used_names:
            identity_document = canonical_feishu_v2_identity_document(
                table.key,
                record.record_type,
                _default_managed_key_identity_specs()[
                    (table.key, record.record_type)
                ].identity_fields,
                record.source_identity,
            )
            collision_attempt = 0
            while True:
                suffix_input = (
                    identity_document
                    if collision_attempt == 0
                    else f"{identity_document}:record-name-collision:{collision_attempt}"
                )
                suffix = sha256(suffix_input.encode("utf-8")).hexdigest()[:8]
                candidate = f"{record.record_name}｜{suffix}"
                if candidate not in used_names:
                    break
                collision_attempt += 1
        if candidate in used_names:
            raise FeishuSourceValidationError(
                "table projection record-name collision could not be resolved"
            )
        used_names.add(candidate)
        resolved.append(replace(record, record_name=candidate))
    return tuple(resolved)


def _sort_records(
    table: FeishuBusinessTableSpec,
    records: Iterable[FeishuV2ProjectedRecord],
    context: _FeishuV2ProjectionContext,
) -> tuple[FeishuV2ProjectedRecord, ...]:
    values = tuple(records)
    sorted_records = tuple(
        sorted(
            values,
            key=lambda record: _identity_sort_key(
                table.key,
                record.record_type,
                context.identity_spec(table.key, record.record_type).identity_fields,
                record.source_identity,
            ),
        )
    )
    return _with_unique_record_names(table, sorted_records)


def _build_overview_projection(
    sources: FeishuV2ProjectionSources,
    table: FeishuBusinessTableSpec,
    context: _FeishuV2ProjectionContext,
) -> FeishuV2TableProjection:
    summaries = sources.theme_decision_summaries
    launches = sources.theme_launch_window_assessments
    risks = sources.theme_decision_risks
    _require_unique((row.identity for row in summaries), "decision summary")
    _require_unique((row.identity for row in launches), "launch-window")
    _require_unique((row.identity for row in risks), "decision risk")
    summary_by_identity = {row.identity: row for row in summaries}
    launches_by_parent: dict[
        tuple[str, str, date, date, str],
        dict[int, ThemeLaunchWindowAssessment],
    ] = {}
    for launch in launches:
        parent_identity = launch.identity[:-1]
        summary = summary_by_identity.get(parent_identity)
        if summary is None:
            raise FeishuSourceValidationError("launch-window row has no decision summary")
        if launch.source_policy_references != summary.source_policy_references:
            raise FeishuSourceValidationError(
                "launch-window source_policy_references do not match the summary"
            )
        if launch.is_forecast is not False:
            raise FeishuSourceValidationError("launch-window rows must remain non-forecast")
        by_horizon = launches_by_parent.setdefault(parent_identity, {})
        if launch.horizon_months in by_horizon:
            raise FeishuSourceValidationError("decision summary has duplicate launch horizon")
        by_horizon[launch.horizon_months] = launch
    for summary in summaries:
        by_horizon = launches_by_parent.get(summary.identity, {})
        if tuple(sorted(by_horizon)) != DECISION_HORIZONS:
            raise FeishuSourceValidationError(
                "every decision summary must have exactly T+1, T+2, and T+3 rows"
            )
    for risk in risks:
        if risk.identity[:5] not in summary_by_identity:
            raise FeishuSourceValidationError("decision risk has no decision summary")
    latest_period_start = max(
        (summary.period_start for summary in summaries),
        default=None,
    )
    records: list[FeishuV2ProjectedRecord] = []
    for summary in summaries:
        child_risks = tuple(risk for risk in risks if risk.identity[:5] == summary.identity)
        child_launches = launches_by_parent[summary.identity]
        records.append(
            _project_record(
                table,
                context=context,
                row=summary,
                record_type=None,
                source_rows={"theme_decision_summaries": summary},
                latest_period_start=latest_period_start,
                launch_rows=child_launches,
                risk_rows=child_risks,
            )
        )
    return FeishuV2TableProjection(
        table_key=table.key,
        table_name=table.name,
        records=_sort_records(table, records, context),
        logical_field_count=len(table.fields),
        non_primary_field_count=sum(not field.is_primary_technical_key for field in table.fields),
    )


def _index_optional_theme_rows(
    rows: Iterable[object],
    *,
    anchor_ids: set[tuple[str, str, date, date, str]],
    label: str,
) -> Mapping[tuple[str, str, date, date, str], object]:
    indexed: dict[tuple[str, str, date, date, str], object] = {}
    for row in rows:
        identity = _theme_identity(row)
        if identity in indexed:
            raise FeishuSourceValidationError(f"{label} contains duplicate identities")
        if identity not in anchor_ids:
            raise FeishuSourceValidationError(f"{label} contains a row outside the history anchor")
        indexed[identity] = row
    return MappingProxyType(indexed)


def _build_history_projection(
    sources: FeishuV2ProjectionSources,
    table: FeishuBusinessTableSpec,
    context: _FeishuV2ProjectionContext,
) -> FeishuV2TableProjection:
    anchors = sources.theme_monthly_metrics
    _require_unique((_theme_identity(row) for row in anchors), "history anchor")
    anchor_ids = {_theme_identity(row) for row in anchors}
    anchor_periods = {_period_identity(row) for row in anchors}
    totals_by_period: dict[tuple[str, str, date, date], MonthlyMarketTotal] = {}
    for total in sources.monthly_market_totals:
        period_identity = _period_identity(total)
        if period_identity in totals_by_period:
            raise FeishuSourceValidationError("monthly market totals contain duplicate periods")
        totals_by_period[period_identity] = total
    if set(totals_by_period) != anchor_periods:
        raise FeishuSourceValidationError(
            "monthly market totals must exactly cover the synchronized history periods"
        )
    optional_indexes = {
        "theme_market_structure_metrics": _index_optional_theme_rows(
            sources.theme_market_structure_metrics,
            anchor_ids=anchor_ids,
            label="market-structure metrics",
        ),
        "theme_growth_source_metrics": _index_optional_theme_rows(
            sources.theme_growth_source_metrics,
            anchor_ids=anchor_ids,
            label="growth-source metrics",
        ),
        "theme_model_summaries": _index_optional_theme_rows(
            sources.theme_model_summaries,
            anchor_ids=anchor_ids,
            label="model summaries",
        ),
        "theme_trend_scores": _index_optional_theme_rows(
            sources.theme_trend_scores,
            anchor_ids=anchor_ids,
            label="trend scores",
        ),
        "theme_monetization_observability_metrics": _index_optional_theme_rows(
            sources.theme_monetization_observability_metrics,
            anchor_ids=anchor_ids,
            label="monetization observability metrics",
        ),
    }
    records: list[FeishuV2ProjectedRecord] = []
    for anchor in anchors:
        theme_identity = _theme_identity(anchor)
        source_rows: dict[str, object | None] = {
            "theme_monthly_metrics": anchor,
            "monthly_market_totals": totals_by_period[_period_identity(anchor)],
        }
        for source_table, index in optional_indexes.items():
            source_rows[source_table] = index.get(theme_identity)
        records.append(
            _project_record(
                table,
                context=context,
                row=anchor,
                record_type=None,
                source_rows=source_rows,
            )
        )
    return FeishuV2TableProjection(
        table_key=table.key,
        table_name=table.name,
        records=_sort_records(table, records, context),
        logical_field_count=len(table.fields),
        non_primary_field_count=sum(not field.is_primary_technical_key for field in table.fields),
    )


def _build_subgenre_projection(
    sources: FeishuV2ProjectionSources,
    table: FeishuBusinessTableSpec,
    context: _FeishuV2ProjectionContext,
) -> FeishuV2TableProjection:
    fits = sources.theme_category_fit_assessments
    migrations = sources.theme_migration_hypotheses
    _require_unique((row.identity for row in fits), "category-fit")
    _require_unique((row.identity for row in migrations), "migration")
    fits_by_identity = {row.identity: row for row in fits}
    for migration in migrations:
        source_identity = (
            *migration.period_key,
            migration.game_theme,
            migration.validated_source_game_subgenre,
        )
        target_identity = (
            *migration.period_key,
            migration.game_theme,
            migration.target_observed_game_subgenre,
        )
        source_fit = fits_by_identity.get(source_identity)
        target_fit = fits_by_identity.get(target_identity)
        if source_fit is None or source_fit.fit_state.value != "validated_fit":
            raise FeishuSourceValidationError(
                "migration source category fit must be a matching validated_fit row"
            )
        if target_fit is None or target_fit.fit_state.value != "observed_fit":
            raise FeishuSourceValidationError(
                "migration target category fit must be a matching observed_fit row"
            )
        if migration.supporting_evidence_codes != FEISHU_V2_MIGRATION_SUPPORTING_EVIDENCE_CODES:
            raise FeishuSourceValidationError("migration evidence codes are not frozen")
        if migration.risk_limitation_codes != FEISHU_V2_MIGRATION_RISK_LIMITATION_CODES:
            raise FeishuSourceValidationError("migration limitation codes are not frozen")
    records: list[FeishuV2ProjectedRecord] = []
    for fit in fits:
        records.append(
            _project_record(
                table,
                context=context,
                row=fit,
                record_type="category_fit",
                source_rows={"theme_category_fit_assessments": fit},
            )
        )
    for migration in migrations:
        records.append(
            _project_record(
                table,
                context=context,
                row=migration,
                record_type="migration_hypothesis",
                source_rows={"theme_migration_hypotheses": migration},
            )
        )
    return FeishuV2TableProjection(
        table_key=table.key,
        table_name=table.name,
        records=_sort_records(table, records, context),
        logical_field_count=len(table.fields),
        non_primary_field_count=sum(not field.is_primary_technical_key for field in table.fields),
    )


def _build_representative_projection(
    sources: FeishuV2ProjectionSources,
    table: FeishuBusinessTableSpec,
    context: _FeishuV2ProjectionContext,
) -> FeishuV2TableProjection:
    rows = sources.theme_representative_games
    _require_unique(
        (
            (
                row.scope_name,
                row.cadence,
                row.period_start,
                row.period_end,
                row.game_theme,
                row.evidence_type,
                row.evidence_rank,
            )
            for row in rows
        ),
        "representative-game",
    )
    records = tuple(
        _project_record(
            table,
            context=context,
            row=row,
            record_type=None,
            source_rows={"theme_representative_games": row},
        )
        for row in rows
    )
    return FeishuV2TableProjection(
        table_key=table.key,
        table_name=table.name,
        records=_sort_records(table, records, context),
        logical_field_count=len(table.fields),
        non_primary_field_count=sum(not field.is_primary_technical_key for field in table.fields),
    )


def _build_metric_quality_projection(
    sources: FeishuV2ProjectionSources,
    table: FeishuBusinessTableSpec,
    context: _FeishuV2ProjectionContext,
) -> FeishuV2TableProjection:
    _require_unique(
        (_period_identity(row) for row in sources.monthly_market_totals),
        "quality period",
    )
    records: list[FeishuV2ProjectedRecord] = []
    for metric_definition in FEISHU_METRIC_DEFINITION_SPECS:
        records.append(
            _project_record(
                table,
                context=context,
                row=None,
                record_type="metric_definition",
                source_rows={},
                metric_definition=metric_definition,
                identity_overrides={
                    "metric_code": metric_definition.metric_code,
                    "policy_or_contract_version": metric_definition.policy_or_contract_version,
                },
            )
        )
    for total in sources.monthly_market_totals:
        for quality_spec in FEISHU_DATA_QUALITY_STATUS_SPECS:
            _quality_counts(total, quality_spec)
            records.append(
                _project_record(
                    table,
                    context=context,
                    row=total,
                    record_type="data_quality_status",
                    source_rows={"monthly_market_totals": total},
                    quality_spec=quality_spec,
                    identity_overrides={
                        "covered_month_or_range": total.period_start,
                        "quality_code": quality_spec.quality_code,
                    },
                )
            )
    return FeishuV2TableProjection(
        table_key=table.key,
        table_name=table.name,
        records=_sort_records(table, records, context),
        logical_field_count=len(table.fields),
        non_primary_field_count=sum(not field.is_primary_technical_key for field in table.fields),
    )


def _validate_registry_and_schema(
    contract: FeishuBusinessDeliveryContract,
    plan: FeishuV2SchemaPlan,
    *,
    contract_validated: bool = False,
) -> None:
    if not contract_validated:
        validate_feishu_business_delivery_contract(contract)
    validate_feishu_v2_schema_plan(plan, contract=contract)
    if contract.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        raise FeishuSourceValidationError("projection contract version is unsupported")
    if tuple((table.key, table.name) for table in contract.tables) != CANONICAL_BUSINESS_TABLES:
        raise FeishuSourceValidationError("projection table order is not canonical")
    plan_by_key = _schema_plan_map(plan)
    for table in contract.tables:
        schema_table = plan_by_key.get(table.key)
        if schema_table is None:
            raise FeishuSourceValidationError("projection table is absent from the schema plan")
        expected_non_primary = tuple(
            field.name for field in table.fields if not field.is_primary_technical_key
        )
        if tuple(field.name for field in schema_table.non_primary_fields) != expected_non_primary:
            raise FeishuSourceValidationError("projection field order differs from the schema plan")
        if schema_table.non_primary_field_count != len(expected_non_primary):
            raise FeishuSourceValidationError("projection schema field count is inconsistent")
        for field in table.fields:
            if field.is_primary_technical_key:
                continue
            record_types = table.record_types or (None,)
            if field.record_types:
                applicable_types: tuple[str | None, ...] = tuple(field.record_types)
            else:
                applicable_types = record_types
            for record_type in applicable_types:
                source_spec = _selected_source_spec(field, record_type)
                if source_spec.source_field is None and source_spec.derivation_code is None:
                    raise FeishuSourceValidationError("projection field source is undefined")
                if source_spec.source_field is not None:
                    model = FEISHU_SOURCE_MODEL_REGISTRY.get(source_spec.source_table)
                    if model is None or source_spec.source_field not in (
                        FEISHU_SOURCE_FIELD_REGISTRY.get(
                            source_spec.source_table,
                            frozenset(),
                        )
                    ):
                        raise FeishuSourceValidationError(
                            "projection direct source is not registered"
                        )
                elif source_spec.derivation_code not in _SUPPORTED_DERIVATIONS:
                    raise FeishuSourceValidationError("projection derivation is unsupported")
        for identity in table.identity_specs:
            if not identity.identity_fields:
                raise FeishuSourceValidationError("projection identity specification is empty")


_SUPPORTED_DERIVATIONS: Final[frozenset[str]] = frozenset(
    {
        "technical_key_from_frozen_identity",
        "fixed_market_scope_statement",
        "launch_window_evidence_state_by_horizon",
        "launch_window_confidence_by_horizon",
        "launch_window_reason_by_horizon",
        "risk_code_tuple_serialization",
        "risk_severity_tuple_serialization",
        "highest_risk_severity_from_child_risks",
        "high_severity_risk_count_from_child_risks",
        "source_policy_reference_tuple_serialization",
        "latest_month_flag_from_period_identity",
        "frozen_record_type_literal",
        "category_fit_limitation_tuple_serialization",
        "migration_evidence_code_tuple_serialization",
        "migration_risk_limitation_tuple_serialization",
        "store_url_unavailable_in_accepted_model",
        "typed_row_metadata_limitation",
        "metric_definition_metadata_registry",
        "quality_period_identity_derivation",
        "quality_code_from_monthly_totals",
        "quality_status_from_counts",
        "quality_source_reference",
        "quality_expected_count_from_snapshot",
        "quality_observed_count_from_monthly_total",
        "quality_coverage_ratio_from_counts",
        "quality_limitation_from_source_contract",
        "quality_timestamp_from_monthly_total",
        "observable_revenue_candidate_status",
    }
)


def _build_projection_context() -> _FeishuV2ProjectionContext:
    """Build and validate one immutable metadata context for one operation."""

    contract = build_feishu_business_delivery_contract()
    validate_feishu_business_delivery_contract(contract)
    schema_plan = build_feishu_v2_schema_plan(contract=contract)
    _validate_registry_and_schema(contract, schema_plan, contract_validated=True)
    return _FeishuV2ProjectionContext.from_parts(contract, schema_plan)


def _projection_context_for_optional_metadata(
    contract: FeishuBusinessDeliveryContract | None,
    schema_plan: FeishuV2SchemaPlan | None,
) -> _FeishuV2ProjectionContext:
    """Build or validate the exact metadata context for a public validator."""

    if contract is None and schema_plan is None:
        return _build_projection_context()
    if contract is None:
        if not isinstance(schema_plan, FeishuV2SchemaPlan):
            raise FeishuSourceValidationError(
                "projection schema plan has an unsupported model"
            )
        contract = build_feishu_business_delivery_contract()
    elif not isinstance(contract, FeishuBusinessDeliveryContract):
        raise FeishuSourceValidationError(
            "projection contract has an unsupported model"
        )
    if schema_plan is None:
        schema_plan = build_feishu_v2_schema_plan(contract=contract)
    elif not isinstance(schema_plan, FeishuV2SchemaPlan):
        raise FeishuSourceValidationError(
            "projection schema plan has an unsupported model"
        )
    validate_feishu_business_delivery_contract(contract)
    _validate_registry_and_schema(contract, schema_plan, contract_validated=True)
    return _FeishuV2ProjectionContext.from_parts(contract, schema_plan)


def _validate_normalized_logical_value(value: object, logical_type: str) -> None:
    if value is None:
        return
    if logical_type == "text" and isinstance(value, str):
        return
    if logical_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise FeishuSourceValidationError("projected number value is invalid")
        if isinstance(value, float) and not isfinite(value):
            raise FeishuSourceValidationError("projected number value is not finite")
        return
    if logical_type in {"date", "date-time"}:
        if isinstance(value, bool) or not isinstance(value, int):
            raise FeishuSourceValidationError("projected epoch value is invalid")
        return
    if logical_type == "checkbox" and isinstance(value, bool):
        return
    raise FeishuSourceValidationError("projected logical value has the wrong type")


def _validate_projected_record(
    record: FeishuV2ProjectedRecord,
    table: FeishuBusinessTableSpec,
    schema_table: FeishuV2TableSchemaPlan,
    context: _FeishuV2ProjectionContext,
) -> None:
    if record.table_key != table.key:
        raise FeishuSourceValidationError("projected record table key does not match its table")
    if table.record_types and record.record_type not in table.record_types:
        raise FeishuSourceValidationError("projected record type is not valid for its table")
    if not table.record_types and record.record_type is not None:
        raise FeishuSourceValidationError("single-type projected record has an unexpected type")
    identity_spec = context.identity_spec(table.key, record.record_type)
    if len(record.source_identity) != len(identity_spec.identity_fields):
        raise FeishuSourceValidationError("projected record identity field count is invalid")
    if any(value is None for value in record.source_identity):
        raise FeishuSourceValidationError("projected record identity contains NULL")
    expected_key = _managed_key_for_identity_with_specs(
        table.key,
        record.record_type,
        identity_spec.identity_fields,
        record.source_identity,
        context.identity_specs,
    )
    if record.managed_key != expected_key:
        raise FeishuSourceValidationError("projected record managed key does not match identity")
    if not isinstance(record.record_name, str) or not record.record_name.strip():
        raise FeishuSourceValidationError("projected record name is invalid")
    if FEISHU_V2_MANAGED_KEY_VERSION + ":" in record.record_name:
        raise FeishuSourceValidationError("projected record name contains a managed key")
    if record.managed_key in record.record_name:
        raise FeishuSourceValidationError("projected record name contains its managed key")
    expected_fields = tuple(
        field.name for field in table.fields if not field.is_primary_technical_key
    )
    if tuple(record.fields) != expected_fields:
        raise FeishuSourceValidationError("projected record fields differ from the Phase B plan")
    if "technical_key" in record.fields:
        raise FeishuSourceValidationError(
            "technical_key must remain outside the logical projection fields"
        )
    if len(expected_fields) != schema_table.non_primary_field_count:
        raise FeishuSourceValidationError(
            "projected record field count differs from the schema plan"
        )
    field_by_name = {field.name: field for field in table.fields}
    identity_values_by_field = dict(
        zip(identity_spec.identity_fields, record.source_identity, strict=True)
    )
    for field_name, value in record.fields.items():
        field = field_by_name[field_name]
        inapplicable = bool(
            field.record_types and record.record_type not in field.record_types
        )
        if inapplicable:
            if value is not None:
                raise FeishuSourceValidationError("inapplicable record-type field is not NULL")
            continue
        _validate_normalized_logical_value(value, field.logical_type)
        if value is None and not field.nullable:
            raise FeishuSourceValidationError("non-nullable projected field is NULL")
        if field_name in identity_values_by_field:
            normalized_identity_value = normalize_feishu_v2_logical_value(
                identity_values_by_field[field_name],
                field.logical_type,
            )
            if normalized_identity_value != value:
                raise FeishuSourceValidationError(
                    "projected identity value differs from its field value"
                )


def _validate_feishu_v2_table_projection(
    projection: FeishuV2TableProjection,
    context: _FeishuV2ProjectionContext,
) -> FeishuV2TableProjection:
    """Validate one table with the complete Phase B/C1 record contract."""

    table = context.table_spec(projection.table_key)
    schema_table = context.schema_table(projection.table_key)
    if projection.table_name != table.name:
        raise FeishuSourceValidationError("table projection name is not canonical")
    if projection.logical_field_count != len(table.fields):
        raise FeishuSourceValidationError("table projection logical field count is invalid")
    if projection.non_primary_field_count != schema_table.non_primary_field_count:
        raise FeishuSourceValidationError("table projection non-primary count is invalid")
    source_identities: set[tuple[object, ...]] = set()
    managed_keys: set[str] = set()
    record_names: set[str] = set()
    canonical_identity_documents: set[str] = set()
    identity_documents: list[str] = []
    for record in projection.records:
        if not isinstance(record, FeishuV2ProjectedRecord):
            raise FeishuSourceValidationError("table projection contains an invalid record")
        _validate_projected_record(record, table, schema_table, context)
        try:
            if record.source_identity in source_identities:
                raise FeishuSourceValidationError(
                    "table projection contains duplicate identity"
                )
            if record.managed_key in managed_keys:
                raise FeishuSourceValidationError(
                    "table projection contains duplicate managed key"
                )
            if record.record_name in record_names:
                raise FeishuSourceValidationError(
                    "table projection contains duplicate record name"
                )
            identity_document = canonical_feishu_v2_identity_document(
                table.key,
                record.record_type,
                context.identity_spec(table.key, record.record_type).identity_fields,
                record.source_identity,
            )
        except FeishuSourceValidationError:
            raise
        except Exception:
            raise FeishuSourceValidationError(
                "table projection identity is not canonical"
            ) from None
        if identity_document in canonical_identity_documents:
            raise FeishuSourceValidationError(
                "table projection contains duplicate canonical identity"
            )
        source_identities.add(record.source_identity)
        managed_keys.add(record.managed_key)
        record_names.add(record.record_name)
        canonical_identity_documents.add(identity_document)
        identity_documents.append(identity_document)
    if tuple(identity_documents) != tuple(sorted(identity_documents)):
        raise FeishuSourceValidationError("table projection record order is not canonical")
    return projection


def _validate_feishu_v2_business_projection(
    projection: FeishuV2BusinessProjection,
    context: _FeishuV2ProjectionContext,
) -> FeishuV2BusinessProjection:
    """Validate a projection against one already-built metadata context."""

    expected_table_keys = tuple(key for key, _name in CANONICAL_BUSINESS_TABLES)
    actual_table_keys = tuple(table.table_key for table in projection.tables)
    if actual_table_keys != expected_table_keys:
        raise FeishuSourceValidationError("business projection table order is not canonical")
    for table_projection in projection.tables:
        _validate_feishu_v2_table_projection(table_projection, context)
    return projection


def validate_feishu_v2_table_projection(
    projection: FeishuV2TableProjection,
    *,
    contract: FeishuBusinessDeliveryContract | None = None,
    schema_plan: FeishuV2SchemaPlan | None = None,
) -> FeishuV2TableProjection:
    """Validate one exact canonical table projection with reusable metadata."""

    if not isinstance(projection, FeishuV2TableProjection):
        raise FeishuSourceValidationError("table projection has an unsupported model")
    context = _projection_context_for_optional_metadata(contract, schema_plan)
    return _validate_feishu_v2_table_projection(projection, context)


def validate_feishu_v2_business_projection(
    projection: FeishuV2BusinessProjection,
) -> FeishuV2BusinessProjection:
    """Validate the exact registry/schema shape of a pure projection."""

    if not isinstance(projection, FeishuV2BusinessProjection):
        raise FeishuSourceValidationError("projection has an unsupported model")
    return _validate_feishu_v2_business_projection(
        projection,
        _build_projection_context(),
    )


def build_feishu_v2_business_projection(
    sources: FeishuV2ProjectionSources,
) -> FeishuV2BusinessProjection:
    """Build the pure five-table FEISHU-004 Phase C1 projection."""

    if not isinstance(sources, FeishuV2ProjectionSources):
        raise FeishuSourceValidationError("projection sources have an unsupported model")
    context = _build_projection_context()
    table_builders = {
        "theme_decision_overview": _build_overview_projection,
        "theme_monthly_history": _build_history_projection,
        "theme_subgenre_fit": _build_subgenre_projection,
        "representative_game_evidence": _build_representative_projection,
        "metric_definitions_data_quality": _build_metric_quality_projection,
    }
    table_projections: list[FeishuV2TableProjection] = []
    for table_key, _table_name in CANONICAL_BUSINESS_TABLES:
        table = context.table_spec(table_key)
        builder = table_builders[table_key]
        table_projections.append(builder(sources, table, context))
    projection = FeishuV2BusinessProjection(tuple(table_projections))
    return _validate_feishu_v2_business_projection(projection, context)


def build_feishu_business_projection(
    sources: FeishuV2ProjectionSources,
) -> FeishuV2BusinessProjection:
    """Compatibility alias for the Phase C1 projection builder."""

    return build_feishu_v2_business_projection(sources)


__all__ = [
    "FEISHU_V2_MANAGED_KEY_PATTERN",
    "FEISHU_V2_MANAGED_KEY_VERSION",
    "FEISHU_V2_MARKET_SCOPE_STATEMENT",
    "FEISHU_V2_MIGRATION_RISK_LIMITATION_CODES",
    "FEISHU_V2_MIGRATION_SUPPORTING_EVIDENCE_CODES",
    "FEISHU_V2_REPRESENTATIVE_SOURCE_METADATA_LIMITATION",
    "FeishuV2BusinessProjection",
    "FeishuV2ProjectedRecord",
    "FeishuV2ProjectionSources",
    "FeishuV2TableProjection",
    "build_feishu_business_projection",
    "build_feishu_v2_business_projection",
    "canonical_feishu_v2_identity_document",
    "feishu_v2_managed_key_for_identity",
    "is_valid_feishu_v2_managed_key",
    "managed_key_for_identity",
    "normalize_feishu_logical_value",
    "normalize_feishu_v2_logical_value",
    "serialize_feishu_v2_tuple_text",
    "validate_feishu_v2_table_projection",
    "validate_feishu_v2_business_projection",
]

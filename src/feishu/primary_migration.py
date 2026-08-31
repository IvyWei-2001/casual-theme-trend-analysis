"""Typed FEISHU-004 Primary Text display migration primitives.

The migration in this module is deliberately a physical-storage adapter.  It
does not change the Phase C1 business contract or the ``ctta:v2`` identity.
The live Primary Text field is discovered by its ``is_primary`` metadata and
the managed key is moved to a normal Text field named ``technical_key``.

All values that could identify a live record are kept in private plan/action
objects.  Public workflow formatters should use the aggregate counts only.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from hashlib import sha256
from types import MappingProxyType
from typing import Final, Literal, NoReturn

from .business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
)
from .business_projection import (
    FEISHU_V2_MANAGED_KEY_VERSION,
    FeishuV2BusinessProjection,
    FeishuV2ProjectedRecord,
    FeishuV2TableProjection,
    is_valid_feishu_v2_managed_key,
    validate_feishu_v2_business_projection,
)
from .business_reconciliation import FeishuV2PrimaryTextSnapshot
from .business_schema import FeishuV2TableSchemaPlan
from .errors import (
    FeishuManagedRecordIntegrityError,
    FeishuSchemaIntegrityError,
    FeishuSourceValidationError,
)
from .field_schema import (
    FeishuDesiredField,
    FeishuSchemaPlan,
    compare_field_compatibility,
)
from .models import FeishuBitableField, FeishuSyncRecord
from .synchronization import normalize_primary_field_value

FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION: Final[str] = (
    "FEISHU004_PRIMARY_DISPLAY_V1"
)
FEISHU_V2_TECHNICAL_KEY_FIELD_NAME: Final[str] = "technical_key"
FEISHU_V2_TECHNICAL_KEY_API_TYPE: Final[int] = 1

_CANONICAL_TABLE_KEYS: Final[tuple[str, ...]] = tuple(
    table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
_CANONICAL_TABLE_KEY_SET: Final[frozenset[str]] = frozenset(_CANONICAL_TABLE_KEYS)
_MANAGED_KEY_PREFIX: Final[str] = f"{FEISHU_V2_MANAGED_KEY_VERSION}:"


class FeishuV2TechnicalKeyFieldState(StrEnum):
    """State of the separate normal managed-key field in one live table."""

    MISSING = "missing"
    COMPATIBLE = "compatible"
    INCOMPATIBLE = "incompatible"
    DUPLICATE = "duplicate"


class FeishuV2PrimaryMigrationState(StrEnum):
    """Pure migration classification for one existing record."""

    LEGACY_MANAGED = "legacy_managed"
    TECHNICAL_KEY_COPIED_TITLE_PENDING = "technical_key_copied_title_pending"
    MIGRATED_MANAGED = "migrated_managed"
    MIGRATED_TITLE_DRIFT = "migrated_title_drift"
    UNMANAGED_BLANK = "unmanaged_blank"
    UNMANAGED_NONBLANK = "unmanaged_nonblank"
    INVALID_OR_CONFLICTING = "invalid_or_conflicting"


MigrationBlockerCode = Literal[
    "incompatible_existing_fields",
    "incompatible_technical_key_field",
    "duplicate_managed_keys",
    "stale_managed_records",
    "missing_managed_records",
    "invalid_or_conflicting_records",
]

_BLOCKER_CODE_ORDER: Final[tuple[MigrationBlockerCode, ...]] = (
    "incompatible_existing_fields",
    "incompatible_technical_key_field",
    "duplicate_managed_keys",
    "stale_managed_records",
    "missing_managed_records",
    "invalid_or_conflicting_records",
)
_TABLE_COUNT_FIELDS: Final[tuple[str, ...]] = (
    "desired_record_count",
    "current_record_count",
    "primary_text_field_count",
    "compatible_technical_key_field_count",
    "missing_technical_key_field_count",
    "incompatible_technical_key_field_count",
    "legacy_managed_count",
    "technical_key_copied_title_pending_count",
    "migrated_managed_count",
    "title_drift_count",
    "unmanaged_blank_count",
    "unmanaged_nonblank_count",
    "invalid_count",
    "conflict_count",
    "duplicate_managed_key_count",
    "planned_field_create_count",
    "planned_record_update_count",
    "unchanged_count",
)


def build_feishu_v2_technical_key_field() -> FeishuDesiredField:
    """Return the only field-create operation permitted by D4C1."""

    return FeishuDesiredField(
        field_name=FEISHU_V2_TECHNICAL_KEY_FIELD_NAME,
        logical_type="text",
        verified_api_type=FEISHU_V2_TECHNICAL_KEY_API_TYPE,
        ui_type=None,
        property=None,
        display_order=1,
    )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PhysicalTableSchemaInspection:
    """Dynamic Primary Text and normal ``technical_key`` schema state."""

    table_plan: FeishuV2TableSchemaPlan
    primary_field_name: str
    business_schema_plan: FeishuSchemaPlan
    technical_key_field_state: FeishuV2TechnicalKeyFieldState
    technical_key_field_count: int

    def __post_init__(self) -> None:
        if not isinstance(self.table_plan, FeishuV2TableSchemaPlan):
            raise FeishuSchemaIntegrityError("physical schema table plan is invalid")
        if self.table_plan.key not in _CANONICAL_TABLE_KEY_SET:
            raise FeishuSchemaIntegrityError("physical schema table key is invalid")
        if not isinstance(self.primary_field_name, str) or not self.primary_field_name.strip():
            raise FeishuSchemaIntegrityError("physical schema primary field is invalid")
        if not isinstance(self.business_schema_plan, FeishuSchemaPlan):
            raise FeishuSchemaIntegrityError("physical business schema plan is invalid")
        if not isinstance(self.technical_key_field_state, FeishuV2TechnicalKeyFieldState):
            raise FeishuSchemaIntegrityError("physical technical-key state is invalid")
        if (
            isinstance(self.technical_key_field_count, bool)
            or not isinstance(self.technical_key_field_count, int)
            or self.technical_key_field_count < 0
        ):
            raise FeishuSchemaIntegrityError("physical technical-key count is invalid")
        if self.technical_key_field_state is FeishuV2TechnicalKeyFieldState.MISSING:
            if self.technical_key_field_count != 0:
                raise FeishuSchemaIntegrityError("missing technical-key state is inconsistent")
        elif self.technical_key_field_state is FeishuV2TechnicalKeyFieldState.DUPLICATE:
            if self.technical_key_field_count < 2:
                raise FeishuSchemaIntegrityError("duplicate technical-key state is inconsistent")
        elif self.technical_key_field_count != 1:
            raise FeishuSchemaIntegrityError("technical-key field state is inconsistent")

    @property
    def table_key(self) -> str:
        return self.table_plan.key

    @property
    def primary_text_field_count(self) -> int:
        return 1

    @property
    def live_field_count(self) -> int:
        return self.business_schema_plan.current_field_count

    @property
    def compatible_technical_key_field(self) -> bool:
        return self.technical_key_field_state is FeishuV2TechnicalKeyFieldState.COMPATIBLE

    @property
    def missing_technical_key_field(self) -> bool:
        return self.technical_key_field_state is FeishuV2TechnicalKeyFieldState.MISSING

    @property
    def incompatible_technical_key_field(self) -> bool:
        return self.technical_key_field_state in {
            FeishuV2TechnicalKeyFieldState.INCOMPATIBLE,
            FeishuV2TechnicalKeyFieldState.DUPLICATE,
        }

    @property
    def schema_blocker_codes(self) -> tuple[MigrationBlockerCode, ...]:
        codes: list[MigrationBlockerCode] = []
        if (
            self.business_schema_plan.missing_field_names
            or self.business_schema_plan.incompatible_fields
        ):
            codes.append("incompatible_existing_fields")
        if self.incompatible_technical_key_field:
            codes.append("incompatible_technical_key_field")
        return tuple(codes)

    @property
    def schema_complete_and_compatible(self) -> bool:
        return not self.schema_blocker_codes and (
            self.technical_key_field_state
            is FeishuV2TechnicalKeyFieldState.COMPATIBLE
        )

    def __repr__(self) -> str:
        return (
            "FeishuV2PhysicalTableSchemaInspection("
            f"table_key={self.table_key!r}, primary_text_field_count=1, "
            f"technical_key_field_state={self.technical_key_field_state.value!r}, "
            f"technical_key_field_count={self.technical_key_field_count!r})"
        )


def inspect_feishu_v2_physical_table_schema(
    fields: Sequence[FeishuBitableField],
    *,
    table_plan: FeishuV2TableSchemaPlan,
) -> FeishuV2PhysicalTableSchemaInspection:
    """Compare a live field list with the D4C1 physical layout.

    This pure adapter accepts a field-list response already normalized by the
    verified client.  It never assumes that the Primary Text field is named
    ``Text`` (or any other configured name).
    """

    if isinstance(fields, (str, bytes)) or not isinstance(fields, Sequence):
        raise FeishuSchemaIntegrityError("physical schema fields are invalid")
    live_fields = tuple(fields)
    if any(not isinstance(item, FeishuBitableField) for item in live_fields):
        raise FeishuSchemaIntegrityError("physical schema contains an invalid field")
    primary_fields = tuple(field for field in live_fields if field.is_primary is True)
    if len(primary_fields) != 1:
        raise FeishuSchemaIntegrityError(
            "physical schema requires exactly one Primary Text field"
        )
    primary_field = primary_fields[0]
    if (
        primary_field.type != FEISHU_V2_TECHNICAL_KEY_API_TYPE
        or not primary_field.field_name.strip()
    ):
        raise FeishuSchemaIntegrityError("physical schema Primary Text field must be Text")

    desired_business_fields = tuple(
        FeishuDesiredField(
            field_name=field.name,
            logical_type=field.logical_type,
            verified_api_type=field.verified_api_type,
            ui_type=field.ui_type,
            property=field.property,
            display_order=index,
        )
        for index, field in enumerate(table_plan.non_primary_fields, start=1)
    )
    # Import lazily: provisioning also exposes the legacy AppConfig boundary,
    # while ``src.config`` imports ``src.feishu.config`` during application
    # bootstrap.
    from .provisioning import build_feishu_schema_plan

    business_schema_plan = build_feishu_schema_plan(
        live_fields,
        apply_requested=False,
        desired_fields=desired_business_fields,
    )
    technical_fields = tuple(
        field
        for field in live_fields
        if field.field_name == FEISHU_V2_TECHNICAL_KEY_FIELD_NAME
    )
    if len(technical_fields) == 0:
        technical_state = FeishuV2TechnicalKeyFieldState.MISSING
    elif len(technical_fields) > 1:
        technical_state = FeishuV2TechnicalKeyFieldState.DUPLICATE
    else:
        technical_field = technical_fields[0]
        technical_state = (
            FeishuV2TechnicalKeyFieldState.COMPATIBLE
            if compare_field_compatibility(
                technical_field,
                build_feishu_v2_technical_key_field(),
            )
            is None
            else FeishuV2TechnicalKeyFieldState.INCOMPATIBLE
        )
    return FeishuV2PhysicalTableSchemaInspection(
        table_plan=table_plan,
        primary_field_name=primary_field.field_name,
        business_schema_plan=business_schema_plan,
        technical_key_field_state=technical_state,
        technical_key_field_count=len(technical_fields),
    )


def _normalize_optional_text(value: object) -> str | None:
    try:
        return normalize_primary_field_value(value)
    except Exception:
        raise FeishuManagedRecordIntegrityError(
            "primary migration Text value is malformed"
        ) from None


def _looks_like_managed_key(value: str | None) -> bool:
    return value is not None and value.startswith(_MANAGED_KEY_PREFIX)


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryMigrationRecord:
    """Private result of classifying one existing record."""

    table_key: str
    record_id: str = field(repr=False)
    state: FeishuV2PrimaryMigrationState
    primary_value: str | None = field(repr=False)
    technical_key_value: str | None = field(repr=False)
    expected_record: FeishuV2ProjectedRecord | None = field(default=None, repr=False)
    reason_code: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.table_key not in _CANONICAL_TABLE_KEY_SET:
            raise FeishuManagedRecordIntegrityError("primary migration table key is invalid")
        if not isinstance(self.record_id, str) or not self.record_id.strip():
            raise FeishuManagedRecordIntegrityError("primary migration record ID is invalid")
        if not isinstance(self.state, FeishuV2PrimaryMigrationState):
            raise FeishuManagedRecordIntegrityError("primary migration record state is invalid")
        for value in (self.primary_value, self.technical_key_value):
            if value is not None and not isinstance(value, str):
                raise FeishuManagedRecordIntegrityError("primary migration Text state is invalid")
        if self.expected_record is not None:
            if self.expected_record.table_key != self.table_key:
                raise FeishuManagedRecordIntegrityError(
                    "primary migration expected record belongs to another table"
                )
        object.__setattr__(self, "record_id", self.record_id.strip())

    @property
    def managed_key(self) -> str | None:
        if self.expected_record is not None:
            return self.expected_record.managed_key
        if self.technical_key_value is not None and is_valid_feishu_v2_managed_key(
            self.technical_key_value,
            expected_table_key=self.table_key,
        ):
            return self.technical_key_value
        if self.primary_value is not None and is_valid_feishu_v2_managed_key(
            self.primary_value,
            expected_table_key=self.table_key,
        ):
            return self.primary_value
        return None

    @property
    def is_managed_state(self) -> bool:
        return self.state in {
            FeishuV2PrimaryMigrationState.LEGACY_MANAGED,
            FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING,
            FeishuV2PrimaryMigrationState.MIGRATED_MANAGED,
            FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT,
        }

    def __repr__(self) -> str:
        return (
            "FeishuV2PrimaryMigrationRecord("
            f"table_key={self.table_key!r}, state={self.state.value!r}, "
            f"expected_record_configured={self.expected_record is not None!r})"
        )


def classify_feishu_v2_primary_record(
    table_key: str,
    record: FeishuSyncRecord,
    expected_records_by_key: Mapping[str, FeishuV2ProjectedRecord],
) -> FeishuV2PrimaryMigrationRecord:
    """Classify one record without inferring ownership from a readable title."""

    if table_key not in _CANONICAL_TABLE_KEY_SET:
        raise FeishuSourceValidationError("primary migration table key is invalid")
    if not isinstance(record, FeishuSyncRecord):
        raise FeishuManagedRecordIntegrityError("primary migration record is invalid")
    if not isinstance(record.fields, Mapping):
        raise FeishuManagedRecordIntegrityError("primary migration record fields are invalid")
    if not isinstance(expected_records_by_key, Mapping):
        raise FeishuSourceValidationError("primary migration expected records are invalid")
    try:
        primary_value = _normalize_optional_text(record.primary_value)
        technical_key_value = _normalize_optional_text(
            record.fields.get(FEISHU_V2_TECHNICAL_KEY_FIELD_NAME)
        )
    except FeishuManagedRecordIntegrityError:
        raise

    def result(
        state: FeishuV2PrimaryMigrationState,
        *,
        expected: FeishuV2ProjectedRecord | None = None,
        reason: str | None = None,
    ) -> FeishuV2PrimaryMigrationRecord:
        return FeishuV2PrimaryMigrationRecord(
            table_key=table_key,
            record_id=record.record_id,
            state=state,
            primary_value=primary_value,
            technical_key_value=technical_key_value,
            expected_record=expected,
            reason_code=reason,
        )

    technical_is_current = is_valid_feishu_v2_managed_key(
        technical_key_value,
        expected_table_key=table_key,
    )
    primary_is_current = is_valid_feishu_v2_managed_key(
        primary_value,
        expected_table_key=table_key,
    )
    technical_is_any_managed = is_valid_feishu_v2_managed_key(technical_key_value)
    primary_is_any_managed = is_valid_feishu_v2_managed_key(primary_value)

    if technical_key_value is not None and technical_is_current:
        if primary_value is not None and primary_value != technical_key_value and (
            primary_is_any_managed or _looks_like_managed_key(primary_value)
        ):
            return result(
                FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                reason="conflicting_primary_and_technical_keys",
            )
        expected = expected_records_by_key.get(technical_key_value)
        if expected is None:
            return result(
                FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                reason="stale_or_unexpected_technical_key",
            )
        if primary_value == technical_key_value:
            return result(
                FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING,
                expected=expected,
            )
        if primary_value == expected.record_name:
            return result(
                FeishuV2PrimaryMigrationState.MIGRATED_MANAGED,
                expected=expected,
            )
        return result(
            FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT,
            expected=expected,
            reason="title_drift",
        )

    if technical_key_value is not None:
        if technical_is_any_managed:
            return result(
                FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                reason="cross_table_technical_key",
            )
        if _looks_like_managed_key(technical_key_value):
            return result(
                FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                reason="invalid_technical_key",
            )
        return result(
            FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
            reason="non_managed_technical_key_value",
        )

    if primary_value is not None and primary_is_current:
        expected = expected_records_by_key.get(primary_value)
        if expected is None:
            return result(
                FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                reason="stale_or_unexpected_primary_key",
            )
        return result(
            FeishuV2PrimaryMigrationState.LEGACY_MANAGED,
            expected=expected,
        )
    if primary_value is not None:
        if primary_is_any_managed:
            return result(
                FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                reason="cross_table_primary_key",
            )
        if _looks_like_managed_key(primary_value):
            return result(
                FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                reason="invalid_primary_key",
            )
        if any(
            expected.record_name == primary_value
            for expected in expected_records_by_key.values()
        ):
            return result(
                FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                reason="readable_title_without_key",
            )
        return result(FeishuV2PrimaryMigrationState.UNMANAGED_NONBLANK)
    if technical_key_value is None:
        return result(FeishuV2PrimaryMigrationState.UNMANAGED_BLANK)
    return result(
        FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
        reason="unreachable_key_state",
    )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryMigrationUpdate:
    """One private Record-ID-targeted title/key update."""

    table_key: str
    record_id: str = field(repr=False)
    expected_record: FeishuV2ProjectedRecord = field(repr=False)
    current_state: FeishuV2PrimaryMigrationState
    current_primary_value: str | None = field(default=None, repr=False)
    current_technical_key_value: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.table_key not in _CANONICAL_TABLE_KEY_SET:
            raise FeishuSourceValidationError("primary migration update table key is invalid")
        if not isinstance(self.record_id, str) or not self.record_id.strip():
            raise FeishuManagedRecordIntegrityError("primary migration update ID is invalid")
        if not isinstance(self.expected_record, FeishuV2ProjectedRecord):
            raise FeishuSourceValidationError("primary migration update record is invalid")
        if self.expected_record.table_key != self.table_key:
            raise FeishuSourceValidationError("primary migration update table is inconsistent")
        if self.current_state not in {
            FeishuV2PrimaryMigrationState.LEGACY_MANAGED,
            FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING,
            FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT,
        }:
            raise FeishuSourceValidationError("primary migration update state is invalid")
        object.__setattr__(self, "record_id", self.record_id.strip())

    def payload(self, primary_field_name: str) -> dict[str, object]:
        """Build the exact two-field update payload at the client boundary."""

        if not isinstance(primary_field_name, str) or not primary_field_name.strip():
            raise FeishuSchemaIntegrityError("primary migration field name is invalid")
        return {
            "record_id": self.record_id,
            "fields": {
                primary_field_name: self.expected_record.record_name,
                FEISHU_V2_TECHNICAL_KEY_FIELD_NAME: self.expected_record.managed_key,
            },
        }

    def __repr__(self) -> str:
        return "FeishuV2PrimaryMigrationUpdate(fields=2)"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryMigrationTablePlan:
    """Count-only migration state and private actions for one table."""

    table_key: str
    desired_record_count: int
    current_record_count: int
    primary_text_field_count: int
    compatible_technical_key_field_count: int
    missing_technical_key_field_count: int
    incompatible_technical_key_field_count: int
    legacy_managed_count: int
    technical_key_copied_title_pending_count: int
    migrated_managed_count: int
    title_drift_count: int
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    invalid_count: int
    conflict_count: int
    duplicate_managed_key_count: int
    planned_field_create_count: int
    planned_record_update_count: int
    unchanged_count: int
    blocker_codes: tuple[MigrationBlockerCode, ...]
    records: tuple[FeishuV2PrimaryMigrationRecord, ...] = field(repr=False)
    planned_updates: tuple[FeishuV2PrimaryMigrationUpdate, ...] = field(repr=False)
    technical_key_field_count: int = field(default=1, repr=False)
    incompatible_existing_field_count: int = field(default=0, repr=False)
    expected_records: tuple[FeishuV2ProjectedRecord, ...] = field(
        default=(),
        repr=False,
    )

    def __post_init__(self) -> None:
        if self.table_key not in _CANONICAL_TABLE_KEY_SET:
            raise FeishuSourceValidationError("primary migration table key is invalid")
        count_fields = (
            "desired_record_count",
            "current_record_count",
            "primary_text_field_count",
            "compatible_technical_key_field_count",
            "missing_technical_key_field_count",
            "incompatible_technical_key_field_count",
            "legacy_managed_count",
            "technical_key_copied_title_pending_count",
            "migrated_managed_count",
            "title_drift_count",
            "unmanaged_blank_count",
            "unmanaged_nonblank_count",
            "invalid_count",
            "conflict_count",
            "duplicate_managed_key_count",
            "planned_field_create_count",
            "planned_record_update_count",
            "unchanged_count",
            "technical_key_field_count",
            "incompatible_existing_field_count",
        )
        if any(
            isinstance(getattr(self, name), bool)
            or not isinstance(getattr(self, name), int)
            or getattr(self, name) < 0
            for name in count_fields
        ):
            raise FeishuSourceValidationError("primary migration table counts are invalid")
        if self.primary_text_field_count != 1:
            raise FeishuSourceValidationError("primary migration primary count is invalid")
        if self.current_record_count != (
            self.legacy_managed_count
            + self.technical_key_copied_title_pending_count
            + self.migrated_managed_count
            + self.title_drift_count
            + self.unmanaged_blank_count
            + self.unmanaged_nonblank_count
            + self.invalid_count
        ):
            raise FeishuSourceValidationError("primary migration current count is inconsistent")
        if self.planned_record_update_count != len(self.planned_updates):
            raise FeishuSourceValidationError("primary migration update count is inconsistent")
        if self.unchanged_count != self.migrated_managed_count:
            raise FeishuSourceValidationError("primary migration unchanged count is inconsistent")
        if self.planned_field_create_count not in {0, 1}:
            raise FeishuSourceValidationError("primary migration field-create count is invalid")
        if self.technical_key_field_count < self.compatible_technical_key_field_count:
            raise FeishuSourceValidationError(
                "primary migration technical-key count is inconsistent"
            )
        if not isinstance(self.expected_records, tuple) or any(
            not isinstance(record, FeishuV2ProjectedRecord)
            for record in self.expected_records
        ):
            raise FeishuSourceValidationError(
                "primary migration expected records are invalid"
            )
        if len(self.expected_records) != self.desired_record_count:
            raise FeishuSourceValidationError(
                "primary migration desired count is inconsistent"
            )
        expected_keys = [record.managed_key for record in self.expected_records]
        if len(set(expected_keys)) != len(expected_keys) or any(
            record.table_key != self.table_key
            or not is_valid_feishu_v2_managed_key(
                record.managed_key,
                expected_table_key=self.table_key,
            )
            for record in self.expected_records
        ):
            raise FeishuSourceValidationError(
                "primary migration expected record relationship is invalid"
            )
        if (
            self.incompatible_existing_field_count > 0
        ) != ("incompatible_existing_fields" in self.blocker_codes):
            raise FeishuSourceValidationError(
                "primary migration existing-field blocker is inconsistent"
            )
        if self.missing_technical_key_field_count and self.technical_key_field_count != 0:
            raise FeishuSourceValidationError(
                "missing technical-key field count is inconsistent"
            )
        if self.compatible_technical_key_field_count and self.technical_key_field_count != 1:
            raise FeishuSourceValidationError(
                "compatible technical-key field count is inconsistent"
            )
        if self.incompatible_technical_key_field_count and self.technical_key_field_count < 1:
            raise FeishuSourceValidationError(
                "incompatible technical-key field count is inconsistent"
            )
        if self.missing_technical_key_field_count != self.planned_field_create_count:
            raise FeishuSourceValidationError("primary migration field state is inconsistent")
        if (
            self.compatible_technical_key_field_count
            + self.missing_technical_key_field_count
            + self.incompatible_technical_key_field_count
            != 1
        ):
            raise FeishuSourceValidationError(
                "primary migration technical-field accounting is inconsistent"
            )
        if self.desired_record_count < (
            self.migrated_managed_count
            + self.title_drift_count
            + self.legacy_managed_count
            + self.technical_key_copied_title_pending_count
        ):
            raise FeishuSourceValidationError("primary migration desired count is inconsistent")
        if not isinstance(self.records, tuple) or not isinstance(
            self.planned_updates, tuple
        ):
            raise FeishuSourceValidationError("primary migration actions are not immutable")
        if self.blocker_codes != tuple(
            code for code in _BLOCKER_CODE_ORDER if code in self.blocker_codes
        ):
            raise FeishuSourceValidationError(
                "primary migration table blockers are not canonical"
            )

    @property
    def blocked(self) -> bool:
        return bool(self.blocker_codes)

    @property
    def blocked_table_count(self) -> int:
        """Expose aggregate-compatible blocked-table accounting for one table."""

        return int(self.blocked)

    def __repr__(self) -> str:
        return (
            "FeishuV2PrimaryMigrationTablePlan("
            f"table_key={self.table_key!r}, desired_record_count={self.desired_record_count!r}, "
            f"current_record_count={self.current_record_count!r}, "
            f"planned_record_update_count={self.planned_record_update_count!r}, "
            f"blocker_codes={self.blocker_codes!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryMigrationPlan:
    """Complete five-table D4C1 migration plan with private state."""

    contract_version: str
    migration_version: str
    table_plans: tuple[FeishuV2PrimaryMigrationTablePlan, ...]
    desired_record_count: int
    current_record_count: int
    primary_text_field_count: int
    compatible_technical_key_field_count: int
    missing_technical_key_field_count: int
    incompatible_technical_key_field_count: int
    legacy_managed_count: int
    technical_key_copied_title_pending_count: int
    migrated_managed_count: int
    title_drift_count: int
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    invalid_count: int
    conflict_count: int
    duplicate_managed_key_count: int
    planned_field_create_count: int
    planned_record_update_count: int
    unchanged_count: int
    blocked_table_count: int
    blocker_codes: tuple[MigrationBlockerCode, ...]
    safety_gate: Literal["passed", "blocked"]

    def __post_init__(self) -> None:
        if self.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
            raise FeishuSourceValidationError("primary migration contract version is invalid")
        if self.migration_version != FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION:
            raise FeishuSourceValidationError("primary migration version is invalid")
        if not isinstance(self.table_plans, tuple) or tuple(
            plan.table_key for plan in self.table_plans
        ) != _CANONICAL_TABLE_KEYS:
            raise FeishuSourceValidationError("primary migration table order is invalid")
        count_fields = (
            "desired_record_count",
            "current_record_count",
            "primary_text_field_count",
            "compatible_technical_key_field_count",
            "missing_technical_key_field_count",
            "incompatible_technical_key_field_count",
            "legacy_managed_count",
            "technical_key_copied_title_pending_count",
            "migrated_managed_count",
            "title_drift_count",
            "unmanaged_blank_count",
            "unmanaged_nonblank_count",
            "invalid_count",
            "conflict_count",
            "duplicate_managed_key_count",
            "planned_field_create_count",
            "planned_record_update_count",
            "unchanged_count",
            "blocked_table_count",
        )
        if any(
            isinstance(getattr(self, name), bool)
            or not isinstance(getattr(self, name), int)
            or getattr(self, name) < 0
            for name in count_fields
        ):
            raise FeishuSourceValidationError("primary migration aggregate counts are invalid")
        if self.primary_text_field_count != 5:
            raise FeishuSourceValidationError("primary migration primary count is invalid")
        for field_name in count_fields:
            expected = sum(getattr(plan, field_name) for plan in self.table_plans)
            if getattr(self, field_name) != expected and field_name != "blocked_table_count":
                raise FeishuSourceValidationError(
                    "primary migration aggregate counts are inconsistent"
                )
        expected_blocked = sum(plan.blocked for plan in self.table_plans)
        if self.blocked_table_count != expected_blocked:
            raise FeishuSourceValidationError(
                "primary migration blocked-table count is inconsistent"
            )
        expected_blockers = tuple(
            code
            for code in _BLOCKER_CODE_ORDER
            if any(code in plan.blocker_codes for plan in self.table_plans)
        )
        if self.blocker_codes != expected_blockers:
            raise FeishuSourceValidationError("primary migration blockers are not canonical")
        if self.safety_gate not in {"passed", "blocked"}:
            raise FeishuSourceValidationError("primary migration safety gate is invalid")
        if self.safety_gate != ("passed" if not self.blocker_codes else "blocked"):
            raise FeishuSourceValidationError("primary migration safety gate is inconsistent")

    @property
    def table_count(self) -> int:
        return len(self.table_plans)

    def __repr__(self) -> str:
        return (
            "FeishuV2PrimaryMigrationPlan("
            f"table_count={self.table_count!r}, "
            f"desired_record_count={self.desired_record_count!r}, "
            f"planned_record_update_count={self.planned_record_update_count!r}, "
            f"blocked_table_count={self.blocked_table_count!r}, safety_gate={self.safety_gate!r})"
        )


def _snapshot_map(
    existing_snapshots: Sequence[object],
) -> Mapping[str, object]:
    if isinstance(existing_snapshots, (str, bytes)) or not isinstance(
        existing_snapshots, Sequence
    ):
        raise FeishuManagedRecordIntegrityError("primary migration snapshots are invalid")
    result: dict[str, object] = {}
    for snapshot in existing_snapshots:
        table_key = getattr(snapshot, "table_key", None)
        if table_key not in _CANONICAL_TABLE_KEY_SET or table_key in result:
            raise FeishuManagedRecordIntegrityError("primary migration snapshots are not canonical")
        result[table_key] = snapshot
    if set(result) != _CANONICAL_TABLE_KEY_SET:
        raise FeishuManagedRecordIntegrityError("primary migration requires five table snapshots")
    return MappingProxyType(result)


def _schema_map(
    inspections: Sequence[FeishuV2PhysicalTableSchemaInspection],
) -> Mapping[str, FeishuV2PhysicalTableSchemaInspection]:
    if isinstance(inspections, (str, bytes)) or not isinstance(inspections, Sequence):
        raise FeishuSchemaIntegrityError("primary migration schema inspections are invalid")
    result: dict[str, FeishuV2PhysicalTableSchemaInspection] = {}
    for inspection in inspections:
        if not isinstance(inspection, FeishuV2PhysicalTableSchemaInspection):
            raise FeishuSchemaIntegrityError("primary migration schema inspection is invalid")
        if inspection.table_key in result:
            raise FeishuSchemaIntegrityError("primary migration schema inspections are duplicated")
        result[inspection.table_key] = inspection
    if set(result) != _CANONICAL_TABLE_KEY_SET:
        raise FeishuSchemaIntegrityError("primary migration requires five schema inspections")
    return MappingProxyType(result)


def _record_key_for_duplicate(record: FeishuV2PrimaryMigrationRecord) -> str | None:
    if record.technical_key_value is not None and is_valid_feishu_v2_managed_key(
        record.technical_key_value,
        expected_table_key=record.table_key,
    ):
        return record.technical_key_value
    if record.primary_value is not None and is_valid_feishu_v2_managed_key(
        record.primary_value,
        expected_table_key=record.table_key,
    ):
        return record.primary_value
    return None


def _classify_table_records(
    table_key: str,
    records: Sequence[FeishuSyncRecord],
    expected_records_by_key: Mapping[str, FeishuV2ProjectedRecord],
) -> tuple[FeishuV2PrimaryMigrationRecord, ...]:
    classified = [
        classify_feishu_v2_primary_record(table_key, record, expected_records_by_key)
        for record in records
    ]
    by_key: dict[str, list[int]] = {}
    for index, item in enumerate(classified):
        key = _record_key_for_duplicate(item)
        if key is not None:
            by_key.setdefault(key, []).append(index)
    for indexes in by_key.values():
        if len(indexes) > 1:
            for index in indexes:
                classified[index] = replace(
                    classified[index],
                    state=FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
                    reason_code="duplicate_managed_key",
                )
    return tuple(
        sorted(
            classified,
            key=_primary_migration_record_sort_key,
        )
    )


def _table_plan(
    table_projection: FeishuV2TableProjection,
    inspection: FeishuV2PhysicalTableSchemaInspection,
    records: Sequence[FeishuSyncRecord],
) -> FeishuV2PrimaryMigrationTablePlan:
    expected_by_key = MappingProxyType(
        {record.managed_key: record for record in table_projection.records}
    )
    classified = _classify_table_records(
        table_projection.table_key,
        records,
        expected_by_key,
    )
    counts = {
        state: sum(item.state is state for item in classified)
        for state in FeishuV2PrimaryMigrationState
    }
    duplicate_keys = {
        key
        for key, items in _group_by_managed_key(classified).items()
        if len(items) > 1
    }
    recovered_expected_keys = {
        item.expected_record.managed_key
        for item in classified
        if item.expected_record is not None
    }
    missing_expected_keys = set(expected_by_key).difference(recovered_expected_keys)
    stale_count = sum(
        item.reason_code in {"stale_or_unexpected_primary_key", "stale_or_unexpected_technical_key"}
        for item in classified
    )
    blocker_codes: list[MigrationBlockerCode] = list(inspection.schema_blocker_codes)
    if duplicate_keys:
        blocker_codes.append("duplicate_managed_keys")
    if stale_count:
        blocker_codes.append("stale_managed_records")
    if missing_expected_keys:
        blocker_codes.append("missing_managed_records")
    if counts[FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING]:
        blocker_codes.append("invalid_or_conflicting_records")
    ordered_blockers = tuple(
        code
        for code in _BLOCKER_CODE_ORDER
        if code in blocker_codes
    )
    updates = tuple(
        FeishuV2PrimaryMigrationUpdate(
            table_key=table_projection.table_key,
            record_id=item.record_id,
            expected_record=item.expected_record,
            current_state=item.state,
            current_primary_value=item.primary_value,
            current_technical_key_value=item.technical_key_value,
        )
        for item in classified
        if item.state
        in {
            FeishuV2PrimaryMigrationState.LEGACY_MANAGED,
            FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING,
            FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT,
        }
        and item.expected_record is not None
    )
    return FeishuV2PrimaryMigrationTablePlan(
        table_key=table_projection.table_key,
        desired_record_count=table_projection.record_count,
        current_record_count=len(records),
        primary_text_field_count=inspection.primary_text_field_count,
        compatible_technical_key_field_count=int(inspection.compatible_technical_key_field),
        missing_technical_key_field_count=int(inspection.missing_technical_key_field),
        incompatible_technical_key_field_count=int(inspection.incompatible_technical_key_field),
        legacy_managed_count=counts[FeishuV2PrimaryMigrationState.LEGACY_MANAGED],
        technical_key_copied_title_pending_count=counts[
            FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING
        ],
        migrated_managed_count=counts[FeishuV2PrimaryMigrationState.MIGRATED_MANAGED],
        title_drift_count=counts[FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT],
        unmanaged_blank_count=counts[FeishuV2PrimaryMigrationState.UNMANAGED_BLANK],
        unmanaged_nonblank_count=counts[FeishuV2PrimaryMigrationState.UNMANAGED_NONBLANK],
        invalid_count=counts[FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING],
        conflict_count=counts[FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING],
        duplicate_managed_key_count=len(duplicate_keys),
        planned_field_create_count=int(inspection.missing_technical_key_field),
        planned_record_update_count=len(updates),
        unchanged_count=counts[FeishuV2PrimaryMigrationState.MIGRATED_MANAGED],
        blocker_codes=ordered_blockers,
        records=classified,
        planned_updates=updates,
        technical_key_field_count=inspection.technical_key_field_count,
        incompatible_existing_field_count=(
            len(inspection.business_schema_plan.missing_field_names)
            + len(inspection.business_schema_plan.incompatible_fields)
        ),
        expected_records=tuple(table_projection.records),
    )


def _group_by_managed_key(
    records: Sequence[FeishuV2PrimaryMigrationRecord],
) -> Mapping[str, tuple[FeishuV2PrimaryMigrationRecord, ...]]:
    grouped: dict[str, list[FeishuV2PrimaryMigrationRecord]] = {}
    for record in records:
        key = _record_key_for_duplicate(record)
        if key is not None:
            grouped.setdefault(key, []).append(record)
    return MappingProxyType({key: tuple(value) for key, value in grouped.items()})


def _primary_migration_record_sort_key(
    record: FeishuV2PrimaryMigrationRecord,
) -> tuple[str, str]:
    """Return the canonical execution-order key for one classified record."""

    return (
        record.expected_record.managed_key
        if record.expected_record is not None
        else "~unmanaged~",
        record.record_id,
    )


def build_feishu_v2_primary_migration_plan(
    projection: FeishuV2BusinessProjection,
    schema_inspections: Sequence[FeishuV2PhysicalTableSchemaInspection],
    existing_snapshots: Sequence[object],
) -> FeishuV2PrimaryMigrationPlan:
    """Build a deterministic pure migration plan from projection and reads."""

    validated_projection = validate_feishu_v2_business_projection(projection)
    schemas = _schema_map(schema_inspections)
    snapshots = _snapshot_map(existing_snapshots)
    projections = {table.table_key: table for table in validated_projection.tables}
    plans: list[FeishuV2PrimaryMigrationTablePlan] = []
    for table_key, _table_name in CANONICAL_BUSINESS_TABLES:
        snapshot = snapshots[table_key]
        primary_snapshot = getattr(snapshot, "primary_text_snapshot", None)
        if not isinstance(primary_snapshot, FeishuV2PrimaryTextSnapshot):
            raise FeishuManagedRecordIntegrityError(
                "primary migration snapshot primary binding is invalid"
            )
        if primary_snapshot.table_key != table_key or (
            primary_snapshot.primary_field_name != schemas[table_key].primary_field_name
        ):
            raise FeishuManagedRecordIntegrityError(
                "primary migration snapshot primary binding changed"
            )
        records = getattr(snapshot, "records", None)
        if isinstance(records, (str, bytes)) or not isinstance(records, Sequence):
            raise FeishuManagedRecordIntegrityError(
                "primary migration snapshot records are invalid"
            )
        plans.append(
            _table_plan(
                projections[table_key],
                schemas[table_key],
                tuple(records),
            )
        )
    blocker_codes: tuple[MigrationBlockerCode, ...] = tuple(
        code
        for code in _BLOCKER_CODE_ORDER
        if any(code in plan.blocker_codes for plan in plans)
    )
    return FeishuV2PrimaryMigrationPlan(
        contract_version=FEISHU_BUSINESS_CONTRACT_VERSION,
        migration_version=FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION,
        table_plans=tuple(plans),
        desired_record_count=sum(plan.desired_record_count for plan in plans),
        current_record_count=sum(plan.current_record_count for plan in plans),
        primary_text_field_count=sum(plan.primary_text_field_count for plan in plans),
        compatible_technical_key_field_count=sum(
            plan.compatible_technical_key_field_count for plan in plans
        ),
        missing_technical_key_field_count=sum(
            plan.missing_technical_key_field_count for plan in plans
        ),
        incompatible_technical_key_field_count=sum(
            plan.incompatible_technical_key_field_count for plan in plans
        ),
        legacy_managed_count=sum(plan.legacy_managed_count for plan in plans),
        technical_key_copied_title_pending_count=sum(
            plan.technical_key_copied_title_pending_count for plan in plans
        ),
        migrated_managed_count=sum(plan.migrated_managed_count for plan in plans),
        title_drift_count=sum(plan.title_drift_count for plan in plans),
        unmanaged_blank_count=sum(plan.unmanaged_blank_count for plan in plans),
        unmanaged_nonblank_count=sum(plan.unmanaged_nonblank_count for plan in plans),
        invalid_count=sum(plan.invalid_count for plan in plans),
        conflict_count=sum(plan.conflict_count for plan in plans),
        duplicate_managed_key_count=sum(
            plan.duplicate_managed_key_count for plan in plans
        ),
        planned_field_create_count=sum(
            plan.planned_field_create_count for plan in plans
        ),
        planned_record_update_count=sum(
            plan.planned_record_update_count for plan in plans
        ),
        unchanged_count=sum(plan.unchanged_count for plan in plans),
        blocked_table_count=sum(plan.blocked for plan in plans),
        blocker_codes=blocker_codes,
        safety_gate="passed" if not blocker_codes else "blocked",
    )


def _private_plan_document(
    plan: FeishuV2PrimaryMigrationPlan,
) -> dict[str, object]:
    """Build the private fingerprint input; callers publish only its digest."""

    tables: list[dict[str, object]] = []
    for table_plan in plan.table_plans:
        records = table_plan.records
        tables.append(
            {
                "table_key": table_plan.table_key,
                "counts": {
                    field_name: getattr(table_plan, field_name)
                    for field_name in _TABLE_COUNT_FIELDS
                },
                "incompatible_existing_field_count": (
                    table_plan.incompatible_existing_field_count
                ),
                "field_create_operations": [
                    {
                        "field_name": FEISHU_V2_TECHNICAL_KEY_FIELD_NAME,
                        "logical_type": "text",
                        "api_type": FEISHU_V2_TECHNICAL_KEY_API_TYPE,
                    }
                ]
                if table_plan.planned_field_create_count
                else [],
                "technical_key_field_state": (
                    "missing"
                    if table_plan.missing_technical_key_field_count
                    else (
                        "duplicate"
                        if table_plan.technical_key_field_count > 1
                        else (
                            "incompatible"
                            if table_plan.incompatible_technical_key_field_count
                            else "compatible"
                        )
                    )
                ),
                "technical_key_field_count": table_plan.technical_key_field_count,
                "records": [
                    {
                        "record_id": item.record_id,
                        "state": item.state.value,
                        "managed_key": item.managed_key,
                        "expected_record_name": (
                            item.expected_record.record_name
                            if item.expected_record is not None
                            else None
                        ),
                        "current_primary_value": item.primary_value,
                        "current_technical_key_value": item.technical_key_value,
                        "reason_code": item.reason_code,
                    }
                    for item in records
                ],
                "expected_records": [
                    {
                        "record_type": item.record_type,
                        "managed_key": item.managed_key,
                        "record_name": item.record_name,
                        "fields": dict(item.fields),
                    }
                    for item in table_plan.expected_records
                ],
                "record_actions": [
                    {
                        "record_id": action.record_id,
                        "state": action.current_state.value,
                        "managed_key": action.expected_record.managed_key,
                        "record_name": action.expected_record.record_name,
                        "field_order": [
                            "<dynamic_primary_text_field>",
                            FEISHU_V2_TECHNICAL_KEY_FIELD_NAME,
                        ],
                    }
                    for action in table_plan.planned_updates
                ],
                "blocker_codes": list(table_plan.blocker_codes),
            }
        )
    return {
        "contract_version": plan.contract_version,
        "migration_version": plan.migration_version,
        "tables": tables,
        "blocker_codes": list(plan.blocker_codes),
        "safety_gate": plan.safety_gate,
        "delete_operations": 0,
    }


def compute_feishu_v2_primary_migration_fingerprint(
    plan: FeishuV2PrimaryMigrationPlan,
) -> str:
    """Return the private, response-order-independent migration digest."""

    validate_feishu_v2_primary_migration_plan(plan)
    document = json.dumps(
        _private_plan_document(plan),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return sha256(document.encode("utf-8")).hexdigest()


def _invalid_primary_migration_plan() -> NoReturn:
    raise FeishuSourceValidationError("primary migration plan is invalid")


def _validate_expected_record_for_table(
    record: object,
    *,
    table_key: str,
) -> FeishuV2ProjectedRecord:
    if not isinstance(record, FeishuV2ProjectedRecord):
        _invalid_primary_migration_plan()
    if record.table_key != table_key:
        _invalid_primary_migration_plan()
    if not isinstance(record.record_type, (str, type(None))):
        _invalid_primary_migration_plan()
    if not isinstance(record.source_identity, tuple):
        _invalid_primary_migration_plan()
    if not isinstance(record.managed_key, str) or not is_valid_feishu_v2_managed_key(
        record.managed_key,
        expected_table_key=table_key,
    ):
        _invalid_primary_migration_plan()
    if not isinstance(record.record_name, str) or not record.record_name.strip():
        _invalid_primary_migration_plan()
    if not isinstance(record.fields, Mapping):
        _invalid_primary_migration_plan()
    return record


def _validate_primary_migration_table_plan(
    table_plan: object,
) -> FeishuV2PrimaryMigrationTablePlan:
    if not isinstance(table_plan, FeishuV2PrimaryMigrationTablePlan):
        _invalid_primary_migration_plan()
    if table_plan.table_key not in _CANONICAL_TABLE_KEY_SET:
        _invalid_primary_migration_plan()
    if not isinstance(table_plan.blocker_codes, tuple) or table_plan.blocker_codes != tuple(
        code
        for code in _BLOCKER_CODE_ORDER
        if code in table_plan.blocker_codes
    ):
        _invalid_primary_migration_plan()
    if any(
        isinstance(getattr(table_plan, field_name), bool)
        or not isinstance(getattr(table_plan, field_name), int)
        or getattr(table_plan, field_name) < 0
        for field_name in (
            *_TABLE_COUNT_FIELDS,
            "technical_key_field_count",
            "incompatible_existing_field_count",
        )
    ):
        _invalid_primary_migration_plan()
    if table_plan.primary_text_field_count != 1:
        _invalid_primary_migration_plan()
    if not isinstance(table_plan.expected_records, tuple) or not isinstance(
        table_plan.records,
        tuple,
    ) or not isinstance(table_plan.planned_updates, tuple):
        _invalid_primary_migration_plan()

    expected_by_key: dict[str, FeishuV2ProjectedRecord] = {}
    expected_names: set[str] = set()
    for expected_record in table_plan.expected_records:
        validated_expected = _validate_expected_record_for_table(
            expected_record,
            table_key=table_plan.table_key,
        )
        if validated_expected.managed_key in expected_by_key:
            _invalid_primary_migration_plan()
        if validated_expected.record_name in expected_names:
            _invalid_primary_migration_plan()
        expected_by_key[validated_expected.managed_key] = validated_expected
        expected_names.add(validated_expected.record_name)
    if table_plan.desired_record_count != len(table_plan.expected_records):
        _invalid_primary_migration_plan()
    expected_by_key_proxy = MappingProxyType(expected_by_key)

    record_by_id: dict[str, FeishuV2PrimaryMigrationRecord] = {}
    for record in table_plan.records:
        if not isinstance(record, FeishuV2PrimaryMigrationRecord):
            _invalid_primary_migration_plan()
        if record.table_key != table_plan.table_key:
            _invalid_primary_migration_plan()
        if not isinstance(record.record_id, str) or not record.record_id.strip():
            _invalid_primary_migration_plan()
        if not isinstance(record.state, FeishuV2PrimaryMigrationState):
            _invalid_primary_migration_plan()
        if any(
            value is not None and not isinstance(value, str)
            for value in (record.primary_value, record.technical_key_value)
        ):
            _invalid_primary_migration_plan()
        if record.reason_code is not None and (
            not isinstance(record.reason_code, str) or not record.reason_code.strip()
        ):
            _invalid_primary_migration_plan()
        if record.record_id in record_by_id:
            _invalid_primary_migration_plan()
        if record.expected_record is not None:
            expected_record = _validate_expected_record_for_table(
                record.expected_record,
                table_key=table_plan.table_key,
            )
            if expected_by_key.get(expected_record.managed_key) != expected_record:
                _invalid_primary_migration_plan()
        record_by_id[record.record_id] = record

    duplicate_groups = _group_by_managed_key(table_plan.records)
    duplicate_keys = {
        key for key, records in duplicate_groups.items() if len(records) > 1
    }
    for record in table_plan.records:
        try:
            derived = classify_feishu_v2_primary_record(
                table_plan.table_key,
                FeishuSyncRecord(
                    record_id=record.record_id,
                    primary_value=record.primary_value,
                    fields=MappingProxyType(
                        {
                            FEISHU_V2_TECHNICAL_KEY_FIELD_NAME: record.technical_key_value
                        }
                        if record.technical_key_value is not None
                        else {}
                    ),
                ),
                expected_by_key_proxy,
            )
        except FeishuSourceValidationError:
            raise
        except Exception:
            _invalid_primary_migration_plan()
        if (
            record.state is FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING
            and record.reason_code == "duplicate_managed_key"
        ):
            if _record_key_for_duplicate(record) not in duplicate_keys:
                _invalid_primary_migration_plan()
        elif (
            record.state is not derived.state
            or record.reason_code != derived.reason_code
        ):
            _invalid_primary_migration_plan()

    if tuple(sorted(table_plan.records, key=_primary_migration_record_sort_key)) != (
        table_plan.records
    ):
        _invalid_primary_migration_plan()

    expected_updates = tuple(
        FeishuV2PrimaryMigrationUpdate(
            table_key=table_plan.table_key,
            record_id=record.record_id,
            expected_record=record.expected_record,
            current_state=record.state,
            current_primary_value=record.primary_value,
            current_technical_key_value=record.technical_key_value,
        )
        for record in table_plan.records
        if record.state
        in {
            FeishuV2PrimaryMigrationState.LEGACY_MANAGED,
            FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING,
            FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT,
        }
        and record.expected_record is not None
    )
    for update in table_plan.planned_updates:
        if not isinstance(update, FeishuV2PrimaryMigrationUpdate):
            _invalid_primary_migration_plan()
        if update.table_key != table_plan.table_key:
            _invalid_primary_migration_plan()
        target = record_by_id.get(update.record_id)
        if target is None:
            _invalid_primary_migration_plan()
        if update.current_state not in {
            FeishuV2PrimaryMigrationState.LEGACY_MANAGED,
            FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING,
            FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT,
        }:
            _invalid_primary_migration_plan()
        expected_record = _validate_expected_record_for_table(
            update.expected_record,
            table_key=table_plan.table_key,
        )
        if expected_by_key.get(expected_record.managed_key) != expected_record:
            _invalid_primary_migration_plan()
        if (
            target.state is not update.current_state
            or target.expected_record != update.expected_record
            or target.primary_value != update.current_primary_value
            or target.technical_key_value != update.current_technical_key_value
        ):
            _invalid_primary_migration_plan()
    if table_plan.planned_updates != expected_updates:
        _invalid_primary_migration_plan()

    state_counts = {
        state: sum(record.state is state for record in table_plan.records)
        for state in FeishuV2PrimaryMigrationState
    }
    expected_keys = set(expected_by_key)
    recovered_expected_keys = {
        record.expected_record.managed_key
        for record in table_plan.records
        if record.expected_record is not None
    }
    missing_expected_keys = expected_keys.difference(recovered_expected_keys)
    stale_count = sum(
        record.reason_code
        in {"stale_or_unexpected_primary_key", "stale_or_unexpected_technical_key"}
        for record in table_plan.records
    )
    blocker_presence: Mapping[MigrationBlockerCode, bool] = {
        "incompatible_existing_fields": table_plan.incompatible_existing_field_count > 0,
        "incompatible_technical_key_field": (
            table_plan.incompatible_technical_key_field_count > 0
        ),
        "duplicate_managed_keys": bool(duplicate_keys),
        "stale_managed_records": stale_count > 0,
        "missing_managed_records": bool(missing_expected_keys),
        "invalid_or_conflicting_records": bool(
            state_counts[FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING]
        ),
    }
    expected_blockers: tuple[MigrationBlockerCode, ...] = tuple(
        code for code in _BLOCKER_CODE_ORDER if blocker_presence[code]
    )

    if table_plan.current_record_count != len(table_plan.records):
        _invalid_primary_migration_plan()
    state_count_fields = (
        ("legacy_managed_count", FeishuV2PrimaryMigrationState.LEGACY_MANAGED),
        (
            "technical_key_copied_title_pending_count",
            FeishuV2PrimaryMigrationState.TECHNICAL_KEY_COPIED_TITLE_PENDING,
        ),
        ("migrated_managed_count", FeishuV2PrimaryMigrationState.MIGRATED_MANAGED),
        ("title_drift_count", FeishuV2PrimaryMigrationState.MIGRATED_TITLE_DRIFT),
        ("unmanaged_blank_count", FeishuV2PrimaryMigrationState.UNMANAGED_BLANK),
        ("unmanaged_nonblank_count", FeishuV2PrimaryMigrationState.UNMANAGED_NONBLANK),
        (
            "invalid_count",
            FeishuV2PrimaryMigrationState.INVALID_OR_CONFLICTING,
        ),
    )
    if any(
        getattr(table_plan, field_name) != state_counts[state]
        for field_name, state in state_count_fields
    ):
        _invalid_primary_migration_plan()
    if table_plan.conflict_count != table_plan.invalid_count:
        _invalid_primary_migration_plan()
    if table_plan.duplicate_managed_key_count != len(duplicate_keys):
        _invalid_primary_migration_plan()
    if table_plan.planned_field_create_count != table_plan.missing_technical_key_field_count:
        _invalid_primary_migration_plan()
    if table_plan.planned_record_update_count != len(expected_updates):
        _invalid_primary_migration_plan()
    if table_plan.unchanged_count != table_plan.migrated_managed_count:
        _invalid_primary_migration_plan()
    if table_plan.blocker_codes != expected_blockers:
        _invalid_primary_migration_plan()

    technical_counts = (
        table_plan.compatible_technical_key_field_count,
        table_plan.missing_technical_key_field_count,
        table_plan.incompatible_technical_key_field_count,
    )
    if table_plan.technical_key_field_count == 0:
        expected_technical_counts = (0, 1, 0)
    elif table_plan.technical_key_field_count == 1:
        expected_technical_counts = (
            (1, 0, 0)
            if table_plan.compatible_technical_key_field_count
            else (0, 0, 1)
        )
    else:
        expected_technical_counts = (0, 0, 1)
    if technical_counts != expected_technical_counts:
        _invalid_primary_migration_plan()

    return table_plan


def validate_feishu_v2_primary_migration_plan(
    plan: object,
) -> FeishuV2PrimaryMigrationPlan:
    """Validate a complete pure D4C1 plan at a public boundary."""

    try:
        if not isinstance(plan, FeishuV2PrimaryMigrationPlan):
            _invalid_primary_migration_plan()
        if plan.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
            _invalid_primary_migration_plan()
        if plan.migration_version != FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION:
            _invalid_primary_migration_plan()
        if not isinstance(plan.table_plans, tuple) or tuple(
            table_plan.table_key
            for table_plan in plan.table_plans
            if isinstance(table_plan, FeishuV2PrimaryMigrationTablePlan)
        ) != _CANONICAL_TABLE_KEYS:
            _invalid_primary_migration_plan()
        if len(plan.table_plans) != len(_CANONICAL_TABLE_KEYS):
            _invalid_primary_migration_plan()
        validated_tables = tuple(
            _validate_primary_migration_table_plan(table_plan)
            for table_plan in plan.table_plans
        )
        aggregate_fields = (*_TABLE_COUNT_FIELDS, "blocked_table_count")
        if any(
            isinstance(getattr(plan, field_name), bool)
            or not isinstance(getattr(plan, field_name), int)
            or getattr(plan, field_name) < 0
            for field_name in aggregate_fields
        ):
            _invalid_primary_migration_plan()
        if plan.primary_text_field_count != len(_CANONICAL_TABLE_KEYS):
            _invalid_primary_migration_plan()
        for field_name in _TABLE_COUNT_FIELDS:
            if getattr(plan, field_name) != sum(
                getattr(table_plan, field_name) for table_plan in validated_tables
            ):
                _invalid_primary_migration_plan()
        expected_blocked_table_count = sum(table_plan.blocked for table_plan in validated_tables)
        if plan.blocked_table_count != expected_blocked_table_count:
            _invalid_primary_migration_plan()
        expected_blockers = tuple(
            code
            for code in _BLOCKER_CODE_ORDER
            if any(code in table_plan.blocker_codes for table_plan in validated_tables)
        )
        if plan.blocker_codes != expected_blockers:
            _invalid_primary_migration_plan()
        if plan.safety_gate not in {"passed", "blocked"}:
            _invalid_primary_migration_plan()
        if plan.safety_gate != ("passed" if not expected_blockers else "blocked"):
            _invalid_primary_migration_plan()
    except FeishuSourceValidationError:
        raise
    except Exception:
        raise FeishuSourceValidationError("primary migration plan is invalid") from None
    return plan


__all__ = [
    "FEISHU_PRIMARY_DISPLAY_MIGRATION_VERSION",
    "FEISHU_V2_TECHNICAL_KEY_FIELD_NAME",
    "FEISHU_V2_TECHNICAL_KEY_API_TYPE",
    "FeishuV2PhysicalTableSchemaInspection",
    "FeishuV2PrimaryMigrationPlan",
    "FeishuV2PrimaryMigrationRecord",
    "FeishuV2PrimaryMigrationState",
    "FeishuV2PrimaryMigrationTablePlan",
    "FeishuV2PrimaryMigrationUpdate",
    "FeishuV2TechnicalKeyFieldState",
    "build_feishu_v2_primary_migration_plan",
    "build_feishu_v2_technical_key_field",
    "classify_feishu_v2_primary_record",
    "compute_feishu_v2_primary_migration_fingerprint",
    "inspect_feishu_v2_physical_table_schema",
    "validate_feishu_v2_primary_migration_plan",
]

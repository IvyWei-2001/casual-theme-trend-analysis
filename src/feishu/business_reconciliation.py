"""Pure FEISHU-004 Phase C2 existing-record reconciliation planning.

This module accepts already-supplied typed record models.  It reads no
configuration, storage, network, or Feishu client state and never creates an
HTTP payload or applies a reconciliation plan.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from types import MappingProxyType
from typing import Any, Final, Literal

from .business_contract import (
    CANONICAL_BUSINESS_TABLES,
    FEISHU_BUSINESS_CONTRACT_VERSION,
    FeishuBusinessDeliveryContract,
    FeishuBusinessTableSpec,
    build_feishu_business_delivery_contract,
    validate_feishu_business_delivery_contract,
)
from .business_projection import (
    FEISHU_V2_MANAGED_KEY_VERSION,
    FeishuV2BusinessProjection,
    FeishuV2ProjectedRecord,
    FeishuV2TableProjection,
    canonical_feishu_v2_identity_document,
    is_valid_feishu_v2_managed_key,
    validate_feishu_v2_business_projection,
    validate_feishu_v2_table_projection,
)
from .business_schema import (
    FeishuV2SchemaPlan,
    FeishuV2TableSchemaPlan,
    build_feishu_v2_schema_plan,
    validate_feishu_v2_schema_plan,
)
from .errors import (
    FeishuManagedRecordIntegrityError,
    FeishuSourceValidationError,
    FeishuSyncIntegrityError,
)
from .models import FeishuSyncRecord
from .synchronization import (
    _canonical_values_equal,
    normalize_managed_field_value,
    normalize_primary_field_value,
)

_CANONICAL_TABLE_KEYS: Final[frozenset[str]] = frozenset(
    table_key for table_key, _table_name in CANONICAL_BUSINESS_TABLES
)
_V2_NAMESPACE_PREFIX: Final[str] = f"{FEISHU_V2_MANAGED_KEY_VERSION}:"

FeishuV2ReconciliationBlockerCode = Literal[
    "duplicate_managed_keys",
    "stale_managed_records",
]


class _FrozenTextList(list[object]):
    """List-compatible immutable copy for Feishu Text response values."""

    __slots__ = ()

    def __init__(self, values: Iterable[object]) -> None:
        list.__init__(self, tuple(values))

    @staticmethod
    def _reject(*_args: Any, **_kwargs: Any) -> None:
        raise TypeError("snapshot value is immutable")

    __setitem__ = _reject
    __delitem__ = _reject
    append = _reject
    extend = _reject
    insert = _reject
    pop = _reject
    clear = _reject
    remove = _reject
    reverse = _reject
    sort = _reject

    def __iadd__(self, _values: Any) -> _FrozenTextList:  # type: ignore[misc]
        raise TypeError("snapshot value is immutable")

    def __imul__(self, _value: Any) -> _FrozenTextList:  # type: ignore[misc]
        raise TypeError("snapshot value is immutable")


def _freeze_snapshot_value(value: object) -> object:
    """Copy and recursively freeze supported nested snapshot containers."""

    if isinstance(value, Mapping):
        return MappingProxyType(
            {
                key: _freeze_snapshot_value(item)
                for key, item in value.items()
            }
        )
    if isinstance(value, list):
        return _FrozenTextList(_freeze_snapshot_value(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_freeze_snapshot_value(item) for item in value)
    return value


def _freeze_sync_record(record: FeishuSyncRecord) -> FeishuSyncRecord:
    """Make a defensive immutable copy of one supplied typed record."""

    if not isinstance(record.fields, Mapping):
        raise FeishuManagedRecordIntegrityError(
            "existing table snapshot record fields are malformed"
        )
    try:
        fields = MappingProxyType(
            {
                key: _freeze_snapshot_value(value)
                for key, value in record.fields.items()
            }
        )
        primary_value = _freeze_snapshot_value(record.primary_value)
    except Exception:
        raise FeishuManagedRecordIntegrityError(
            "existing table snapshot record values are malformed"
        ) from None
    return FeishuSyncRecord(
        record_id=record.record_id,
        primary_value=primary_value,  # type: ignore[arg-type]
        fields=fields,
    )


class FeishuV2ExistingRecordClassification(StrEnum):
    """Sanitized classification of one supplied existing record."""

    MANAGED_CURRENT_TABLE = "managed_current_table"
    UNMANAGED_BLANK = "unmanaged_blank"
    UNMANAGED_NONBLANK = "unmanaged_nonblank"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PrimaryTextSnapshot:
    """The accepted primary Text binding observed for one table."""

    table_key: str
    primary_field_name: str
    logical_type: Literal["text"] = "text"

    def __post_init__(self) -> None:
        if not isinstance(self.table_key, str) or self.table_key not in _CANONICAL_TABLE_KEYS:
            raise FeishuManagedRecordIntegrityError(
                "existing table primary snapshot has a noncanonical table key"
            )
        if not isinstance(self.primary_field_name, str) or not self.primary_field_name.strip():
            raise FeishuManagedRecordIntegrityError(
                "existing table primary snapshot has an invalid field name"
            )
        if self.logical_type != "text":
            raise FeishuManagedRecordIntegrityError(
                "existing table primary snapshot must use Text"
            )

    def __repr__(self) -> str:
        return (
            "FeishuV2PrimaryTextSnapshot("
            f"table_key={self.table_key!r}, logical_type='text')"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2ExistingTableSnapshot:
    """Immutable supplied existing-record snapshot for one canonical table."""

    table_key: str
    primary_text_snapshot: FeishuV2PrimaryTextSnapshot
    records: tuple[FeishuSyncRecord, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.table_key, str) or self.table_key not in _CANONICAL_TABLE_KEYS:
            raise FeishuManagedRecordIntegrityError(
                "existing table snapshot has a noncanonical table key"
            )
        if not isinstance(self.primary_text_snapshot, FeishuV2PrimaryTextSnapshot):
            raise FeishuManagedRecordIntegrityError(
                "existing table snapshot has an unsupported primary snapshot"
            )
        if self.primary_text_snapshot.table_key != self.table_key:
            raise FeishuManagedRecordIntegrityError(
                "existing table snapshot primary binding does not match its table"
            )
        if isinstance(self.records, (str, bytes)) or not isinstance(self.records, Sequence):
            raise FeishuManagedRecordIntegrityError(
                "existing table snapshot records must be a typed sequence"
            )
        normalized_records = tuple(self.records)
        if any(not isinstance(record, FeishuSyncRecord) for record in normalized_records):
            raise FeishuManagedRecordIntegrityError(
                "existing table snapshot contains an unsupported record model"
            )
        normalized_records = tuple(_freeze_sync_record(record) for record in normalized_records)
        object.__setattr__(self, "records", normalized_records)

    @property
    def primary_text(self) -> FeishuV2PrimaryTextSnapshot:
        """Compatibility alias for the primary Text snapshot."""

        return self.primary_text_snapshot

    def __repr__(self) -> str:
        return (
            "FeishuV2ExistingTableSnapshot("
            f"table_key={self.table_key!r}, record_count={len(self.records)!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2NormalizedExistingRecord:
    """Reconciliation-private normalized state with sanitized representation."""

    record_id: str = field(repr=False)
    normalized_primary_value: str | None = field(repr=False)
    classification: FeishuV2ExistingRecordClassification
    normalized_managed_fields: Mapping[str, object] = field(repr=False)
    normalized_record_name: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.record_id, str) or not self.record_id.strip():
            raise FeishuManagedRecordIntegrityError(
                "normalized existing record identifier is invalid"
            )
        if self.normalized_primary_value is not None and not isinstance(
            self.normalized_primary_value,
            str,
        ):
            raise FeishuManagedRecordIntegrityError(
                "normalized existing primary value is invalid"
            )
        if self.normalized_record_name is not None and not isinstance(
            self.normalized_record_name,
            str,
        ):
            raise FeishuManagedRecordIntegrityError(
                "normalized existing record name is invalid"
            )
        if not isinstance(self.classification, FeishuV2ExistingRecordClassification):
            raise FeishuManagedRecordIntegrityError(
                "normalized existing record classification is invalid"
            )
        if not isinstance(self.normalized_managed_fields, Mapping):
            raise FeishuManagedRecordIntegrityError(
                "normalized existing managed fields are invalid"
            )
        if self.classification is FeishuV2ExistingRecordClassification.MANAGED_CURRENT_TABLE:
            if (
                self.normalized_primary_value is None
                or not is_valid_feishu_v2_managed_key(self.normalized_primary_value)
                or not self.normalized_managed_fields
            ):
                raise FeishuManagedRecordIntegrityError(
                    "managed existing record classification is inconsistent"
                )
        elif self.classification is FeishuV2ExistingRecordClassification.UNMANAGED_BLANK:
            if self.normalized_primary_value is not None or self.normalized_managed_fields:
                raise FeishuManagedRecordIntegrityError(
                    "blank existing record classification is inconsistent"
                )
        elif self.classification is FeishuV2ExistingRecordClassification.UNMANAGED_NONBLANK:
            if (
                self.normalized_primary_value is None
                or not self.normalized_primary_value.strip()
                or self.normalized_primary_value.startswith(_V2_NAMESPACE_PREFIX)
                or self.normalized_managed_fields
            ):
                raise FeishuManagedRecordIntegrityError(
                    "nonblank existing record classification is inconsistent"
                )
        object.__setattr__(
            self,
            "record_id",
            self.record_id.strip(),
        )
        object.__setattr__(
            self,
            "normalized_managed_fields",
            MappingProxyType(
                {
                    key: _freeze_snapshot_value(value)
                    for key, value in self.normalized_managed_fields.items()
                }
            ),
        )
        if self.normalized_record_name is not None:
            object.__setattr__(
                self,
                "normalized_record_name",
                self.normalized_record_name.strip() or None,
            )

    @property
    def managed_current_table(self) -> bool:
        return self.classification is FeishuV2ExistingRecordClassification.MANAGED_CURRENT_TABLE

    @property
    def unmanaged_blank(self) -> bool:
        return self.classification is FeishuV2ExistingRecordClassification.UNMANAGED_BLANK

    @property
    def unmanaged_nonblank(self) -> bool:
        return self.classification is FeishuV2ExistingRecordClassification.UNMANAGED_NONBLANK

    @property
    def managed_field_count(self) -> int:
        return len(self.normalized_managed_fields)

    def __repr__(self) -> str:
        return (
            "FeishuV2NormalizedExistingRecord("
            f"classification={self.classification.value!r}, "
            f"managed_field_count={self.managed_field_count!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PlannedCreate:
    """One desired record absent from the supplied current table."""

    desired_record: FeishuV2ProjectedRecord

    def __post_init__(self) -> None:
        validate_feishu_v2_planned_create(self)

    def __repr__(self) -> str:
        return (
            "FeishuV2PlannedCreate("
            f"desired_field_count={len(self.desired_record.fields)!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2PlannedUpdate:
    """One private existing-record update without an HTTP payload."""

    record_id: str = field(repr=False)
    desired_record: FeishuV2ProjectedRecord = field(repr=False)
    changed_fields: Mapping[str, object] = field(repr=False)
    record_name_value: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.record_id, str) or not self.record_id.strip():
            raise FeishuManagedRecordIntegrityError("planned update identifier is invalid")
        object.__setattr__(self, "record_id", self.record_id.strip())
        validate_feishu_v2_planned_update(self)
        object.__setattr__(
            self,
            "changed_fields",
            MappingProxyType(
                {
                    field_name: _freeze_snapshot_value(value)
                    for field_name, value in self.changed_fields.items()
                }
            ),
        )
        if self.record_name_value is not None:
            if not isinstance(self.record_name_value, str) or not self.record_name_value.strip():
                raise FeishuSourceValidationError("planned record name is invalid")
            object.__setattr__(self, "record_name_value", self.record_name_value.strip())

    @property
    def existing_record_id(self) -> str:
        """Return the private target identifier for internal application code."""

        return self.record_id

    @property
    def fields(self) -> Mapping[str, object]:
        """Return the immutable desired values for changed canonical fields."""

        return self.changed_fields

    @property
    def updates_record_name(self) -> bool:
        """Return whether the dynamic Primary Text title is part of the update."""

        return self.record_name_value is not None

    def __repr__(self) -> str:
        return f"FeishuV2PlannedUpdate(changed_field_count={len(self.changed_fields)!r})"


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2TableReconciliationPlan:
    """Deterministic sanitized reconciliation result for one table."""

    table_key: str
    desired_record_count: int
    current_record_count: int
    managed_record_count: int
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    duplicate_managed_key_group_count: int
    stale_managed_record_count: int
    create_count: int
    update_count: int
    unchanged_count: int
    changed_field_count: int
    planned_creates: tuple[FeishuV2PlannedCreate, ...]
    planned_updates: tuple[FeishuV2PlannedUpdate, ...]
    blocker_codes: tuple[FeishuV2ReconciliationBlockerCode, ...]
    stale_record_policy: str
    is_safe_to_apply: bool

    def __post_init__(self) -> None:
        if not isinstance(self.table_key, str) or self.table_key not in _CANONICAL_TABLE_KEYS:
            raise FeishuSourceValidationError(
                "table reconciliation plan has a noncanonical table key"
            )
        counts = (
            self.desired_record_count,
            self.current_record_count,
            self.managed_record_count,
            self.unmanaged_blank_count,
            self.unmanaged_nonblank_count,
            self.duplicate_managed_key_group_count,
            self.stale_managed_record_count,
            self.create_count,
            self.update_count,
            self.unchanged_count,
            self.changed_field_count,
        )
        if any(
            isinstance(count, bool) or not isinstance(count, int) or count < 0
            for count in counts
        ):
            raise FeishuSourceValidationError("table reconciliation plan has invalid counts")
        if not isinstance(self.planned_creates, tuple) or not isinstance(
            self.planned_updates,
            tuple,
        ):
            raise FeishuSourceValidationError("table reconciliation actions must be immutable")
        if not isinstance(self.blocker_codes, tuple) or any(
            not isinstance(code, str)
            or code not in {"duplicate_managed_keys", "stale_managed_records"}
            for code in self.blocker_codes
        ):
            raise FeishuSourceValidationError("table reconciliation blocker codes are invalid")
        if (
            not isinstance(self.stale_record_policy, str)
            or not self.stale_record_policy
        ):
            raise FeishuSourceValidationError("table reconciliation stale policy is invalid")
        if not isinstance(self.is_safe_to_apply, bool):
            raise FeishuSourceValidationError("table reconciliation safety state is invalid")
        validate_feishu_v2_table_reconciliation_plan(self)

    @property
    def duplicate_managed_key_count(self) -> int:
        return self.duplicate_managed_key_group_count

    @property
    def stale_count(self) -> int:
        return self.stale_managed_record_count

    @property
    def safe_to_apply(self) -> bool:
        return self.is_safe_to_apply

    def __repr__(self) -> str:
        return (
            "FeishuV2TableReconciliationPlan("
            f"table_key={self.table_key!r}, "
            f"desired_record_count={self.desired_record_count!r}, "
            f"current_record_count={self.current_record_count!r}, "
            f"managed_record_count={self.managed_record_count!r}, "
            f"unmanaged_blank_count={self.unmanaged_blank_count!r}, "
            f"unmanaged_nonblank_count={self.unmanaged_nonblank_count!r}, "
            f"duplicate_managed_key_group_count={self.duplicate_managed_key_group_count!r}, "
            f"stale_managed_record_count={self.stale_managed_record_count!r}, "
            f"create_count={self.create_count!r}, update_count={self.update_count!r}, "
            f"unchanged_count={self.unchanged_count!r}, "
            f"changed_field_count={self.changed_field_count!r}, "
            f"blocker_codes={self.blocker_codes!r}, "
            f"is_safe_to_apply={self.is_safe_to_apply!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class FeishuV2BusinessReconciliationPlan:
    """Complete canonical five-table reconciliation plan."""

    contract_version: str
    managed_key_version: str
    table_plans: tuple[FeishuV2TableReconciliationPlan, ...]
    desired_record_count: int
    current_record_count: int
    managed_record_count: int
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    duplicate_managed_key_group_count: int
    stale_managed_record_count: int
    create_count: int
    update_count: int
    unchanged_count: int
    changed_field_count: int
    blocked_table_count: int
    blocker_codes: tuple[FeishuV2ReconciliationBlockerCode, ...]
    is_safe_to_apply: bool
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key"

    def __post_init__(self) -> None:
        if self.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
            raise FeishuSourceValidationError("business reconciliation contract version is invalid")
        if self.managed_key_version != FEISHU_V2_MANAGED_KEY_VERSION:
            raise FeishuSourceValidationError(
                "business reconciliation managed-key version is invalid"
            )
        if not isinstance(self.table_plans, tuple) or any(
            not isinstance(plan, FeishuV2TableReconciliationPlan)
            for plan in self.table_plans
        ) or tuple(plan.table_key for plan in self.table_plans) != tuple(
            key for key, _name in CANONICAL_BUSINESS_TABLES
        ):
            raise FeishuSourceValidationError("business reconciliation table order is invalid")
        counts = (
            self.desired_record_count,
            self.current_record_count,
            self.managed_record_count,
            self.unmanaged_blank_count,
            self.unmanaged_nonblank_count,
            self.duplicate_managed_key_group_count,
            self.stale_managed_record_count,
            self.create_count,
            self.update_count,
            self.unchanged_count,
            self.changed_field_count,
            self.blocked_table_count,
        )
        if any(
            isinstance(count, bool) or not isinstance(count, int) or count < 0
            for count in counts
        ):
            raise FeishuSourceValidationError("business reconciliation plan has invalid counts")
        if not isinstance(self.blocker_codes, tuple) or any(
            not isinstance(code, str)
            or code not in {"duplicate_managed_keys", "stale_managed_records"}
            for code in self.blocker_codes
        ):
            raise FeishuSourceValidationError("business reconciliation blocker codes are invalid")
        if not isinstance(self.is_safe_to_apply, bool):
            raise FeishuSourceValidationError("business reconciliation safety state is invalid")
        if self.storage_layout not in {"legacy_primary_key", "primary_display"}:
            raise FeishuSourceValidationError("business reconciliation storage layout is invalid")
        validate_feishu_v2_business_reconciliation_plan(self)

    @property
    def tables(self) -> tuple[FeishuV2TableReconciliationPlan, ...]:
        return self.table_plans

    @property
    def table_count(self) -> int:
        return len(self.table_plans)

    @property
    def duplicate_managed_key_count(self) -> int:
        return self.duplicate_managed_key_group_count

    @property
    def stale_count(self) -> int:
        return self.stale_managed_record_count

    @property
    def safe_to_apply(self) -> bool:
        return self.is_safe_to_apply

    def __repr__(self) -> str:
        return (
            "FeishuV2BusinessReconciliationPlan("
            f"table_count={self.table_count!r}, "
            f"desired_record_count={self.desired_record_count!r}, "
            f"current_record_count={self.current_record_count!r}, "
            f"managed_record_count={self.managed_record_count!r}, "
            f"unmanaged_blank_count={self.unmanaged_blank_count!r}, "
            f"unmanaged_nonblank_count={self.unmanaged_nonblank_count!r}, "
            f"duplicate_managed_key_group_count={self.duplicate_managed_key_group_count!r}, "
            f"stale_managed_record_count={self.stale_managed_record_count!r}, "
            f"create_count={self.create_count!r}, update_count={self.update_count!r}, "
            f"unchanged_count={self.unchanged_count!r}, "
            f"changed_field_count={self.changed_field_count!r}, "
            f"blocked_table_count={self.blocked_table_count!r}, "
            f"blocker_codes={self.blocker_codes!r}, "
            f"is_safe_to_apply={self.is_safe_to_apply!r})"
        )


class FeishuV2ReconciliationSafetyError(FeishuSyncIntegrityError):
    """Raised when a reconciliation plan is not safe for a future apply."""

    def __init__(
        self,
        blocker_codes: tuple[FeishuV2ReconciliationBlockerCode, ...],
        duplicate_managed_key_group_count: int,
        stale_managed_record_count: int,
        blocked_table_count: int,
    ) -> None:
        self.blocker_codes = blocker_codes
        self.duplicate_managed_key_group_count = duplicate_managed_key_group_count
        self.stale_managed_record_count = stale_managed_record_count
        self.blocked_table_count = blocked_table_count
        super().__init__(
            "FEISHU-004 reconciliation is blocked; "
            f"blocker_codes={blocker_codes!r}; "
            "duplicate_managed_key_group_count="
            f"{duplicate_managed_key_group_count!r}; "
            "stale_managed_record_count="
            f"{stale_managed_record_count!r}; "
            f"blocked_table_count={blocked_table_count!r}"
        )

    def __repr__(self) -> str:
        return (
            "FeishuV2ReconciliationSafetyError("
            f"blocker_codes={self.blocker_codes!r}, "
            "duplicate_managed_key_group_count="
            f"{self.duplicate_managed_key_group_count!r}, "
            "stale_managed_record_count="
            f"{self.stale_managed_record_count!r}, "
            f"blocked_table_count={self.blocked_table_count!r})"
        )


@dataclass(frozen=True, slots=True)
class _FeishuV2ReconciliationMetadata:
    contract: FeishuBusinessDeliveryContract
    schema_plan: FeishuV2SchemaPlan
    table_specs: Mapping[str, FeishuBusinessTableSpec]
    schema_tables: Mapping[str, FeishuV2TableSchemaPlan]


@dataclass(frozen=True, slots=True)
class _FeishuV2ExistingTableAnalysis:
    normalized_records: tuple[FeishuV2NormalizedExistingRecord, ...]
    managed_by_key: Mapping[str, tuple[FeishuV2NormalizedExistingRecord, ...]]
    unmanaged_blank_count: int
    unmanaged_nonblank_count: int
    duplicate_managed_key_group_count: int


def _build_reconciliation_metadata() -> _FeishuV2ReconciliationMetadata:
    contract = build_feishu_business_delivery_contract()
    validate_feishu_business_delivery_contract(contract)
    schema_plan = build_feishu_v2_schema_plan(contract=contract)
    validate_feishu_v2_schema_plan(schema_plan, contract=contract)
    if (
        contract.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION
        or schema_plan.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION
    ):
        raise FeishuSourceValidationError("reconciliation contract versions do not reconcile")
    return _FeishuV2ReconciliationMetadata(
        contract=contract,
        schema_plan=schema_plan,
        table_specs=MappingProxyType({table.key: table for table in contract.tables}),
        schema_tables=MappingProxyType({table.key: table for table in schema_plan.tables}),
    )


@lru_cache(maxsize=1)
def _cached_reconciliation_metadata() -> _FeishuV2ReconciliationMetadata:
    """Reuse one validated immutable metadata context for action checks."""

    return _build_reconciliation_metadata()


def _metadata_table(
    metadata: _FeishuV2ReconciliationMetadata,
    table_key: str,
) -> tuple[FeishuBusinessTableSpec, FeishuV2TableSchemaPlan]:
    table = metadata.table_specs.get(table_key)
    schema_table = metadata.schema_tables.get(table_key)
    if table is None or schema_table is None:
        raise FeishuSourceValidationError("reconciliation table is not canonical")
    return table, schema_table


def _canonical_field_specs(
    table: FeishuBusinessTableSpec,
    schema_table: FeishuV2TableSchemaPlan,
) -> tuple[tuple[str, str], ...]:
    field_types = {
        field.name: field.logical_type
        for field in table.fields
        if not field.is_primary_technical_key
    }
    expected_names = tuple(field.name for field in schema_table.non_primary_fields)
    if tuple(field_types) != expected_names:
        raise FeishuSourceValidationError("reconciliation field order is not canonical")
    return tuple((name, field_types[name]) for name in expected_names)


def _validate_projected_record_for_action(
    record: FeishuV2ProjectedRecord,
) -> tuple[tuple[str, ...], str]:
    """Apply the exact shared Phase C1 table validator to one action record."""

    if not isinstance(record, FeishuV2ProjectedRecord):
        raise FeishuSourceValidationError("reconciliation action has an unsupported record")
    metadata = _cached_reconciliation_metadata()
    table, schema_table = _metadata_table(metadata, record.table_key)
    candidate = FeishuV2TableProjection(
        table_key=table.key,
        table_name=table.name,
        records=(record,),
        logical_field_count=len(table.fields),
        non_primary_field_count=schema_table.non_primary_field_count,
    )
    validate_feishu_v2_table_projection(
        candidate,
        contract=metadata.contract,
        schema_plan=metadata.schema_plan,
    )
    return (
        tuple(field.name for field in schema_table.non_primary_fields),
        _projected_record_order_document(record, metadata),
    )


def _projected_record_order_document(
    record: FeishuV2ProjectedRecord,
    metadata: _FeishuV2ReconciliationMetadata | None = None,
) -> str:
    """Return the existing C1 canonical identity document for one record."""

    resolved_metadata = (
        _cached_reconciliation_metadata() if metadata is None else metadata
    )
    table, _schema_table = _metadata_table(resolved_metadata, record.table_key)
    identity_specs = tuple(
        identity
        for identity in table.identity_specs
        if identity.record_type == record.record_type
    )
    if len(identity_specs) != 1:
        raise FeishuSourceValidationError(
            "reconciliation action has no unique identity specification"
        )
    return canonical_feishu_v2_identity_document(
        record.table_key,
        record.record_type,
        identity_specs[0].identity_fields,
        record.source_identity,
    )


def _exact_immutable_values_equal(left: object, right: object) -> bool:
    """Compare planned values without numeric tolerance or representation coercion."""

    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, list) or isinstance(right, list):
        if not isinstance(left, list) or not isinstance(right, list):
            return False
        return len(left) == len(right) and all(
            _exact_immutable_values_equal(left_item, right_item)
            for left_item, right_item in zip(left, right, strict=True)
        )
    if isinstance(left, tuple) or isinstance(right, tuple):
        if not isinstance(left, tuple) or not isinstance(right, tuple):
            return False
        return len(left) == len(right) and all(
            _exact_immutable_values_equal(left_item, right_item)
            for left_item, right_item in zip(left, right, strict=True)
        )
    if isinstance(left, Mapping) or isinstance(right, Mapping):
        if not isinstance(left, Mapping) or not isinstance(right, Mapping):
            return False
        left_keys = tuple(left)
        right_keys = tuple(right)
        return left_keys == right_keys and all(
            _exact_immutable_values_equal(left[key], right[key])
            for key in left_keys
        )
    return type(left) is type(right) and left == right


def validate_feishu_v2_planned_create(
    action: FeishuV2PlannedCreate,
) -> FeishuV2PlannedCreate:
    """Revalidate one planned create at the public action boundary."""

    if not isinstance(action, FeishuV2PlannedCreate):
        raise FeishuSourceValidationError(
            "planned create has an unsupported model"
        )
    if not isinstance(action.desired_record, FeishuV2ProjectedRecord):
        raise FeishuSourceValidationError(
            "planned create has an unsupported desired record"
        )
    _validate_projected_record_for_action(action.desired_record)
    return action


def validate_feishu_v2_planned_update(
    action: FeishuV2PlannedUpdate,
) -> FeishuV2PlannedUpdate:
    """Revalidate one planned update at the public action boundary."""

    if not isinstance(action, FeishuV2PlannedUpdate):
        raise FeishuSourceValidationError(
            "planned update has an unsupported model"
        )
    if not isinstance(action.record_id, str) or not action.record_id.strip():
        raise FeishuManagedRecordIntegrityError("planned update identifier is invalid")
    if not isinstance(action.desired_record, FeishuV2ProjectedRecord):
        raise FeishuSourceValidationError(
            "planned update has an unsupported desired record"
        )
    desired_field_names, _order_document = _validate_projected_record_for_action(
        action.desired_record
    )
    if not isinstance(action.changed_fields, Mapping) or (
        not action.changed_fields and action.record_name_value is None
    ):
        raise FeishuSourceValidationError("planned update has no changed fields")
    if "technical_key" in action.changed_fields:
        raise FeishuSourceValidationError("planned update cannot change the technical key")
    changed_field_names = tuple(action.changed_fields)
    if any(field_name not in desired_field_names for field_name in changed_field_names):
        raise FeishuSourceValidationError("planned update contains an unknown field")
    expected_changed_order = tuple(
        field_name
        for field_name in desired_field_names
        if field_name in action.changed_fields
    )
    if changed_field_names != expected_changed_order:
        raise FeishuSourceValidationError("planned update field order is not canonical")
    if any(
        not _exact_immutable_values_equal(
            action.changed_fields[field_name],
            action.desired_record.fields[field_name],
        )
        for field_name in changed_field_names
    ):
        raise FeishuSourceValidationError(
            "planned update value differs from its desired record"
        )
    if (
        action.record_name_value is not None
        and action.record_name_value != action.desired_record.record_name
    ):
        raise FeishuSourceValidationError(
            "planned update record name differs from its desired record"
        )
    return action


def validate_feishu_v2_table_reconciliation_plan(
    plan: FeishuV2TableReconciliationPlan,
) -> FeishuV2TableReconciliationPlan:
    """Validate all counts, actions, blockers, and invariants for one table."""

    if not isinstance(plan, FeishuV2TableReconciliationPlan):
        raise FeishuSourceValidationError(
            "table reconciliation plan has an unsupported model"
        )
    if plan.table_key not in _CANONICAL_TABLE_KEYS:
        raise FeishuSourceValidationError(
            "table reconciliation plan has a noncanonical table key"
        )
    counts = (
        plan.desired_record_count,
        plan.current_record_count,
        plan.managed_record_count,
        plan.unmanaged_blank_count,
        plan.unmanaged_nonblank_count,
        plan.duplicate_managed_key_group_count,
        plan.stale_managed_record_count,
        plan.create_count,
        plan.update_count,
        plan.unchanged_count,
        plan.changed_field_count,
    )
    if any(
        isinstance(count, bool) or not isinstance(count, int) or count < 0
        for count in counts
    ):
        raise FeishuSourceValidationError("table reconciliation plan has invalid counts")
    if not isinstance(plan.blocker_codes, tuple) or any(
        not isinstance(code, str)
        or code not in {"duplicate_managed_keys", "stale_managed_records"}
        for code in plan.blocker_codes
    ):
        raise FeishuSourceValidationError("table reconciliation blocker codes are invalid")
    if not isinstance(plan.is_safe_to_apply, bool):
        raise FeishuSourceValidationError("table reconciliation safety state is invalid")
    if plan.stale_record_policy != "fail_before_write":
        raise FeishuSourceValidationError(
            "table reconciliation stale policy is not canonical"
        )
    if not isinstance(plan.planned_creates, tuple) or not isinstance(
        plan.planned_updates,
        tuple,
    ):
        raise FeishuSourceValidationError("table reconciliation actions must be immutable")
    if any(not isinstance(action, FeishuV2PlannedCreate) for action in plan.planned_creates):
        raise FeishuSourceValidationError("table reconciliation creates are invalid")
    if any(not isinstance(action, FeishuV2PlannedUpdate) for action in plan.planned_updates):
        raise FeishuSourceValidationError("table reconciliation updates are invalid")
    expected_blockers = tuple(
        code
        for code in ("duplicate_managed_keys", "stale_managed_records")
        if code in plan.blocker_codes
    )
    if plan.blocker_codes != expected_blockers:
        raise FeishuSourceValidationError(
            "table reconciliation blocker codes are not canonical"
        )

    action_managed_keys: set[str] = set()
    update_record_ids: set[str] = set()
    create_order_documents: list[str] = []
    update_order_documents: list[str] = []
    for create_action in plan.planned_creates:
        validate_feishu_v2_planned_create(create_action)
        if create_action.desired_record.table_key != plan.table_key:
            raise FeishuSourceValidationError(
                "table reconciliation create belongs to another table"
            )
        create_order_documents.append(
            _projected_record_order_document(create_action.desired_record)
        )
        managed_key = create_action.desired_record.managed_key
        if managed_key in action_managed_keys:
            raise FeishuSourceValidationError(
                "table reconciliation actions contain a duplicate desired record"
            )
        action_managed_keys.add(managed_key)
    for update_action in plan.planned_updates:
        validate_feishu_v2_planned_update(update_action)
        if update_action.desired_record.table_key != plan.table_key:
            raise FeishuSourceValidationError(
                "table reconciliation update belongs to another table"
            )
        update_order_documents.append(
            _projected_record_order_document(update_action.desired_record)
        )
        managed_key = update_action.desired_record.managed_key
        if managed_key in action_managed_keys:
            raise FeishuSourceValidationError(
                "table reconciliation actions contain a duplicate desired record"
            )
        action_managed_keys.add(managed_key)
        if update_action.record_id in update_record_ids:
            raise FeishuSourceValidationError(
                "table reconciliation updates contain a duplicate target"
            )
        update_record_ids.add(update_action.record_id)
    if create_order_documents != sorted(create_order_documents):
        raise FeishuSourceValidationError(
            "table reconciliation create order is not canonical"
        )
    if update_order_documents != sorted(update_order_documents):
        raise FeishuSourceValidationError(
            "table reconciliation update order is not canonical"
        )

    if plan.create_count != len(plan.planned_creates):
        raise FeishuSourceValidationError("table reconciliation create count is inconsistent")
    if plan.update_count != len(plan.planned_updates):
        raise FeishuSourceValidationError("table reconciliation update count is inconsistent")
    if plan.changed_field_count != sum(
        len(action.changed_fields) + int(action.updates_record_name)
        for action in plan.planned_updates
    ):
        raise FeishuSourceValidationError(
            "table reconciliation changed-field count is inconsistent"
        )
    if plan.current_record_count != (
        plan.managed_record_count
        + plan.unmanaged_blank_count
        + plan.unmanaged_nonblank_count
    ):
        raise FeishuSourceValidationError(
            "table reconciliation current-record accounting is inconsistent"
        )
    if plan.duplicate_managed_key_group_count > plan.managed_record_count:
        raise FeishuSourceValidationError(
            "table reconciliation duplicate-group count is inconsistent"
        )
    if plan.stale_managed_record_count > plan.managed_record_count:
        raise FeishuSourceValidationError(
            "table reconciliation stale-record count is inconsistent"
        )
    if (plan.duplicate_managed_key_group_count > 0) != (
        "duplicate_managed_keys" in plan.blocker_codes
    ):
        raise FeishuSourceValidationError(
            "table reconciliation duplicate blocker accounting is inconsistent"
        )
    if (plan.stale_managed_record_count > 0) != (
        "stale_managed_records" in plan.blocker_codes
    ):
        raise FeishuSourceValidationError(
            "table reconciliation stale blocker accounting is inconsistent"
        )
    if plan.duplicate_managed_key_group_count and (
        plan.planned_creates
        or plan.planned_updates
        or plan.create_count
        or plan.update_count
        or plan.unchanged_count
        or plan.changed_field_count
    ):
        raise FeishuSourceValidationError(
            "table reconciliation duplicate blocker has write actions"
        )
    if not plan.duplicate_managed_key_group_count:
        if plan.managed_record_count != (
            plan.update_count
            + plan.unchanged_count
            + plan.stale_managed_record_count
        ):
            raise FeishuSourceValidationError(
                "table reconciliation managed-record accounting is inconsistent"
            )
        if plan.desired_record_count != (
            plan.create_count + plan.update_count + plan.unchanged_count
        ):
            raise FeishuSourceValidationError(
                "table reconciliation desired-record accounting is inconsistent"
            )
    if plan.is_safe_to_apply != (not plan.blocker_codes):
        raise FeishuSourceValidationError(
            "table reconciliation safety state is inconsistent"
        )
    return plan


def validate_feishu_v2_business_reconciliation_plan(
    plan: FeishuV2BusinessReconciliationPlan,
) -> FeishuV2BusinessReconciliationPlan:
    """Validate complete five-table aggregate reconciliation invariants."""

    if not isinstance(plan, FeishuV2BusinessReconciliationPlan):
        raise FeishuSourceValidationError(
            "business reconciliation plan has an unsupported model"
        )
    if plan.contract_version != FEISHU_BUSINESS_CONTRACT_VERSION:
        raise FeishuSourceValidationError(
            "business reconciliation contract version is invalid"
        )
    if plan.managed_key_version != FEISHU_V2_MANAGED_KEY_VERSION:
        raise FeishuSourceValidationError(
            "business reconciliation managed-key version is invalid"
        )
    expected_table_keys = tuple(key for key, _name in CANONICAL_BUSINESS_TABLES)
    if not isinstance(plan.table_plans, tuple) or any(
        not isinstance(table_plan, FeishuV2TableReconciliationPlan)
        for table_plan in plan.table_plans
    ) or tuple(table_plan.table_key for table_plan in plan.table_plans) != expected_table_keys:
        raise FeishuSourceValidationError(
            "business reconciliation table order is invalid"
        )
    counts = (
        plan.desired_record_count,
        plan.current_record_count,
        plan.managed_record_count,
        plan.unmanaged_blank_count,
        plan.unmanaged_nonblank_count,
        plan.duplicate_managed_key_group_count,
        plan.stale_managed_record_count,
        plan.create_count,
        plan.update_count,
        plan.unchanged_count,
        plan.changed_field_count,
        plan.blocked_table_count,
    )
    if any(
        isinstance(count, bool) or not isinstance(count, int) or count < 0
        for count in counts
    ):
        raise FeishuSourceValidationError("business reconciliation plan has invalid counts")
    if not isinstance(plan.blocker_codes, tuple) or any(
        not isinstance(code, str)
        or code not in {"duplicate_managed_keys", "stale_managed_records"}
        for code in plan.blocker_codes
    ):
        raise FeishuSourceValidationError("business reconciliation blocker codes are invalid")
    if not isinstance(plan.is_safe_to_apply, bool):
        raise FeishuSourceValidationError("business reconciliation safety state is invalid")
    for table_plan in plan.table_plans:
        validate_feishu_v2_table_reconciliation_plan(table_plan)

    table_sums = {
        field_name: sum(getattr(table_plan, field_name) for table_plan in plan.table_plans)
        for field_name in (
            "desired_record_count",
            "current_record_count",
            "managed_record_count",
            "unmanaged_blank_count",
            "unmanaged_nonblank_count",
            "duplicate_managed_key_group_count",
            "stale_managed_record_count",
            "create_count",
            "update_count",
            "unchanged_count",
            "changed_field_count",
        )
    }
    if any(getattr(plan, field_name) != expected for field_name, expected in table_sums.items()):
        raise FeishuSourceValidationError(
            "business reconciliation aggregate counts are inconsistent"
        )
    expected_blocked_table_count = sum(
        not table_plan.is_safe_to_apply for table_plan in plan.table_plans
    )
    if plan.blocked_table_count != expected_blocked_table_count:
        raise FeishuSourceValidationError(
            "business reconciliation blocked-table count is inconsistent"
        )
    expected_blockers = tuple(
        code
        for code in ("duplicate_managed_keys", "stale_managed_records")
        if any(code in table_plan.blocker_codes for table_plan in plan.table_plans)
    )
    if plan.blocker_codes != expected_blockers:
        raise FeishuSourceValidationError(
            "business reconciliation blocker codes are not canonical"
        )
    if plan.current_record_count != (
        plan.managed_record_count
        + plan.unmanaged_blank_count
        + plan.unmanaged_nonblank_count
    ):
        raise FeishuSourceValidationError(
            "business reconciliation current-record accounting is inconsistent"
        )
    if not plan.duplicate_managed_key_group_count:
        if plan.managed_record_count != (
            plan.update_count
            + plan.unchanged_count
            + plan.stale_managed_record_count
        ):
            raise FeishuSourceValidationError(
                "business reconciliation managed-record accounting is inconsistent"
            )
        if plan.desired_record_count != (
            plan.create_count + plan.update_count + plan.unchanged_count
        ):
            raise FeishuSourceValidationError(
                "business reconciliation desired-record accounting is inconsistent"
            )
    expected_safe = not plan.blocker_codes and all(
        table_plan.is_safe_to_apply for table_plan in plan.table_plans
    )
    if plan.is_safe_to_apply != expected_safe:
        raise FeishuSourceValidationError(
            "business reconciliation safety state is inconsistent"
        )
    return plan


def _normalize_existing_record(
    record: FeishuSyncRecord,
    snapshot: FeishuV2ExistingTableSnapshot,
    field_specs: tuple[tuple[str, str], ...],
    *,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> FeishuV2NormalizedExistingRecord:
    if not isinstance(record, FeishuSyncRecord):
        raise FeishuManagedRecordIntegrityError(
            "existing record has an unsupported typed model"
        )
    if not isinstance(record.record_id, str) or not record.record_id.strip():
        raise FeishuManagedRecordIntegrityError("existing record identifier is malformed")
    if not isinstance(record.fields, Mapping):
        raise FeishuManagedRecordIntegrityError("existing record fields are malformed")
    try:
        primary_value = normalize_primary_field_value(record.primary_value)
    except FeishuManagedRecordIntegrityError:
        raise
    except Exception:
        raise FeishuManagedRecordIntegrityError(
            "existing record primary Text value is malformed"
        ) from None

    if primary_value is None:
        if storage_layout == "primary_display":
            technical_key_value = normalize_primary_field_value(
                record.fields.get("technical_key")
            )
            if technical_key_value is not None:
                if not is_valid_feishu_v2_managed_key(
                    technical_key_value,
                    expected_table_key=snapshot.table_key,
                ):
                    raise FeishuManagedRecordIntegrityError(
                        "existing record contains an invalid technical key"
                    )
                normalized_fields: dict[str, object] = {}
                for field_name, logical_type in field_specs:
                    normalized_fields[field_name] = normalize_managed_field_value(
                        record.fields.get(field_name),
                        logical_type=logical_type,
                    )
                return FeishuV2NormalizedExistingRecord(
                    record_id=record.record_id,
                    normalized_primary_value=technical_key_value,
                    classification=FeishuV2ExistingRecordClassification.MANAGED_CURRENT_TABLE,
                    normalized_managed_fields=MappingProxyType(normalized_fields),
                    normalized_record_name=None,
                )
        return FeishuV2NormalizedExistingRecord(
            record_id=record.record_id,
            normalized_primary_value=None,
            classification=FeishuV2ExistingRecordClassification.UNMANAGED_BLANK,
            normalized_managed_fields=MappingProxyType({}),
            normalized_record_name=None,
        )
    if storage_layout == "primary_display":
        technical_key_value = normalize_primary_field_value(
            record.fields.get("technical_key")
        )
        if primary_value.startswith(_V2_NAMESPACE_PREFIX):
            raise FeishuManagedRecordIntegrityError(
                "FEISHU-004 primary display migration is incomplete"
            )
        if technical_key_value is None:
            return FeishuV2NormalizedExistingRecord(
                record_id=record.record_id,
                normalized_primary_value=primary_value,
                classification=FeishuV2ExistingRecordClassification.UNMANAGED_NONBLANK,
                normalized_managed_fields=MappingProxyType({}),
                normalized_record_name=primary_value,
            )
        if not is_valid_feishu_v2_managed_key(
            technical_key_value,
            expected_table_key=snapshot.table_key,
        ):
            raise FeishuManagedRecordIntegrityError(
                "existing record contains an invalid technical key"
            )
        normalized_primary_display_fields: dict[str, object] = {}
        for field_name, logical_type in field_specs:
            normalized_primary_display_fields[field_name] = normalize_managed_field_value(
                record.fields.get(field_name),
                logical_type=logical_type,
            )
        return FeishuV2NormalizedExistingRecord(
            record_id=record.record_id,
            normalized_primary_value=technical_key_value,
            classification=FeishuV2ExistingRecordClassification.MANAGED_CURRENT_TABLE,
            normalized_managed_fields=MappingProxyType(normalized_primary_display_fields),
            normalized_record_name=primary_value,
        )
    if not primary_value.startswith(_V2_NAMESPACE_PREFIX):
        return FeishuV2NormalizedExistingRecord(
            record_id=record.record_id,
            normalized_primary_value=primary_value,
            classification=FeishuV2ExistingRecordClassification.UNMANAGED_NONBLANK,
            normalized_managed_fields=MappingProxyType({}),
            normalized_record_name=primary_value,
        )
    if not is_valid_feishu_v2_managed_key(
        primary_value,
        expected_table_key=snapshot.table_key,
    ):
        raise FeishuManagedRecordIntegrityError(
            "existing record contains an invalid current-table V2 managed key"
        )

    legacy_normalized_fields: dict[str, object] = {}
    for field_name, logical_type in field_specs:
        try:
            legacy_normalized_fields[field_name] = normalize_managed_field_value(
                record.fields.get(field_name),
                logical_type=logical_type,
            )
        except FeishuManagedRecordIntegrityError:
            raise
        except Exception:
            raise FeishuManagedRecordIntegrityError(
                "existing managed field has an unsupported value shape"
            ) from None
    return FeishuV2NormalizedExistingRecord(
        record_id=record.record_id,
        normalized_primary_value=primary_value,
        classification=FeishuV2ExistingRecordClassification.MANAGED_CURRENT_TABLE,
        normalized_managed_fields=MappingProxyType(legacy_normalized_fields),
        normalized_record_name=primary_value,
    )


def _analyze_existing_snapshot(
    snapshot: FeishuV2ExistingTableSnapshot,
    metadata: _FeishuV2ReconciliationMetadata,
    *,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> _FeishuV2ExistingTableAnalysis:
    table, schema_table = _metadata_table(metadata, snapshot.table_key)
    if snapshot.primary_text_snapshot.logical_type != "text":
        raise FeishuManagedRecordIntegrityError(
            "existing table primary binding must be Text"
        )
    field_specs = _canonical_field_specs(table, schema_table)
    normalized_records: list[FeishuV2NormalizedExistingRecord] = []
    record_ids: set[str] = set()
    managed_by_key: dict[str, list[FeishuV2NormalizedExistingRecord]] = {}
    unmanaged_blank_count = 0
    unmanaged_nonblank_count = 0
    for record in snapshot.records:
        normalized = _normalize_existing_record(
            record,
            snapshot,
            field_specs,
            storage_layout=storage_layout,
        )
        if normalized.record_id in record_ids:
            raise FeishuManagedRecordIntegrityError(
                "existing table contains duplicate record identifiers"
            )
        record_ids.add(normalized.record_id)
        normalized_records.append(normalized)
        if normalized.managed_current_table:
            primary_value = normalized.normalized_primary_value
            if primary_value is None:
                raise FeishuManagedRecordIntegrityError(
                    "managed existing record has no normalized key"
                )
            managed_by_key.setdefault(primary_value, []).append(normalized)
        elif normalized.unmanaged_blank:
            unmanaged_blank_count += 1
        else:
            unmanaged_nonblank_count += 1
    frozen_managed_by_key = MappingProxyType(
        {
            key: tuple(records)
            for key, records in managed_by_key.items()
        }
    )
    return _FeishuV2ExistingTableAnalysis(
        normalized_records=tuple(normalized_records),
        managed_by_key=frozen_managed_by_key,
        unmanaged_blank_count=unmanaged_blank_count,
        unmanaged_nonblank_count=unmanaged_nonblank_count,
        duplicate_managed_key_group_count=sum(
            len(records) > 1 for records in managed_by_key.values()
        ),
    )


def normalize_feishu_v2_existing_record(
    record: FeishuSyncRecord,
    snapshot: FeishuV2ExistingTableSnapshot,
    *,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> FeishuV2NormalizedExistingRecord:
    """Normalize one supplied typed record without accessing live Feishu state."""

    if not isinstance(snapshot, FeishuV2ExistingTableSnapshot):
        raise FeishuManagedRecordIntegrityError(
            "existing table snapshot has an unsupported model"
        )
    metadata = _build_reconciliation_metadata()
    table, schema_table = _metadata_table(metadata, snapshot.table_key)
    return _normalize_existing_record(
        record,
        snapshot,
        _canonical_field_specs(table, schema_table),
        storage_layout=storage_layout,
    )


def _build_table_reconciliation_plan(
    desired_table_projection: FeishuV2TableProjection,
    existing_table_snapshot: FeishuV2ExistingTableSnapshot,
    metadata: _FeishuV2ReconciliationMetadata,
    *,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> FeishuV2TableReconciliationPlan:
    if not isinstance(desired_table_projection, FeishuV2TableProjection):
        raise FeishuSourceValidationError(
            "desired table projection has an unsupported model"
        )
    validate_feishu_v2_table_projection(
        desired_table_projection,
        contract=metadata.contract,
        schema_plan=metadata.schema_plan,
    )
    if not isinstance(existing_table_snapshot, FeishuV2ExistingTableSnapshot):
        raise FeishuManagedRecordIntegrityError(
            "existing table snapshot has an unsupported model"
        )
    if desired_table_projection.table_key != existing_table_snapshot.table_key:
        raise FeishuManagedRecordIntegrityError(
            "desired and existing table keys do not match"
        )
    table, schema_table = _metadata_table(metadata, desired_table_projection.table_key)
    field_specs = _canonical_field_specs(table, schema_table)
    analysis = _analyze_existing_snapshot(
        existing_table_snapshot,
        metadata,
        storage_layout=storage_layout,
    )
    if storage_layout == "primary_display":
        desired_record_names = {
            record.record_name for record in desired_table_projection.records
        }
        if any(
            record.unmanaged_nonblank
            and record.normalized_record_name in desired_record_names
            for record in analysis.normalized_records
        ):
            raise FeishuManagedRecordIntegrityError(
                "FEISHU-004 primary display migration is incomplete"
            )
    desired_keys = {record.managed_key for record in desired_table_projection.records}
    stale_count = sum(
        len(records)
        for key, records in analysis.managed_by_key.items()
        if key not in desired_keys
    )
    blocker_codes: list[FeishuV2ReconciliationBlockerCode] = []
    if analysis.duplicate_managed_key_group_count:
        blocker_codes.append("duplicate_managed_keys")
    if stale_count:
        blocker_codes.append("stale_managed_records")

    planned_creates: list[FeishuV2PlannedCreate] = []
    planned_updates: list[FeishuV2PlannedUpdate] = []
    unchanged_count = 0
    if not analysis.duplicate_managed_key_group_count:
        for desired_record in desired_table_projection.records:
            matching_records = analysis.managed_by_key.get(desired_record.managed_key, ())
            if not matching_records:
                planned_creates.append(FeishuV2PlannedCreate(desired_record))
                continue
            existing_record = matching_records[0]
            changed_fields: dict[str, object] = {}
            for field_name, _logical_type in field_specs:
                desired_value = desired_record.fields[field_name]
                existing_value = existing_record.normalized_managed_fields[field_name]
                if not _canonical_values_equal(existing_value, desired_value):
                    changed_fields[field_name] = desired_value
            record_name_value = None
            if storage_layout == "primary_display" and (
                existing_record.normalized_record_name != desired_record.record_name
            ):
                record_name_value = desired_record.record_name
            if changed_fields or record_name_value is not None:
                planned_updates.append(
                    FeishuV2PlannedUpdate(
                        record_id=existing_record.record_id,
                        desired_record=desired_record,
                        changed_fields=MappingProxyType(changed_fields),
                        record_name_value=record_name_value,
                    )
                )
            else:
                unchanged_count += 1
    return FeishuV2TableReconciliationPlan(
        table_key=table.key,
        desired_record_count=len(desired_table_projection.records),
        current_record_count=len(existing_table_snapshot.records),
        managed_record_count=sum(
            len(records) for records in analysis.managed_by_key.values()
        ),
        unmanaged_blank_count=analysis.unmanaged_blank_count,
        unmanaged_nonblank_count=analysis.unmanaged_nonblank_count,
        duplicate_managed_key_group_count=analysis.duplicate_managed_key_group_count,
        stale_managed_record_count=stale_count,
        create_count=len(planned_creates),
        update_count=len(planned_updates),
        unchanged_count=unchanged_count,
        changed_field_count=sum(
            len(update.changed_fields) + int(update.updates_record_name)
            for update in planned_updates
        ),
        planned_creates=tuple(planned_creates),
        planned_updates=tuple(planned_updates),
        blocker_codes=tuple(blocker_codes),
        stale_record_policy=table.stale_record_policy,
        is_safe_to_apply=not blocker_codes,
    )


def build_feishu_v2_table_reconciliation_plan(
    desired_table_projection: FeishuV2TableProjection,
    existing_table_snapshot: FeishuV2ExistingTableSnapshot,
    *,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> FeishuV2TableReconciliationPlan:
    """Build one pure table reconciliation plan without a write payload."""

    metadata = _build_reconciliation_metadata()
    return _build_table_reconciliation_plan(
        desired_table_projection,
        existing_table_snapshot,
        metadata,
        storage_layout=storage_layout,
    )


def _validate_snapshot_set(
    existing_snapshots: Sequence[FeishuV2ExistingTableSnapshot],
) -> Mapping[str, FeishuV2ExistingTableSnapshot]:
    if isinstance(existing_snapshots, (str, bytes)) or not isinstance(
        existing_snapshots,
        Sequence,
    ):
        raise FeishuManagedRecordIntegrityError(
            "existing table snapshots must be a typed sequence"
        )
    snapshots = tuple(existing_snapshots)
    by_key: dict[str, FeishuV2ExistingTableSnapshot] = {}
    for snapshot in snapshots:
        if not isinstance(snapshot, FeishuV2ExistingTableSnapshot):
            raise FeishuManagedRecordIntegrityError(
                "existing table snapshots contain an unsupported model"
            )
        if snapshot.table_key in by_key:
            raise FeishuManagedRecordIntegrityError(
                "existing table snapshots contain duplicate tables"
            )
        by_key[snapshot.table_key] = snapshot
    expected_keys = tuple(key for key, _name in CANONICAL_BUSINESS_TABLES)
    if set(by_key) != set(expected_keys):
        raise FeishuManagedRecordIntegrityError(
            "existing table snapshots must contain exactly five canonical tables"
        )
    return MappingProxyType(by_key)


def build_feishu_v2_business_reconciliation_plan(
    projection: FeishuV2BusinessProjection,
    existing_snapshots: Sequence[FeishuV2ExistingTableSnapshot],
    *,
    storage_layout: Literal["legacy_primary_key", "primary_display"] = "legacy_primary_key",
) -> FeishuV2BusinessReconciliationPlan:
    """Build the deterministic pure five-table reconciliation plan."""

    validated_projection = validate_feishu_v2_business_projection(projection)
    metadata = _build_reconciliation_metadata()
    snapshots_by_key = _validate_snapshot_set(existing_snapshots)
    table_projections = {
        table_projection.table_key: table_projection
        for table_projection in validated_projection.tables
    }
    table_plans = tuple(
        _build_table_reconciliation_plan(
            table_projections[table_key],
            snapshots_by_key[table_key],
            metadata,
            storage_layout=storage_layout,
        )
        for table_key, _table_name in CANONICAL_BUSINESS_TABLES
    )
    blocker_codes: list[FeishuV2ReconciliationBlockerCode] = []
    for code in ("duplicate_managed_keys", "stale_managed_records"):
        if any(code in table_plan.blocker_codes for table_plan in table_plans):
            blocker_codes.append(code)
    return FeishuV2BusinessReconciliationPlan(
        contract_version=metadata.contract.contract_version,
        managed_key_version=FEISHU_V2_MANAGED_KEY_VERSION,
        table_plans=table_plans,
        desired_record_count=sum(plan.desired_record_count for plan in table_plans),
        current_record_count=sum(plan.current_record_count for plan in table_plans),
        managed_record_count=sum(plan.managed_record_count for plan in table_plans),
        unmanaged_blank_count=sum(plan.unmanaged_blank_count for plan in table_plans),
        unmanaged_nonblank_count=sum(plan.unmanaged_nonblank_count for plan in table_plans),
        duplicate_managed_key_group_count=sum(
            plan.duplicate_managed_key_group_count for plan in table_plans
        ),
        stale_managed_record_count=sum(
            plan.stale_managed_record_count for plan in table_plans
        ),
        create_count=sum(plan.create_count for plan in table_plans),
        update_count=sum(plan.update_count for plan in table_plans),
        unchanged_count=sum(plan.unchanged_count for plan in table_plans),
        changed_field_count=sum(plan.changed_field_count for plan in table_plans),
        blocked_table_count=sum(not plan.is_safe_to_apply for plan in table_plans),
        blocker_codes=tuple(blocker_codes),
        is_safe_to_apply=not blocker_codes,
        storage_layout=storage_layout,
    )


def build_feishu_v2_primary_display_reconciliation_plan(
    projection: FeishuV2BusinessProjection,
    existing_snapshots: Sequence[FeishuV2ExistingTableSnapshot],
) -> FeishuV2BusinessReconciliationPlan:
    """Build normal reconciliation against the D4C1 physical layout."""

    return build_feishu_v2_business_reconciliation_plan(
        projection,
        existing_snapshots,
        storage_layout="primary_display",
    )


def require_feishu_v2_reconciliation_safe_to_apply(
    plan: FeishuV2BusinessReconciliationPlan,
) -> None:
    """Reject any plan containing a stable fail-before-write blocker."""

    if not isinstance(plan, FeishuV2BusinessReconciliationPlan):
        raise FeishuSyncIntegrityError(
            "FEISHU-004 reconciliation safety gate received an unsupported plan"
        )
    validated_plan = validate_feishu_v2_business_reconciliation_plan(plan)
    if not validated_plan.is_safe_to_apply:
        raise FeishuV2ReconciliationSafetyError(
            validated_plan.blocker_codes,
            validated_plan.duplicate_managed_key_group_count,
            validated_plan.stale_managed_record_count,
            validated_plan.blocked_table_count,
        )


__all__ = [
    "FeishuV2BusinessReconciliationPlan",
    "FeishuV2ExistingRecordClassification",
    "FeishuV2ExistingTableSnapshot",
    "FeishuV2NormalizedExistingRecord",
    "FeishuV2PlannedCreate",
    "FeishuV2PlannedUpdate",
    "FeishuV2PrimaryTextSnapshot",
    "FeishuV2ReconciliationBlockerCode",
    "FeishuV2ReconciliationSafetyError",
    "FeishuV2TableReconciliationPlan",
    "build_feishu_v2_business_reconciliation_plan",
    "build_feishu_v2_primary_display_reconciliation_plan",
    "build_feishu_v2_table_reconciliation_plan",
    "normalize_feishu_v2_existing_record",
    "require_feishu_v2_reconciliation_safe_to_apply",
    "validate_feishu_v2_planned_create",
    "validate_feishu_v2_planned_update",
    "validate_feishu_v2_business_reconciliation_plan",
    "validate_feishu_v2_table_reconciliation_plan",
]

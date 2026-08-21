"""Focused synthetic tests for FEISHU-004 Phase C2 reconciliation planning."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from types import MappingProxyType

import pytest

from src.feishu.business_contract import CANONICAL_BUSINESS_TABLES
from src.feishu.business_projection import (
    FeishuV2BusinessProjection,
    FeishuV2ProjectedRecord,
    FeishuV2TableProjection,
    build_feishu_v2_business_projection,
)
from src.feishu.business_reconciliation import (
    FeishuV2ExistingRecordClassification,
    FeishuV2ExistingTableSnapshot,
    FeishuV2NormalizedExistingRecord,
    FeishuV2PlannedCreate,
    FeishuV2PlannedUpdate,
    FeishuV2PrimaryTextSnapshot,
    FeishuV2ReconciliationSafetyError,
    build_feishu_v2_business_reconciliation_plan,
    build_feishu_v2_table_reconciliation_plan,
    normalize_feishu_v2_existing_record,
    require_feishu_v2_reconciliation_safe_to_apply,
    validate_feishu_v2_business_reconciliation_plan,
    validate_feishu_v2_planned_create,
    validate_feishu_v2_planned_update,
    validate_feishu_v2_table_reconciliation_plan,
)
from src.feishu.business_schema import build_feishu_v2_schema_plan
from src.feishu.errors import (
    FeishuManagedRecordIntegrityError,
    FeishuSourceValidationError,
    FeishuSyncIntegrityError,
)
from src.feishu.models import FeishuSyncRecord
from tests.test_feishu_v2_projection import _sources, _table


def _projection() -> FeishuV2BusinessProjection:
    return build_feishu_v2_business_projection(_sources())


def _snapshot(
    table_key: str,
    records: tuple[FeishuSyncRecord, ...] = (),
) -> FeishuV2ExistingTableSnapshot:
    return FeishuV2ExistingTableSnapshot(
        table_key=table_key,
        primary_text_snapshot=FeishuV2PrimaryTextSnapshot(
            table_key=table_key,
            primary_field_name="technical_key",
        ),
        records=records,
    )


def _existing_record(
    desired_record: FeishuV2ProjectedRecord,
    *,
    record_id: str = "existing-record",
    primary_value: object = None,
    fields: object = None,
) -> FeishuSyncRecord:
    primary = desired_record.managed_key if primary_value is None else primary_value
    field_values = dict(desired_record.fields) if fields is None else fields
    return FeishuSyncRecord(record_id, primary, field_values)  # type: ignore[arg-type]


def _matching_snapshot(
    table: FeishuV2TableProjection,
    *,
    record_id_prefix: str = "existing",
    records: tuple[FeishuSyncRecord, ...] | None = None,
) -> FeishuV2ExistingTableSnapshot:
    if records is None:
        records = tuple(
            _existing_record(
                record,
                record_id=f"{record_id_prefix}-{index}",
            )
            for index, record in enumerate(table.records)
        )
    return _snapshot(table.table_key, records)


def _all_matching_snapshots(
    projection: FeishuV2BusinessProjection,
) -> tuple[FeishuV2ExistingTableSnapshot, ...]:
    return tuple(_matching_snapshot(table) for table in projection.tables)


def _schema_field_types(table_key: str) -> dict[str, str]:
    schema = build_feishu_v2_schema_plan()
    table = next(item for item in schema.tables if item.key == table_key)
    return {field.name: field.logical_type for field in table.non_primary_fields}


def _record_with_field(
    desired_record: FeishuV2ProjectedRecord,
    field_name: str,
    value: object,
) -> FeishuV2ProjectedRecord:
    return replace(
        desired_record,
        fields=MappingProxyType({**desired_record.fields, field_name: value}),
    )


def _first_record_with_value(
    projection: FeishuV2BusinessProjection,
    predicate: object,
) -> tuple[FeishuV2TableProjection, FeishuV2ProjectedRecord, str]:
    for table in projection.tables:
        for record in table.records:
            for field_name, value in record.fields.items():
                if callable(predicate) and predicate(value):
                    return table, record, field_name
    raise AssertionError("synthetic fixture does not contain the requested value")


def _first_record_with_typed_value(
    projection: FeishuV2BusinessProjection,
    logical_type: str,
    predicate: object,
) -> tuple[FeishuV2TableProjection, FeishuV2ProjectedRecord, str]:
    for table in projection.tables:
        field_types = _schema_field_types(table.table_key)
        for record in table.records:
            for field_name, value in record.fields.items():
                if (
                    field_types[field_name] == logical_type
                    and callable(predicate)
                    and predicate(value)
                ):
                    return table, record, field_name
    raise AssertionError("synthetic fixture does not contain the requested typed value")


def test_primary_classification_preserves_unmanaged_rows_without_parsing_fields() -> None:
    snapshot = _snapshot("theme_monthly_history")
    blank = FeishuSyncRecord(
        "blank-record-sentinel",
        None,
        {"malformed_manual_field": object()},
    )
    nonblank = FeishuSyncRecord(
        "nonblank-record-sentinel",
        "ctta:v1:legacy-sentinel",
        {"malformed_manual_field": object()},
    )

    blank_result = normalize_feishu_v2_existing_record(blank, snapshot)
    nonblank_result = normalize_feishu_v2_existing_record(nonblank, snapshot)

    assert blank_result.classification is FeishuV2ExistingRecordClassification.UNMANAGED_BLANK
    assert blank_result.normalized_managed_fields == {}
    assert nonblank_result.classification is (
        FeishuV2ExistingRecordClassification.UNMANAGED_NONBLANK
    )
    assert nonblank_result.normalized_managed_fields == {}
    assert "blank-record-sentinel" not in repr(blank_result)
    assert "legacy-sentinel" not in repr(nonblank_result)


def test_valid_current_table_v2_record_is_normalized_and_text_shapes_are_supported() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    field_name = next(
        name for name, value in desired.fields.items() if isinstance(value, str)
    )
    existing_fields = dict(desired.fields)
    existing_fields[field_name] = [{"text": desired.fields[field_name]}]
    existing = _existing_record(
        desired,
        record_id="managed-record-sentinel",
        fields=existing_fields,
    )

    result = normalize_feishu_v2_existing_record(existing, _snapshot(table.table_key))

    assert result.managed_current_table
    assert result.normalized_primary_value == desired.managed_key
    assert result.normalized_managed_fields[field_name] == desired.fields[field_name]
    assert result.managed_field_count == len(desired.fields)
    assert "managed-record-sentinel" not in repr(result)
    assert desired.managed_key not in repr(result)


def test_invalid_v2_namespace_and_foreign_table_key_are_integrity_errors() -> None:
    projection = _projection()
    history = _table(projection, "theme_monthly_history")
    overview = _table(projection, "theme_decision_overview")
    invalid = FeishuSyncRecord(
        "invalid-record-sentinel",
        "ctta:v2:invalid-sentinel",
        {},
    )
    foreign = _existing_record(
        overview.records[0],
        record_id="foreign-record-sentinel",
    )

    for record in (invalid, foreign):
        with pytest.raises(FeishuManagedRecordIntegrityError) as caught:
            normalize_feishu_v2_existing_record(record, _snapshot(history.table_key))
        assert "invalid-sentinel" not in str(caught.value)
        assert "foreign-record-sentinel" not in str(caught.value)
        assert "invalid-record-sentinel" not in repr(caught.value)


def test_duplicate_record_id_and_malformed_managed_field_are_rejected() -> None:
    projection = _projection()
    table = _table(projection, "theme_monthly_history")
    first = table.records[0]
    second = table.records[0]
    duplicate_ids = (
        _existing_record(first, record_id="duplicate-id-sentinel"),
        _existing_record(second, record_id="duplicate-id-sentinel"),
    )
    with pytest.raises(FeishuManagedRecordIntegrityError):
        build_feishu_v2_table_reconciliation_plan(
            replace(table, records=()),
            _matching_snapshot(table, records=duplicate_ids),
        )

    number_table, number_record, number_field = _first_record_with_typed_value(
        projection,
        "number",
        lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    )
    malformed_fields = dict(number_record.fields)
    malformed_fields[number_field] = "1,234"
    with pytest.raises(FeishuManagedRecordIntegrityError) as caught:
        normalize_feishu_v2_existing_record(
            _existing_record(
                number_record,
                record_id="malformed-field-sentinel",
                fields=malformed_fields,
            ),
            _snapshot(number_table.table_key),
        )
    assert "malformed-field-sentinel" not in str(caught.value)
    assert "1,234" not in repr(caught.value)


def test_normalized_equivalent_values_are_unchanged_and_missing_means_none() -> None:
    projection = _projection()
    number_table, number_record, number_field = _first_record_with_typed_value(
        projection,
        "number",
        lambda value: isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value != 0,
    )
    number_desired = _record_with_field(number_record, number_field, 1.5)
    number_fields = dict(number_desired.fields)
    number_fields[number_field] = "1.50"
    number_plan = build_feishu_v2_table_reconciliation_plan(
        replace(number_table, records=(number_desired,)),
        _matching_snapshot(
            number_table,
            records=(_existing_record(number_desired, fields=number_fields),),
        ),
    )
    assert number_plan.unchanged_count == 1
    assert number_plan.update_count == 0

    missing_table, missing_record, missing_field = _first_record_with_value(
        projection,
        lambda value: value is None,
    )
    missing_fields = dict(missing_record.fields)
    del missing_fields[missing_field]
    missing_plan = build_feishu_v2_table_reconciliation_plan(
        replace(missing_table, records=(missing_record,)),
        _matching_snapshot(
            missing_table,
            records=(_existing_record(missing_record, fields=missing_fields),),
        ),
    )
    assert missing_plan.unchanged_count == 1
    assert missing_plan.update_count == 0


def test_zero_false_and_primary_text_list_values_are_preserved() -> None:
    projection = _projection()
    table, record, zero_field = _first_record_with_typed_value(
        projection,
        "number",
        lambda value: value == 0 and not isinstance(value, bool),
    )
    bool_table, bool_record, bool_field = _first_record_with_typed_value(
        projection,
        "checkbox",
        lambda value: value is False,
    )
    zero_result = normalize_feishu_v2_existing_record(
        _existing_record(record),
        _snapshot(table.table_key),
    )
    bool_result = normalize_feishu_v2_existing_record(
        _existing_record(bool_record),
        _snapshot(bool_table.table_key),
    )
    assert zero_result.normalized_managed_fields[zero_field] == 0
    assert bool_result.normalized_managed_fields[bool_field] is False

    primary_as_list = FeishuSyncRecord(
        "primary-list-sentinel",
        [{"text": record.managed_key}],
        dict(record.fields),
    )  # type: ignore[arg-type]
    primary_result = normalize_feishu_v2_existing_record(
        primary_as_list,
        _snapshot(table.table_key),
    )
    assert primary_result.managed_current_table


def test_one_changed_field_produces_an_update_without_technical_key() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    field_name = next(name for name, value in desired.fields.items() if isinstance(value, str))
    existing_fields = dict(desired.fields)
    existing_fields[field_name] = "old-observed-value"
    plan = build_feishu_v2_table_reconciliation_plan(
        table,
        _matching_snapshot(
            table,
            records=(_existing_record(desired, fields=existing_fields),),
        ),
    )

    assert plan.create_count == 0
    assert plan.update_count == 1
    assert plan.unchanged_count == 0
    assert tuple(plan.planned_updates[0].changed_fields) == (field_name,)
    assert "technical_key" not in plan.planned_updates[0].changed_fields
    assert plan.planned_updates[0].changed_fields[field_name] == desired.fields[field_name]


def test_multiple_changed_fields_follow_phase_b_order() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    field_names = tuple(desired.fields)[:3]
    existing_fields = dict(desired.fields)
    for field_name in field_names:
        logical_type = _schema_field_types(table.table_key)[field_name]
        existing_fields[field_name] = {
            "text": "old-text",
            "number": 999,
            "date": 1,
            "date-time": 1,
            "checkbox": not bool(desired.fields[field_name]),
        }[logical_type]
    plan = build_feishu_v2_table_reconciliation_plan(
        table,
        _matching_snapshot(
            table,
            records=(_existing_record(desired, fields=existing_fields),),
        ),
    )

    assert tuple(plan.planned_updates[0].changed_fields) == field_names
    assert plan.changed_field_count == len(field_names)


def test_existing_non_null_to_desired_none_is_an_explicit_clear() -> None:
    projection = _projection()
    table, desired, field_name = _first_record_with_value(
        projection,
        lambda value: value is None,
    )
    logical_type = _schema_field_types(table.table_key)[field_name]
    observed_value = {
        "text": "observed-old-value",
        "number": 7,
        "date": 7,
        "date-time": 7,
        "checkbox": False,
    }[logical_type]
    existing_fields = dict(desired.fields)
    existing_fields[field_name] = observed_value
    plan = build_feishu_v2_table_reconciliation_plan(
        table,
        _matching_snapshot(
            table,
            records=(_existing_record(desired, fields=existing_fields),),
        ),
    )

    assert plan.update_count == 1
    assert field_name in plan.planned_updates[0].changed_fields
    assert plan.planned_updates[0].changed_fields[field_name] is None


def test_extra_manual_fields_are_ignored() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    existing_fields = {
        **desired.fields,
        "manual-extra-sentinel": {"unexpected": object()},
    }
    plan = build_feishu_v2_table_reconciliation_plan(
        table,
        _matching_snapshot(
            table,
            records=(_existing_record(desired, fields=existing_fields),),
        ),
    )

    assert plan.unchanged_count == 1
    assert plan.update_count == 0


def test_missing_desired_key_creates_and_stale_managed_record_blocks_without_delete() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    create_plan = build_feishu_v2_table_reconciliation_plan(
        replace(table, records=()),
        _snapshot(table.table_key),
    )
    assert create_plan.create_count == 0

    stale_plan = build_feishu_v2_table_reconciliation_plan(
        replace(table, records=()),
        _matching_snapshot(
            table,
            records=(_existing_record(desired, record_id="stale-id-sentinel"),),
        ),
    )
    assert stale_plan.stale_managed_record_count == 1
    assert stale_plan.blocker_codes == ("stale_managed_records",)
    assert not stale_plan.is_safe_to_apply
    assert not hasattr(stale_plan, "planned_deletes")
    assert not hasattr(stale_plan, "delete_actions")

    populated = build_feishu_v2_table_reconciliation_plan(
        table,
        _snapshot(table.table_key),
    )
    assert populated.create_count == 1
    assert populated.planned_creates[0].desired_record == desired


def test_duplicate_managed_key_blocks_and_unmanaged_rows_are_not_stale() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    duplicate_snapshot = _matching_snapshot(
        table,
        records=(
            _existing_record(desired, record_id="duplicate-a-sentinel"),
            _existing_record(desired, record_id="duplicate-b-sentinel"),
        ),
    )
    duplicate_plan = build_feishu_v2_table_reconciliation_plan(table, duplicate_snapshot)
    assert duplicate_plan.duplicate_managed_key_group_count == 1
    assert duplicate_plan.blocker_codes == ("duplicate_managed_keys",)
    assert duplicate_plan.create_count == 0
    assert duplicate_plan.update_count == 0
    assert duplicate_plan.unchanged_count == 0

    unmanaged_plan = build_feishu_v2_table_reconciliation_plan(
        replace(table, records=()),
        _matching_snapshot(
            table,
            records=(
                FeishuSyncRecord("blank-id", None, {}),
                FeishuSyncRecord("manual-id", "manual-row", {}),
            ),
        ),
    )
    assert unmanaged_plan.unmanaged_blank_count == 1
    assert unmanaged_plan.unmanaged_nonblank_count == 1
    assert unmanaged_plan.stale_managed_record_count == 0
    assert unmanaged_plan.is_safe_to_apply


def test_apply_safety_gate_accepts_safe_and_rejects_blocked_plans() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    safe_plan = build_feishu_v2_table_reconciliation_plan(table, _matching_snapshot(table))
    require_feishu_v2_reconciliation_safe_to_apply(
        build_feishu_v2_business_reconciliation_plan(
            projection,
            _all_matching_snapshots(projection),
        )
    )
    assert safe_plan.is_safe_to_apply

    blocked_plan = build_feishu_v2_business_reconciliation_plan(
        projection,
        tuple(
            _matching_snapshot(
                item,
                records=(
                    *_matching_snapshot(item).records,
                    _existing_record(
                        item.records[0],
                        record_id="blocked-duplicate-id-sentinel",
                    ),
                )
                if item.table_key == table.table_key
                else _matching_snapshot(item).records,
            )
            for item in projection.tables
        ),
    )
    with pytest.raises(FeishuV2ReconciliationSafetyError) as caught:
        require_feishu_v2_reconciliation_safe_to_apply(blocked_plan)
    assert caught.value.blocker_codes == ("duplicate_managed_keys",)
    assert "blocked-duplicate-id-sentinel" not in str(caught.value)
    assert "ctta:v2:" not in repr(caught.value)


def test_complete_plan_is_five_tables_in_canonical_order_and_shuffled_inputs_match() -> None:
    projection = _projection()
    canonical_snapshots = _all_matching_snapshots(projection)
    canonical_plan = build_feishu_v2_business_reconciliation_plan(
        projection,
        canonical_snapshots,
    )
    shuffled_snapshots = []
    for snapshot in reversed(canonical_snapshots):
        shuffled_records = tuple(
            FeishuSyncRecord(
                record.record_id,
                record.primary_value,
                dict(reversed(tuple(record.fields.items()))),
            )
            for record in reversed(snapshot.records)
        )
        shuffled_snapshots.append(_snapshot(snapshot.table_key, shuffled_records))
    shuffled_plan = build_feishu_v2_business_reconciliation_plan(
        projection,
        tuple(shuffled_snapshots),
    )

    assert tuple(plan.table_key for plan in canonical_plan.table_plans) == tuple(
        key for key, _name in CANONICAL_BUSINESS_TABLES
    )
    assert canonical_plan == shuffled_plan
    assert canonical_plan.is_safe_to_apply
    assert canonical_plan.unchanged_count == canonical_plan.desired_record_count


def test_complete_plan_rejects_missing_duplicate_and_extra_snapshot_models() -> None:
    projection = _projection()
    snapshots = _all_matching_snapshots(projection)
    with pytest.raises(FeishuManagedRecordIntegrityError):
        build_feishu_v2_business_reconciliation_plan(projection, snapshots[:-1])
    with pytest.raises(FeishuManagedRecordIntegrityError):
        build_feishu_v2_business_reconciliation_plan(
            projection,
            (*snapshots, snapshots[0]),
        )
    with pytest.raises(FeishuManagedRecordIntegrityError):
        build_feishu_v2_business_reconciliation_plan(
            projection,
            (*snapshots, object()),  # type: ignore[arg-type]
        )


def test_aggregate_accounting_includes_unmanaged_rows_but_not_stale_or_actions() -> None:
    projection = _projection()
    snapshots = list(_all_matching_snapshots(projection))
    first = snapshots[0]
    snapshots[0] = _snapshot(
        first.table_key,
        (
            *first.records,
            FeishuSyncRecord("unmanaged-blank-sentinel", None, {}),
            FeishuSyncRecord("unmanaged-manual-sentinel", "manual-row", {}),
        ),
    )
    plan = build_feishu_v2_business_reconciliation_plan(projection, tuple(snapshots))

    assert plan.current_record_count == plan.managed_record_count + 2
    assert plan.unmanaged_blank_count == 1
    assert plan.unmanaged_nonblank_count == 1
    assert plan.managed_record_count == plan.update_count + plan.unchanged_count
    assert plan.desired_record_count == plan.create_count + plan.update_count + plan.unchanged_count
    assert plan.stale_managed_record_count == 0


def test_safe_repr_and_safety_errors_do_not_reveal_sensitive_values() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    field_name = next(name for name, value in desired.fields.items() if isinstance(value, str))
    existing_fields = dict(desired.fields)
    existing_fields[field_name] = "sentinel-field-value"
    table_plan = build_feishu_v2_table_reconciliation_plan(
        table,
        _matching_snapshot(
            table,
            records=(
                _existing_record(
                    desired,
                    record_id="sentinel-record-id",
                    fields=existing_fields,
                ),
            ),
        ),
    )
    full_plan = build_feishu_v2_business_reconciliation_plan(
        projection,
        _all_matching_snapshots(projection),
    )
    update = table_plan.planned_updates[0]
    rendered = " ".join((repr(update), repr(table_plan), repr(full_plan)))
    for sentinel in ("sentinel-record-id", desired.managed_key, "sentinel-field-value"):
        assert sentinel not in rendered

    stale_plan = build_feishu_v2_table_reconciliation_plan(
        replace(table, records=()),
        _matching_snapshot(
            table,
            records=(_existing_record(desired, record_id="sentinel-stale-id"),),
        ),
    )
    assert stale_plan.stale_managed_record_count == 1
    assert "sentinel-stale-id" not in repr(stale_plan)
    assert "sentinel-stale-id" not in str(stale_plan)


def test_table_planning_reuses_the_exact_c1_projection_boundary() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    invalid_records = (
        replace(
            desired,
            managed_key=f"ctta:v2:{table.table_key}:{'0' * 64}",
        ),
        replace(desired, record_type="forged_record_type"),
        _record_with_field(desired, "game_theme", "forged-theme"),
        _record_with_field(desired, "scope_name", 7),
        _record_with_field(desired, "scope_name", None),
    )
    for invalid in invalid_records:
        invalid_table = replace(table, records=(invalid,))
        with pytest.raises(FeishuSourceValidationError):
            build_feishu_v2_table_reconciliation_plan(
                invalid_table,
                _snapshot(table.table_key),
            )

    multi_record_table = _table(projection, "metric_definitions_data_quality")
    with pytest.raises(FeishuSourceValidationError):
        build_feishu_v2_table_reconciliation_plan(
            replace(multi_record_table, records=tuple(reversed(multi_record_table.records))),
            _snapshot(multi_record_table.table_key),
        )


def test_existing_snapshot_defensively_copies_nested_mutable_inputs() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    primary_items = [{"text": desired.managed_key}]
    field_values = dict(desired.fields)
    original_records = [
        FeishuSyncRecord("mutable-record-id", primary_items, field_values),  # type: ignore[arg-type]
    ]
    snapshot = _snapshot(table.table_key, original_records)  # type: ignore[arg-type]

    primary_items[0]["text"] = "mutated-primary"
    primary_items.append({"text": "mutated-extra"})
    field_values["scope_name"] = "mutated-field"
    original_records.clear()

    assert len(snapshot.records) == 1
    assert isinstance(snapshot.records[0].primary_value, list)
    assert snapshot.records[0].primary_value[0]["text"] == desired.managed_key  # type: ignore[index]
    assert snapshot.records[0].fields["scope_name"] == desired.fields["scope_name"]
    with pytest.raises(TypeError):
        snapshot.records[0].primary_value[0]["text"] = "mutated-snapshot"  # type: ignore[index]
    with pytest.raises(TypeError):
        snapshot.records[0].primary_value.append({"text": "mutated-snapshot"})  # type: ignore[union-attr]
    with pytest.raises(TypeError):
        snapshot.records[0].fields["scope_name"] = "mutated-snapshot"  # type: ignore[index]
    assert normalize_feishu_v2_existing_record(
        snapshot.records[0],
        snapshot,
    ).managed_current_table

    with pytest.raises(FeishuManagedRecordIntegrityError):
        _snapshot(
            table.table_key,
            (FeishuSyncRecord("malformed-fields", desired.managed_key, object()),),  # type: ignore[arg-type]
        )


def test_normalized_record_classification_invariants_are_enforced() -> None:
    projection = _projection()
    desired = _table(projection, "theme_decision_overview").records[0]
    managed = FeishuV2ExistingRecordClassification.MANAGED_CURRENT_TABLE
    blank = FeishuV2ExistingRecordClassification.UNMANAGED_BLANK
    nonblank = FeishuV2ExistingRecordClassification.UNMANAGED_NONBLANK
    invalid_cases = (
        (desired.managed_key, managed, {}),
        ("manual-value", blank, {}),
        (None, blank, {"scope_name": "unexpected"}),
        ("ctta:v2:legacy", nonblank, {}),
        ("manual-value", nonblank, {"scope_name": "unexpected"}),
    )
    for primary_value, classification, fields in invalid_cases:
        with pytest.raises(FeishuManagedRecordIntegrityError):
            FeishuV2NormalizedExistingRecord(
                record_id="normalized-record",
                normalized_primary_value=primary_value,
                classification=classification,
                normalized_managed_fields=fields,
            )


def test_planned_actions_reject_forged_or_inconsistent_desired_values() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    forged = replace(
        desired,
        managed_key=f"ctta:v2:{table.table_key}:{'1' * 64}",
    )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2PlannedCreate(forged)

    field_names = tuple(desired.fields)[:2]
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2PlannedUpdate(
            "update-record",
            desired,
            {"invented-field": "value"},
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2PlannedUpdate(
            "update-record",
            desired,
            {"technical_key": desired.managed_key},
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2PlannedUpdate(
            "update-record",
            desired,
            {field_names[0]: "wrong-value"},
        )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2PlannedUpdate(
            "update-record",
            desired,
            {
                field_names[1]: desired.fields[field_names[1]],
                field_names[0]: desired.fields[field_names[0]],
            },
        )


def test_table_and_business_plan_validators_reject_forged_accounting() -> None:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    table_plan = build_feishu_v2_table_reconciliation_plan(
        table,
        _matching_snapshot(table),
    )
    invalid_table_changes = (
        {"create_count": table_plan.create_count + 1},
        {"changed_field_count": table_plan.changed_field_count + 1},
        {"stale_managed_record_count": 1},
        {"blocker_codes": ("stale_managed_records",)},
        {"current_record_count": table_plan.current_record_count + 1},
        {"is_safe_to_apply": False},
    )
    for changes in invalid_table_changes:
        forged_table_plan = copy(table_plan)
        for field_name, value in changes.items():
            object.__setattr__(forged_table_plan, field_name, value)
        with pytest.raises(FeishuSourceValidationError):
            validate_feishu_v2_table_reconciliation_plan(forged_table_plan)

    business_plan = build_feishu_v2_business_reconciliation_plan(
        projection,
        _all_matching_snapshots(projection),
    )
    invalid_business_changes = (
        {"desired_record_count": business_plan.desired_record_count + 1},
        {"blocked_table_count": business_plan.blocked_table_count + 1},
        {"is_safe_to_apply": False},
    )
    for changes in invalid_business_changes:
        forged_business_plan = copy(business_plan)
        for field_name, value in changes.items():
            object.__setattr__(forged_business_plan, field_name, value)
        with pytest.raises(FeishuSourceValidationError):
            validate_feishu_v2_business_reconciliation_plan(forged_business_plan)
        with pytest.raises(FeishuSourceValidationError):
            require_feishu_v2_reconciliation_safe_to_apply(forged_business_plan)


def test_safety_error_reports_only_stable_aggregate_blocker_counts() -> None:
    projection = _projection()
    first_table = projection.tables[0]
    first_snapshot = _matching_snapshot(first_table)
    duplicate_record = _existing_record(
        first_table.records[0],
        record_id="safety-error-record-sentinel",
    )
    snapshots = list(_all_matching_snapshots(projection))
    snapshots[0] = _snapshot(
        first_table.table_key,
        (*first_snapshot.records, duplicate_record),
    )
    blocked_plan = build_feishu_v2_business_reconciliation_plan(projection, tuple(snapshots))

    with pytest.raises(FeishuV2ReconciliationSafetyError) as caught:
        require_feishu_v2_reconciliation_safe_to_apply(blocked_plan)
    error = caught.value
    assert error.blocker_codes == ("duplicate_managed_keys",)
    assert error.duplicate_managed_key_group_count == 1
    assert error.stale_managed_record_count == 0
    assert error.blocked_table_count == 1
    rendered = f"{error!s} {error!r}"
    assert "duplicate_managed_keys" in rendered
    assert "duplicate_managed_key_group_count=1" in rendered
    assert "stale_managed_record_count=0" in rendered
    assert "blocked_table_count=1" in rendered
    assert "safety-error-record-sentinel" not in rendered


def _two_field_update_plan() -> tuple[
    FeishuV2BusinessProjection,
    FeishuV2TableProjection,
    object,
]:
    projection = _projection()
    table = _table(projection, "theme_decision_overview")
    desired = table.records[0]
    field_names = tuple(desired.fields)[:2]
    existing_fields = dict(desired.fields)
    for index, field_name in enumerate(field_names):
        existing_fields[field_name] = f"old-value-{index}"
    plan = build_feishu_v2_table_reconciliation_plan(
        table,
        _matching_snapshot(
            table,
            records=(_existing_record(desired, fields=existing_fields),),
        ),
    )
    assert plan.update_count == 1
    assert len(plan.planned_updates[0].changed_fields) == 2
    return projection, table, plan


def _multi_update_plan() -> tuple[FeishuV2TableProjection, object]:
    projection = _projection()
    table = _table(projection, "metric_definitions_data_quality")
    current_records = []
    for index, desired in enumerate(table.records):
        field_name = next(
            name for name, value in desired.fields.items() if isinstance(value, str)
        )
        existing_fields = dict(desired.fields)
        existing_fields[field_name] = f"old-multi-value-{index}"
        current_records.append(
            _existing_record(
                desired,
                record_id=f"multi-update-{index}",
                fields=existing_fields,
            )
        )
    plan = build_feishu_v2_table_reconciliation_plan(
        table,
        _matching_snapshot(table, records=tuple(current_records)),
    )
    assert plan.update_count == len(table.records)
    return table, plan


def test_planned_update_uses_exact_immutable_values() -> None:
    projection = _projection()
    candidates: dict[str, tuple[FeishuV2ProjectedRecord, str, object]] = {}
    for table in projection.tables:
        for record in table.records:
            for field_name, value in record.fields.items():
                if value is None and "none" not in candidates:
                    candidates["none"] = (record, field_name, value)
                elif value is False and "false" not in candidates:
                    candidates["false"] = (record, field_name, value)
                elif (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and value == 0
                    and "zero" not in candidates
                ):
                    candidates["zero"] = (record, field_name, value)
                elif isinstance(value, str) and "string" not in candidates:
                    candidates["string"] = (record, field_name, value)
                elif (
                    isinstance(value, int)
                    and not isinstance(value, bool)
                    and "integer" not in candidates
                ):
                    candidates["integer"] = (record, field_name, value)
                elif isinstance(value, float) and "float" not in candidates:
                    candidates["float"] = (record, field_name, value)
    assert set(candidates) == {"none", "false", "zero", "string", "integer", "float"}
    for record, field_name, value in candidates.values():
        action = FeishuV2PlannedUpdate(
            "exact-value-record",
            record,
            {field_name: value},
        )
        assert validate_feishu_v2_planned_update(action) is action

    float_record, float_field, float_value = candidates["float"]
    assert isinstance(float_value, float)
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2PlannedUpdate(
            "near-equal-record",
            float_record,
            {float_field: float_value + 0.5e-9},
        )

    one_record = next(
        record
        for table in projection.tables
        for record in table.records
        if record.fields.get("coverage") == 1.0
    )
    with pytest.raises(FeishuSourceValidationError):
        FeishuV2PlannedUpdate(
            "int-float-record",
            one_record,
            {"coverage": 1},
        )


def test_mutated_child_actions_are_revalidated_by_table_and_business_gate() -> None:
    projection, table, table_plan = _two_field_update_plan()
    table_index = next(
        index for index, item in enumerate(projection.tables) if item.table_key == table.table_key
    )
    snapshots = list(_all_matching_snapshots(projection))
    snapshots[table_index] = _matching_snapshot(
        table,
        records=(_existing_record(
            table.records[0],
            fields={
                **table.records[0].fields,
                tuple(table.records[0].fields)[0]: "old-value-0",
                tuple(table.records[0].fields)[1]: "old-value-1",
            },
        ),),
    )
    business_plan = build_feishu_v2_business_reconciliation_plan(
        projection,
        tuple(snapshots),
    )
    base_update = table_plan.planned_updates[0]
    field_names = tuple(base_update.changed_fields)
    mutations = (
        ("blank-id", {"record_id": " "}),
        ("empty-fields", {"changed_fields": MappingProxyType({})}),
        ("invented-field", {"changed_fields": MappingProxyType({"invented": "value"})}),
        (
            "technical-key",
            {
                "changed_fields": MappingProxyType(
                    {"technical_key": base_update.desired_record.managed_key}
                )
            },
        ),
        (
            "wrong-order",
            {
                "changed_fields": MappingProxyType(
                    {
                        field_names[1]: base_update.desired_record.fields[field_names[1]],
                        field_names[0]: base_update.desired_record.fields[field_names[0]],
                    }
                )
            },
        ),
        (
            "wrong-value",
            {
                "changed_fields": MappingProxyType(
                    {
                        field_names[0]: "wrong-value",
                        field_names[1]: base_update.desired_record.fields[field_names[1]],
                    }
                )
            },
        ),
        (
            "forged-desired",
            {
                "desired_record": replace(
                    base_update.desired_record,
                    managed_key=f"ctta:v2:{table.table_key}:{'3' * 64}",
                )
            },
        ),
    )
    for _label, changes in mutations:
        mutated_update = copy(base_update)
        for field_name, value in changes.items():
            object.__setattr__(mutated_update, field_name, value)
        with pytest.raises(FeishuSyncIntegrityError):
            validate_feishu_v2_planned_update(mutated_update)
        mutated_table_plan = copy(table_plan)
        object.__setattr__(mutated_table_plan, "planned_updates", (mutated_update,))
        with pytest.raises(FeishuSyncIntegrityError):
            validate_feishu_v2_table_reconciliation_plan(mutated_table_plan)
        mutated_business_plan = copy(business_plan)
        table_plans = list(business_plan.table_plans)
        table_plans[table_index] = mutated_table_plan
        object.__setattr__(mutated_business_plan, "table_plans", tuple(table_plans))
        with pytest.raises(FeishuSyncIntegrityError):
            require_feishu_v2_reconciliation_safe_to_apply(mutated_business_plan)


def test_planned_create_and_update_action_order_must_be_canonical() -> None:
    projection = _projection()
    create_table = _table(projection, "metric_definitions_data_quality")
    create_plan = build_feishu_v2_table_reconciliation_plan(
        create_table,
        _snapshot(create_table.table_key),
    )
    assert create_plan.create_count >= 3
    for create_action in create_plan.planned_creates:
        assert validate_feishu_v2_planned_create(create_action) is create_action
    validate_feishu_v2_table_reconciliation_plan(create_plan)
    reversed_creates = copy(create_plan)
    object.__setattr__(
        reversed_creates,
        "planned_creates",
        tuple(reversed(create_plan.planned_creates)),
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_table_reconciliation_plan(reversed_creates)
    permuted_creates = copy(create_plan)
    creates = create_plan.planned_creates
    object.__setattr__(
        permuted_creates,
        "planned_creates",
        (creates[0], creates[2], creates[1], *creates[3:]),
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_table_reconciliation_plan(permuted_creates)

    update_table, update_plan = _multi_update_plan()
    assert update_plan.update_count >= 3
    validate_feishu_v2_table_reconciliation_plan(update_plan)
    reversed_updates = copy(update_plan)
    object.__setattr__(
        reversed_updates,
        "planned_updates",
        tuple(reversed(update_plan.planned_updates)),
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_table_reconciliation_plan(reversed_updates)
    prefixed_updates = copy(update_plan)
    updates = update_plan.planned_updates
    object.__setattr__(
        prefixed_updates,
        "planned_updates",
        (updates[0], updates[2], updates[1], *updates[3:]),
    )
    with pytest.raises(FeishuSourceValidationError):
        validate_feishu_v2_table_reconciliation_plan(prefixed_updates)
    assert update_table.table_key == "metric_definitions_data_quality"


def test_existing_numeric_tolerance_and_normal_reconciliation_output_remain_unchanged() -> None:
    projection = _projection()
    metric_table = _table(projection, "metric_definitions_data_quality")
    desired = next(
        record for record in metric_table.records if record.fields.get("coverage") == 1.0
    )
    observed_fields = dict(desired.fields)
    observed_fields["coverage"] = "1.0000000005"
    tolerance_plan = build_feishu_v2_table_reconciliation_plan(
        replace(metric_table, records=(desired,)),
        _matching_snapshot(
            metric_table,
            records=(_existing_record(desired, fields=observed_fields),),
        ),
    )
    assert tolerance_plan.unchanged_count == 1
    assert tolerance_plan.update_count == 0

    safe_plan = build_feishu_v2_business_reconciliation_plan(
        projection,
        _all_matching_snapshots(projection),
    )
    assert validate_feishu_v2_business_reconciliation_plan(safe_plan) == safe_plan
    require_feishu_v2_reconciliation_safe_to_apply(safe_plan)

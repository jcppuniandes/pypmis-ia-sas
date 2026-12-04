"""Persistence ownership and update-policy parity without database mutation."""

from copy import deepcopy

import pytest

from app.modules.maintenance_management.migration_schema import (
    MAINTENANCE_MIGRATION_TABLE_NAMES,
    MUTABLE,
    validate_update,
)


def row(state="DRAFT"):
    return {
        "id": 1, "tenant_id": 2, "project_workspace_id": 3, "version": 1,
        "code": "WO-FROZEN", "description": "Canonical intent", "status": state,
        "created_by": 4, "created_at": "2026-11-29T00:00:00", "updated_by": 4,
        "updated_at": "2026-11-29T00:00:00", "source_hash": "a" * 64,
        "configuration_id": 5, "configuration_hash": "b" * 64,
    }


def successor(previous, state, **fields):
    return previous | {"status": state, "version": previous["version"] + 1, "source_hash": "c" * 64} | fields


def test_twelve_owned_tables_do_not_replace_canonical_asset_or_native_authorities():
    assert len(MAINTENANCE_MIGRATION_TABLE_NAMES) == 12
    assert all(name.startswith("maintenance_") for name in MAINTENANCE_MIGRATION_TABLE_NAMES)
    assert MUTABLE == {"maintenance_work_orders", "maintenance_pm_schedules"}


@pytest.mark.parametrize("table", sorted(MAINTENANCE_MIGRATION_TABLE_NAMES - MUTABLE))
def test_accepted_work_facts_remain_append_only(table):
    before = row()
    with pytest.raises(ValueError, match="APPEND_ONLY"):
        validate_update(table, before, successor(before, "APPROVED"))


@pytest.mark.parametrize("source,destination,fields", [
    ("DRAFT", "APPROVED", {"approved_by": 8, "approved_at": "2026-11-29T01:00:00"}),
    ("APPROVED", "IN_PROGRESS", {"started_by": 9, "started_at": "2026-11-29T02:00:00"}),
    ("IN_PROGRESS", "COMPLETED", {"completed_by": 9, "completed_at": "2026-11-29T03:00:00"}),
    ("COMPLETED", "RETURNED_TO_SERVICE", {"returned_by": 10, "returned_at": "2026-11-29T04:00:00"}),
    ("DRAFT", "CANCELLED", {}), ("APPROVED", "CANCELLED", {}),
])
def test_work_update_allows_only_declared_lifecycle_and_exact_action_audit(source, destination, fields):
    previous = row(source)
    validate_update("maintenance_work_orders", previous, successor(previous, destination, **fields))


@pytest.mark.parametrize("field,value", [
    ("tenant_id", 77), ("project_workspace_id", 77), ("description", "rewritten"),
    ("code", "renamed"), ("configuration_id", 77), ("configuration_hash", "d" * 64),
    ("created_by", 77), ("created_at", "2026-11-30T00:00:00"),
])
def test_approval_cannot_rewrite_scope_identity_or_prepared_work_intent(field, value):
    previous = row()
    changed = successor(previous, "APPROVED", **{field: value})
    with pytest.raises(ValueError, match="FROZEN_WORK_INTENT"):
        validate_update("maintenance_work_orders", previous, changed)


@pytest.mark.parametrize("source,destination", [
    ("DRAFT", "IN_PROGRESS"), ("APPROVED", "COMPLETED"), ("COMPLETED", "IN_PROGRESS"),
    ("RETURNED_TO_SERVICE", "APPROVED"), ("CANCELLED", "APPROVED"), ("DRAFT", "DRAFT"),
])
def test_out_of_sequence_or_terminal_reopen_is_rejected(source, destination):
    previous = row(source)
    with pytest.raises(ValueError, match="STATE_TRANSITION_INVALID"):
        validate_update("maintenance_work_orders", previous, successor(previous, destination))


def test_consecutive_version_and_schedule_approval_only():
    previous = row()
    validate_update("maintenance_pm_schedules", previous, successor(previous, "APPROVED"))
    with pytest.raises(ValueError, match="CONSECUTIVE_VERSION"):
        validate_update("maintenance_work_orders", previous, previous | {"status": "APPROVED"})
    approved = successor(previous, "APPROVED")
    with pytest.raises(ValueError, match="STATE_TRANSITION_INVALID"):
        validate_update("maintenance_pm_schedules", approved, successor(approved, "IN_PROGRESS"))
    unchanged = deepcopy(previous)
    with pytest.raises(ValueError, match="STATE_TRANSITION_INVALID"):
        validate_update("maintenance_pm_schedules", previous, unchanged)

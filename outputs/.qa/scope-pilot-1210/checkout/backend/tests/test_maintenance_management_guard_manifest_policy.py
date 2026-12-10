"""O4B frozen migration and ORM-listener contracts, without database writes."""

import hashlib
import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import event

from app.modules.maintenance_management.migration_schema import (
    MAINTENANCE_MIGRATION_TABLE_NAMES,
    _delete,
    _insert,
    _update,
    validate_update,
)
from app.modules.maintenance_management.models import MODELS

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "backend/alembic/versions/20261129_0084_maintenance_management.py"


@pytest.mark.parametrize("model", MODELS)
def test_every_owned_model_installs_guards_and_named_foreign_keys(model):
    assert event.contains(model, "before_insert", _insert)
    assert event.contains(model, "before_update", _update)
    assert event.contains(model, "before_delete", _delete)
    assert all(constraint.name.startswith("fk_mm_") for constraint in model.__table__.foreign_key_constraints)


def test_delete_policy_rejects_without_opening_a_database():
    with pytest.raises(ValueError, match="MAINTENANCE_FACT_DELETE_FORBIDDEN"):
        _delete()


@pytest.mark.parametrize("table", ["maintenance_work_orders", "maintenance_pm_schedules"])
def test_status_only_approval_keeps_content_hash_but_advances_version(table):
    # Shared O4A hashing excludes status and approval audit. A version change,
    # not a fabricated content change, distinguishes this explicit decision.
    old = {"id": 1, "status": "DRAFT", "version": 1, "source_hash": "a" * 64}
    new = old | {"status": "APPROVED", "version": 2, "approved_by": 2, "approved_at": "2026-12-04"}
    validate_update(table, old, new)


def test_frozen_ddl_matches_manifest_and_exact_additive_ownership():
    spec = importlib.util.spec_from_file_location("o4b_manifest_test", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ddl = MIGRATION.with_suffix(".sql").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(ddl).hexdigest() == module.DDL_SHA256
    assert module.revision == "20261129_0084" and module.down_revision == "20261124_0083"
    assert set(module.TABLES) == MAINTENANCE_MIGRATION_TABLE_NAMES
    assert ddl.decode().count("CREATE TABLE maintenance_") == 12


def test_sql_fact_guards_do_not_mutate_existing_native_authorities():
    ddl = MIGRATION.with_suffix(".sql").read_text("utf-8")
    assert ddl.count("CREATE TRIGGER tr_o4b_record_guard ") == 12
    assert "O4B append-only fact is immutable" in ddl
    assert "O4B facts cannot be deleted" in ddl
    assert "ALTER TABLE asset_" not in ddl and "DELETE FROM " not in ddl
    assert "INSERT INTO " not in ddl and "UPDATE asset_" not in ddl


def test_empty_only_downgrade_preflights_all_facts_before_any_drop():
    source = MIGRATION.read_text("utf-8").split("def downgrade():", 1)[1]
    assert source.index("LOCK TABLE") < source.index("populated =") < source.index("if populated:")
    assert source.index("if populated:") < source.index("op.drop_table")
    assert "CASCADE" not in source

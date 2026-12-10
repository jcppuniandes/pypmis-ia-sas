"""Adversarial O4A assertions for an already governed literal PostgreSQL fixture.

Nothing connects at import, provisions fixtures, creates facts, or resets data.
Every adversarial statement must fail; even an unexpected success is rolled back.
Callers create assets/operations/CMMS through their normal governed HTTP helpers.
"""

import importlib.util
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import insert, literal, select, text
from sqlalchemy.exc import DBAPIError
from tests.asset_information_release_fixture import assert_database, native_signatures

from app.modules.asset_information import migration_schema as policy


def _engine(f):
    assert_database(f.db)
    assert f.project_workspace_id != 14 and f.legacy_project_id != 14
    return f.db.get_bind()


def _one(f, query, parameters=None):
    with _engine(f).connect() as connection:
        return connection.execute(text(query), parameters or {}).mappings().one()


def _owned_signatures(f):
    with _engine(f).connect() as connection:
        return {
            table: connection.scalar(
                text(f"SELECT md5(coalesce(string_agg(to_jsonb(t)::text,',' ORDER BY id),'')) FROM {table} t")
            )
            for table in sorted(policy.ASSET_MIGRATION_TABLE_NAMES)
        }


@contextmanager
def _facts_unchanged(f):
    native_before, owned_before = native_signatures(f), _owned_signatures(f)
    try:
        yield
    finally:
        assert native_signatures(f) == native_before, "Adversarial SQL changed native authority"
        assert _owned_signatures(f) == owned_before, "Adversarial SQL changed governed O4A facts"


def reject_sql(f, statement, parameters=None, *, message):
    """Run one expected failure with unconditional rollback on unexpected success."""
    with pytest.raises(DBAPIError, match=message):
        with _engine(f).begin() as connection:
            connection.execute(text("SET LOCAL lock_timeout='5s'"))
            connection.execute(statement if not isinstance(statement, str) else text(statement), parameters or {})
            # Exercise deferred completeness constraints before declaring success.
            connection.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
            pytest.fail("PostgreSQL accepted an adversarial O4A mutation")


def _clone_insert(table_name, identity, **overrides):
    """One INSERT SELECT expected to fail; no successful setup DML is needed."""
    table = policy.MODEL_BY_TABLE[table_name].__table__
    columns = [column for column in table.columns if column.name != "id"]
    expressions = [
        literal(overrides[column.name], type_=column.type) if column.name in overrides else column for column in columns
    ]
    return insert(table).from_select(
        [column.name for column in columns], select(*expressions).where(table.c.id == identity)
    )


def _history_id(f):
    return _one(f, "SELECT id FROM asset_history WHERE tenant_id=:tenant ORDER BY id LIMIT 1", {"tenant": f.tenant_id})[
        "id"
    ]


def _version(f):
    assert getattr(f, "active_asset", None), "Root must call activate_asset(f) first"
    return _one(
        f,
        "SELECT v.* FROM asset_versions v JOIN asset_equipment a ON a.current_version_id=v.id "
        "WHERE a.id=:asset AND a.tenant_id=:tenant",
        {"asset": f.active_asset["id"], "tenant": f.tenant_id},
    )


def assert_history_immutable(f):
    identity = _history_id(f)
    with _facts_unchanged(f):
        reject_sql(
            f,
            "UPDATE asset_history SET reason='adversarial rewrite', version=version+1 WHERE id=:id",
            {"id": identity},
            message="O4A append-only fact is immutable",
        )
        reject_sql(
            f, "DELETE FROM asset_history WHERE id=:id", {"id": identity}, message="O4A history cannot be deleted"
        )


def assert_asset_version_immutable(f):
    version = _version(f)
    with _facts_unchanged(f):
        reject_sql(
            f,
            "UPDATE asset_versions SET technical_snapshot='{}'::json, version=version+1 WHERE id=:id",
            {"id": version["id"]},
            message="O4A append-only fact is immutable",
        )
        reject_sql(
            f, "DELETE FROM asset_versions WHERE id=:id", {"id": version["id"]}, message="O4A history cannot be deleted"
        )


def assert_published_class_pin(f):
    """Check the exact adopted class pin and published schema immutability."""
    version = _version(f)
    cls = _one(f, "SELECT * FROM asset_classes WHERE id=:id", {"id": f.asset_class["id"]})
    assert cls["status"] == "PUBLISHED"
    assert version["class_snapshot"]["class"]["id"] == cls["id"]
    assert version["class_snapshot"]["class"]["version"] == cls["version"]
    assert version["class_snapshot"]["class"]["source_hash"] == cls["source_hash"]
    attribute = _one(
        f,
        "SELECT id FROM asset_class_attribute_definitions WHERE asset_class_id=:id ORDER BY id LIMIT 1",
        {"id": cls["id"]},
    )
    with _facts_unchanged(f):
        reject_sql(
            f,
            "UPDATE asset_classes SET title='adversarial class rewrite', version=version+1 WHERE id=:id",
            {"id": cls["id"]},
            message="O4A terminal fact is immutable",
        )
        reject_sql(
            f,
            "UPDATE asset_class_attribute_definitions SET title='adversarial schema rewrite', version=version+1 WHERE id=:id",
            {"id": attribute["id"]},
            message="O4A published parent definitions are frozen",
        )


def assert_draft_operational_profile_rejected(f, draft_profile):
    """Caller supplies a real same-tenant draft profile created through the API."""
    draft_id = draft_profile["id"] if isinstance(draft_profile, dict) else draft_profile
    draft = _one(f, "SELECT * FROM admin_configurations WHERE id=:id", {"id": draft_id})
    assert draft["tenant_id"] == f.tenant_id
    assert draft["kind"] == "asset_information_profile" and draft["status"] == "draft"
    assert getattr(f, "asset_assessment", None), "Root must call activate_asset(f) first"
    with _facts_unchanged(f):
        reject_sql(
            f,
            _clone_insert(
                "asset_readiness_assessments",
                f.asset_assessment["id"],
                configuration_id=draft_id,
                configuration_hash=draft["content_hash"],
            ),
            message="O4A published governance profile pin invalid",
        )
        reject_sql(
            f,
            _clone_insert(
                "asset_history",
                _history_id(f),
                configuration_id=draft_id,
                configuration_hash=draft["content_hash"],
                entity_type="AssetEquipment",
                entity_id=f.active_asset["id"],
                project_workspace_id=f.project_workspace_id,
            ),
            message="O4A published governance profile pin invalid",
        )


def assert_stable_pointer_clearing_rejected(f):
    assert getattr(f, "active_asset", None), "Root must call activate_asset(f) first"
    cases = (("asset_equipment", f.active_asset["id"]), ("asset_functional_locations", f.asset_location["id"]))
    with _facts_unchanged(f):
        for table, identity in cases:
            changed_hash = sha256(f"adversarial-pointer-{table}-{identity}".encode()).hexdigest()
            reject_sql(
                f,
                f"UPDATE {table} SET current_version_id=NULL, version=version+1, source_hash=:hash WHERE id=:id",
                {"id": identity, "hash": changed_hash},
                message="O4A stable version pointer cannot be cleared",
            )


def assert_cross_scope_foreign_keys_rejected(f):
    assert getattr(f, "asset_assessment", None), "Root must call activate_asset(f) first"
    other_workspace = f.workspaces["other_project"].id
    foreign_user = f.users["foreign"].id
    assert other_workspace != f.project_workspace_id
    assert f.users["foreign"].tenant_id != f.tenant_id
    with _facts_unchanged(f):
        reject_sql(
            f,
            _clone_insert("asset_history", _history_id(f), created_by=foreign_user),
            message="O4A parent tenant or workspace mismatch",
        )
        reject_sql(
            f,
            _clone_insert(
                "asset_readiness_assessments", f.asset_assessment["id"], project_workspace_id=other_workspace
            ),
            message="O4A parent tenant or workspace mismatch",
        )


def assert_operations_acceptance_immutable(f):
    assert getattr(f, "operations_acceptance", None), "Root must call prepare_operations(f) first"
    with _facts_unchanged(f):
        reject_sql(
            f,
            "UPDATE operations_acceptances SET to_party='adversarial owner', version=version+1 WHERE id=:id",
            {"id": f.operations_acceptance["id"]},
            message="O4A append-only fact is immutable",
        )


def assert_cmms_immutability(f):
    assert getattr(f, "cmms_package", None) and getattr(f, "cmms_adoption", None), (
        "Root must call prepare_cmms(f) first"
    )
    with _facts_unchanged(f):
        reject_sql(
            f,
            "UPDATE cmms_activation_decisions SET external_system_reference='adversarial overwrite', version=version+1 WHERE id=:id",
            {"id": f.cmms_adoption["id"]},
            message="O4A append-only fact is immutable",
        )
        reject_sql(
            f,
            "UPDATE cmms_handover_packages SET frozen_snapshot='{}'::json, status='SUPERSEDED', version=version+1 WHERE id=:id",
            {"id": f.cmms_package["id"]},
            message="O4A frozen CMMS snapshot cannot be rewritten",
        )


def assert_populated_downgrade_refused(f):
    """Invoke real 0083 against PG inside a rollback-only Alembic transaction.

    No subprocess can accidentally commit DDL if the refusal regresses. The
    normal refusal is raised before the first DROP and releases its table locks.
    """
    migration_path = Path(__file__).parents[1] / "alembic/versions/20261124_0083_asset_information.py"
    spec = importlib.util.spec_from_file_location("o4a_pg_downgrade_assertion", migration_path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    before_head = _one(f, "SELECT version_num FROM alembic_version")["version_num"]
    # Exercise the 0083 refusal guard, never an actual downgrade of a populated
    # integrated database. At 0084 its additive schema must also be present.
    assert before_head in {"20261124_0083", "20261129_0084"}, before_head
    installed = _one(f, "SELECT to_regclass('maintenance_work_orders') IS NOT NULL AS installed")["installed"]
    assert installed == (before_head == "20261129_0084")
    with _facts_unchanged(f):
        with pytest.raises(RuntimeError, match="Refusing to discard governed O4A facts from"):
            with _engine(f).begin() as connection:
                connection.execute(text("SET LOCAL lock_timeout='5s'"))
                assert connection.scalar(text("SELECT EXISTS (SELECT 1 FROM asset_history)"))
                migration.op = Operations(MigrationContext.configure(connection))
                migration.downgrade()
                pytest.fail("A populated O4A downgrade was accepted")
    assert _one(f, "SELECT version_num FROM alembic_version")["version_num"] == before_head

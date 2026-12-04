"""Pure O4A frozen-DDL and mutation policy contracts; no engine or app fixture.

These tests complement, but do not replace, literal PostgreSQL migration QA.
Run with --noconftest so the repository's database fixtures cannot initialize.
"""

import importlib.util
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable

from app.modules.asset_information import migration_schema as policy
from app.modules.asset_information.infrastructure_models import AssetHistory
from app.modules.asset_information.models import AssetEquipment, FunctionalLocation

MIGRATION_PATH = Path(__file__).parents[1] / "alembic/versions/20261124_0083_asset_information.py"
SQL_PATH = MIGRATION_PATH.with_suffix(".sql")
SPEC = importlib.util.spec_from_file_location("o4a_migration_policy_test", MIGRATION_PATH)
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)
DDL = SQL_PATH.read_bytes().replace(b"\r\n", b"\n")


def statements():
    return [
        re.sub(r"(?m)^--[^\n]*\n?", "", item).strip().rstrip(";")
        for item in DDL.decode().strip().split(MIGRATION.STATEMENT_SEPARATOR)
    ]


def normalized(statement):
    return re.sub(r"\s+", " ", statement).strip().rstrip(";")


def record(**updates):
    return {
        "id": 1,
        "tenant_id": 2,
        "project_workspace_id": 3,
        "version": 1,
        "status": "DRAFT",
        "created_by": 4,
        "created_at": datetime(2026, 11, 24),
        "configuration_id": 5,
        "configuration_hash": "a" * 64,
        "source_hash": "b" * 64,
        **updates,
    }


def test_frozen_revision_checksum_and_exact_owned_inventory():
    assert MIGRATION.revision == "20261124_0083"
    assert MIGRATION.down_revision == "20261122_0082"
    assert sha256(DDL).hexdigest() == MIGRATION.DDL_SHA256
    assert len(MIGRATION.TABLES) == len(set(MIGRATION.TABLES)) == len(policy.MODELS) == 38
    assert set(MIGRATION.TABLES) == policy.ASSET_MIGRATION_TABLE_NAMES
    assert set(re.findall(r"CREATE FUNCTION (\w+)\(\)", DDL.decode())) == set(MIGRATION.FUNCTIONS)
    assert len(MIGRATION.FUNCTIONS) == 11


def test_every_orm_table_index_and_deferred_foreign_key_matches_frozen_postgresql_ddl():
    frozen = {normalized(item) for item in statements()}
    generated = []
    for model in policy.MODELS:
        table = model.__table__
        generated.append(CreateTable(table))
        generated.extend(CreateIndex(index) for index in table.indexes)
        generated.extend(AddConstraint(foreign) for foreign in table.foreign_key_constraints if foreign.use_alter)
        assert all(foreign.name.startswith("fk_o4a_") for foreign in table.foreign_key_constraints)
        assert all(len(foreign.name) <= 63 for foreign in table.foreign_key_constraints)
    expected = {normalized(str(item.compile(dialect=dialect()))) for item in generated}
    actual = {
        item
        for item in frozen
        if item.startswith(("CREATE TABLE ", "CREATE INDEX ", "CREATE UNIQUE INDEX ", "ALTER TABLE "))
    }
    assert expected == actual


def test_migration_only_creates_or_alters_owned_schema_without_backfill_or_native_writes():
    for statement in statements():
        table = re.match(r"(?:CREATE TABLE|ALTER TABLE) (\w+)", statement)
        if table:
            assert table.group(1) in policy.ASSET_MIGRATION_TABLE_NAMES
        assert statement.startswith(
            (
                "CREATE TABLE ",
                "CREATE INDEX ",
                "CREATE UNIQUE INDEX ",
                "ALTER TABLE ",
                "CREATE FUNCTION ",
                "CREATE TRIGGER ",
                "CREATE CONSTRAINT TRIGGER ",
            )
        )
        assert " CASCADE" not in statement
    assert "create_all" not in MIGRATION_PATH.read_text()
    assert "app.modules" not in MIGRATION_PATH.read_text()


def test_every_owned_table_has_a_matching_append_only_and_terminal_guard():
    guarded = re.findall(
        r"CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON (\w+) "
        r"FOR EACH ROW EXECUTE FUNCTION o4a_record_guard\('([^']*)','([^']*)'\)",
        DDL.decode(),
    )
    assert len(guarded) == len(policy.MODELS)
    assert {table for table, _, _ in guarded} == policy.ASSET_MIGRATION_TABLE_NAMES
    assert {table for table, append, _ in guarded if append == "*"} == policy.APPEND_ONLY
    assert {table: set(terminal.split(",")) for table, _, terminal in guarded if terminal} == policy.TERMINAL


def profile_parent(**updates):
    return {
        "id": 5,
        "tenant_id": 2,
        "kind": "asset_information_profile",
        "status": "draft",
        "version": 3,
        "content_hash": "a" * 64,
        **updates,
    }


def profile_history(**updates):
    return AssetHistory(
        **{
            "tenant_id": 2,
            "configuration_id": 5,
            "configuration_hash": "a" * 64,
            "project_workspace_id": None,
            "entity_type": "AdminConfiguration",
            "entity_id": 5,
            "entity_version": 3,
            "new_state": "draft",
            "event_type": "PROFILE_CREATED",
            **updates,
        }
    )


@pytest.mark.parametrize("event", ["PROFILE_CREATED", "PROFILE_UPDATED", "PROFILE_SUCCESSOR_CREATED"])
def test_draft_profiles_can_only_authorize_their_own_exact_administrative_history(event):
    assert policy.configuration_pin_valid(profile_history(event_type=event), profile_parent())


@pytest.mark.parametrize(
    "updates",
    [
        {"entity_type": "AssetCandidate"},
        {"entity_id": 9},
        {"configuration_id": 9},
        {"configuration_hash": "b" * 64},
        {"tenant_id": 9},
        {"project_workspace_id": 3},
        {"entity_version": 2},
        {"new_state": "published"},
        {"event_type": "ASSET_VERSION_ACTIVATED"},
    ],
)
def test_draft_profile_history_exception_cannot_be_used_for_operational_or_mismatched_facts(updates):
    assert not policy.configuration_pin_valid(profile_history(**updates), profile_parent())


@pytest.mark.parametrize(
    "updates",
    [
        {"id": 9},
        {"tenant_id": 9},
        {"kind": "scope_profile"},
        {"content_hash": "b" * 64},
        {"status": "retired"},
    ],
)
def test_administrative_history_still_requires_exact_tenant_kind_hash_and_live_draft(updates):
    assert not policy.configuration_pin_valid(profile_history(), profile_parent(**updates))


@pytest.mark.parametrize("model", [model for model in policy.MODELS if model is not AssetHistory])
def test_every_operational_model_still_requires_a_published_profile(model):
    row = model(tenant_id=2, configuration_id=5, configuration_hash="a" * 64)
    assert not policy.configuration_pin_valid(row, profile_parent())
    assert policy.configuration_pin_valid(row, profile_parent(status="published"))


@pytest.mark.parametrize("table", sorted(policy.APPEND_ONLY))
def test_append_only_facts_reject_even_audit_only_or_noop_updates(table):
    previous = record()
    for current in (dict(previous), {**previous, "version": 2}, {**previous, "source_hash": "c" * 64}):
        with pytest.raises(ValueError, match="APPEND_ONLY"):
            policy.validate_update(table, previous, current)


@pytest.mark.parametrize("field", sorted(policy.IDENTITY_FIELDS))
def test_canonical_scope_authorship_and_profile_pins_cannot_be_rewritten(field):
    previous = record()
    with pytest.raises(ValueError, match="CANONICAL_IDENTITY_IMMUTABLE"):
        policy.validate_update("asset_candidates", previous, {**previous, field: "rewritten", "version": 2})


@pytest.mark.parametrize(
    "table,state", [(table, state) for table, states in policy.TERMINAL.items() for state in sorted(states)]
)
def test_terminal_facts_cannot_be_rewritten_even_with_new_audit_version(table, state):
    previous = record(status=state)
    with pytest.raises(ValueError, match="TERMINAL_RECORD_IMMUTABLE"):
        policy.validate_update(table, previous, {**previous, "version": 2})


@pytest.mark.parametrize(
    "table,transition", [(table, edge) for table, edges in policy.TRANSITIONS.items() for edge in sorted(edges)]
)
def test_explicit_workflow_edges_are_allowed_with_a_consecutive_version(table, transition):
    old, new = transition
    previous = record(status=old, current_version_id=10)
    policy.validate_update(
        table,
        previous,
        {
            **previous,
            "status": new,
            "version": 2,
            "current_version_id": 11 if table in policy.STABLE_IDENTITIES else 10,
        },
    )


@pytest.mark.parametrize("table", sorted(policy.TRANSITIONS))
def test_workflows_reject_unrecognized_state_transitions(table):
    previous = record(status="DRAFT", current_version_id=10)
    with pytest.raises(ValueError, match="STATE_TRANSITION_INVALID"):
        policy.validate_update(table, previous, {**previous, "status": "INVENTED", "version": 2})


def test_approved_location_cannot_revert_to_draft():
    previous = record(status="APPROVED", current_version_id=10)
    with pytest.raises(ValueError, match="STATE_TRANSITION_INVALID"):
        policy.validate_update(
            "asset_functional_locations",
            previous,
            {**previous, "status": "DRAFT", "version": 2, "current_version_id": 11},
        )


@pytest.mark.parametrize("table", sorted(policy.STABLE_IDENTITIES))
def test_stable_identity_initial_pointer_exception_cannot_rewrite_content(table):
    previous = record(current_version_id=None)
    policy.validate_update(table, previous, {**previous, "current_version_id": 7})
    with pytest.raises(ValueError, match="INITIAL_POINTER_ONLY"):
        policy.validate_update(table, previous, {**previous, "current_version_id": 7, "title": "changed"})
    with pytest.raises(ValueError, match="SUCCESSOR_VERSION_POINTER_REQUIRED"):
        policy.validate_update(table, previous, {**previous, "version": 2})


def test_ready_for_cmms_is_only_an_approved_plan_status_transition():
    previous = record(status="APPROVED", task_references=[{"id": 8}])
    policy.validate_update(
        "asset_maintenance_plan_templates", previous, {**previous, "status": "READY_FOR_CMMS", "version": 2}
    )
    with pytest.raises(ValueError, match="READY_STATUS_ONLY"):
        policy.validate_update(
            "asset_maintenance_plan_templates",
            previous,
            {**previous, "status": "READY_FOR_CMMS", "version": 2, "task_references": []},
        )
    with pytest.raises(ValueError, match="TERMINAL_RECORD_IMMUTABLE"):
        policy.validate_update(
            "asset_maintenance_task_templates", previous, {**previous, "status": "READY_FOR_CMMS", "version": 2}
        )


def test_validated_candidate_and_approved_cmms_snapshot_cannot_be_rewritten():
    previous = record(status="VALIDATED", title="validated")
    with pytest.raises(ValueError, match="VALIDATED_CANDIDATE_FROZEN"):
        policy.validate_update(
            "asset_candidates", previous, {**previous, "status": "ACTIVATED", "version": 2, "title": "replaced"}
        )
    previous = record(status="APPROVED", frozen_snapshot={"assets": [1]})
    with pytest.raises(ValueError, match="FROZEN_PACKAGE_SNAPSHOT_IMMUTABLE"):
        policy.validate_update(
            "cmms_handover_packages",
            previous,
            {**previous, "status": "EXPORTED", "version": 2, "frozen_snapshot": {"assets": [2]}},
        )
    with pytest.raises(ValueError, match="FROZEN_PACKAGE_WORKFLOW_ONLY"):
        policy.validate_update("cmms_handover_packages", previous, {**previous, "version": 2})


def pointer_connection(version):
    return SimpleNamespace(
        execute=lambda *_args: SimpleNamespace(mappings=lambda: SimpleNamespace(first=lambda: version))
    )


@pytest.mark.parametrize("model", [AssetEquipment, FunctionalLocation])
def test_stable_pointer_requires_exact_subject_first_revision_and_frozen_metadata(model):
    row = model(id=1, tenant_id=2, project_workspace_id=3, current_version_id=7, status="APPROVED", title="frozen")
    equipment = model is AssetEquipment
    if equipment:
        row.activated_candidate_id = 8
        row.activated_at = datetime(2026, 11, 24, 12, 30, 0, 123450)
    version = {
        "id": 7,
        "tenant_id": 2,
        "project_workspace_id": 3,
        "revision": 1,
        "supersedes_id": None,
        "status": "APPROVED",
        "candidate_id": 8,
        "asset_id" if equipment else "functional_location_id": 1,
    }
    snapshot = {field: getattr(row, field) for field in policy.STABLE_SNAPSHOT_FIELDS[row.__tablename__]}
    if equipment:
        snapshot["activated_at"] = row.activated_at.isoformat()
        version["identity_snapshot"] = snapshot
    else:
        version.update(snapshot)
    connection = pointer_connection(version)
    policy._stable_pointer(connection, row, None)
    version["revision"] = 2
    with pytest.raises(ValueError, match="INITIAL_VERSION_REQUIRED"):
        policy._stable_pointer(connection, row, None)
    version["revision"] = 1
    row.title = "rewritten"
    with pytest.raises(ValueError, match="METADATA_SNAPSHOT_MISMATCH"):
        policy._stable_pointer(connection, row, None)
    row.current_version_id = None
    with pytest.raises(ValueError, match="POINTER_CANNOT_BE_CLEARED"):
        policy._stable_pointer(connection, row, {"current_version_id": 7})


class MigrationConnection:
    def __init__(self, populated=(), engine="postgresql"):
        self.dialect = dialect() if engine == "postgresql" else SimpleNamespace(name=engine)
        self.populated = set(populated)
        self.reads = []
        self.executed = []

    def scalar(self, statement):
        query = str(statement)
        self.reads.append(query)
        if query == "SELECT current_schema()":
            return "o4a_test"
        table = re.fullmatch(r"SELECT EXISTS \(SELECT 1 FROM o4a_test\.(\w+)\)", query).group(1)
        return table in self.populated

    def execute(self, statement, *_args):
        self.executed.append(str(statement))
        return SimpleNamespace(all=lambda: [])


def migration_ops(monkeypatch, connection):
    mutations = []
    monkeypatch.setattr(
        MIGRATION,
        "op",
        SimpleNamespace(
            get_bind=lambda: connection,
            execute=lambda statement: mutations.append(("execute", str(statement))),
            drop_constraint=lambda *args, **kwargs: mutations.append(("drop_constraint", args, kwargs)),
            drop_table=lambda *args, **kwargs: mutations.append(("drop_table", args, kwargs)),
        ),
    )
    return mutations


@pytest.mark.parametrize("table", MIGRATION.TABLES)
def test_downgrade_refuses_any_populated_owned_table_before_any_schema_mutation(monkeypatch, table):
    connection = MigrationConnection([table])
    mutations = migration_ops(monkeypatch, connection)
    with pytest.raises(RuntimeError, match="Refusing to discard governed O4A facts from " + table):
        MIGRATION.downgrade()
    assert mutations == []
    assert len(connection.reads) == len(MIGRATION.TABLES) + 1
    assert len(connection.executed) == 1
    lock = connection.executed[0]
    assert lock.startswith("LOCK TABLE ") and lock.endswith(" IN ACCESS EXCLUSIVE MODE")
    assert all("o4a_test." + name in lock for name in MIGRATION.TABLES)


def test_empty_downgrade_only_removes_owned_functions_and_tables_without_cascade(monkeypatch):
    connection = MigrationConnection()
    mutations = migration_ops(monkeypatch, connection)
    MIGRATION.downgrade()
    assert [item[1][0] for item in mutations if item[0] == "drop_table"] == list(reversed(MIGRATION.TABLES))
    functions = [item[1] for item in mutations if item[0] == "execute"]
    assert functions == [f"DROP FUNCTION o4a_test.{name}()" for name in reversed(MIGRATION.FUNCTIONS)]
    assert all("CASCADE" not in str(item) for item in mutations)


@pytest.mark.parametrize("operation", ["upgrade", "downgrade"])
def test_migrations_refuse_non_postgresql_before_any_mutation(monkeypatch, operation):
    mutations = migration_ops(monkeypatch, MigrationConnection(engine="sqlite"))
    with pytest.raises(RuntimeError, match="require PostgreSQL"):
        getattr(MIGRATION, operation)()
    assert mutations == []


def test_upgrade_verifies_frozen_hash_before_any_ddl_and_executes_exact_literal_statements(monkeypatch):
    mutations = migration_ops(monkeypatch, MigrationConnection())
    expected = MIGRATION.DDL_SHA256
    monkeypatch.setattr(MIGRATION, "DDL_SHA256", "0" * 64)
    with pytest.raises(RuntimeError, match="Frozen O4A migration DDL changed"):
        MIGRATION.upgrade()
    assert mutations == []
    monkeypatch.setattr(MIGRATION, "DDL_SHA256", expected)
    MIGRATION.upgrade()
    assert len(mutations) == len(statements())
    assert all(operation == "execute" for operation, _ in mutations)

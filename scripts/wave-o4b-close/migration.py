"""Real O4B migration round trip on a new isolated database clone only.

The historical Alembic base assumes pre-existing native tables. A pg_dump
snapshot supplies those native facts; no create_all or manual stamp is used.
The populated-source database and the normal application database are never
targets of migration, truncation, deletion or restore.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import DBAPIError

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"
CONTAINER = "pypmis-wave-o4a-validation"
SOURCE_URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"
REVISION = "20261129_0084"
PREVIOUS = "20261124_0083"
MIGRATION = ROOT / "backend/alembic/versions/20261129_0084_maintenance_management.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signatures(connection, tables):
    result = {}
    for table in tables:
        assert re.fullmatch("[a-z_0-9]+", table)
        result[table] = {
            "count": connection.scalar(text(f'SELECT count(*) FROM "{table}"')),
            "md5": connection.scalar(text(
                f"SELECT md5(COALESCE(string_agg(row_to_json(t)::text,'|' ORDER BY row_to_json(t)::text),'')) FROM \"{table}\" t"
            )),
        }
    return result


def module():
    spec = importlib.util.spec_from_file_location("o4b_close_migration", MIGRATION)
    selected = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(selected)
    return selected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert re.fullmatch("[a-z0-9-]+", args.cut)
    out = QA / "migration" / args.cut
    out.mkdir(parents=True, exist_ok=False)
    db_name = "o4b_close_migration_" + datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    assert re.fullmatch("o4b_close_migration_[0-9]{14}", db_name)
    clone_url = SOURCE_URL.rsplit("/", 1)[0] + "/" + db_name
    info = json.loads(subprocess.check_output(["docker", "inspect", CONTAINER], text=True))[0]
    assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o4a-disposable"
    assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "5571"}]
    selected = module()
    ddl = MIGRATION.with_suffix(".sql").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(ddl).hexdigest() == selected.DDL_SHA256
    source = create_engine(SOURCE_URL)
    with source.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        assert connection.scalar(text("SELECT current_database()")) == "o4a"
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == REVISION
        source_counts = {table: connection.scalar(text(f'SELECT count(*) FROM "{table}"')) for table in selected.TABLES}
        connection.rollback()
    dump = out / "isolated-source-snapshot.dump"
    with dump.open("xb") as stream:
        dump_run = subprocess.run(["docker", "exec", CONTAINER, "pg_dump", "-U", "o4a", "-d", "o4a",
                                   "--format=custom", "--no-owner", "--no-privileges"], stdout=stream,
                                  stderr=subprocess.PIPE, check=False)
    (out / "dump.log").write_bytes(dump_run.stderr)
    assert dump_run.returncode == 0, dump_run.stderr.decode(errors="replace")
    with source.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        assert connection.scalar(text("SELECT 1 FROM pg_database WHERE datname=:name"), {"name": db_name}) is None
        connection.execute(text(f'CREATE DATABASE "{db_name}" OWNER o4a'))
    with dump.open("rb") as stream:
        restore = subprocess.run(["docker", "exec", "-i", CONTAINER, "pg_restore", "-U", "o4a", "-d", db_name,
                                  "--no-owner", "--no-privileges", "--exit-on-error"], stdin=stream,
                                 capture_output=True, check=False)
    (out / "restore.log").write_bytes(restore.stdout + restore.stderr)
    assert restore.returncode == 0, restore.stderr.decode(errors="replace")
    clone = create_engine(clone_url)
    checks = []
    with clone.connect() as connection:
        transaction = connection.begin()
        assert connection.scalar(text("SELECT current_database()")) == db_name
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == REVISION
        tables = connection.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")).all()
        native_names = [table for table in tables if table not in {*selected.TABLES, "alembic_version"}]
        prior = signatures(connection, native_names)
        populated = {table: connection.scalar(text(f'SELECT count(*) FROM "{table}"')) for table in selected.TABLES}
        assert any(populated.values()), "Need actual populated maintenance facts for refusal evidence"
        copied_request = connection.scalar(text("SELECT to_jsonb(r) FROM maintenance_requests r ORDER BY id LIMIT 1"))
        copied_meter = connection.scalar(text("SELECT to_jsonb(r) FROM maintenance_meter_readings r ORDER BY id LIMIT 1"))
        assert copied_request is not None and copied_meter is not None
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        selected.op = Operations(MigrationContext.configure(connection))
        observed_sql = []

        def observe(_connection, _cursor, statement, _parameters, _context, _many):
            observed_sql.append(statement)

        event.listen(clone, "before_cursor_execute", observe)
        try:
            selected.downgrade()
        except RuntimeError as error:
            assert "Refusing to discard governed O4B facts" in str(error)
            refusal = str(error)
        else:
            raise AssertionError("Populated downgrade did not refuse")
        finally:
            event.remove(clone, "before_cursor_execute", observe)
        assert not any(re.match(r"\s*(CREATE|ALTER|DROP|TRUNCATE|DELETE|UPDATE|INSERT)\b", sql, re.IGNORECASE)
                       for sql in observed_sql)
        checks.append({"check": "populated downgrade refused before DDL", "status": "PASS",
                       "refusal": refusal, "statements": observed_sql})
        transaction.rollback()
    # Only the explicitly created clone is emptied; all twelve owned tables are
    # listed, and no native table may point into them.
    with clone.begin() as connection:
        assert connection.scalar(text("SELECT current_database()")) == db_name
        assert not connection.scalar(text(
            "SELECT count(*) FROM pg_constraint c JOIN pg_class child ON child.oid=c.conrelid "
            "JOIN pg_class parent ON parent.oid=c.confrelid WHERE c.contype='f' "
            "AND parent.relname=ANY(:owned) AND NOT child.relname=ANY(:owned)"
        ), {"owned": selected.TABLES})
        quote = connection.dialect.identifier_preparer.quote
        connection.execute(text("TRUNCATE TABLE " + ", ".join(quote(table) for table in selected.TABLES)))
        assert prior == signatures(connection, prior)
    env = os.environ | {"DATABASE_URL": clone_url, "AUTO_CREATE_SCHEMA": "false", "SEED_DEMO_DATA": "false"}
    stages = [("downgrade", PREVIOUS), ("upgrade", REVISION), ("downgrade", PREVIOUS), ("upgrade", REVISION)]
    for number, (action, revision) in enumerate(stages, 1):
        run = subprocess.run([sys.executable, "-m", "alembic", action, revision], cwd=ROOT / "backend", env=env,
                             capture_output=True, text=True, check=False)
        (out / f"{number}-{action}.log").write_text(run.stdout + run.stderr, encoding="utf-8")
        assert run.returncode == 0, run.stderr[-8000:]
        with clone.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == revision
            assert prior == signatures(connection, prior)
            count = connection.scalar(text("SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename=ANY(:owned)"),
                                      {"owned": selected.TABLES})
            assert count == (0 if action == "downgrade" else 12)
            if action == "upgrade":
                fks = connection.execute(text(
                    "SELECT count(*),bool_and(c.convalidated) FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid "
                    "WHERE c.contype='f' AND t.relname=ANY(:owned)"
                ), {"owned": selected.TABLES}).one()
                triggers = connection.scalar(text("SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgname='tr_o4b_record_guard'"))
                assert fks[0] > 0 and fks[1] is True and triggers == 12
            else:
                fks, triggers = (0, True), 0
        checks.append({"check": action, "status": "PASS", "revision": revision, "owned_tables": count,
                       "validated_foreign_keys": fks[0], "guard_triggers": triggers, "prior_signatures_match": True})
    # Exercise the installed guards with real canonical references retained in
    # the clone, never by weakening constraints or using the normal database.
    sql_checks = []
    with clone.connect() as connection:
        transaction = connection.begin()
        statement = "INSERT INTO maintenance_requests SELECT (jsonb_populate_record(NULL::maintenance_requests,CAST(:payload AS jsonb))).*"
        connection.execute(text(statement), {"payload": json.dumps(copied_request)})
        assert connection.scalar(text("SELECT count(*) FROM maintenance_requests")) == 1
        wrong_workspace = connection.scalar(text(
            "SELECT id FROM enterprise_workspaces WHERE tenant_id=:tenant AND workspace_type_code='project' AND id<>:workspace ORDER BY id LIMIT 1"
        ), {"tenant": copied_request["tenant_id"], "workspace": copied_request["project_workspace_id"]})
        wrong_tenant = connection.scalar(text("SELECT id FROM tenants WHERE id<>:tenant ORDER BY id LIMIT 1"),
                                         {"tenant": copied_request["tenant_id"]})
        assert wrong_workspace is not None and wrong_tenant is not None
        bad_location = json.loads(json.dumps(copied_request))
        bad_location["subject_snapshot"]["location"]["source_hash"] = "f" * 64
        cases = [
            ("tenant scope", statement, {"payload": json.dumps(copied_request | {"tenant_id": wrong_tenant})}, "active canonical project"),
            ("workspace scope", statement, {"payload": json.dumps(copied_request | {"project_workspace_id": wrong_workspace})}, "parent tenant/workspace mismatch"),
            ("published configuration pin", statement, {"payload": json.dumps(copied_request | {"configuration_hash": "f" * 64})}, "published o4a profile provenance pin"),
            ("current location pin", statement, {"payload": json.dumps(bad_location)}, "approved location subject pin"),
            ("exact source hash shape", statement, {"payload": json.dumps(copied_request | {"source_hash": "short"})}, "exact hashes"),
            ("append-only accepted request", "UPDATE maintenance_requests SET description='forbidden rewrite' WHERE id=:id", {"id": copied_request["id"]}, "append-only"),
            ("accepted fact deletion", "DELETE FROM maintenance_requests WHERE id=:id", {"id": copied_request["id"]}, "cannot be deleted"),
            ("non-finite meter", "INSERT INTO maintenance_meter_readings SELECT (jsonb_populate_record(NULL::maintenance_meter_readings,CAST(:payload AS jsonb))).*",
             {"payload": json.dumps(copied_meter | {"reading_value": "NaN"})}, "finite physical"),
        ]
        for label, query, parameters, expected in cases:
            savepoint = connection.begin_nested()
            try:
                connection.execute(text(query), parameters)
            except DBAPIError as error:
                assert expected in str(error).lower(), str(error)
                sql_checks.append({"check": label, "status": "PASS", "expected_guard": expected,
                                   "retained_mutation": False})
            else:
                raise AssertionError("SQL fact guard did not reject " + label)
            finally:
                savepoint.rollback()
        transaction.rollback()
    with clone.connect() as connection:
        assert all(connection.scalar(text(f'SELECT count(*) FROM "{table}"')) == 0 for table in selected.TABLES)
        assert prior == signatures(connection, prior)
    with source.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        original_head_after = connection.scalar(text("SELECT version_num FROM alembic_version"))
        assert original_head_after == REVISION
        connection.rollback()
    proof = {"status": "PASS", "observed_at_utc": datetime.now(UTC).isoformat(), "source_database": "o4a@127.0.0.1:5571",
             "validation_database": db_name, "port": 5571, "normal_database_used": False,
             "fixture_origin": "Consistent read-only pg_dump snapshot of the existing synthetic O4A/O4B isolated chain; twelve O4B tables emptied only in the new clone after proving populated downgrade refusal.",
             "source_counts_at_capture": source_counts, "populated_clone_counts": populated,
             "prior_native_tables": len(prior), "prior_native_signatures": prior,
             "source_head_preserved": original_head_after, "effective_clone_head": REVISION,
             "migration_py_sha256": sha(MIGRATION), "ddl_sha256": hashlib.sha256(ddl).hexdigest(),
             "snapshot_sha256": sha(dump), "create_all_used": False, "manual_stamp_used": False,
             "checks": checks, "sql_guard_checks": sql_checks, "all_sql_attempts_rolled_back": True}
    with (out / "result.json").open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, indent=2)
    print(json.dumps({key: value for key, value in proof.items() if key not in
                      {"prior_native_signatures", "checks", "source_counts_at_capture", "populated_clone_counts"}}), flush=True)


if __name__ == "__main__":
    main()

"""Empty O4B round trip on the literal isolated DB, retaining all prior facts."""

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-20261129/migration"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"
MIGRATION = ROOT / "backend/alembic/versions/20261129_0084_maintenance_management.py"


def signatures(connection, tables):
    return {table: connection.scalar(text(
        f"SELECT md5(COALESCE(string_agg(row_to_json(t)::text,'|' ORDER BY row_to_json(t)::text),'')) FROM \"{table}\" t"
    )) for table in tables}


def main():
    global QA
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", default="migration")
    args = parser.parse_args()
    assert args.cut.replace("-", "").isalnum()
    QA = QA.parent / args.cut
    info = json.loads(subprocess.check_output(["docker", "inspect", "pypmis-wave-o4a-validation"], text=True))[0]
    assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o4a-disposable"
    assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "5571"}]
    QA.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location("o4b_migration", MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine(URL)
    with engine.connect() as connection:
        head = connection.scalar(text("SELECT version_num FROM alembic_version"))
        assert head in {"20261124_0083", "20261129_0084"}
        if head == "20261129_0084":
            assert all(connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0 for table in migration.TABLES)
        tables = connection.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname='public'")).all()
        before = signatures(connection, [t for t in tables if t not in {"alembic_version", *migration.TABLES}])
    env = os.environ | {"DATABASE_URL": URL, "AUTO_CREATE_SCHEMA": "false", "SEED_DEMO_DATA": "false"}
    checks = []
    steps = [("upgrade", "20261129_0084"), ("downgrade", "20261124_0083"), ("upgrade", "20261129_0084")]
    if head == "20261129_0084":
        steps.insert(0, ("downgrade", "20261124_0083"))
    for index, (action, revision) in enumerate(steps, 1):
        result = subprocess.run([sys.executable, "-m", "alembic", action, revision], cwd=ROOT / "backend",
                                env=env, capture_output=True, text=True, check=False)
        (QA / f"{index}-{action}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        assert result.returncode == 0, result.stderr[-6000:]
        with engine.connect() as connection:
            assert before == signatures(connection, before)
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == revision
            count = connection.scalar(text("SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename=ANY(:tables)"),
                                      {"tables": migration.TABLES})
            assert count == (0 if action == "downgrade" else 12)
        checks.append({"action": action, "revision": revision, "tables": count, "prior_facts_unchanged": True})
    proof = {"status": "PASS", "checks": checks, "isolated_port": 5571, "ordinary_database_used": False,
             "prior_table_signatures": before, "ddl_sha256": hashlib.sha256(MIGRATION.with_suffix(".sql").read_bytes()).hexdigest()}
    (QA / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in proof.items() if k != "prior_table_signatures"}))


if __name__ == "__main__":
    main()

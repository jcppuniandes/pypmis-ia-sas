"""O4A real empty upgrade/downgrade/upgrade on the literal isolated database."""

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124/migration"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"
REVISION = "20261124_0083"
PREVIOUS = "20261122_0082"
MIGRATION = ROOT / "backend/alembic/versions/20261124_0083_asset_information.py"


def main():
    global QA
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", default="migration")
    args = parser.parse_args()
    assert Path(args.cut).name == args.cut and args.cut not in {"", ".", ".."}
    QA = QA.parent / args.cut
    info = json.loads(subprocess.check_output(["docker", "inspect", "pypmis-wave-o4a-validation"], text=True))[0]
    assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o4a-disposable"
    assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "5571"}]
    QA.mkdir(parents=True, exist_ok=True)
    assert not (QA / "round-trip.json").exists(), "Preserve earlier migration evidence"
    spec = importlib.util.spec_from_file_location("o4a_migration", MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine(URL)
    with engine.connect() as db:
        before = db.scalar(text("SELECT version_num FROM alembic_version"))
        assert before in {PREVIOUS, REVISION}
        if before == REVISION:
            assert all(db.scalar(text(f"SELECT count(*) FROM {table}")) == 0 for table in migration.TABLES), (
                "Never downgrade populated governed facts"
            )
        native_tables = db.scalars(text(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY 1"
        )).all()
        native = {table: db.scalar(text(f'SELECT count(*) FROM "{table}"')) for table in native_tables
                  if table not in {*migration.TABLES, "alembic_version"}}
    env = os.environ | {"DATABASE_URL": URL, "AUTO_CREATE_SCHEMA": "false", "SEED_DEMO_DATA": "false"}
    results = []
    for index, (direction, revision) in enumerate((("upgrade", REVISION), ("downgrade", PREVIOUS),
                                                  ("upgrade", REVISION)), 1):
        done = subprocess.run([sys.executable, "-m", "alembic", direction, revision], cwd=ROOT / "backend", env=env,
                              capture_output=True, text=True, check=False)
        (QA / f"{index}-{direction}.log").write_text(done.stdout + done.stderr, encoding="utf-8")
        assert done.returncode == 0, done.stderr[-6000:]
        with engine.connect() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == revision
            tables = set(db.scalars(text(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
            )).all()).intersection(migration.TABLES)
            assert len(tables) == (0 if direction == "downgrade" else 38)
            assert all(db.scalar(text(f"SELECT count(*) FROM {table}")) == 0 for table in tables)
            assert native == {table: db.scalar(text(f'SELECT count(*) FROM "{table}"')) for table in native}
            triggers = db.scalar(text(
                "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgname LIKE 'tr_o4a_%'"
            ))
        results.append({"direction": direction, "revision": revision, "owned_tables": len(tables),
                        "guard_triggers": triggers, "native_table_counts_preserved": True, "status": "PASS"})
    proof = {"status": "PASS", "database": "o4a@127.0.0.1:5571/o4a", "ordinary_database_used": False,
             "observed_at": datetime.now(UTC).isoformat(), "empty_round_trip": results,
             "migration_py_sha256": hashlib.sha256(MIGRATION.read_bytes()).hexdigest(),
             "migration_sql_sha256": hashlib.sha256(MIGRATION.with_suffix(".sql").read_bytes()).hexdigest()}
    with (QA / "round-trip.json").open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, indent=2)
    print(json.dumps(proof), flush=True)


if __name__ == "__main__":
    main()

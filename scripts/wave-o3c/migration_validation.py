"""Actual empty PostgreSQL round trip, guarded by literal O3C container identity."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o3c-20261122/migration"
URL = "postgresql+psycopg://o3c:o3c@127.0.0.1:5569/o3c"
REVISION = "20261122_0082"


def main():
    global QA
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", default="migration")
    args = parser.parse_args()
    assert Path(args.cut).name == args.cut
    QA = QA.parent / args.cut
    info = json.loads(
        subprocess.check_output(
            ["docker", "inspect", "pypmis-wave-o3c-validation"], text=True
        )
    )[0]
    assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o3c-disposable"
    assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [
        {"HostIp": "127.0.0.1", "HostPort": "5569"}
    ]
    QA.mkdir(parents=True, exist_ok=True)
    assert not (QA / "round-trip.json").exists(), (
        "Preserve the original migration validation"
    )
    engine = create_engine(URL)
    env = os.environ | {
        "DATABASE_URL": URL,
        "AUTO_CREATE_SCHEMA": "false",
        "SEED_DEMO_DATA": "false",
    }
    with engine.connect() as db:
        before = db.scalar(text("SELECT version_num FROM alembic_version"))
        assert before in {"20261120_0081", REVISION}
        if before == REVISION:
            import importlib.util

            spec = importlib.util.spec_from_file_location(
                "o3c_frozen_revision",
                ROOT / "backend/alembic/versions/20261122_0082_systems_completion.py",
            )
            migration = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(migration)
            assert all(
                db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
                for table in migration.TABLES
            ), "Never downgrade a populated governed database"
    results = []
    for index, (direction, revision) in enumerate(
        (("upgrade", REVISION), ("downgrade", "20261120_0081"), ("upgrade", REVISION)),
        1,
    ):
        completed = subprocess.run(
            [sys.executable, "-m", "alembic", direction, revision],
            cwd=ROOT / "backend",
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        (QA / f"{index}-{direction}.log").write_text(
            completed.stdout + completed.stderr, encoding="utf-8"
        )
        assert completed.returncode == 0, completed.stderr[-4000:]
        with engine.connect() as db:
            actual = db.scalar(text("SELECT version_num FROM alembic_version"))
            assert actual == revision
            tables = (
                db.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND (table_name LIKE 'completion_%' OR table_name LIKE 'commissioning_%' OR table_name LIKE 'precommissioning_%' OR table_name LIKE 'turnover_%' OR table_name IN ('mechanical_completion_certificates','ready_for_commissioning_certificates','ready_for_startup_certificates','energization_authorizations','energization_events','startup_events')) ORDER BY 1"
                    )
                )
                .scalars()
                .all()
            )
            assert len(tables) == (0 if direction == "downgrade" else 34)
            triggers = db.execute(
                text(
                    "SELECT DISTINCT event_object_table,trigger_name FROM information_schema.triggers WHERE trigger_name LIKE 'tr_o3c_%' ORDER BY 1,2"
                )
            ).all()
            assert len(triggers) == (0 if direction == "downgrade" else 37)
            if direction == "upgrade":
                assert all(
                    db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
                    for table in tables
                )
        results.append(
            {
                "direction": direction,
                "revision": actual,
                "owned_tables": len(tables),
                "guard_triggers": len(triggers),
                "status": "PASS",
            }
        )
    proof = {
        "status": "PASS",
        "database": "o3c@127.0.0.1:5569/o3c",
        "ordinary_database_used": False,
        "observed_at": datetime.now(UTC).isoformat(),
        "empty_round_trip": results,
        "migration_py_sha256": hashlib.sha256(
            (
                ROOT / "backend/alembic/versions/20261122_0082_systems_completion.py"
            ).read_bytes()
        ).hexdigest(),
        "migration_sql_sha256": hashlib.sha256(
            (
                ROOT / "backend/alembic/versions/20261122_0082_systems_completion.sql"
            ).read_bytes()
        ).hexdigest(),
    }
    (QA / "round-trip.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(json.dumps(proof), flush=True)


if __name__ == "__main__":
    main()

"""Initialize the literal O3C disposable PostgreSQL through the actual O3B HEAD."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o3c-20261122/database"
NAME = "pypmis-wave-o3c-validation"
URL = "postgresql+psycopg://o3c:o3c@127.0.0.1:5569/o3c"


def run(command, **kwargs):
    result = subprocess.run(
        command,
        cwd=ROOT / "backend",
        capture_output=True,
        text=True,
        check=False,
        **kwargs,
    )
    with (QA / "commands.log").open("a", encoding="utf-8") as log:
        log.write(" ".join(command) + "\n" + result.stdout + result.stderr + "\n")
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:] or result.stdout[-4000:])
    return result.stdout


def main():
    QA.mkdir(parents=True, exist_ok=True)
    # docker run refuses an existing name. Never replace a database or use a broad cleanup.
    run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            NAME,
            "--label",
            "pypmis.scope=wave-o3c-disposable",
            "-e",
            "POSTGRES_DB=o3c",
            "-e",
            "POSTGRES_USER=o3c",
            "-e",
            "POSTGRES_PASSWORD=o3c",
            "-p",
            "127.0.0.1:5569:5432",
            "postgres:16-alpine",
        ]
    )
    info = json.loads(run(["docker", "inspect", NAME]))[0]
    assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o3c-disposable"
    assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [
        {"HostIp": "127.0.0.1", "HostPort": "5569"}
    ]
    for _ in range(50):
        try:
            count = run(
                [
                    "docker",
                    "exec",
                    NAME,
                    "psql",
                    "-X",
                    "-At",
                    "-U",
                    "o3c",
                    "-d",
                    "o3c",
                    "-c",
                    "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'",
                ]
            ).strip()
            break
        except RuntimeError:
            time.sleep(0.4)
    else:
        raise RuntimeError("Disposable PostgreSQL did not become ready")
    assert count == "0", "Never bootstrap a populated database"
    run(
        [
            "docker",
            "cp",
            str(ROOT / "backend/tests/fixtures/o2b_close_pre_alembic_postgres.sql"),
            f"{NAME}:/tmp/bootstrap.sql",
        ]
    )
    run(
        [
            "docker",
            "exec",
            NAME,
            "psql",
            "-X",
            "-U",
            "o3c",
            "-d",
            "o3c",
            "-v",
            "ON_ERROR_STOP=1",
            "-f",
            "/tmp/bootstrap.sql",
        ]
    )
    env = os.environ | {
        "DATABASE_URL": URL,
        "AUTO_CREATE_SCHEMA": "false",
        "SEED_DEMO_DATA": "false",
    }
    run([sys.executable, "-m", "alembic", "upgrade", "20261120_0081"], env=env)
    print("O3C disposable PostgreSQL initialized through actual O3B 0081", flush=True)


if __name__ == "__main__":
    main()

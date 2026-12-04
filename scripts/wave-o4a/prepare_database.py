"""Create a new, persistent, literal O4A QA database; never reset an existing one."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124/database"
NAME = "pypmis-wave-o4a-validation"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def run(command, **kwargs):
    result = subprocess.run(command, cwd=ROOT / "backend", capture_output=True, text=True, check=False, **kwargs)
    with (QA / "commands.log").open("a", encoding="utf-8") as log:
        log.write(" ".join(command) + "\n" + result.stdout + result.stderr + "\n")
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:] or result.stdout[-4000:])
    return result.stdout


def main():
    QA.mkdir(parents=True, exist_ok=True)
    # Docker refuses existing names and named volumes persist across restarts.
    # Never remove or replace either resource to rerun this initializer.
    run(["docker", "run", "-d", "--name", NAME, "--label", "pypmis.scope=wave-o4a-disposable",
         "-e", "POSTGRES_DB=o4a", "-e", "POSTGRES_USER=o4a", "-e", "POSTGRES_PASSWORD=o4a",
         "-p", "127.0.0.1:5571:5432", "--mount",
         "type=volume,source=pypmis-wave-o4a-validation-data,target=/var/lib/postgresql/data",
         "postgres:16-alpine"])
    info = json.loads(run(["docker", "inspect", NAME]))[0]
    assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o4a-disposable"
    assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "5571"}]
    for _ in range(50):
        try:
            count = run(["docker", "exec", NAME, "psql", "-X", "-At", "-U", "o4a", "-d", "o4a", "-c",
                         "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'"]).strip()
            break
        except RuntimeError:
            time.sleep(0.4)
    else:
        raise RuntimeError("O4A PostgreSQL did not become ready")
    assert count == "0", "Never bootstrap a populated database"
    run(["docker", "cp", str(ROOT / "backend/tests/fixtures/o2b_close_pre_alembic_postgres.sql"),
         f"{NAME}:/tmp/bootstrap.sql"])
    run(["docker", "exec", NAME, "psql", "-X", "-U", "o4a", "-d", "o4a", "-v", "ON_ERROR_STOP=1", "-f",
         "/tmp/bootstrap.sql"])
    env = os.environ | {"DATABASE_URL": URL, "AUTO_CREATE_SCHEMA": "false", "SEED_DEMO_DATA": "false"}
    run([sys.executable, "-m", "alembic", "upgrade", "20261122_0082"], env=env)
    print("O4A QA PostgreSQL initialized through released O3C 0082", flush=True)


if __name__ == "__main__":
    main()

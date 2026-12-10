"""O4B.CLOSE evidence boundaries and source freeze; never mutates a database."""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"
OUT = ROOT / "outputs/wave-o4b-close-20261204"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"
NODE = Path("C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies/node/bin/node.exe")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sources():
    paths = [*(ROOT / "backend/app").rglob("*.py"), *(ROOT / "backend/tests").glob("*.py"),
             *(ROOT / "frontend/src").rglob("*"), *(ROOT / "frontend/e2e").glob("*maintenance*.ts"),
             *(ROOT / "backend/alembic/versions").glob("*008[234]*")]
    # Validation scripts are frozen separately from artifact authoring so a
    # report layout edit cannot silently invalidate or certify API/UI evidence.
    for name in ("package.json", "pnpm-lock.yaml", "playwright.config.ts", "vite.config.ts"):
        paths.append(ROOT / "frontend" / name)
    paths += [ROOT / "backend/pyproject.toml", ROOT / "backend/alembic.ini"]
    return {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(paths)) if p.is_file()}


def protected():
    before = json.loads((QA / "baseline.json").read_text("utf-8"))["protected_sha256"]
    return {name: {"expected": value, "actual": sha(ROOT / name) if (ROOT / name).is_file() else None}
            for name, value in before.items() if not (ROOT / name).is_file() or sha(ROOT / name) != value}


def assert_isolated():
    data = json.loads(subprocess.check_output(["docker", "inspect", "pypmis-wave-o4a-validation"], text=True))[0]
    assert data["Config"]["Labels"]["pypmis.scope"] == "wave-o4a-disposable"
    assert data["HostConfig"]["PortBindings"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "5571"}]


def freeze(path):
    from sqlalchemy import create_engine, text
    assert_isolated()
    assert not protected(), "Historical sources or approved evidence changed"
    baseline = json.loads((QA / "baseline.json").read_text("utf-8"))
    with create_engine(URL).connect() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        profiles = db.scalars(text("SELECT to_jsonb(c) FROM admin_configurations c WHERE tenant_id IN (5,11) "
                                  "AND status='published' ORDER BY id")).all()
        head = db.scalar(text("SELECT version_num FROM alembic_version"))
        pg = db.scalar(text("SELECT version()"))
    value = {"frozen_at_utc": datetime.now(UTC).isoformat(),
             "base_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
             "historical_baseline_commit": baseline["base_commit"],
             "checkout_status": subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"],
                                                       cwd=ROOT, text=True),
             "database": "o4a@127.0.0.1:5571/o4a", "alembic_head": head, "postgres_version": pg,
             "source_sha256": sources(), "published_profiles": profiles,
             "ordinary_database_used_for_mutations": False, "protected_deltas": protected()}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        json.dump(value, output, ensure_ascii=False, indent=2)
    return value


def assert_freeze(path):
    record = json.loads(Path(path).read_text("utf-8"))
    assert record["source_sha256"] == sources(), "Code or tests changed after freeze"
    assert not protected(), "Approved historical evidence changed"
    return record

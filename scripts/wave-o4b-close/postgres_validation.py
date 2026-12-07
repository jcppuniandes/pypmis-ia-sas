"""Run new CLOSE tests only on the explicitly labelled isolated PostgreSQL."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def source_hashes():
    paths = [*(ROOT / "backend/app").rglob("*.py"), *(ROOT / "backend/tests").glob("*maintenance_close*.py"),
             *(ROOT / "backend/alembic/versions").glob("*0084*"), *(ROOT / "frontend/src").rglob("*")]
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths if p.is_file()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert args.cut.replace("-", "").isalnum()
    target = QA / "postgres" / args.cut
    target.mkdir(parents=True, exist_ok=False)
    info = json.loads(subprocess.check_output(["docker", "inspect", "pypmis-wave-o4a-validation"], text=True))[0]
    assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o4a-disposable"
    assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "5571"}]
    before = source_hashes()
    (target / "source-before.json").write_text(json.dumps(before, indent=2), encoding="utf-8")
    env = os.environ | {"DATABASE_URL": URL, "PYPMIS_TEST_DATABASE_URL": URL, "PYPMIS_O4A_FIXTURE": "disposable-only",
        "PYPMIS_O4B_FIXTURE": "disposable-only", "PYPMIS_O4B_CLOSE_FIXTURE": "disposable-only",
        "AUTO_CREATE_SCHEMA": "false", "SEED_DEMO_DATA": "false", "RATE_LIMIT_ENABLED": "false",
        "MAINTENANCE_CLOSE_CUT": args.cut, "PYPMIS_PYTEST_RUNTIME_DIR": str(target / "runtime"),
        "DOCUMENT_STORAGE_PATH": str(ROOT / "outputs/.qa/wave-o4a-20261124/document-storage")}
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=",
        "tests/test_maintenance_close_release.py", f"--junitxml={target / 'junit.xml'}"],
        cwd=ROOT / "backend", env=env, text=True, capture_output=True, check=False)
    (target / "pytest.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    after = source_hashes()
    counts = {}
    if (target / "junit.xml").exists():
        suites = list(ET.parse(target / "junit.xml").getroot().iter("testsuite"))
        counts = {key: sum(int(row.get(key, 0)) for row in suites) for key in ("tests", "failures", "errors", "skipped")}
    proof = {"status": "PASS" if result.returncode == 0 and before == after and not counts.get("skipped") else "FAIL",
        "observed_at_utc": datetime.now(UTC).isoformat(), "counts": counts, "exit_code": result.returncode,
        "source_unchanged": before == after, "source_sha256": after, "isolated_database": URL,
        "ordinary_database_used": False}
    (target / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in proof.items() if k != "source_sha256"}), flush=True)
    if proof["status"] != "PASS":
        print(result.stdout[-10000:] + result.stderr[-3000:], flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()

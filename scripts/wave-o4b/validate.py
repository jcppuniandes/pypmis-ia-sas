"""Immutable O4B validation cuts; only literal isolated PostgreSQL is allowed."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-20261129"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot():
    paths = [*(ROOT / "backend/app").rglob("*.py"), *(ROOT / "backend/tests").glob("*maintenance_management*.py"),
             *(ROOT / "backend/alembic/versions").glob("*0084*"), *(ROOT / "frontend/src").rglob("*")]
    return {p.relative_to(ROOT).as_posix(): sha(p) for p in paths if p.is_file()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=["policy", "postgres", "regression", "frontend"])
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"[A-Za-z0-9-]+", args.cut)
    target = QA / args.cut
    target.mkdir(parents=True, exist_ok=False)
    env = os.environ | {"DATABASE_URL": URL, "PYPMIS_TEST_DATABASE_URL": URL, "PYPMIS_O4A_FIXTURE": "disposable-only",
        "PYPMIS_O4B_FIXTURE": "disposable-only", "AUTO_CREATE_SCHEMA": "false", "SEED_DEMO_DATA": "false",
        "RATE_LIMIT_ENABLED": "false", "PYPMIS_PYTEST_RUNTIME_DIR": str(target / "runtime"),
        "O4B_CUT": args.cut, "O4B_BROWSER_CREDENTIALS": "explicit-isolated-only",
        "DOCUMENT_STORAGE_PATH": str(QA.parent / "wave-o4a-20261124/document-storage")}
    before = snapshot()
    (target / "source-before.json").write_text(json.dumps(before, indent=2), encoding="utf-8")
    if args.suite == "frontend":
        node = Path("C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies/node/bin/node.exe")
        env["PATH"] = str(node.parent) + os.pathsep + env.get("PATH", "")
        paths = ["src/features/maintenance-management", "src/features/workspace-context/WorkspaceOperationalPage.tsx"]
        commands = [
            ("typescript", [str(node), "node_modules/typescript/bin/tsc", "--noEmit"]),
            ("unit", [str(node), "node_modules/vitest/vitest.mjs", "run", "src/features/maintenance-management", "src/features/workspace-context/WorkspaceOperationalPage.test.tsx", "--reporter=json", f"--outputFile={target / 'unit.json'}"]),
            ("eslint", [str(node), "node_modules/eslint/bin/eslint.js", *paths, "--max-warnings=0"]),
            ("prettier", [str(node), "node_modules/prettier/bin/prettier.cjs", "--check", *paths]),
            ("build", [str(node), "node_modules/vite/bin/vite.js", "build", "--outDir", str(target / "dist")])]
        cwd = ROOT / "frontend"
    else:
        if args.suite == "postgres":
            info = json.loads(subprocess.check_output(["docker", "inspect", "pypmis-wave-o4a-validation"], text=True))[0]
            assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o4a-disposable"
            assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "5571"}]
            files = ["tests/test_maintenance_management_release.py"]
        else:
            pattern = "test_maintenance_management*policy.py" if args.suite == "policy" else "test_asset_information*policy.py"
            files = [str(p.relative_to(ROOT / "backend")) for p in (ROOT / "backend/tests").glob(pattern)]
        assert files
        commands = [("pytest", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", *files, f"--junitxml={target / 'junit.xml'}"])]
        if args.suite == "policy":
            commands += [("ruff", [sys.executable, "-m", "ruff", "check", "app", "tests"])]
        cwd = ROOT / "backend"
    checks = []
    for name, command in commands:
        run = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True, check=False)
        (target / (name + ".log")).write_text(run.stdout + run.stderr, encoding="utf-8")
        checks.append({"check": name, "exit_code": run.returncode})
        print(json.dumps(checks[-1]), flush=True)
    after = snapshot()
    counts = {}
    if (target / "junit.xml").exists():
        suites = ET.parse(target / "junit.xml").getroot().iter("testsuite")
        rows = list(suites)
        counts = {key: sum(int(row.get(key, 0)) for row in rows) for key in ("tests", "failures", "errors", "skipped")}
    if (target / "unit.json").exists():
        unit = json.loads((target / "unit.json").read_text("utf-8"))
        counts = {key: unit.get(key) for key in ("numTotalTests", "numPassedTests", "numFailedTests", "numPendingTests")}
    baseline = json.loads((QA / "baseline.json").read_text("utf-8"))["sha256"]
    preserved = all((ROOT / name).is_file() and sha(ROOT / name) == value for name, value in baseline.items())
    proof = {"status": "PASS" if before == after and preserved and all(c["exit_code"] == 0 for c in checks) else "FAIL",
        "observed_at": datetime.now(UTC).isoformat(), "suite": args.suite, "counts": counts, "checks": checks,
        "source_unchanged": before == after, "source_sha256": after, "o4a_o3c_preserved": preserved,
        "ordinary_database_used": False, "database": "o4a@127.0.0.1:5571/o4a"}
    (target / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in proof.items() if k != "source_sha256"}), flush=True)
    if proof["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

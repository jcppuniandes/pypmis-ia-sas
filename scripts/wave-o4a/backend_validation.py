"""Reproducible O4A test cuts with source hashes and literal PostgreSQL isolation."""

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def snapshot():
    paths = list((ROOT / "backend/app").rglob("*.py"))
    paths += list((ROOT / "backend/tests").glob("*asset_information*.py"))
    paths += list((ROOT / "backend/alembic/versions").glob("*0083*"))
    return {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in paths
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=("policy", "postgres", "regression-policy"))
    parser.add_argument("--cut", required=True)
    parser.add_argument("--reuse-native", default="")
    parser.add_argument(
        "--select",
        default="",
        help="Explicit diagnostic pytest selection; not the complete suite",
    )
    args = parser.parse_args()
    assert Path(args.cut).name == args.cut and args.cut not in {".", "..", ""}
    target = QA / args.cut
    target.mkdir(parents=True, exist_ok=False)
    before = snapshot()
    (target / "source-before.json").write_text(
        json.dumps(before, indent=2), encoding="utf-8"
    )
    env = os.environ | {
        "DATABASE_URL": URL,
        "PYPMIS_TEST_DATABASE_URL": URL,
        "PYPMIS_O4A_FIXTURE": "disposable-only",
        "SEED_DEMO_DATA": "false",
        "AUTO_CREATE_SCHEMA": "false",
        "RATE_LIMIT_ENABLED": "false",
        "DOCUMENT_STORAGE_PATH": str(QA / "document-storage"),
        "PYPMIS_PYTEST_RUNTIME_DIR": str(target / "runtime"),
    }
    if args.reuse_native:
        env["PYPMIS_O4A_REUSE_NATIVE"] = args.reuse_native
    env["O4A_CORE_CUT"] = args.cut
    junit = target / "junit.xml"
    files = (
        [
            str(p.relative_to(ROOT / "backend"))
            for p in (ROOT / "backend/tests").glob("test_asset_information*policy.py")
        ]
        if args.suite == "policy"
        else ["tests/test_asset_information_release.py"]
    )
    if args.suite == "regression-policy":
        spec = importlib.util.spec_from_file_location(
            "o4a_reused_regression_inventory",
            ROOT / "scripts/wave-o3c/backend_validation.py",
        )
        previous = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(previous)
        files = [f"tests/test_{name}.py" for name in previous.POLICY]
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "-o",
        "addopts=",
        "--tb=short",
        f"--junitxml={junit}",
        *files,
    ]
    if args.suite in {"policy", "regression-policy"}:
        command.append("--noconftest")
    if args.select:
        command.extend(["-k", args.select, "--maxfail=1"])
    started = datetime.now(UTC).isoformat()
    backend_lint = None
    if args.suite == "policy":
        lint = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "app", "tests"],
            cwd=ROOT / "backend",
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        (target / "backend-lint.log").write_text(
            lint.stdout + lint.stderr, encoding="utf-8"
        )
        backend_lint = {
            "scope": "backend/app and backend/tests",
            "exit_code": lint.returncode,
        }
    done = subprocess.run(
        command,
        cwd=ROOT / "backend",
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    (target / "pytest.log").write_text(done.stdout + done.stderr, encoding="utf-8")
    after = snapshot()
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    if junit.exists():
        suites = ET.parse(junit).getroot()
        for suite in suites.iter("testsuite"):
            for key in counts:
                counts[key] += int(suite.attrib.get(key, 0))
    proof = {
        "suite": args.suite,
        "test_selection": args.select or "complete",
        "started_at": started,
        "finished_at": datetime.now(UTC).isoformat(),
        "status": "PASS"
        if done.returncode == 0
        and before == after
        and counts["tests"] > 0
        and (backend_lint is None or backend_lint["exit_code"] == 0)
        else "FAIL",
        "exit_code": done.returncode,
        "source_unchanged": before == after,
        "counts": counts,
        "source_sha256": after,
        "database": "isolated-loopback5571/o4a",
        "ordinary_database_used": False,
        "backend_lint": backend_lint,
    }
    (target / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {key: value for key, value in proof.items() if key != "source_sha256"}
        ),
        flush=True,
    )
    if proof["status"] != "PASS":
        print((done.stdout + done.stderr)[-14000:], flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()

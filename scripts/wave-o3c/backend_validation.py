"""Repeatable checks on the explicitly named O3C disposable database only."""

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
QA = ROOT / "outputs/.qa/wave-o3c-20261122"
URL = "postgresql+psycopg://o3c:o3c@127.0.0.1:5569/o3c"
POLICY = [
    "awp_policy",
    "contracts_core_policy",
    "contracts_security_policy",
    "cost_financial_policy",
    "cost_foundation_policy",
    "engineering_core_policy",
    "engineering_integration_policy",
    "field_operations_consumer_policy",
    "field_operations_core_policy",
    "forecast_foundation_policy",
    "forecast_reporting_policy",
    "procurement_sourcing_policy",
    "progress_foundation_policy",
    "progress_integration_policy",
    "quality_execution_policy",
    "schedule_foundation_policy",
    "quality_source_policy",
    "quality_consumer_policy",
    "systems_completion_policy",
    "systems_completion_hardening_policy",
    "systems_completion_consumer_policy",
    "systems_completion_turnover_policy",
    "systems_completion_request_memo_policy",
]
LEGACY = [
    "tests/test_field_operations_consumers_release.py::test_field_progress_explicit_adoption_is_draft_and_idempotent",
    "tests/test_field_operations_consumers_release.py::test_native_consumers_do_not_cross_authority",
    "tests/test_quality_core_release.py",
    "tests/test_quality_execution_release.py",
    "tests/test_quality_consumer_release.py::test_progress_native_policy_requires_quality_but_quality_does_not_write_progress",
    "tests/test_quality_consumer_release.py::test_awp_explicit_quality_assessment_does_not_release_or_clear",
    "tests/test_quality_consumer_release.py::test_consumers_are_native_scoped_and_information_only_when_required",
]


def snapshot():
    paths = list((ROOT / "backend/app").rglob("*.py"))
    paths += list((ROOT / "backend/tests").glob("*systems_completion*.py"))
    paths += list((ROOT / "backend/alembic/versions").glob("*0082*"))
    return {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in paths
    }


class LegacyEvidenceIsolation:
    """Redirect test evidence, not domain logic, before any legacy fixture runs."""

    def __init__(self, target):
        self.target = target

    def pytest_collection_modifyitems(self, items):
        for module in {item.module for item in items}:
            if hasattr(module, "QA_ROOT"):
                module.QA_ROOT = self.target
            if hasattr(module, "QA"):
                module.QA = self.target / module.__name__.rsplit(".", 1)[-1]
                module.QA.mkdir(exist_ok=True)


def execute_child(suite, junit, target):
    import pytest

    files = (
        [f"tests/test_{name}.py" for name in POLICY]
        if suite == "policy"
        else ["tests/test_systems_completion_release.py"]
        if suite == "postgres"
        else LEGACY
    )
    plugins = [LegacyEvidenceIsolation(target)] if suite == "legacy" else []
    return pytest.main(
        [
            "-q",
            "-o",
            "addopts=",
            "-p",
            "no:cacheprovider",
            f"--junitxml={junit}",
            *files,
        ],
        plugins=plugins,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=("policy", "postgres", "legacy"))
    parser.add_argument("--cut", required=True)
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    target = QA / args.cut
    assert target.parent == QA and args.cut not in {"", ".", ".."}
    junit = target / "junit.xml"
    if args.child:
        assert (
            os.environ.get("DATABASE_URL")
            == os.environ.get("PYPMIS_TEST_DATABASE_URL")
            == URL
        )
        assert os.environ.get("PYPMIS_O3C_FIXTURE") == "disposable-only"
        sys.path.insert(0, str(ROOT / "backend"))
        os.chdir(ROOT / "backend")
        raise SystemExit(execute_child(args.suite, junit, target))
    target.mkdir(exist_ok=False)
    before = snapshot()
    env = os.environ | {
        "DATABASE_URL": URL,
        "PYPMIS_TEST_DATABASE_URL": URL,
        "PYPMIS_O3C_FIXTURE": "disposable-only",
        "PYPMIS_O3B_FIXTURE": "disposable-only",
        "PYPMIS_O3A_FIXTURE": "disposable-only",
        "AUTO_CREATE_SCHEMA": "false",
        "SEED_DEMO_DATA": "false",
        "RATE_LIMIT_ENABLED": "false",
        "LOG_LEVEL": "WARNING",
        "DOCUMENT_STORAGE_PATH": str(target / "document-storage"),
        "O3C_CORE_CUT": args.cut,
    }
    started = datetime.now(UTC).isoformat()
    command = [
        sys.executable,
        "-X",
        "utf8",
        str(Path(__file__).resolve()),
        args.suite,
        "--cut",
        args.cut,
        "--child",
    ]
    with (target / "run.log").open("x", encoding="utf-8") as output:
        result = subprocess.run(
            command,
            cwd=ROOT / "backend",
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
            check=False,
        )
    unchanged = snapshot() == before
    cases = list(ET.parse(junit).iter("testcase")) if junit.exists() else []
    counts = {
        "tests": len(cases),
        **{
            key: sum(case.find(tag) is not None for case in cases)
            for key, tag in (
                ("failures", "failure"),
                ("errors", "error"),
                ("skipped", "skipped"),
            )
        },
    }
    proof = {
        "status": "PASS"
        if result.returncode == 0
        and unchanged
        and counts["tests"]
        and not any(counts[k] for k in ("failures", "errors", "skipped"))
        else "FAIL",
        "suite": args.suite,
        "started_at": started,
        "finished_at": datetime.now(UTC).isoformat(),
        "database": "o3c@127.0.0.1:5569/o3c",
        "ordinary_database_used": False,
        "exit_code": result.returncode,
        "counts": counts,
        "source_unchanged": unchanged,
        "source_sha256": before,
    }
    (target / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(
        json.dumps({k: v for k, v in proof.items() if k != "source_sha256"}), flush=True
    )
    if proof["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

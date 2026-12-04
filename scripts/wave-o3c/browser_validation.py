"""Run real O3C Chromium only after fresh passing isolated backend/frontend cuts.

This runner never provisions data or issues domain API commands. The browser spec
performs O3C writes through the operator UI; native signatures are a separate
read-only proof owned by the release aggregator.
"""

import argparse
import hashlib
import json
import os
import subprocess
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
QA = ROOT / "outputs/.qa/wave-o3c-20261122"
SPEC = FRONTEND / "e2e/systems-completion.spec.ts"
REQUIRED_SCREENSHOTS = {
    "01-admin-published.png",
    "02-mechanical-completion.png",
    "03-rfsu-explicit.png",
    "04-turnover-accepted.png",
    "05-trace.png",
    "06-history.png",
    "07-mobile-ready.png",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contained(path, directory):
    absolute = Path(path).resolve()
    if not absolute.is_relative_to(directory.resolve()):
        raise ValueError(f"Evidence must stay in the isolated QA directory: {path}")
    return absolute


def backend_snapshot():
    paths = list((ROOT / "backend/app").rglob("*.py"))
    paths += list((ROOT / "backend/tests").glob("*systems_completion*.py"))
    paths += list((ROOT / "backend/alembic/versions").glob("*0082*"))
    return {str(path.relative_to(ROOT)): sha(path) for path in paths}


def frontend_snapshot():
    return {
        str(path.relative_to(FRONTEND)): sha(path)
        for path in (FRONTEND / "src").rglob("*")
        if path.is_file()
    }


def load_passing_proof(path, kind, current):
    proof = json.loads(path.read_text(encoding="utf-8"))
    if proof.get("status") != "PASS" or proof.get("source_unchanged") is not True:
        raise ValueError(f"{kind} proof is not a stable PASS")
    if proof.get("source_sha256") != current:
        raise ValueError(f"{kind} source has changed since the passing evidence cut")
    if kind == "backend":
        counts = proof.get("counts", {})
        if (
            proof.get("suite") != "postgres"
            or proof.get("database") != "o3c@127.0.0.1:5569/o3c"
            or proof.get("ordinary_database_used") is not False
            or counts.get("tests", 0) < 1
            or counts.get("failures") != 0
            or counts.get("errors") != 0
            or counts.get("skipped") != 0
        ):
            raise ValueError(
                "Backend evidence contains no tests or has non-passing tests"
            )
    elif {row.get("check") for row in proof.get("checks", [])} != {
        "eslint",
        "prettier",
        "typescript",
        "unit",
        "build",
    } or any(row.get("exit_code") != 0 for row in proof.get("checks", [])):
        raise ValueError("Frontend evidence must include all five passing checks")
    return proof


def junit_counts(path):
    if not path.exists():
        return {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    tree = ET.parse(path)
    suites = tree.findall(".//testsuite")
    if tree.getroot().tag == "testsuite":
        suites = [tree.getroot()]
    return {
        key: sum(int(suite.attrib.get(key, 0)) for suite in suites)
        for key in ("tests", "failures", "errors", "skipped")
    }


def validate_summary(summary):
    steps = summary.get("steps", [])
    responses = summary.get("api_responses", [])
    observed = summary.get("observed", {})
    views = summary.get("visited_views", [])
    return (
        summary.get("passed") is True
        and summary.get("errors") == []
        and summary.get("console_errors") == []
        and len(steps) > 0
        and all(200 <= step.get("status", 0) < 300 for step in steps)
        and len(responses) > 0
        and all(200 <= response.get("status", 0) < 300 for response in responses)
        and any(view.get("mode") == "ADMIN" for view in views)
        and any(view.get("mode") == "completion" for view in views)
        and any(view.get("mode") == "commissioning" for view in views)
        and all(
            type(observed.get(key)) is int and observed[key] > 0
            for key in (
                "system",
                "completion_package",
                "mc",
                "rfc",
                "rfsu",
                "turnover_package",
                "dossier",
                "turnover_acceptance",
            )
        )
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", required=True)
    parser.add_argument("--fixture", required=True)
    parser.add_argument("--backend-proof", required=True)
    parser.add_argument("--frontend-proof", required=True)
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    if Path(args.cut).name != args.cut or args.cut in {".", ".."}:
        raise ValueError("Cut must be one new evidence directory name")
    target = contained(QA / args.cut, QA)
    if target.exists():
        raise ValueError("Preserve prior evidence; choose a fresh browser cut")
    fixture_path = contained(args.fixture, QA)
    backend_path = contained(args.backend_proof, QA)
    frontend_path = contained(args.frontend_proof, QA)
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    if (
        fixture.get("database") != "o3c@127.0.0.1:5569/o3c"
        or fixture.get("ordinary_database_used") is not False
        or fixture.get("o3c_facts_precreated") is not False
        or fixture.get("completion_profile_precreated") is not False
        or type(fixture.get("project_workspace_id")) is not int
        or fixture.get("project_workspace_id", 0) <= 0
        or fixture.get("project_workspace_id") == 14
        or not fixture.get("completion_counts_before_browser")
        or any(fixture["completion_counts_before_browser"].values())
    ):
        raise ValueError("Browser requires a fresh upstream-only isolated O3C fixture")
    backend_before = backend_snapshot()
    frontend_before = frontend_snapshot()
    load_passing_proof(backend_path, "backend", backend_before)
    load_passing_proof(frontend_path, "frontend", frontend_before)
    backend_proof_before = sha(backend_path)
    frontend_proof_before = sha(frontend_path)
    spec_before = sha(SPEC)
    fixture_before = sha(fixture_path)
    target.mkdir()
    environment = os.environ.copy()
    environment.update(
        {
            "E2E_API_URL": "http://127.0.0.1:8866",
            "E2E_BASE_URL": "http://127.0.0.1:5526",
            "E2E_O3C_FIXTURE": str(fixture_path),
            "E2E_O3C_OUTPUT": str(target),
            "PLAYWRIGHT_JUNIT_OUTPUT_FILE": str(target / "junit.xml"),
            "PLAYWRIGHT_HTML_OUTPUT_DIR": str(target / "html"),
            "PLAYWRIGHT_HTML_OPEN": "never",
        }
    )
    command = [
        args.node,
        "node_modules/@playwright/test/cli.js",
        "test",
        "e2e/systems-completion.spec.ts",
        "--project=chromium",
        "--workers=1",
        "--retries=0",
        "--reporter=line,junit,html",
        "--output",
        str(target / "test-results"),
    ]
    started = datetime.now(UTC).isoformat()
    with (target / "browser.log").open("x", encoding="utf-8") as log:
        process = subprocess.run(
            command,
            cwd=FRONTEND,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
        )
    summary_path = target / "summary.json"
    summary = (
        json.loads(summary_path.read_text(encoding="utf-8"))
        if summary_path.exists()
        else {}
    )
    counts = junit_counts(target / "junit.xml")
    backend_unchanged = backend_before == backend_snapshot()
    frontend_unchanged = frontend_before == frontend_snapshot()
    spec_unchanged = spec_before == sha(SPEC)
    fixture_unchanged = fixture_before == sha(fixture_path)
    proofs_unchanged = backend_proof_before == sha(
        backend_path
    ) and frontend_proof_before == sha(frontend_path)
    artifacts = {
        str(path.relative_to(target)): sha(path)
        for path in target.rglob("*")
        if path.is_file()
    }
    summary_valid = validate_summary(summary)
    screenshots_complete = REQUIRED_SCREENSHOTS.issubset(artifacts)
    passed = (
        process.returncode == 0
        and counts == {"tests": 1, "failures": 0, "errors": 0, "skipped": 0}
        and backend_unchanged
        and frontend_unchanged
        and spec_unchanged
        and fixture_unchanged
        and proofs_unchanged
        and summary_valid
        and screenshots_complete
        and "trace.zip" in artifacts
    )
    proof = {
        "status": "PASS" if passed else "FAIL",
        "exit_code": process.returncode,
        "started_at": started,
        "finished_at": datetime.now(UTC).isoformat(),
        "database": fixture["database"],
        "ordinary_database_used": False,
        "tenant_id": fixture["tenant_id"],
        "project_workspace_id": fixture["project_workspace_id"],
        "fixture_path": str(fixture_path.relative_to(ROOT)),
        "fixture_sha256": fixture_before,
        "fixture_unchanged": fixture_unchanged,
        "backend_proof": str(backend_path.relative_to(ROOT)),
        "backend_proof_sha256": backend_proof_before,
        "frontend_proof": str(frontend_path.relative_to(ROOT)),
        "frontend_proof_sha256": frontend_proof_before,
        "proofs_unchanged": proofs_unchanged,
        "source_sha256": frontend_before,
        "backend_source_sha256": backend_before,
        "source_unchanged": frontend_unchanged,
        "backend_source_unchanged": backend_unchanged,
        "spec_sha256": spec_before,
        "spec_unchanged": spec_unchanged,
        "runner_sha256": sha(Path(__file__)),
        "junit": counts,
        "summary_contract_valid": summary_valid,
        "screenshots_complete": screenshots_complete,
        "browser_summary_sha256": sha(summary_path) if summary_path.exists() else None,
        "artifacts": artifacts,
        "native_signatures": "SEPARATE_READ_ONLY_OBSERVER_REQUIRED",
        "release_validated": False,
    }
    (target / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(
        json.dumps({"status": proof["status"], "result": str(target / "result.json")})
    )
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

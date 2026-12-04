"""Fail-closed O3C evidence gate; never connects to any application database.

Run only after explicitly selecting completed evidence in selected-evidence.json.
Neither an incomplete attempt nor a declared PASS can replace its underlying proof.
The technical gate never emits the foundation release marker. The final gate also
requires the reviewed Word/XLSX artifacts and a validated, closed defect registry.
"""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

from report_content import BASELINE, MARKER, OUT, QA, ROOT

REVISION = "20261122_0082"
PREVIOUS_MARKER = "WAVE_O3B_QUALITY_MANAGEMENT_INSPECTION_FOUNDATION_RELEASE_VALIDATED"
REQUIRED_KEYS = {
    "policy",
    "postgres",
    "legacy",
    "frontend",
    "migration",
    "baseline",
    "browser",
    "preservation",
    "performance",
    "lifecycle",
    "junit",
}
CHAIN_FLAGS = {
    "COMPLETION",
    "PRECOMMISSIONING",
    "COMMISSIONING",
    "TURNOVER",
    "PURE_READS",
    "PROGRESS_CONSUMER",
    "FORECAST_CONSUMER",
}
FORECAST_KINDS = {
    "SYSTEM_TARGET",
    "COMPLETION_TARGET",
    "PRECOMMISSIONING_TARGET",
    "COMMISSIONING_TARGET",
    "TURNOVER_TARGET",
}
CLOSED_STATES = {"CLOSED", "CERRADO_VALIDADO", "CORREGIDO_VALIDADO"}
INHERITED_DEBT = ["O2C-S3-01", "O2C-S3-02", "O3A-S3-UI01", "O3A-S3-01"]
OBSERVED_HASHES = None


class GateError(RuntimeError):
    """An observed mandatory gate is missing, inconsistent, or unsuccessful."""


def require(condition, message):
    if not condition:
        raise GateError(message)


def digest(path):
    return observe(path, path.read_bytes())


def observe(path, content):
    value = hashlib.sha256(content).hexdigest()
    if OBSERVED_HASHES is not None:
        previous = OBSERVED_HASHES.setdefault(path.resolve(), value)
        require(previous == value, f"Evidence changed while validating: {path}")
    return value


def bounded(base, name):
    require(
        isinstance(name, str) and bool(name.strip()),
        "Expected an explicit evidence path",
    )
    path = (base / name).resolve()
    require(
        path.is_relative_to(base.resolve()), f"Evidence escapes its boundary: {name}"
    )
    require(path.is_file(), f"Missing evidence: {path}")
    return path


def read_path(path):
    try:
        content = path.read_bytes()
        observe(path, content)
        value = json.loads(content.decode("utf-8-sig"))
    except (ValueError, OSError) as error:
        raise GateError(f"Unreadable JSON evidence: {path}") from error
    require(isinstance(value, dict), f"Expected a JSON object: {path}")
    return value


def linked(value, base=QA):
    require(isinstance(value, dict), "Expected a hash-pinned evidence reference")
    path = bounded(base, value.get("path"))
    require(digest(path) == value.get("sha256"), f"Evidence hash differs: {path}")
    return path


def selected_proof(manifest, key):
    return read_path(bounded(QA, manifest[key]))


def source_cut(proof, prefix=ROOT):
    require(
        proof.get("source_unchanged") is True,
        "The evidence source cut changed while running",
    )
    values = proof.get("source_sha256")
    require(
        isinstance(values, dict) and bool(values), "Missing observed source SHA256 cut"
    )
    if prefix == ROOT:
        paths = list((ROOT / "backend/app").rglob("*.py"))
        paths += list((ROOT / "backend/tests").glob("*systems_completion*.py"))
        paths += list((ROOT / "backend/alembic/versions").glob("*0082*"))
    else:
        require(prefix == ROOT / "frontend", "Unrecognized source snapshot boundary")
        paths = [path for path in (prefix / "src").rglob("*") if path.is_file()]
    require(
        set(values) == {str(path.relative_to(prefix)) for path in paths},
        "Source cut omitted a file or a new source file appeared after validation",
    )
    for name, expected in values.items():
        require(
            digest(bounded(prefix, name)) == expected, f"Source cut is stale: {name}"
        )
    return values


def junit(path):
    try:
        content = path.read_bytes()
        observe(path, content)
        cases = list(ET.fromstring(content).iter("testcase"))
    except (ET.ParseError, OSError) as error:
        raise GateError(f"Unreadable JUnit evidence: {path}") from error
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
    require(
        counts["tests"] > 0
        and not any(counts[k] for k in ("failures", "errors", "skipped")),
        f"JUnit must have real passing cases, no errors/failures/skips: {path}",
    )
    names = [case.get("classname", "") + "::" + case.get("name", "") for case in cases]
    return {"path": str(path.relative_to(QA)), "sha256": digest(path), **counts}, names


def runs(manifest):
    suites, names, backend_cuts = [], {}, []
    selected_junit = manifest["junit"]
    require(
        isinstance(selected_junit, list)
        and len(set(selected_junit)) == len(selected_junit),
        "Select explicit, unique JUnit files",
    )
    expected_junit = set()
    for key in ("policy", "postgres", "legacy", "frontend"):
        path = bounded(QA, manifest[key])
        data = read_path(path)
        require(data.get("status") == "PASS", f"Selected {key} attempt did not pass")
        cut = source_cut(data, ROOT / "frontend" if key == "frontend" else ROOT)
        if key != "frontend":
            require(
                data.get("suite") == key and data.get("exit_code") == 0,
                f"Unexpected selected backend suite: {key}",
            )
            require(
                data.get("ordinary_database_used") is False
                and data.get("database") == "o3c@127.0.0.1:5569/o3c",
                "Backend evidence must use the explicitly isolated O3C database",
            )
            backend_cuts.append(cut)
        else:
            checks = {
                row.get("check"): row.get("exit_code") for row in data.get("checks", [])
            }
            require(
                set(checks) == {"eslint", "prettier", "typescript", "unit", "build"}
                and all(code == 0 for code in checks.values()),
                "Frontend checks are incomplete",
            )
        junit_path = path.parent / (
            "unit-junit.xml" if key == "frontend" else "junit.xml"
        )
        require(junit_path.is_file(), f"Missing selected suite JUnit: {junit_path}")
        expected_junit.add(str(junit_path.relative_to(QA)).replace("\\", "/"))
        result, names[key] = junit(junit_path)
        if key != "frontend":
            require(
                data.get("counts")
                == {k: result[k] for k in ("tests", "failures", "errors", "skipped")},
                f"Suite JSON counts do not match JUnit: {key}",
            )
        suites.append(result | {"gate": key})
    require(
        all(cut == backend_cuts[0] for cut in backend_cuts),
        "Policy, PostgreSQL and legacy must validate the same complete backend source cut",
    )
    actual = {name.replace("\\", "/") for name in selected_junit}
    require(expected_junit <= actual, "Manifest omits a mandatory selected suite JUnit")
    for name in selected_junit:
        if name.replace("\\", "/") not in expected_junit:
            result, extra_names = junit(bounded(QA, name))
            suites.append(result | {"gate": "supplemental"})
            names.setdefault("supplemental", []).extend(extra_names)
    for expected in (
        "actual_system_completion_check_sheet_punch_and_explicit_mc",
        "actual_precommissioning_pass_is_not_automatic_rfc",
        "actual_functional_failure_successor_deficiency_and_explicit_rfsu",
        "actual_turnover_uses_engineering_as_built_dossier_and_explicit_acceptance",
        "populated_o3c_downgrade_refuses_before_any_ddl",
        "explicit_progress_consumer_does_not_duplicate_measurement_and_native_approval_remains_native",
        "forecast_target_signals_are_read_only_until_explicit_native_adoption",
    ):
        require(
            any(expected in name for name in names["postgres"]),
            f"Missing critical PG test: {expected}",
        )
    require(
        any(
            "native_consumers_do_not_cross_authority" in name
            for name in names["legacy"]
        ),
        "Legacy authority regression was not selected",
    )
    return suites, names


def migration(manifest):
    value = selected_proof(manifest, "migration")
    require(
        value.get("status") == "PASS"
        and value.get("ordinary_database_used") is False
        and value.get("database") == "o3c@127.0.0.1:5569/o3c",
        "Migration is not isolated PASS",
    )
    steps = value.get("empty_round_trip", [])
    require(len(steps) == 3, "Missing empty upgrade/downgrade/upgrade observations")
    expected = [
        ("upgrade", REVISION, 34, 37),
        ("downgrade", "20261120_0081", 0, 0),
        ("upgrade", REVISION, 34, 37),
    ]
    for step, (direction, revision, tables, triggers) in zip(
        steps, expected, strict=True
    ):
        require(
            step.get("status") == "PASS"
            and step.get("direction") == direction
            and step.get("revision") == revision
            and step.get("owned_tables") == tables
            and step.get("guard_triggers") == triggers,
            "Migration round trip count/revision differs",
        )
    for extension in ("py", "sql"):
        path = (
            ROOT / f"backend/alembic/versions/{REVISION}_systems_completion.{extension}"
        )
        require(
            digest(path) == value.get(f"migration_{extension}_sha256"),
            f"Migration {extension} changed after the observed round trip",
        )
    populated = bounded(
        QA, str(Path(manifest["postgres"]).parent / "migration/populated-refusal.json")
    )
    refusal = read_path(populated)
    require(
        refusal.get("status") == "PASS"
        and refusal.get("real_alembic_operations") is True
        and refusal.get("revision_unchanged") == REVISION
        and refusal.get("ddl_executed") is False
        and isinstance(refusal.get("preserved_governed_systemization_id"), int),
        "Populated downgrade refusal must be observed in the selected PostgreSQL run",
    )
    return {
        "tables": 34,
        "guard_triggers": 37,
        "populated_refusal_sha256": digest(populated),
    }


def routes():
    """Import route metadata with schema/seed disabled; never start lifespan or a DB session."""
    command = (
        "import json; from app.main import app; "
        "print(json.dumps(sorted((m,r.path) for r in app.routes "
        "if 'systems-completion' in getattr(r,'path','') or 'completion-adoptions' in getattr(r,'path','') "
        "for m in sorted(getattr(r,'methods',set())-{'HEAD','OPTIONS'}))))"
    )
    env = os.environ | {
        "AUTO_CREATE_SCHEMA": "false",
        "SEED_DEMO_DATA": "false",
        "DATABASE_URL": "postgresql+psycopg://o3c:o3c@127.0.0.1:5569/o3c",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LOG_LEVEL": "ERROR",
    }
    result = subprocess.run(
        [sys.executable, "-c", command],
        cwd=ROOT / "backend",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    require(
        result.returncode == 0,
        "Unable to inspect current O3C route metadata without starting services",
    )
    try:
        actual = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as error:
        raise GateError("Current route metadata was not valid JSON") from error
    inventory = read_path(bounded(QA, "implementation-inventory.json"))
    expected = sorted(
        [[row["method"], row["path"]] for row in inventory.get("routes", [])]
    )
    require(
        len(actual) == 142
        and len({tuple(row) for row in actual}) == 142
        and actual == expected,
        "Expected exactly 142 current, unique routes matching observed inventory",
    )
    require(
        inventory.get("database_opened") is False, "Route inventory opened a database"
    )
    return {
        "routes": len(actual),
        "inventory_sha256": digest(QA / "implementation-inventory.json"),
    }


def baseline(manifest):
    value = selected_proof(manifest, "baseline")
    require(
        value.get("entry_commit") == BASELINE
        and value.get("released_o3b_marker") == PREVIOUS_MARKER
        and value.get("o3b_close_created") is False,
        "O3B baseline/closure exclusion differs",
    )
    require(
        value.get("inherited_debt") == INHERITED_DEBT,
        "Inherited debt must remain explicitly preserved",
    )
    hashes = value.get("sha256")
    require(
        isinstance(hashes, dict) and len(hashes) >= 7,
        "Incomplete O3B released evidence preservation",
    )
    for name, expected in hashes.items():
        require(
            digest(bounded(ROOT, name)) == expected,
            f"Released O3B evidence changed: {name}",
        )
    app = ROOT / "frontend/src/App.tsx"
    result = subprocess.run(
        ["git", "show", f"{BASELINE}:frontend/src/App.tsx"],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    require(
        result.returncode == 0
        and result.stdout.replace(b"\r\n", b"\n")
        == app.read_bytes().replace(b"\r\n", b"\n"),
        "App.tsx differs from the preserved entry baseline",
    )
    return {"o3b_artifacts_preserved": len(hashes), "App_tsx_unchanged": True}


def preservation(manifest):
    value = selected_proof(manifest, "preservation")
    require(value.get("status") == "PASS", "Project 14 preservation is not PASS")
    before = read_path(linked(value.get("before")))
    after = read_path(linked(value.get("after")))
    require(
        before.get("read_only") is True
        and after.get("read_only") is True
        and isinstance(before.get("observation"), dict)
        and bool(before["observation"])
        and before["observation"] == after.get("observation"),
        "Project 14 read-only observations differ or are missing",
    )
    require(
        before.get("observed_at_utc", "") < after.get("observed_at_utc", ""),
        "Project 14 preservation requires independently timed before/after observations",
    )
    return {"project14_preserved": True, "read_only": True}


def lifecycle(manifest):
    require(
        bounded(QA, manifest["lifecycle"])
        == bounded(
            QA,
            str(Path(manifest["postgres"]).parent / "critical-lifecycle-evidence.json"),
        ),
        "Lifecycle evidence must be generated by the selected PostgreSQL run, not another attempt",
    )
    value = selected_proof(manifest, "lifecycle")
    require(
        value.get("status") == "PASS"
        and CHAIN_FLAGS <= set(value.get("pass_flags", [])),
        "Four lifecycle chains and explicit consumer gates are not all observed PASS",
    )
    require(
        value.get("ordinary_database_used") is False
        and value.get("legacy_project_id") != 14
        and value.get("workspace_id") != 14,
        "Lifecycle must not use ordinary DB or Project 14",
    )
    require(
        value.get("database") == "o3c@127.0.0.1:5569/o3c", "Wrong lifecycle database"
    )
    before = value.get("native_before_completion")
    require(
        isinstance(before, dict)
        and bool(before)
        and before == value.get("native_after_completion")
        and value.get("native_side_effects_unchanged") is True,
        "Completion mutated upstream native authority",
    )
    require(
        value.get("historical_failed_test_retained") is True,
        "Historical failed test was not preserved",
    )
    identities = value.get("identities", {})
    for name, state in (
        ("mc", "ISSUED"),
        ("rfc", "ISSUED"),
        ("rfsu", "ISSUED"),
        ("turnover_dossier", "VERIFIED"),
        ("turnover_acceptance", "ACCEPTED"),
    ):
        row = identities.get(name, {})
        require(
            isinstance(row.get("id"), int)
            and row["id"] > 0
            and row.get("status") == state,
            f"Missing real persisted lifecycle identity: {name}",
        )
        require(
            isinstance(row.get("source_hash"), str) and len(row["source_hash"]) == 64,
            f"Missing immutable lifecycle hash: {name}",
        )
    progress = value.get("native_progress_approved") or {}
    require(
        progress.get("status") == "APPROVED"
        and progress.get("numerator_unchanged") is True
        and progress.get("measurement_id", 0) > 0
        and progress.get("completion_decision_id", 0) > 0,
        "Progress requires explicit native approval without creating completion quantity",
    )
    forecasts = value.get("native_forecast_signal_decisions") or []
    require(
        len(forecasts) == 5
        and {row.get("kind") for row in forecasts} == FORECAST_KINDS,
        "All five forecast-only target kinds must be adopted and reconciled",
    )
    require(
        all(
            all(
                isinstance(row.get(key), int) and row[key] > 0
                for key in ("adoption_id", "reconciliation_id", "native_forecast_id")
            )
            and row["adoption_id"] != row["reconciliation_id"]
            for row in forecasts
        ),
        "Forecast adoption/reconciliation needs distinct persisted native-bound decisions",
    )
    return {
        "four_chains": True,
        "progress_native_approved": True,
        "forecast_target_kinds": sorted(FORECAST_KINDS),
    }


def performance(manifest):
    require(
        bounded(QA, manifest["performance"])
        == bounded(QA, str(Path(manifest["postgres"]).parent / "performance.json")),
        "Performance evidence must be generated by the selected PostgreSQL run, not another attempt",
    )
    value = selected_proof(manifest, "performance")
    rows = value.get("reads", [])
    require(
        value.get("no_sql_writes") is True
        and len(rows) == 11
        and len({row.get("query") for row in rows}) == 11,
        "Expected 11 independent pure reads and zero DML",
    )
    for row in rows:
        for field in ("samples_ms", "bytes", "rows"):
            values = row.get(field, [])
            require(
                len(values) == 3
                and all(
                    isinstance(n, (int, float))
                    and not isinstance(n, bool)
                    and math.isfinite(n)
                    and n >= 0
                    for n in values
                ),
                f"Expected three real bounded measurements: {row.get('query')}/{field}",
            )
    return {"reads": 11, "samples_per_read": 3, "no_sql_writes": True}


def browser(manifest):
    value = selected_proof(manifest, "browser")
    require(
        value.get("status") == "PASS", "The selected browser aggregate did not pass"
    )
    wrapper_path = linked(value.get("runner_proof"))
    wrapper = read_path(wrapper_path)
    require(
        wrapper.get("status") == "PASS"
        and wrapper.get("exit_code") == 0
        and wrapper.get("fixture_unchanged") is True
        and wrapper.get("proofs_unchanged") is True
        and wrapper.get("backend_source_unchanged") is True
        and wrapper.get("spec_unchanged") is True
        and wrapper.get("summary_contract_valid") is True
        and wrapper.get("screenshots_complete") is True,
        "Browser wrapper must pass without source, fixture, spec or evidence changes",
    )
    source_cut(wrapper, ROOT / "frontend")
    require(
        wrapper.get("backend_source_sha256")
        == selected_proof(manifest, "postgres").get("source_sha256"),
        "Browser backend snapshot differs from the selected PostgreSQL cut",
    )
    for kind, prefix in (("backend", "postgres"), ("frontend", "frontend")):
        path = bounded(ROOT, wrapper.get(f"{kind}_proof"))
        require(
            path == bounded(QA, manifest[prefix])
            and digest(path) == wrapper.get(f"{kind}_proof_sha256"),
            f"Browser must retain the selected current {kind} cut",
        )
    require(
        digest(ROOT / "frontend/e2e/systems-completion.spec.ts")
        == wrapper.get("spec_sha256")
        and digest(ROOT / "scripts/wave-o3c/browser_validation.py")
        == wrapper.get("runner_sha256"),
        "Browser spec or runner changed after the observed run",
    )
    summary_path = bounded(wrapper_path.parent, "summary.json")
    require(
        digest(summary_path) == wrapper.get("browser_summary_sha256"),
        "Browser summary hash differs",
    )
    require(
        linked(value.get("raw_summary")) == summary_path,
        "Aggregate refers to another raw browser run",
    )
    raw = read_path(summary_path)
    require(
        all(
            value.get(key) == raw.get(key)
            for key in (
                "passed",
                "stage",
                "tenant_id",
                "project_workspace_id",
                "steps",
                "observed",
                "errors",
                "console_errors",
                "api_responses",
                "visited_views",
                "finished_at",
            )
        ),
        "Aggregate changed the observed raw Chromium result",
    )
    require(
        value.get("passed") is True
        and value.get("errors") == []
        and value.get("console_errors") == [],
        "Browser must be an observed complete PASS with zero JavaScript errors",
    )
    result, _ = junit(bounded(wrapper_path.parent, "junit.xml"))
    require(
        wrapper.get("junit")
        == {key: result[key] for key in ("tests", "failures", "errors", "skipped")}
        and result["tests"] == 1,
        "Browser JUnit must independently confirm the one uninterrupted full chain",
    )
    steps = value.get("steps", [])
    require(
        bool(steps)
        and all(
            isinstance(row.get("status"), int) and 200 <= row["status"] < 300
            for row in steps
        ),
        "Every observed browser command must receive a successful API response",
    )
    responses = value.get("api_responses", [])
    require(
        bool(responses)
        and all(
            type(row.get("status")) is int and 200 <= row["status"] < 300
            for row in responses
        ),
        "All captured API responses, not only submitted commands, must be successful",
    )
    require(
        {"ADMIN", "completion", "commissioning"}
        <= {row.get("mode") for row in value.get("visited_views", [])},
        "Real Chromium must visit ADMIN and both USER-mode workspaces",
    )
    require(
        {
            "ADMIN",
            "SYSTEMIZATION",
            "COMPLETION",
            "PRECOMMISSIONING",
            "COMMISSIONING",
            "TURNOVER",
        }
        <= {row.get("stage") for row in steps},
        "Browser misses ADMIN/USER lifecycle stages",
    )
    observed = value.get("observed", {})
    for key in (
        "profile",
        "system",
        "subsystem",
        "completion_package",
        "check",
        "punch",
        "mc",
        "rfc",
        "failed_test",
        "passed_test",
        "deficiency",
        "rfsu",
        "dossier",
        "turnover_acceptance",
    ):
        require(
            isinstance(observed.get(key), int) and observed[key] > 0,
            f"Browser lacks an observed UI fact: {key}",
        )
    fixture_path = bounded(ROOT, wrapper.get("fixture_path"))
    require(
        fixture_path.is_relative_to(QA.resolve())
        and digest(fixture_path) == wrapper.get("fixture_sha256"),
        "Browser fixture must remain hash-pinned inside O3C evidence",
    )
    require(
        linked(value.get("fixture")) == fixture_path,
        "Aggregate fixture differs from the runner fixture",
    )
    fixture = read_path(fixture_path)
    counts = fixture.get("completion_counts_before_browser", {})
    require(
        isinstance(counts, dict)
        and bool(counts)
        and all(count == 0 for count in counts.values())
        and fixture.get("o3c_facts_precreated") is False
        and fixture.get("completion_profile_precreated") is False,
        "Browser fixture precreated a completion fact or profile",
    )
    require(
        fixture.get("ordinary_database_used") is False
        and fixture.get("database") == "o3c@127.0.0.1:5569/o3c"
        and fixture.get("project_workspace_id") == value.get("project_workspace_id")
        and fixture.get("tenant_id") == value.get("tenant_id")
        and fixture.get("project_workspace_id") != 14
        and fixture.get("legacy_project_id") != 14,
        "Browser fixture identity/isolation differs",
    )
    require(
        value.get("observer_transaction_read_only") is True
        and value.get("ordinary_database_used") is False,
        "Browser aggregate needs its independent read-only native facts observation",
    )
    before = fixture.get("native_signatures_before_browser")
    require(
        isinstance(before, dict)
        and bool(before)
        and before == value.get("native_signatures_before_browser")
        and before == value.get("native_signatures_after_browser"),
        "Browser native authority changed or lacks proof",
    )
    actual = value.get("independent_database_facts", {})
    for key, state in (
        ("mc", "ISSUED"),
        ("rfc", "ISSUED"),
        ("rfsu", "ISSUED"),
        ("dossier", "VERIFIED"),
        ("turnover_acceptance", "ACCEPTED"),
        ("failed_test", "FAILED"),
        ("passed_test", "PASSED"),
    ):
        row = actual.get(key, {})
        require(
            row.get("id") == observed.get(key)
            and row.get("status") == state
            and type(row.get("version")) is int
            and row["version"] > 0
            and isinstance(row.get("source_hash"), str)
            and len(row["source_hash"]) == 64,
            f"Independent browser facts do not confirm the persisted UI result: {key}",
        )
    artifacts = wrapper.get("artifacts", {})
    require(
        isinstance(artifacts, dict) and bool(artifacts),
        "Browser artifact manifest is empty",
    )
    for name, expected in artifacts.items():
        require(
            digest(bounded(wrapper_path.parent, name)) == expected,
            f"Browser artifact changed: {name}",
        )
    screenshots = [name for name in artifacts if name.endswith(".png")]
    require(
        len(screenshots) >= 7,
        "Browser requires reviewed ADMIN, chains, trace/history and mobile screenshots",
    )
    reported_screenshots = value.get("screenshots", [])
    require(len(reported_screenshots) >= 7, "Aggregate screenshots are missing")
    for row in reported_screenshots:
        path = linked(row)
        require(
            path.parent == wrapper_path.parent
            and path.suffix == ".png"
            and artifacts.get(path.name) == row.get("sha256"),
            "Aggregate screenshot differs from browser artifacts",
        )
    require("trace.zip" in artifacts, "Browser must preserve its real Playwright trace")
    mobile = observed.get("mobile", {})
    require(
        mobile.get("width") == 390 and mobile.get("scroll", 391) <= 390,
        "Mobile browser overflow gate failed",
    )
    return {
        "commands": len(steps),
        "screenshots": len(screenshots),
        "api_responses": len(responses),
        "zero_javascript_errors": True,
        "read_only_native_observer": True,
    }


def matches_testcase(qualified_name, expected):
    return qualified_name.rsplit("::", 1)[-1].split("[", 1)[0] == expected


def defects(names):
    value = read_path(bounded(QA, "defects.json"))
    rows = value.get("defects", [])
    require(
        len(rows) >= 10 and len({row.get("id") for row in rows}) == len(rows),
        "The audited S2 defect registry must not be empty or duplicated",
    )
    for row in rows:
        required = row.get("required_tests", [])
        require(
            bool(required), f"Defect lacks named regression evidence: {row.get('id')}"
        )
        for test in required:
            needle = test.get("required_testcase")
            require(
                isinstance(needle, str)
                and bool(needle)
                and any(
                    matches_testcase(name, needle)
                    for name in names.get(test.get("gate"), [])
                ),
                f"Defect regression missing from selected passing JUnit: {row.get('id')}/{needle}",
            )
        if row.get("severity") in {"S1", "S2"}:
            require(
                row.get("state") in CLOSED_STATES,
                f"Defect still needs explicit validated closure: {row.get('id')}/{row.get('state')}",
            )
    return {
        "open_S1": 0,
        "open_S2": 0,
        "defects": rows,
        "defects_sha256": digest(QA / "defects.json"),
    }


def artifacts(manifest):
    word = read_path(bounded(QA, manifest.get("word", "word-qa.json")))
    matrix = read_path(bounded(QA, manifest.get("matrix", "matrix-qa.json")))
    require(
        word.get("status") == matrix.get("status") == "PASS", "Artifact QA did not pass"
    )
    require(
        word.get("all_pages_reviewed") is True
        and word.get("chapters") == 49
        and word.get("pages", 0) > 0,
        "Word requires all rendered pages reviewed and 49 chapters",
    )
    require(
        matrix.get("all_sheets_reviewed") is True
        and matrix.get("sheets") == 21
        and matrix.get("requirements") == 104
        and matrix.get("reimported_values_equal") is True
        and matrix.get("formula_error_matches") == 0,
        "Matrix requires 21 reviewed sheets and 104 verified requirements",
    )
    document, workbook = (
        bounded(OUT, word.get("filename")),
        bounded(OUT, matrix.get("filename")),
    )
    require(
        document.suffix.lower() == ".docx" and workbook.suffix.lower() == ".xlsx",
        "Wrong final artifact type",
    )
    require(
        digest(document) == word.get("sha256")
        and digest(workbook) == matrix.get("sha256"),
        "Artifact changed after rendered visual QA",
    )
    with ZipFile(document) as archive:
        xml = ET.fromstring(archive.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        heading = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val"
        require(
            sum(
                p.get(heading) == "Heading1"
                for p in xml.findall(".//w:pPr/w:pStyle", ns)
            )
            == 49,
            "Actual Word artifact does not contain exactly 49 primary chapters",
        )
    with ZipFile(workbook) as archive:
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        sheets = ET.fromstring(archive.read("xl/workbook.xml")).findall(
            "s:sheets/s:sheet", ns
        )
        require(
            len(sheets) == 21
            and any(s.get("name") == "01_REQUIREMENTS" for s in sheets),
            "Actual workbook structure differs from its reviewed 21 sheets",
        )
        text = " ".join(
            archive.read(name).decode("utf-8")
            for name in archive.namelist()
            if name.startswith(("xl/worksheets/", "xl/sharedStrings"))
            and name.endswith(".xml")
        )
        require(
            {int(n) for n in re.findall(r"O3C-(\d{3})\b", text)} == set(range(1, 105)),
            "Actual workbook does not contain all 104 numbered requirements",
        )
    return {
        "word_sha256": word["sha256"],
        "matrix_sha256": matrix["sha256"],
        "chapters": 49,
        "sheets": 21,
        "requirements": 104,
        "artifact_review_completed": True,
    }


def main():
    global OBSERVED_HASHES
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("technical", "final"))
    args = parser.parse_args()
    try:
        OBSERVED_HASHES = {}
        selected_path = bounded(QA, "selected-evidence.json")
        selection_hash = digest(selected_path)
        manifest = read_path(selected_path)
        require(
            REQUIRED_KEYS <= set(manifest),
            f"Selection misses keys: {sorted(REQUIRED_KEYS - set(manifest))}",
        )
        suites, names = runs(manifest)
        checks = {
            "migration": migration(manifest),
            "routes": routes(),
            "baseline": baseline(manifest),
            "preservation": preservation(manifest),
            "lifecycle": lifecycle(manifest),
            "performance": performance(manifest),
            "browser": browser(manifest),
            "defects": defects(names),
        }
        review = (
            artifacts(manifest)
            if args.stage == "final"
            else {"artifact_review_completed": False}
        )
        # Check again at the end: concurrent edits cannot silently invalidate the gate.
        runs(manifest)
        require(
            digest(selected_path) == selection_hash,
            "Evidence selection changed while validating",
        )
        for path, expected in list(OBSERVED_HASHES.items()):
            require(
                hashlib.sha256(path.read_bytes()).hexdigest() == expected,
                f"Validated source or proof changed before the final decision: {path}",
            )
        proof = {
            "status": MARKER
            if args.stage == "final"
            else "VALIDADO EN ENTORNO AISLADO",
            "technical_status": "PASS",
            "stage": args.stage,
            "checked_at": datetime.now(UTC).isoformat(),
            "selected_evidence_sha256": selection_hash,
            "validator_sha256": digest(Path(__file__)),
            "selected_evidence_hashes": {
                key: digest(bounded(QA, manifest[key]))
                for key in REQUIRED_KEYS - {"junit"}
            },
            "checks": checks,
            "suites": suites,
            **review,
            "ordinary_database_used_for_writes": False,
            "validator_database_connections": 0,
            "project14_preserved": True,
            "App_tsx_unchanged": True,
            "production_deployed": False,
            "next_wave_started": False,
            "o3b_close_created": False,
            "open_S1": 0,
            "open_S2": 0,
            "inherited_debt_retained": INHERITED_DEBT,
        }
        target = QA / "release-decision.json"
        if target.exists():
            existing = read_path(target)
            require(
                not (args.stage == "technical" and existing.get("status") == MARKER),
                "Preserve an existing final marker; do not overwrite it with a technical attempt",
            )
        target.write_text(
            json.dumps(proof, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    key: proof[key]
                    for key in (
                        "status",
                        "technical_status",
                        "stage",
                        "artifact_review_completed",
                        "open_S1",
                        "open_S2",
                    )
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    except (GateError, KeyError, TypeError, ValueError, OSError) as error:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "stage": args.stage,
                    "error": str(error),
                    "release_marker_emitted": False,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()

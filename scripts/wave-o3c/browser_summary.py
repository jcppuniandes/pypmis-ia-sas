"""Aggregate observed Chromium results and independently read native facts."""

import argparse
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o3c-20261122"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def within(value):
    path = Path(value).resolve(strict=True)
    assert path.is_relative_to(QA.resolve()), (
        "Only the O3C private evidence tree is accepted"
    )
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", required=True)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--runner-proof", required=True)
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"[A-Za-z0-9-]+", args.cut)
    fixture_path, raw_path, runner_path = map(
        within, (args.fixture, args.summary, args.runner_proof)
    )
    fixture, raw, runner = [
        json.loads(path.read_text("utf-8-sig"))
        for path in (fixture_path, raw_path, runner_path)
    ]
    assert fixture["database"] == "o3c@127.0.0.1:5569/o3c"
    assert fixture["ordinary_database_used"] is False
    assert (
        fixture["o3c_facts_precreated"]
        is fixture["completion_profile_precreated"]
        is False
    )
    assert not any(fixture["completion_counts_before_browser"].values())
    assert (
        raw["passed"] and raw["stage"] == "TRACE_HISTORY_MOBILE" and raw["errors"] == []
    )
    assert runner["status"] == "PASS" and runner["source_unchanged"]
    assert all(200 <= step["status"] < 300 for step in raw["steps"])
    assert raw["project_workspace_id"] == fixture["project_workspace_id"] != 14
    assert fixture["legacy_project_id"] != 14
    assert raw["tenant_id"] == fixture["tenant_id"]
    observed = raw["observed"]
    tables = {
        "mc": ("mechanical_completion_certificates", "ISSUED"),
        "rfc": ("ready_for_commissioning_certificates", "ISSUED"),
        "rfsu": ("ready_for_startup_certificates", "ISSUED"),
        "dossier": ("turnover_dossiers", "VERIFIED"),
        "turnover_acceptance": ("turnover_acceptances", "ACCEPTED"),
        "failed_test": ("commissioning_test_executions", "FAILED"),
        "passed_test": ("commissioning_test_executions", "PASSED"),
    }
    native_before = fixture["native_signatures_before_browser"]
    native_after, actual = {}, {}
    with psycopg.connect(
        "host=127.0.0.1 port=5569 dbname=o3c user=o3c password=o3c"
    ) as db:
        db.execute("BEGIN READ ONLY")
        assert db.execute("SHOW transaction_read_only").fetchone()[0] == "on"
        assert (
            db.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            == "20261122_0082"
        )
        for table in native_before:
            assert re.fullmatch(r"[a-z_]+", table)
            native_after[table] = db.execute(
                sql.SQL(
                    "SELECT md5(coalesce(string_agg(to_jsonb(t)::text,',' ORDER BY id),'')) FROM {} t WHERE tenant_id=%s"
                ).format(sql.Identifier(table)),
                (fixture["tenant_id"],),
            ).fetchone()[0]
        for key, (table, status) in tables.items():
            assert isinstance(observed[key], int) and observed[key] > 0
            value = db.execute(
                sql.SQL(
                    "SELECT to_jsonb(t) FROM {} t WHERE id=%s AND tenant_id=%s AND project_workspace_id=%s"
                ).format(sql.Identifier(table)),
                (observed[key], fixture["tenant_id"], fixture["project_workspace_id"]),
            ).fetchone()
            assert value and value[0]["status"] == status
            actual[key] = {
                field: value[0][field]
                for field in ("id", "version", "status", "source_hash")
            }
            if key == "passed_test":
                assert value[0]["supersedes_id"] == observed["failed_test"]
        db.rollback()
    assert native_before == native_after, "Chromium changed a native source authority"
    assert observed["mobile"]["scroll"] <= observed["mobile"]["width"] == 390
    screenshots = [
        {"path": str(path.relative_to(QA)), "sha256": digest(path)}
        for path in sorted(raw_path.parent.glob("*.png"))
    ]
    assert len(screenshots) >= 7
    result = {
        **raw,
        "status": "PASS",
        "validated_at": datetime.now(UTC).isoformat(),
        "fixture": {
            "path": str(fixture_path.relative_to(QA)),
            "sha256": digest(fixture_path),
        },
        "raw_summary": {
            "path": str(raw_path.relative_to(QA)),
            "sha256": digest(raw_path),
        },
        "runner_proof": {
            "path": str(runner_path.relative_to(QA)),
            "sha256": digest(runner_path),
        },
        "source_cuts": runner.get("source_cuts", {}),
        "stages": [
            "ADMIN",
            "SYSTEMIZATION",
            "COMPLETION",
            "PRECOMMISSIONING",
            "COMMISSIONING",
            "TURNOVER",
            "TRACE_HISTORY_MOBILE",
        ],
        "screenshots": screenshots,
        "native_signatures_before_browser": native_before,
        "native_signatures_after_browser": native_after,
        "independent_database_facts": actual,
        "observer_transaction_read_only": True,
        "ordinary_database_used": False,
    }
    target = QA / args.cut
    target.mkdir(exist_ok=False)
    (target / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "PASS",
                "successful_ui_commands": len(raw["steps"]),
                "native_tables_unchanged": len(native_after),
                "screenshots": len(screenshots),
            }
        )
    )


if __name__ == "__main__":
    main()

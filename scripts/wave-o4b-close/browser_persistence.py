"""Read-only PostgreSQL corroboration of facts actually authored in Chromium."""

import argparse
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204/chromium"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"[A-Za-z0-9-]+", args.cut)
    target = QA / args.cut
    fixture = json.loads((target / "fixture.json").read_text("utf-8"))
    browser = json.loads((target / "browser-evidence.json").read_text("utf-8"))
    assert browser["status"] == "PASS"
    tables = {"request": "maintenance_requests", "schedule": "maintenance_pm_schedules",
              "due_event": "maintenance_pm_due_events", "failure_event": "maintenance_failure_events",
              "work_order": "maintenance_work_orders", "condition": "maintenance_condition_readings",
              "meter_reading": "maintenance_meter_readings"}
    selected = browser["selected"]
    persisted = {}
    preserved = {}
    engine = create_engine(URL)
    with engine.connect() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        assert db.scalar(text("SELECT current_database()")) == "o4a"
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "20261129_0084"
        for key, table in tables.items():
            row = selected[key]
            actual = db.execute(text(f"SELECT * FROM {table} WHERE id=:id"), {"id": row["id"]}).mappings().one()
            assert all(actual[field] == row[field] for field in ("id", "tenant_id", "project_workspace_id", "source_hash", "version"))
            if "status" in row:
                assert actual["status"] == row["status"]
            persisted[key] = dict(actual)
        for key, table in (("tasks", "maintenance_task_executions"), ("usages", "maintenance_resource_usages")):
            persisted[key] = []
            for row in selected[key]:
                actual = db.execute(text(f"SELECT * FROM {table} WHERE id=:id"), {"id": row["id"]}).mappings().one()
                assert actual["source_hash"] == row["source_hash"] and actual["work_order_id"] == selected["work_order"]["id"]
                persisted[key].append(dict(actual))
        for key, table in (("completion", "maintenance_work_completions"), ("service_return", "maintenance_service_returns")):
            row = db.execute(text(f"SELECT * FROM {table} WHERE work_order_id=:id"), {"id": selected["work_order"]["id"]}).mappings().one()
            persisted[key] = dict(row)
        assert persisted["completion"]["execution_snapshot"]["tasks"]
        assert {row["usage_kind"] for row in persisted["completion"]["execution_snapshot"]["usages"]} == {"LABOR", "EQUIPMENT", "MATERIAL"}
        assert persisted["service_return"]["completion_id"] == persisted["completion"]["id"]
        for context in ("main", "meter"):
            entry = fixture[context]
            before = entry["native_and_asset_preservation"]
            checks = {}
            for group in ("native", "asset"):
                actual = {}
                for table in before[group + "_before"]:
                    assert re.fullmatch(r"[a-z_]+", table)
                    actual[table] = db.scalar(text(
                        f"SELECT md5(coalesce(string_agg(to_jsonb(t)::text,',' ORDER BY id),'')) FROM {table} t WHERE tenant_id=:tenant"
                    ), {"tenant": entry["tenant_id"]})
                assert actual == before[group + "_before"]
                checks[group + "_unchanged"] = True
                checks[group + "_after"] = actual
            preserved[context] = checks
        db.rollback()
    proof = {"status": "PASS", "observed_at_utc": datetime.now(UTC).isoformat(), "database": URL,
             "read_only": True, "ordinary_database_used": False, "project_14_used": False,
             "browser_evidence_sha256": hashlib.sha256((target / "browser-evidence.json").read_bytes()).hexdigest(),
             "persisted": persisted, "preservation": preserved,
             "scope": "Canonical SQL rows and completion/resource snapshots corroborate the browser-authored critical lifecycle; upstream O4A and native facts remained unchanged in both synthetic tenants."}
    with (target / "persistence.json").open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, indent=2, ensure_ascii=False, default=str)
    print(json.dumps({"status": "PASS", "selected_sql_facts": sum(len(x) if isinstance(x, list) else 1 for x in persisted.values()),
                      "native_and_asset_preserved": True, "proof": str(target / "persistence.json")}))


if __name__ == "__main__":
    main()

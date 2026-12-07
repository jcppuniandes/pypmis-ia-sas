"""At least three local real HTTP GET samples, bytes, SQL counts and zero DML."""

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--postgres-cut", required=True)
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert all(value.replace("-", "").isalnum() for value in (args.postgres_cut, args.cut))
    target = QA / "performance" / args.cut
    target.mkdir(parents=True, exist_ok=False)
    source = QA / "postgres" / args.postgres_cut
    assert json.loads((source / "result.json").read_text("utf-8"))["status"] == "PASS"
    main_proof = json.loads((source / "lifecycle.json").read_text("utf-8"))
    meter_proof = json.loads((source / "meter/lifecycle.json").read_text("utf-8"))
    os.environ.update(DATABASE_URL=URL, PYPMIS_TEST_DATABASE_URL=URL, PYPMIS_O4A_FIXTURE="disposable-only",
        PYPMIS_O4B_FIXTURE="disposable-only", PYPMIS_O4B_CLOSE_FIXTURE="disposable-only",
        AUTO_CREATE_SCHEMA="false", SEED_DEMO_DATA="false", RATE_LIMIT_ENABLED="false",
        DOCUMENT_STORAGE_PATH=str(ROOT / "outputs/.qa/wave-o4a-20261124/document-storage"))
    sys.path.insert(0, str(ROOT / "backend"))
    from app.database.session import SessionLocal
    from app.domain.models import UserAccount
    from app.main import app
    from app.modules.maintenance_management.models import MODELS
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from tests.maintenance_close_fixture import assert_gets_read_only, call
    from tests.operational_context_fixture import fixture_headers
    rows = []
    with SessionLocal() as db, TestClient(app) as client:
        assert db.bind.url.port == 5571 and db.bind.url.database == "o4a"
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "20261129_0084"
        def context(proof, actor):
            user = db.get(UserAccount, proof["actor_ids"][actor])
            return SimpleNamespace(tenant_id=proof["tenant_id"], project_workspace_id=proof["workspace_id"],
                actor_ids={actor: user.id}, headers={actor: fixture_headers(user)}, close_http=[], client=client)
        main_context = context(main_proof, "maintenance_reader")
        meter_context = context(meter_proof, "maintenance_executor")
        endpoints = [
            ("orders", "/work-orders", main_context, "maintenance_reader"),
            ("detail", f"/work-orders/{main_proof['selected']['critical_order']['id']}", main_context, "maintenance_reader"),
            ("backlog", "/backlog", main_context, "maintenance_reader"),
            ("pm_compliance", "/signals", main_context, "maintenance_reader"),
            ("meter_readings", "/meter-readings", meter_context, "maintenance_executor"),
            ("history", "/history", main_context, "maintenance_reader"),
        ]
        for name, route, f, actor in endpoints:
            samples = []
            for _ in range(3):
                response = call(f, "GET", route, actor=actor)
                assert response.status_code == 200, response.text
                sample = f.close_http[-1]
                assert not sample["dml"]
                count = len(response.json().get("items", [])) if isinstance(response.json(), dict) else None
                samples.append({"elapsed_ms": sample["elapsed_ms"], "sql_count": sample["sql_count"],
                                "bytes": sample["bytes"], "dml_count": len(sample["dml"]), "returned_rows": count})
            volume = {model.__tablename__: db.scalar(text(
                f"SELECT count(*) FROM {model.__tablename__} WHERE tenant_id=:tenant"), {"tenant": f.tenant_id}) for model in MODELS}
            rows.append({"operation": name, "path": route, "tenant_id": f.tenant_id, "workspace_id": f.project_workspace_id,
                         "samples": samples, "median_ms": median(s["elapsed_ms"] for s in samples),
                         "median_sql": median(s["sql_count"] for s in samples),
                         "median_bytes": median(s["bytes"] for s in samples), "volume": volume})
        assert_gets_read_only(main_context)
        assert_gets_read_only(meter_context)
    sources = json.loads((source / "result.json").read_text("utf-8"))["source_sha256"]
    unchanged = all(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == value for path, value in sources.items())
    assert unchanged
    proof = {"status": "PASS", "observed_at_utc": datetime.now(UTC).isoformat(), "database": URL,
             "samples_per_operation": 3, "ordinary_database_used": False, "dml_on_get": 0,
             "measurements": rows, "source_sha256": sources,
             "limits": "Single-process local HTTP/TestClient; existing small synthetic volumes; no load, SLA or production capacity claim. Historical O4A measurements are not rerun or merged."}
    (target / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(json.dumps({"status": proof["status"], "measurements": [{k: v for k, v in row.items() if k in
                     {"operation", "median_ms", "median_sql", "median_bytes"}} for row in rows]}))


if __name__ == "__main__":
    main()

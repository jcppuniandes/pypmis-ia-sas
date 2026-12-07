"""Prepare explicit isolated browser identities; never author maintenance facts."""

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204/chromium"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"[A-Za-z0-9-]+", args.cut)
    target = QA / args.cut
    target.mkdir(parents=True, exist_ok=False)
    os.environ.update(DATABASE_URL=URL, PYPMIS_TEST_DATABASE_URL=URL, PYPMIS_O4B_FIXTURE="disposable-only",
                      AUTO_CREATE_SCHEMA="false", SEED_DEMO_DATA="false", RATE_LIMIT_ENABLED="false",
                      DOCUMENT_STORAGE_PATH=str(ROOT / "outputs/.qa/wave-o4a-20261124/document-storage"))
    sys.path.insert(0, str(ROOT / "backend"))
    from app.database.session import SessionLocal
    from app.main import app
    from app.modules.maintenance_management.models import MODELS
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select, text
    from tests.maintenance_close_fixture import capture, setup_close, setup_meter_close

    contexts = {}
    with SessionLocal() as db, TestClient(app) as client:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "20261129_0084"
        for label, builder in (("main", setup_close), ("meter", setup_meter_close)):
            f = builder(db, client, credentials=True)
            assert f.project_workspace_id != 14 and f.legacy_project_id != 14
            contexts[label] = {
                "tenant_id": f.tenant_id, "project_workspace_id": f.project_workspace_id,
                "legacy_project_id": f.legacy_project_id, "asset_id": f.asset_id, "location_id": f.location_id,
                "template_id": getattr(f, "template_id", None), "meter_definition_id": getattr(f, "meter_definition_id", None),
                "material_item_id": getattr(f, "asset_material_id", None),
                "completion_document": getattr(f, "completion_document", None),
                "password": f.browser_password,
                "users": {name: user.email for name, user in f.users.items() if name.startswith("maintenance_")},
                "user_ids": {name: user.id for name, user in f.users.items() if name.startswith("maintenance_")},
                "native_and_asset_preservation": capture(f),
                "existing_maintenance_counts": {model.__tablename__: db.scalar(select(func.count(model.id)).where(
                    model.tenant_id == f.tenant_id)) for model in MODELS},
            }
    manifest = {"observed_at_utc": datetime.now(UTC).isoformat(), "database": URL,
                "ordinary_database_used": False, "project_14_used": False, **contexts,
                "maintenance_business_facts_authored_by_fixture": False,
                "fixture_preparation": "Reused canonical O4A identities and evidence. Explicit new isolated login credentials, duty assignments and module enablement only. Prior O4B facts remain present but are not reused as the browser's new maintenance chain."}
    with (target / "fixture.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, ensure_ascii=False)
    print(json.dumps({"fixture": str(target / "fixture.json"), "business_commands_authored": False,
                      "tenants": [f["tenant_id"] for f in contexts.values()]}))


if __name__ == "__main__":
    main()

"""Create real upstream O3C facts; Chromium must author every O4A fact itself."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    assert Path(args.run).name == args.run and args.run not in {".", "..", ""}
    target = QA / "browser-fixtures" / args.run
    assert not target.exists(), "Preserve prior browser evidence"
    os.environ.update(DATABASE_URL=URL, PYPMIS_TEST_DATABASE_URL=URL, PYPMIS_O4A_FIXTURE="disposable-only",
                      AUTO_CREATE_SCHEMA="false", SEED_DEMO_DATA="false", RATE_LIMIT_ENABLED="false",
                      DOCUMENT_STORAGE_PATH=str(QA / "browser-document-storage"))
    os.environ.pop("PYPMIS_O4A_REUSE_NATIVE", None)
    sys.path.insert(0, str(ROOT / "backend"))
    from app.database.session import SessionLocal
    from app.domain.models import AdminConfiguration, SecurityRole
    from app.main import app
    from app.modules.asset_information.migration_schema import MODELS
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select, text
    from tests.asset_information_release_fixture import (
        assert_database,
        native_signatures,
        setup,
    )
    from tests.engineering_release_fixture import request
    from tests.test_procurement_o2b_release import expect
    with SessionLocal() as db, TestClient(app) as client:
        assert_database(db)
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "20261124_0083"
        f = setup(db, client, credentials=True, publish=False)
        # Populate this existing shell prerequisite legitimately before UAT,
        # rather than suppressing its missing-row response in the browser.
        legacy_setup = f"/api/v1/projects/{f.legacy_project_id}/operational-setup"
        expect(request(f, "PUT", legacy_setup, actor="admin", payload={
            "project_number": "O4A-BROWSER-" + f.token, "setup_template": "O4A isolated browser upstream",
            "attribute_form": "Governed project operational setup", "permissions_configured": True,
            "modules_configured": True, "cost_sheet_ready": True, "funding_sheet_ready": True,
            "p6_mapping_ready": True, "status": "ready"}), 200)
        counts = {model.__tablename__: db.scalar(select(func.count(model.id)).where(model.tenant_id == f.tenant_id))
                  for model in MODELS}
        assert not any(counts.values()), "Browser fixture must contain no O4A facts"
        assert not db.scalar(select(AdminConfiguration.id).where(AdminConfiguration.tenant_id == f.tenant_id,
            AdminConfiguration.kind == "asset_information_profile")), "Browser must author its own asset profile"
        skill = db.scalar(select(SecurityRole.id).where(SecurityRole.tenant_id == f.tenant_id,
                                                       SecurityRole.code == "asset_maintenance_preparer"))
        users = {name: row for name, row in f.users.items() if row.tenant_id == f.tenant_id}
        manifest = {"database": "o4a@127.0.0.1:5571/o4a", "ordinary_database_used": False,
            "o4a_facts_precreated": False, "asset_profile_precreated": False, "asset_counts_before_browser": counts,
            "tenant_id": f.tenant_id, "project_workspace_id": f.project_workspace_id,
            "legacy_project_id": f.legacy_project_id, "password": f.password,
            "users": {name: row.email for name, row in users.items()},
            "user_ids": {name: row.id for name, row in users.items()}, "asset_skill_role_id": skill,
            "system_id": f.completion_system["id"], "subsystem_id": f.completion_subsystem["id"],
            "scope_id": f.scope_items[0]["id"], "ifc_id": f.ifc["id"], "material_item_id": f.asset_material_id,
            "vendor_id": f.chain["po"]["vendor_id"], "turnover_acceptance_id": f.turnover_acceptance["id"],
            "document_reference": f.completion_document, "as_built_revision_id": f.completion_as_built_revision["id"],
            "as_built_document_reference": f.completion_as_built_document,
            "native_signatures_before_browser": native_signatures(f)}
    target.mkdir(parents=True, exist_ok=False)
    (target / "fixture.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"fixture": str(target / "fixture.json"), "tenant_id": manifest["tenant_id"],
                      "workspace_id": manifest["project_workspace_id"], "o4a_facts_precreated": False}), flush=True)


if __name__ == "__main__":
    main()

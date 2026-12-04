"""Create real upstream evidence only; Chromium must author every O3C fact."""

import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o3c-20261122/browser-synthetic"
URL = "postgresql+psycopg://o3c:o3c@127.0.0.1:5569/o3c"


def main():
    if (
        os.getenv("DATABASE_URL") != URL
        or os.getenv("PYPMIS_TEST_DATABASE_URL") != URL
        or os.getenv("PYPMIS_O3C_FIXTURE") != "disposable-only"
        or os.getenv("AUTO_CREATE_SCHEMA", "").lower() not in {"false", "0"}
        or os.getenv("SEED_DEMO_DATA", "").lower() not in {"false", "0"}
    ):
        raise RuntimeError(
            "Explicit O3C loopback5569-only fixture with create_all and demo seed disabled required"
        )
    run_name = os.getenv("O3C_BROWSER_RUN", "browser-attempt1")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_name):
        raise RuntimeError("Expected one bounded browser run identifier, never a path")
    output = QA / run_name
    if output.exists():
        raise RuntimeError(
            "Preserve prior browser evidence; select a fresh O3C_BROWSER_RUN"
        )
    sys.path.insert(0, str(ROOT / "backend"))
    from app.database.session import SessionLocal
    from app.main import app
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from tests.engineering_release_fixture import TODAY, request
    from tests.systems_completion_release_fixture import native_signatures, setup
    from tests.test_procurement_o2b_release import expect

    with SessionLocal() as db, TestClient(app) as client:
        assert (
            db.scalar(text("SELECT version_num FROM alembic_version"))
            == "20261122_0082"
        )
        f = setup(db, client, credentials=True, publish=False)
        assert not any(f.completion_initial_counts.values()), (
            "Browser source fixture must contain no O3C records"
        )
        # The legacy ADMIN shell reads this native upstream record. Provision it
        # legitimately instead of suppressing its otherwise expected missing-row
        # 404 in Chromium, while still leaving every O3C record absent.
        operational_setup_path = (
            f"/api/v1/projects/{f.legacy_project_id}/operational-setup"
        )
        operational_setup = expect(
            request(
                f,
                "PUT",
                operational_setup_path,
                actor="admin",
                payload={
                    "project_number": f"O3C-BROWSER-{f.token}",
                    "setup_template": "Isolated browser upstream validation",
                    "attribute_form": "Governed project operational setup",
                    "permissions_configured": True,
                    "modules_configured": True,
                    "cost_sheet_ready": True,
                    "funding_sheet_ready": True,
                    "p6_mapping_ready": True,
                    "status": "ready",
                },
            ),
            200,
        )
        for actor in ("completion_configurator", "completion_publisher"):
            observed_setup = expect(
                request(f, "GET", operational_setup_path, actor=actor), 200
            )
            assert observed_setup["id"] == operational_setup["id"]
        measurement = expect(
            request(
                f,
                "GET",
                f"/api/v1/progress/projects/{f.project_workspace_id}/measurements/{f.completion_native_measurement_id}",
                actor="cost_controller",
            ),
            200,
        )
        own_users = {
            name: user
            for name, user in f.users.items()
            if user.tenant_id == f.tenant_id
        }
        manifest = {
            "database": "o3c@127.0.0.1:5569/o3c",
            "ordinary_database_used": False,
            "tenant_id": f.tenant_id,
            "project_workspace_id": f.project_workspace_id,
            "legacy_project_id": f.legacy_project_id,
            "password": f.password,
            "users": {name: user.email for name, user in own_users.items()},
            "user_ids": {name: user.id for name, user in own_users.items()},
            "scope_item_id": f.scope_items[0]["id"],
            "plan_item_id": f.plan_items[0]["id"],
            "scope_unit": f.scope_items[0]["unit"],
            "iwp_id": f.field_released_iwp["id"],
            "workfront_id": f.field_front["id"],
            "production_id": f.field_production["id"],
            "quality_acceptance_id": f.quality_acceptance["id"],
            "quality_inspection_id": f.quality_inspection["id"],
            "document_id": f.completion_document["document_id"],
            "attachment_id": f.completion_document["attachment_id"],
            "document_reference": f.completion_document,
            "ifc_id": f.ifc["id"],
            "field_source": f.completion_field_pin,
            "quality_source": f.completion_quality_pin,
            "engineering_source": f.completion_engineering_pin,
            "as_built_revision_id": f.completion_as_built_revision["id"],
            "as_built_document_reference": f.completion_as_built_document,
            "as_built_source": f.completion_as_built_pin,
            "native_measurement_id": measurement["id"],
            "native_measurement_numerator": measurement["numerator"],
            "native_measurement_status": measurement["status"],
            "upstream_operational_setup_id": operational_setup["id"],
            "upstream_operational_setup_verified": True,
            "period_id": f.current_period["id"],
            "effective_date": TODAY.isoformat(),
            "created_at_utc": datetime.now(UTC).isoformat(),
            "completion_counts_before_browser": f.completion_initial_counts,
            "native_signatures_before_browser": native_signatures(f),
            "o3c_facts_precreated": False,
            "completion_profile_precreated": False,
            "provisioning": "Real Scope Engineering Field verified production approved DCR Quality acceptance and native partial Field Progress adoption; no completion facts, certificates, profile or O3C consumer decisions pre-created",
        }
    output.mkdir(parents=True, exist_ok=False)
    target = output / "fixture.json"
    target.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "manifest": str(target),
                "tenant_id": manifest["tenant_id"],
                "workspace_id": manifest["project_workspace_id"],
                "o3c_facts_precreated": False,
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()

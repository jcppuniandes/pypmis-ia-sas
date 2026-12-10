"""Provision genuine, distinct instruments for the isolated Chromium scenario."""
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.operational_context_fixture import fixture_headers

from app.database.session import SessionLocal
from app.domain.models import UserAccount
from app.main import app


@pytest.mark.skipif(os.getenv("O4B1_PG") != "isolated", reason="disposable PostgreSQL only")
def test_prepare_mixed_browser_scenario():
    out = Path(__file__).resolve().parents[2] / "outputs/.qa/o4b1-pending"
    out.mkdir(exist_ok=True, parents=True)
    with SessionLocal() as db, TestClient(app) as client:
        url = db.get_bind().url
        assert (url.host, url.port, url.database) == ("127.0.0.1", 5571, "o4b1_validation_1210")
        assert db.scalar(text("select current_database()")) == url.database
        tag = uuid4().hex[:10].upper()
        now = datetime.now(UTC)
        def post(module, path, actor, data, expected=201, version=0):
            r = client.post(f"/api/v1/{module}/projects/177375994/{path}", json={
                "reason": "Ensayo aislado de sustitución física y cumplimiento", **data
            }, headers=fixture_headers(db.get(UserAccount, actor)) | {
                "If-Match": str(version), "Idempotency-Key": uuid4().hex})
            assert r.status_code == expected, r.text
            return r.json()
        meters = [post("asset-information","meters",327,dict(asset_id=9,code=f"QA-{tag}-{i}",
            description="Horómetro de ensayo",meter_type="HOURS",uom="h",measurement_basis="Operating hours",
            effective_from=(now-timedelta(days=1)).isoformat()))["id"] for i in (1,2)]
        for minutes, value in [(20,990),(15,998)]:
            post("maintenance-management","meter-readings",857,dict(asset_id=9,meter_definition_id=meters[0],
                observed_at=(now-timedelta(minutes=minutes)).isoformat(),reading_value=value,uom="h",
                evidence_documents=[dict(document_id=10,attachment_id=10)]))
        series="MT-"+tag
        rule=post("maintenance-management","recurrence/rules",855,dict(schedule_id=10,series=series,
            meter_id=meters[0],step=100,anchor=0,zone="America/Bogota",starts_at="2026-12-01T00:00:00Z",
            ends_at="2027-02-28T23:59:59Z"))
        post("maintenance-management",f"recurrence/rules/{rule['id']}/approve",856,{},200,1)
        (out/"scenario.json").write_text(json.dumps(dict(meters=meters,series=series,rule=rule["id"])))

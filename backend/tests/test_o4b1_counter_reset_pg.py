import json
import os
from datetime import UTC,datetime,timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.operational_context_fixture import fixture_headers

from app.database.session import SessionLocal
from app.domain.models import UserAccount
from app.main import app


@pytest.mark.skipif(os.getenv("O4B1_PG")!="isolated",reason="requires disposable baseline")
def test_physical_reset_persists_balance_and_original_readings():
    root=Path(__file__).resolve().parents[2]
    hist=root/"outputs/.qa/wave-o4a-20261124/native-fixtures"
    actor=json.loads(next(hist.glob("native-fixture-b7429d8e4*.json")).read_text())["user_ids"]["admin"]
    with SessionLocal() as db, TestClient(app) as c:
        assert db.get_bind().url.port==5571 and db.scalar(text("select current_database()"))=="o4b1_validation_1210"
        prefix="/api/v1/maintenance-management/projects/115095529/counter/segments"
        def native():
            return db.execute(text("select id,reading_value,uom,observed_at from maintenance_meter_readings where tenant_id=5 and asset_id=3 and meter_definition_id=1 order by observed_at,id")).all()
        before=native()
        r=before[-1]; last=db.execute(text("select id,balance,initial_value from maintenance_counter_segments where tenant_id=5 and asset_id=3 and original_meter=1 order by effective_at desc limit 1")).first()
        raw=r.reading_value;balance=raw
        if last:
            raw=db.scalar(text("select value from maintenance_segment_readings where segment_id=:id order by observed_at desc limit 1"),{"id":last.id})
            raw=raw if raw is not None else last.initial_value
            balance=last.balance+raw-last.initial_value
        def post(url,user,body):
            return c.post(url,json=body|{"reason":"Ensayo autorizado de continuidad del instrumento","evidence_documents":[{"document_id":7,"attachment_id":7}]},
                          headers=fixture_headers(db.get(UserAccount,user))|{"If-Match":"0","Idempotency-Key":uuid4().hex})
        at=datetime.now(UTC)-timedelta(seconds=5)
        payload={"asset_id":3,"original_meter":1,"old_meter":1,"new_meter":1,"final_value":str(raw),"initial_value":"5","effective_at":at.isoformat(),"uom":"h"}
        assert post(prefix,571,payload).status_code==403
        saved=post(prefix,actor,payload)
        assert saved.status_code==201,saved.text
        sid=saved.json()["id"]
        assert Decimal(saved.json()["balance"])==balance
        reading={"value":"7","uom":"h","observed_at":datetime.now(UTC).isoformat()}
        assert post(prefix+f"/{sid}/readings",571,reading|{"uom":"km"}).status_code==422
        result=post(prefix+f"/{sid}/readings",571,reading)
        assert result.status_code==201,result.text
        assert Decimal(result.json()["accumulated"])==balance+2
        assert before==native()
        (root/"outputs/.qa/o4b1-revision-1210/reset.json").write_text(json.dumps({"segment":sid,"instrument":1,
          "prior":str(balance),"initial":"5","reading":"7","accumulated":result.json()["accumulated"],"unchanged_native_rows":len(before)}))

"""Supplement (not replace) the historical O4A route-absence test on the integrated 0084 API."""
import json
import os
import sys
from types import SimpleNamespace
from uuid import uuid4
from common import QA,ROOT,URL,assert_freeze,assert_isolated

def main():
    cut="pagination-1206"
    assert_isolated()
    assert_freeze(QA/"release"/cut/"freeze.json")
    origin=json.loads((QA/"postgres"/cut/"lifecycle.json").read_text("utf-8"))
    os.environ.update(DATABASE_URL=URL, AUTO_CREATE_SCHEMA="false", SEED_DEMO_DATA="false",RATE_LIMIT_ENABLED="false")
    sys.path.insert(0,str(ROOT/"backend"))
    from app.database.session import SessionLocal
    from app.domain.models import UserAccount
    from app.main import app
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from tests.maintenance_close_fixture import call
    from tests.operational_context_fixture import fixture_headers
    with SessionLocal() as db, TestClient(app) as client:
        actor=db.get(UserAccount,origin["actor_ids"]["asset_preparer"])
        assert actor.tenant_id==origin["tenant_id"] and db.bind.url.port==5571
        f=SimpleNamespace(client=client,actor_ids={"asset_preparer":actor.id},close_http=[],
                          headers={"asset_preparer":fixture_headers(actor)},project_workspace_id=origin["workspace_id"])
        valid=next(x for x in origin["commands"] if x["method"]=="POST" and x["path"].endswith("/work-orders") and x["status"]==201)
        payload=valid["payload"]|{"code":"CLOSE-SOD-"+uuid4().hex[:14]}
        check=text("SELECT id,version,source_hash FROM maintenance_work_orders WHERE tenant_id=:t ORDER BY id")
        before=db.execute(check,{"t":actor.tenant_id}).all()
        reply=call(f,"POST","/work-orders",actor="asset_preparer",payload=payload)
        after=db.execute(check,{"t":actor.tenant_id}).all()
        assert reply.status_code==403 and before==after,(reply.status_code,reply.text)
    proof={"status":"PASS","historical_suite_reclassified":False,"accepted_payload_source":valid["path"],
           "persisted_work_orders_unchanged":True,"work_orders_observed":len(before),"commands":f.close_http}
    with (QA/"postgres"/cut/"asset-actor-0084.json").open("x",encoding="utf-8") as out:
        json.dump(proof,out,indent=2,ensure_ascii=False)

if __name__=="__main__":
    main()

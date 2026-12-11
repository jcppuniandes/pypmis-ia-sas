import json,os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import select,text
from tests.test_scope_foundation_release import request,item,revision,success,REASON
from tests.operational_context_fixture import fixture_headers
from app.database.session import SessionLocal
from app.domain.models import UserAccount
from app.main import app
q=Path(__file__).resolve().parents[2]
s=json.loads((q/"setup.json").read_text())
a=json.loads(Path(os.environ["PILOT_PRIVATE"]).read_text())
out={}
with SessionLocal() as db,TestClient(app) as c:
    assert db.get_bind().url.port==5571 and db.scalar(text("select current_database()"))=="scope_pilot_1210"
    f=SimpleNamespace(client=c,project_workspace_id=s["workspace"],headers={k:fixture_headers(db.scalar(select(UserAccount).where(UserAccount.email==e))) for k,e in a["users"].items()})
    ctrl=item(f,"NEG-"+uuid4().hex[:7],quantity=100,unit="m")
    revision(f,[ctrl])
    def body(code,qty):return dict(code=code,name=code,allocations=[dict(scope_item_id=ctrl["id"],quantity=qty,unit="m")],**REASON)
    def create(code,qty,**kw):return request(f,"POST","/plan-items",payload=body(code,qty),**kw)
    first="A-"+uuid4().hex[:7]
    k=uuid4().hex
    p=success(create(first,60,actor="scope_manager",key=k),201)
    assert success(create(first,60,actor="scope_manager",key=k),201)["id"]==p["id"]
    url=f"/plan-items/{p['id']}/publish"
    bad=request(f,"POST",url,actor="publisher",version=p["version"]+8,payload=REASON)
    assert bad.status_code in (409,412),bad.text
    partial=request(f,"POST",url,actor="publisher",version=p["version"],payload=REASON)
    assert partial.status_code==422 and "RECONCILIATION_REQUIRED" in partial.text
    excess=create("BAD-"+first,50,actor="scope_manager")
    assert excess.status_code==422 and "OVERALLOCATED" in excess.text,excess.text
    denied=create("READ-"+first,40,actor="executive")
    assert denied.status_code==403,denied.text
    second=success(create("B-"+first,40,actor="scope_manager"),201)
    success(request(f,"POST",url,actor="publisher",version=p["version"],payload=REASON))
    success(request(f,"POST",f"/plan-items/{second['id']}/publish",actor="publisher",version=second["version"],payload=REASON))
    rows=db.execute(text("select p.id,p.version,p.status,l.quantity,l.unit from scope_plan_items p join scope_plan_item_links l on p.id=l.plan_item_id where l.scope_item_id=:i order by p.id"),{"i":ctrl["id"]}).mappings().all()
    assert len(rows)==2 and sum(r["quantity"] for r in rows)==100
    out.update(item=ctrl["id"],rows=[dict(r) for r in rows],replay=p["id"],stale=bad.status_code,excess=excess.status_code,reader=denied.status_code)
    (q/"api.json").write_text(json.dumps(out,indent=2,default=str))

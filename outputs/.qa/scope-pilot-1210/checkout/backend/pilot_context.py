import json,os
from pathlib import Path
from sqlalchemy import select,text
from fastapi.testclient import TestClient
from app.main import app
from app.database.session import SessionLocal
from app.domain.models import EnterpriseWorkspace,UserAccount,SecurityAccessAssignment as Grant,WorkspaceModuleSetting
from tests.operational_context_fixture import fixture_headers
q=Path(__file__).resolve().parents[2]
f=json.loads(Path(os.environ["PILOT_PRIVATE"]).read_text());t=f["tenant"];w=f["workspace"]
with SessionLocal() as db,TestClient(app) as c:
    assert db.get_bind().url.port==5571 and db.scalar(text("select current_database()"))=="scope_pilot_1210"
    user=db.scalar(select(UserAccount).where(UserAccount.tenant_id==t,UserAccount.email==f["users"]["scope_manager"]))
    admin=db.scalar(select(UserAccount).where(UserAccount.tenant_id==t,UserAccount.email==f["users"]["admin"]))
    g=db.scalar(select(Grant).where(Grant.user_id==user.id,Grant.workspace_id==w))
    results={}
    for label,suffix,enabled in [("empty","other_project",True),("disabled","contractor",False)]:
        ws=db.scalar(select(EnterpriseWorkspace).where(EnterpriseWorkspace.tenant_id==t,EnterpriseWorkspace.name.like("O1A "+suffix.title()+" %")))
        assert ws and ws.id not in (14,w) and ws.workspace_type_code=="project"
        db.add(Grant(tenant_id=t,user_id=user.id,role_id=g.role_id,subject_type="user",scope_type="workspace",workspace_id=ws.id,status="active",granted_by_user_id=admin.id))
        db.add(WorkspaceModuleSetting(tenant_id=t,workspace_id=ws.id,module_key="scope-manager",enabled=enabled,updated_by_user_id=admin.id))
        db.commit()
        headers=fixture_headers(user)
        route=f"/workspaces/{ws.id}/scope-manager"
        result=c.post(f"/api/v1/workspaces/{ws.id}/open",json={"route":route},headers=headers)
        results[label]={"workspace":ws.id,"status":result.status_code}
        if enabled:
            assert result.status_code==200,result.text
            rows=c.get(f"/api/v1/scope/projects/{ws.id}/overview",headers=headers)
            assert rows.status_code==200 and rows.json()["items"]==rows.json()["plan_items"]==[]
        else:
            assert result.status_code==409 and "WORKSPACE_ROUTE_NOT_OPERATIONAL" in result.text
            results[label]["reason"]="WORKSPACE_ROUTE_NOT_OPERATIONAL"
        (q/"context.json").write_text(json.dumps(results,indent=2))

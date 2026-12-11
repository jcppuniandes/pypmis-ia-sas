from pathlib import Path
import json,secrets,os
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.test_scope_foundation_release import create_scope_fixture,profile,item,revision,DEFAULT_PROFILE,OPERATIONAL_PROFILE,success,request
from app.database.session import SessionLocal
from app.main import app
from app.core.security import hash_password
from app.domain.models import AuthCredential,ProjectMembership

out=Path(__file__).resolve().parents[2]
with SessionLocal() as db, TestClient(app) as client:
    u=db.get_bind().url
    assert (u.host,u.port,u.database)==("127.0.0.1",5571,"scope_pilot_1210") and db.scalar(text("select current_database()"))==u.database
    f=create_scope_fixture(db)
    f.client=client
    pw=secrets.token_urlsafe(25)
    for label in ["scope_manager","executive","unassigned","publisher","admin"]:
        user=f.users[label]
        db.add(AuthCredential(tenant_id=f.tenant_id,user_id=user.id,provider="local",password_hash=hash_password(pw),is_active=True))
        if label!="unassigned":
            db.add(ProjectMembership(tenant_id=f.tenant_id,user_id=user.id,project_id=f.legacy_project_id,role="Executive Viewer",can_configure=False,can_capture_cost=False,can_capture_progress=False))
    db.commit()
    profile(f,"/api/v1/operational",OPERATIONAL_PROFILE)
    profile(f,"/api/v1/scope",DEFAULT_PROFILE|{"quantity_tolerance":"0"})
    row=item(f,"ALC-100",quantity=100,unit="m",name="Partida de control del piloto")
    rev=revision(f,[row])
    private=Path(os.environ["PILOT_PRIVATE"]).resolve()
    assert private.is_relative_to(Path(os.environ["TEMP"]).resolve()) and not private.exists()
    private.write_text(json.dumps(dict(password=pw,tenant=f.tenant_id,users={k:v.email for k,v in f.users.items()},workspace=f.project_workspace_id)))
    results={"workspace":f.project_workspace_id,"legacy":f.legacy_project_id,"item":row["id"],"revision":rev["id"],"tenant":f.tenant_id}
    for role in ["scope_manager","executive","unassigned","foreign"]:
        results[role]={p:request(f,"GET",p,actor=role).status_code for p in ["/overview",f"/api/v1/workspaces/{f.project_workspace_id}/context"]}
    (out/"setup.json").write_text(json.dumps(results,indent=2))
    print(results)

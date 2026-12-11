"""Rotate/revoke only the five generated pilot accounts in the named disposable clone."""
import json,os,secrets,sys
from pathlib import Path
from sqlalchemy import create_engine,text
from app.core.security import hash_password

p=Path(os.environ["PILOT_PRIVATE"]).resolve()
assert p.is_relative_to(Path(os.environ["TEMP"]).resolve())
f=json.loads(p.read_text())
q=Path(__file__).resolve().parents[2]
known=json.loads((q/"setup.json").read_text())
assert known["tenant"]==f["tenant"] and f["workspace"]==known["workspace"]
e=create_engine(os.environ["DATABASE_URL"])
assert (e.url.host,e.url.port,e.url.database)==("127.0.0.1",5571,"scope_pilot_1210")
active=sys.argv[1]=="rotate"
pw=secrets.token_urlsafe(40)
hashed=hash_password(pw)
with e.begin() as db:
    assert db.scalar(text("select current_database()"))==e.url.database
    for role in ["scope_manager","executive","unassigned","publisher","admin"]:
        r=db.execute(text("update auth_credentials set password_hash=:p,is_active=:a where tenant_id=:t and provider='local' and user_id=(select id from user_accounts where email=:email and tenant_id=:t)"),dict(p=hashed,a=active,t=f["tenant"],email=f["users"][role]))
        assert r.rowcount==1
if active:p.write_text(json.dumps(f|{"password":pw}))
print("Cinco accesos sintéticos", "rotados" if active else "desactivados")

"""Isolated pilot: compare stored records around a reader's UI/API checks."""
import datetime as dt
import hashlib
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy import create_engine, text
from app.core.security import hash_password

q = Path(__file__).resolve().parents[2]
out = q / "close-scope"
out.mkdir(exist_ok=True)
meta = json.loads((q / "setup.json").read_text())
assert (meta["workspace"], meta["tenant"], meta["item"], meta["revision"]) == (164155964,41,69,21)
url = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/scope_pilot_1210"
engine = create_engine(url)
old = json.loads(Path(os.environ["PILOT_IDENTITY_SOURCE"]).read_text())
assert (old["workspace"], old["tenant"]) == (meta["workspace"], meta["tenant"])
email = old["users"]["executive"]
def credential(active, secret):
    with engine.begin() as db:
        assert db.scalar(text("select current_database()")) == "scope_pilot_1210"
        n = db.execute(text("""update auth_credentials set password_hash=:ph, is_active=:active
                  where tenant_id=41 and provider='local' and user_id=
                  (select id from user_accounts where tenant_id=41 and email=:email)
                  returning is_active"""), dict(ph=hash_password(secret),active=active,email=email)).scalar_one()
        assert n == active
def snapshot():
    rows={}
    with engine.connect() as db:
        db.exec_driver_sql("SET TRANSACTION READ ONLY")
        for table,clause in [("scope_items","id=69"),("scope_baselines","id=21"),("scope_plan_items","id IN (72,73)"),("scope_plan_item_links","plan_item_id IN (72,73)")]:
            raw=db.execute(text(f"select to_jsonb(s)::text from {table} s where tenant_id=41 and project_workspace_id=164155964 and {clause} order by id")).scalars().all()
            assert len(raw)==(2 if table in ("scope_plan_items","scope_plan_item_links") else 1)
            rows[table]=hashlib.sha256("\n".join(raw).encode()).hexdigest()
        facts=[dict(x) for x in db.execute(text(json.loads((q/"sql.json").read_text())["query"]), dict(id=69,t=41,w=164155964)).mappings()]
        item=db.execute(text("select id,scope_code,source_type,quantity,unit,revision,baseline_reference,status,version from scope_items where id=69 and tenant_id=41 and project_workspace_id=164155964")).mappings().one()
    return {"rows_sha256": rows, "item":dict(item),"plans":facts}
with tempfile.TemporaryDirectory(prefix="ppmis-piloto-lector-") as temp:
    file=Path(temp)/"reader.json"
    pw=secrets.token_urlsafe(40)
    before=snapshot()
    (out/"sql-before.json").write_text(json.dumps(before,default=str,indent=2))
    file.write_text(json.dumps(dict(email=email,password=pw)))
    try:
        credential(True,pw)
        subprocess.run([sys.executable,str(q/"run_browser.py"),"close_scope_checks.cjs"],env=os.environ|{"PILOT_READER":str(file)},check=True)
    finally:
        credential(False,secrets.token_urlsafe(40))
        after=snapshot()
        evidence=dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),database=engine.url.database,tenant=41,workspace=164155964,after=after,unchanged=before==after,reader_disabled=True)
        (out/"sql-after.json").write_text(json.dumps(evidence,default=str,indent=2))
        assert before==after

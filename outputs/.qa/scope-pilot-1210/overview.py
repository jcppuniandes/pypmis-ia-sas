"""Authenticated API projection checked against the independent, read-only SQL result."""
import json,os
from urllib.request import Request,urlopen
from pathlib import Path
q=Path(__file__).resolve().parent
f=json.loads(Path(os.environ["PILOT_PRIVATE"]).read_text())
s=json.loads((q/"sql.json").read_text())["rows"]
base="http://127.0.0.1:5548/api/v1"
def read(req):
    with urlopen(req,timeout=30) as r:return json.load(r)
t=read(Request(base+"/auth/login",data=json.dumps(dict(email=f["users"]["executive"],password=f["password"],tenant_id=f["tenant"])).encode(),headers={"Content-Type":"application/json"}))
r=read(Request(base+f"/scope/projects/{f['workspace']}/overview",headers={"Authorization":"Bearer "+t["access_token"]}))
items=r.get("items",r.get("scope_items",[]))
i=next(x for x in items if x["scope_code"]=="ALC-100")
observed=[]
for sql in s:
    plan=next(x for x in r["plan_items"] if x["id"]==sql["id"])
    a=next(a for a in plan["allocations"] if a["scope_item_id"]==i["id"])
    assert float(a["quantity"])==float(sql["quantity"]) and a["unit"]==sql["unit"] and plan["version"]==sql["version"] and plan["status"]==sql["status"]
    observed.append(dict(id=plan["id"],quantity=a["quantity"],unit=a["unit"],version=plan["version"],status=plan["status"]))
(q/"overview.json").write_text(json.dumps({"item":{k:i[k] for k in ["id","scope_code","quantity","source_type","revision","status","baseline_reference"]},"plans":observed},indent=2))

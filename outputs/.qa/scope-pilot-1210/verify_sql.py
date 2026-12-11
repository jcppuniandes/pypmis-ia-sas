import os,json
from pathlib import Path
from sqlalchemy import create_engine,text
q=Path(__file__).resolve().parent
s=json.loads((q/"setup.json").read_text()); a=json.loads((q/"after.json").read_text())
ids=next(i["value"] for i in a["checks"] if i["label"]=="publicados")
e=create_engine(os.environ["DATABASE_URL"])
assert (e.url.host,e.url.port,e.url.database)==("127.0.0.1",5571,"scope_pilot_1210")
query="""SELECT i.scope_code,i.source_type,i.quantity AS approved_quantity,i.revision,i.baseline_reference,
    p.id,p.version,p.code,p.status,p.created_by,p.published_by,l.unit,l.quantity
    FROM scope_items i JOIN scope_plan_item_links l ON l.scope_item_id=i.id
    JOIN scope_plan_items p ON p.id=l.plan_item_id WHERE i.id=:id AND i.tenant_id=:t AND i.project_workspace_id=:w
    AND p.tenant_id=i.tenant_id AND p.project_workspace_id=i.project_workspace_id ORDER BY p.id"""
with e.connect() as c:
    c.exec_driver_sql("SET TRANSACTION READ ONLY")
    rows=c.execute(text(query),{"id":s["item"],"t":s["tenant"],"w":s["workspace"]}).mappings().all()
    assert [x["id"] for x in rows]==ids and [x["quantity"] for x in rows]==[60,40]
    assert all(x["status"]=="PUBLISHED" and x["unit"]=="m" and x["created_by"]!=x["published_by"] and x["approved_quantity"]==100 for x in rows)
    (q/"sql.json").write_text(json.dumps({"query":query,"rows":[dict(x) for x in rows]},indent=2,default=str))

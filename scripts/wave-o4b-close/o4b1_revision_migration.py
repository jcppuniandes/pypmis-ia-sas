"""Only mutates a new, named disposable database copied from the O4B synthetic fixture."""
import json
import os
import subprocess
import sys
from datetime import UTC,datetime
from pathlib import Path

from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url

root=Path(__file__).resolve().parents[2]
source=make_url(os.environ["PYPMIS_TEST_DATABASE_URL"])
assert (source.database,source.host,source.port)==("o4b1_validation_1210","127.0.0.1",5571)
name="o4b1_rev_mig_"+datetime.now(UTC).strftime("%y%m%d%H%M%S")
admin=create_engine(source.set(database="postgres"),isolation_level="AUTOCOMMIT")
with admin.connect() as c:c.exec_driver_sql(f"CREATE DATABASE {name} TEMPLATE o4a")
target=source.set(database=name)
db=create_engine(target)
def query(sql):
    with db.connect() as c:return c.scalar(text(sql))
def signatures():
    with db.connect() as c:
        tables=c.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname='public' AND (tablename LIKE 'asset_%' OR tablename LIKE 'maintenance_%') ORDER BY tablename")).all()
        return {t:c.exec_driver_sql(f"""SELECT md5(coalesce(string_agg(x,'|' ORDER BY x),'')) FROM (SELECT to_jsonb(r)::text x FROM "{t}" r) q""").scalar() for t in tables}
def migrate(action,rev):
    subprocess.run([sys.executable,"-m","alembic",action,rev],check=True,cwd=root/"backend",
                   env=os.environ|{"DATABASE_URL":target.render_as_string(hide_password=False)})
head="SELECT version_num FROM alembic_version"
assert query(head)=="20261129_0084"
before=signatures()
migrate("upgrade","20261210_0088");assert query(head)=="20261210_0088"
after=signatures()
assert all(after[t]==v for t,v in before.items())
migrate("downgrade","20261129_0084");assert query(head)=="20261129_0084" and before==signatures()
p=root/"outputs/.qa/o4b1-revision-1210/migration.json"
p.write_text(json.dumps({"clone":name,"utc":datetime.now(UTC).isoformat(),"path":["0084","0088","0084"],
                         "protected_tables":before,"after_downgrade_identical":True},indent=2))

"""Attempt a destructive migration solely on a fresh disposable clone and verify refusal."""
import json
import os
import subprocess
import sys
from datetime import UTC,datetime
from pathlib import Path
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url

root=Path(__file__).resolve().parents[2]
url=make_url(os.environ["PYPMIS_TEST_DATABASE_URL"])
assert (url.host,url.port,url.database)==("127.0.0.1",5571,"o4b1_validation_1210")
name="o4b1_guard_"+datetime.now(UTC).strftime("%y%m%d%H%M%S")
admin=create_engine(url.set(database="postgres"),isolation_level="AUTOCOMMIT")
with admin.connect() as c:c.exec_driver_sql(f"CREATE DATABASE {name} TEMPLATE o4b1_validation_1210")
target=url.set(database=name)
engine=create_engine(target)
def facts():
    with engine.connect() as c:
        return {t:c.exec_driver_sql(f"SELECT md5(string_agg(to_jsonb(r)::text,',' ORDER BY id)) FROM {t} r").scalar() for t in
                ("maintenance_counter_segments","maintenance_segment_readings","maintenance_recurrence_rules","maintenance_recurrence_occurrences","maintenance_recurrence_dues","maintenance_task_successors")}
before=facts()
assert all(before.values())
p=subprocess.run([sys.executable,"-m","alembic","downgrade","20261210_0087"],env=os.environ|{"DATABASE_URL":target.render_as_string(hide_password=False)},
                 cwd=root/"backend",capture_output=True,text=True)
assert p.returncode!=0 and "RuntimeError" in p.stderr
with engine.connect() as c:assert c.scalar(text("SELECT version_num FROM alembic_version"))=="20261210_0088"
assert before==facts()
(root/"outputs/.qa/o4b1-revision-1210/guard.json").write_text(json.dumps({"clone":name,"revision_after":"0088","refused":True,"exit":p.returncode,
        "facts_before_and_after":before,"error":p.stderr.strip().splitlines()[-1]},indent=2))

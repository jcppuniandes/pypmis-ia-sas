"""Verify historical 0083 populated refusal at the actual revision, on a fresh clone."""
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime,UTC
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine,event,text
from common import QA,ROOT,URL,assert_isolated

def main():
    assert_isolated()
    parent=QA/"migration/candidate-1206/result.json"
    original=json.loads(parent.read_text(encoding="utf-8"))
    source=original["validation_database"]
    assert original["status"]=="PASS" and re.fullmatch("o4b_close_migration_[0-9]{14}",source)
    clone="o4b_legacy_guard_"+datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    base=URL.rsplit("/",1)[0]+"/"
    engine=create_engine(base+clone)
    with create_engine(URL).connect().execution_options(isolation_level="AUTOCOMMIT") as admin:
        assert not admin.scalar(text("SELECT count(*) FROM pg_database WHERE datname=:n"),{"n":clone})
        admin.execute(text(f'CREATE DATABASE "{clone}" TEMPLATE "{source}"'))
    with engine.connect() as c:
        assert c.scalar(text("SELECT current_database()"))==clone
        assert c.scalar(text("SELECT version_num FROM alembic_version"))=="20261129_0084"
        for tbl in original["populated_clone_counts"]:
            assert re.fullmatch("maintenance_[a-z_]+",tbl) and not c.scalar(text(f"SELECT EXISTS(SELECT 1 FROM {tbl})"))
    env=os.environ|{"DATABASE_URL":base+clone,"AUTO_CREATE_SCHEMA":"false","SEED_DEMO_DATA":"false"}
    subprocess.run([sys.executable,"-m","alembic","downgrade","20261124_0083"],env=env,cwd=ROOT/"backend",check=True)
    spec=importlib.util.spec_from_file_location("guard0083",ROOT/"backend/alembic/versions/20261124_0083_asset_information.py")
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    with engine.connect() as c:
        assert c.scalar(text("SELECT version_num FROM alembic_version"))=="20261124_0083"
        assert c.scalar(text("SELECT EXISTS (SELECT 1 FROM asset_history)"))
        statements=[]
        m.op=Operations(MigrationContext.configure(c))
        event.listen(c,"before_cursor_execute",lambda _c,_k,s,*_a:statements.append(s))
        try: m.downgrade()
        except RuntimeError as err:
            reason=str(err)
            assert reason.startswith("Refusing to discard governed O4A facts from")
        else: raise AssertionError("Expected refusal")
        assert all(re.match(r"\s*(SELECT|LOCK)\b",s,re.I) for s in statements)
        c.rollback()
    proof={"status":"PASS","database":clone,"effective_head":"20261124_0083","refusal":reason,
           "ddl_or_dml_issued":False,"observed_statements":statements,"normal_database_used":False}
    with (QA/"migration/candidate-1206/o4a-0083-guard.json").open("x",encoding="utf-8") as out:json.dump(proof,out,indent=2)

if __name__=="__main__":
    main()

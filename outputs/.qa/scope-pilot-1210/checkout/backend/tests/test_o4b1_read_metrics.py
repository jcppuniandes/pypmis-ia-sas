import json
import os
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from tests.operational_context_fixture import fixture_headers

from app.database.session import SessionLocal
from app.domain.models import UserAccount
from app.main import app


@pytest.mark.skipif(os.getenv("O4B1_PG") != "isolated", reason="isolated PostgreSQL required")
def test_get_read_metrics():
    with SessionLocal() as db, TestClient(app) as client:
        assert db.scalar(text("SELECT current_database()")) == "o4b1_validation_1210"
        assert db.get_bind().url.port == 5571
        w=177375994
        base=f"/api/v1/maintenance-management/projects/{w}"
        headers=fixture_headers(db.get(UserAccount,859))
        rule,task=db.execute(text("SELECT (SELECT min(id) FROM maintenance_recurrence_rules WHERE tenant_id=11 AND workspace_id=:w AND version=2),"
                                   "(SELECT min(t.id) FROM maintenance_task_executions t JOIN maintenance_task_successors s ON s.root_id=t.id WHERE t.tenant_id=11 AND t.project_workspace_id=:w)"),{"w":w}).one()
        assert rule and task
        window={"start":"2026-12-01T00:00:00Z","end":"2027-02-28T23:59:59Z"}
        report={}
        for name,(path,params) in {
            "projection":(f"/recurrence/rules/{rule}/preview",window),
            "recovery_history":(f"/task-recovery/{task}",{}),
            "compliance":("/recurrence/calendar-compliance",window|{"cutoff":datetime.now(UTC).isoformat()}),
        }.items():
            samples=[]
            for _ in range(3):
                statements=[]
                def watch(conn,cursor,stmt,params,ctx,many):
                    statements.append(stmt.lstrip().split(None,1)[0].upper())
                engine=db.get_bind()
                event.listen(engine,"before_cursor_execute",watch)
                try:
                    start=perf_counter()
                    resp=client.get(base+path,params=params,headers=headers)
                    ms=(perf_counter()-start)*1000
                finally:
                    event.remove(engine,"before_cursor_execute",watch)
                assert resp.status_code==200, resp.status_code
                assert statements and not set(statements)&{"INSERT","DELETE","UPDATE","MERGE","TRUNCATE"}
                samples.append({"ms":round(ms,2),"bytes":len(resp.content),"statements":len(statements),
                                "rows":len(resp.json().get("items",[])),"sql_verbs":sorted(set(statements))})
            report[name]={"samples":samples,"median_ms":median(s["ms"] for s in samples),"path":path}
        out=Path(__file__).resolve().parents[2]/"outputs/.qa/o4b1-revision-1210"
        out.mkdir(parents=True,exist_ok=True)
        (out/"metrics.json").write_text(json.dumps(report,indent=2),encoding="utf-8")

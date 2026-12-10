"""Exercise the real local API with concurrent clients; never use the operational database."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.test_recurrence_o4b1_pg import test_calendar_governed_http as calendar_flow

from app.database.session import SessionLocal
from app.main import app


@pytest.mark.skipif(os.getenv("O4B1_PG") != "isolated", reason="isolated PostgreSQL required")
@pytest.mark.parametrize("same_key", [True, False], ids=["same-key", "different-keys"])
def test_competing_commands(monkeypatch, same_key):
    original = TestClient.post
    raced = {}

    def post(client, url, **kwargs):
        action = url.split("/")[-1]
        if action in raced or action not in {"materialize", "evaluate", "work-orders", "attempt"}:
            return original(client, url, **kwargs)
        barrier = Barrier(2)
        def call(second):
            headers = dict(kwargs["headers"])
            if second and not same_key:
                headers["Idempotency-Key"] = uuid4().hex
            with TestClient(app) as concurrent_client:
                barrier.wait(timeout=30)
                return original(concurrent_client, url, **(kwargs | {"headers": headers}))
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b = list(pool.map(call,[False,True]))
        raced[action] = True
        if same_key:
            assert a.status_code == b.status_code and a.json() == b.json(), action
            return a
        if action in {"work-orders","attempt"}:
            good,bad=sorted((a,b),key=lambda r:r.status_code)
            assert good.status_code in (200,201) and bad.status_code==409, (action,a.status_code,b.status_code)
            return good
        assert a.status_code==b.status_code==200
        def fresh(response):
            return sum(row["state"]=="new" for row in response.json()["items"])
        good,old=sorted((a,b),key=fresh,reverse=True)
        assert fresh(good)==(3 if action=="materialize" else 1) and fresh(old)==0
        return good
    monkeypatch.setattr(TestClient,"post",post)
    calendar_flow()
    assert len(raced)==4
    with SessionLocal() as db:
        assert db.scalar(text("SELECT current_database()"))=="o4b1_validation_1210"
        for table,keys,where in [
            ("maintenance_work_orders","tenant_id,project_workspace_id,origin_snapshot->>'recurrence_due_id'",
             "origin_snapshot->>'recurrence_due_id' IS NOT NULL AND status!='CANCELLED'"),
            ("maintenance_recurrence_dues","occurrence_id","true"),
            ("maintenance_task_successors","root_id,sequence","true"),
        ]:
            assert not db.execute(text(f"SELECT 1 FROM {table} WHERE {where} GROUP BY {keys} HAVING count(*)>1")).first()

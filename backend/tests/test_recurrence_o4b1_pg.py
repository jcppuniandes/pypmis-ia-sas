"""Run only on the local, disposable 0085 clone of the O4B.CLOSE fixture."""
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.operational_context_fixture import fixture_headers

from app.database.session import SessionLocal
from app.domain.models import UserAccount
from app.main import app


@pytest.mark.skipif(os.getenv("O4B1_PG") != "isolated", reason="requires isolated O4B.CLOSE clone")
def test_calendar_governed_http():
    run_calendar_flow()


def run_calendar_flow(early=False, monkeypatch=None):
    with SessionLocal() as db, TestClient(app) as c:
        url = db.get_bind().url
        assert (url.host, url.port, url.database) == ("127.0.0.1", 5571, "o4b1_validation_1210")
        assert db.scalar(text("SELECT version_num FROM alembic_version")) in {"20261210_0088","20261210_0089"}
        w = 177375994
        base = f"/api/v1/maintenance-management/projects/{w}/recurrence/rules"
        def headers(actor, version=0, key=None):
            return fixture_headers(db.get(UserAccount, actor)) | {"If-Match": str(version),
                "Idempotency-Key": key or uuid4().hex}
        def post(path, actor, body, status, version=0, key=None):
            r = c.post(path if path.startswith("/api/") else base+path,json={"reason":"O4B1 synthetic validation",**body},headers=headers(actor,version,key))
            assert r.status_code == status, r.text
            return r.json()
        def count_orders():
            return db.scalar(text("SELECT count(*) FROM maintenance_work_orders WHERE tenant_id=11"))
        before = count_orders()
        body = {"series":"PM-"+uuid4().hex[:10], "schedule_id":10, "zone":"America/Bogota","months":1,
                "starts_at":"2026-12-01T00:00:00Z","ends_at":"2027-02-28T23:59:59Z"}
        post("",859,body,403)
        key = uuid4().hex
        rule = post("",855,body,201,key=key)
        assert post("",855,body,201,key=key) == rule
        post("",855,body | {"months":2},409,key=key)
        path = "/"+str(rule["id"])
        post(path+"/approve",856,{},412,0)
        post(path+"/approve",856,{},200,1)
        page = c.get(base+path+"/preview",params={"start":body["starts_at"],"end":body["ends_at"]},
                     headers=headers(859))
        assert page.status_code == 200, page.text
        ordinals = [i["ordinal"] for i in page.json()["items"]]
        assert len(ordinals)==3
        first = post(path+"/materialize",855,{"ordinals":[*ordinals,-1]},200,2)
        assert (first["new"],first["rejected"]) == (3,1)
        again = post(path+"/materialize",855,{"ordinals":ordinals},200,2)
        assert again["existing"]==3 and again["new"]==0
        assert count_orders()==before
        due_body = {"ordinals":ordinals, "cutoff":"2026-12-08T05:00:00Z"}
        evaluated = post(path+"/evaluate",855,due_body,200,2)
        assert [i["state"] for i in evaluated["items"]] == ["new","rejected","rejected"]
        assert post(path+"/evaluate",855,due_body,200,2)["items"][0]["state"]=="existing"
        assert count_orders()==before
        root=base.removesuffix("/recurrence/rules")
        now=datetime.now(UTC)
        occurrence=first["items"][1]["occurrence_id"] if early else None
        link={"recurrence_occurrence_id":occurrence} if early else {"recurrence_due_id":evaluated["items"][0]["due_id"]}
        order={"code":"TEST-"+uuid4().hex[:12],"description":"Synthetic recurrence and rework",
               **link,"asset_id":9,"responsible_user_id":857,
               "planned_start":now.isoformat(),"planned_finish":(now+timedelta(days=1)).isoformat()}
        work=post(root+"/work-orders",855,order,201)
        if early:
            assert db.scalar(text("select count(*) from maintenance_recurrence_dues where occurrence_id=:o"),{"o":occurrence})==0
            post(root+"/work-orders",859,order,403)
        post(root+"/work-orders",855,order|{"code":"DUPE-"+uuid4().hex[:10]},409)
        wp=root+"/work-orders/"+str(work["id"])
        post(wp+"/approve",856,{},200,1)
        post(wp+"/start",857,{},200,2)
        docs={"evidence_documents":[{"document_id":10,"attachment_id":10}]}
        for n,plan in enumerate(work["origin_snapshot"]["job_plan"]["tasks"],1):
            task=post(root+"/task-executions",857,docs|{"work_order_id":work["id"],"task_code":plan["code"],
                       "sequence":n,"result":"FAIL" if n==1 else "PASS","observed_at":datetime.now(UTC).isoformat(),
                       "observation":"Synthetic isolation inspection"},201,3)
            if n==1:
                failed=task["id"]
        complete=docs|{"completion_summary":"Recovery was independently authorized"}
        post(wp+"/complete",857,complete,409,3)
        decision=post(root+"/task-recovery/authorize",856,docs|{"task_id":failed},200,3)
        attempted=docs|{"task_id":failed,"parent_id":decision["id"],"result":"PASS"}
        retry=post(root+"/task-recovery/attempt",857,attempted|{"result":"FAIL"},200,3)
        post(wp+"/complete",857,complete,409,3)
        post(root+"/task-recovery/attempt",857,attempted,409,3)
        second=post(root+"/task-recovery/authorize",856,docs|{"task_id":failed,"parent_id":retry["id"]},200,3)
        attempted["parent_id"]=second["id"]
        post(root+"/task-recovery/attempt",857,attempted,200,3)
        post(root+"/task-recovery/attempt",857,attempted,409,3)
        post(wp+"/complete",857,complete,200,3)
        ret=docs|{"service_observation":"Independent synthetic service restoration"}
        post(wp+"/return-service",857,ret,403,4)
        post(wp+"/return-service",858,ret,200,4)
        chain=c.get(root+"/task-recovery/"+str(failed),headers=headers(859)).json()
        assert chain["task"]["result"]=="FAIL" and [x["kind"] for x in chain["items"]]==["AUTHORIZE","FAIL","AUTHORIZE","PASS"]
        assert [x["parent_id"] for x in chain["items"]]==[None,decision["id"],retry["id"],second["id"]]
        result=c.get(root+"/recurrence/calendar-compliance",headers=headers(859), params={
            "start":body["starts_at"],"end":body["ends_at"],"cutoff":datetime.now(UTC).isoformat()})
        assert result.status_code==200,result.text
        if not early:
            assert result.json()["late"]>=1
        else:
            # Observe a future reporting cut; never change persisted event times.
            from app.modules.maintenance_management import recurrence_api
            due=db.scalar(text("select due_at from maintenance_recurrence_occurrences where id=:o"),{"o":occurrence})
            closed=db.scalar(text("select observed_at from maintenance_work_completions where work_order_id=:w"),{"w":work["id"]}).replace(tzinfo=UTC)
            assert closed < due
            def report_at(cut):
                monkeypatch.setattr(recurrence_api,"utc_now",lambda:cut)
                report=c.get(root+"/recurrence/calendar-compliance",headers=headers(859),params={
                    "start":due.isoformat(),"end":due.isoformat(),"cutoff":cut.isoformat()})
                assert report.status_code==200,report.text
                return [i for i in report.json()["items"] if i["key"][0]==body["series"].upper()]
            assert report_at(due-timedelta(seconds=1))==[]
            matched=report_at(due)
            assert len(matched)==1 and matched[0]["state"]=="on_time"
            assert db.scalar(text("select count(*) from maintenance_recurrence_dues where occurrence_id=:o"),{"o":occurrence})==0
            # The DB clock is deliberately not simulated. Test the two origins against
            # the actually elapsed first occurrence, not a fictional future event.
            monkeypatch.undo()
            past={**order,"recurrence_occurrence_id":first["items"][0]["occurrence_id"],"code":"P-"+uuid4().hex[:10]}
            post(root+"/work-orders",855,past,201)
            post(root+"/work-orders",855,{**past,"recurrence_occurrence_id":None,"recurrence_due_id":evaluated["items"][0]["due_id"],"code":"D-"+uuid4().hex[:10]},409)
            assert len(report_at(due))==1


@pytest.mark.skipif(os.getenv("O4B1_PG") != "isolated", reason="requires isolated PostgreSQL")
def test_prepare_complete_before_due_without_advancing_obligation(monkeypatch):
    run_calendar_flow(True,monkeypatch)

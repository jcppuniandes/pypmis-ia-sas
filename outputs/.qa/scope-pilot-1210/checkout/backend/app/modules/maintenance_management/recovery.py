"""Recovery history supplements, but never overwrites, a failed execution."""
import json

from fastapi import APIRouter, Depends, Response
from pydantic import Field
from sqlalchemy import inspect, text
from typing import Literal

from app.modules.asset_information.contracts import DocumentPinIn, Identity, ReasonIn
from app.modules.maintenance_management.dependencies import expected, out, owner
from app.modules.maintenance_management.models import TaskExecution
from app.modules.portfolio_review.router import _idempotency_key

router = APIRouter(prefix="/projects/{workspace_id}/task-recovery")


class RecoveryIn(ReasonIn):
    task_id: Identity
    parent_id: Identity | None = None
    evidence_documents: list[DocumentPinIn] = Field(min_length=1,max_length=30)


class AttemptIn(RecoveryIn):
    result: Literal["PASS","FAIL"]


def history(service, task):
    if not inspect(service.db.connection()).has_table("maintenance_task_successors"):
        return []
    return [dict(r) for r in service.db.execute(text("SELECT * FROM maintenance_task_successors "
        "WHERE root_id=:id ORDER BY sequence"),{"id":task.id}).mappings()]


def record(s, workspace, data, duty, kind, key, version):
    def apply():
        s._ready(workspace,duty)
        task=s._get(TaskExecution,workspace,data.task_id)
        work=s._executing(workspace,task.work_order_id)
        s._version(work.version,version)
        if not inspect(s.db.connection()).has_table("maintenance_task_successors"):
            s._error(409,"PM_RECOVERY_MIGRATION_REQUIRED")
        events=history(s,task)
        last=events[-1] if events else None
        if task.result!="FAIL" or data.parent_id!=(last["id"] if last else None):
            s._error(409,"PM_RECOVERY_STALE_PARENT")
        previous=last["kind"] if last else task.result
        if (kind=="AUTHORIZE" and previous!="FAIL") or (kind!="AUTHORIZE" and previous!="AUTHORIZE"):
            s._error(409,"PM_RECOVERY_INVALID_SUCCESSOR")
        s._independent(last["actor"] if last else task.created_by)
        s._documents(workspace,task.evidence_documents)
        for event in events:
            s._documents(workspace,event["evidence"])
        evidence=s._documents(workspace,data.evidence_documents)
        row=s.db.execute(text("INSERT INTO maintenance_task_successors "
            "(root_id,parent_id,sequence,kind,actor,reason,evidence) VALUES (:id,:p,:n,:kind,:a,:r,CAST(:docs AS jsonb)) "
            "RETURNING id,sequence,kind"),{"id":task.id,"p":data.parent_id,"n":len(events)+1,"kind":kind,
            "a":s.actor_id,"r":data.reason,"docs":json.dumps(evidence,default=str)}).mappings().one()
        return dict(row) | {"work_order_id":work.id,"task_id":task.id,"version":work.version}
    return s._write("recovery."+kind,workspace,data,key,apply,data.task_id,version)


@router.post("/authorize")
def authorize(workspace_id:int,data:RecoveryIn,response:Response,version=Depends(expected),
              key=Depends(_idempotency_key),s=Depends(owner("work.approve"))):
    return out(response,record(s,workspace_id,data,"work.approve","AUTHORIZE",key,version))


@router.post("/attempt")
def attempt(workspace_id:int,data:AttemptIn,response:Response,version=Depends(expected),
            key=Depends(_idempotency_key),s=Depends(owner("work.execute"))):
    return out(response,record(s,workspace_id,data,"work.execute",data.result,key,version))


@router.get("/{task_id}")
def task_history(workspace_id:int,task_id:int,s=Depends(owner())):
    s._ready(workspace_id,"read")
    task=s._get(TaskExecution,workspace_id,task_id)
    return {"task":s._out(task),"items":history(s,task)}

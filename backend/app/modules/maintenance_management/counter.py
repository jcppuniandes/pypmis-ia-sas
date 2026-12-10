"""Continuity and as-known-at-cutoff projections for project maintenance counters."""
import json
from datetime import UTC
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Response
from pydantic import AwareDatetime, Field
from sqlalchemy import text

from app.core.time import utc_now
from app.modules.asset_information.contracts import DocumentPinIn, Identity, ReasonIn
from app.modules.asset_information.foundation_models import MeterDefinition
from app.modules.asset_information.models import AssetEquipment
from app.modules.maintenance_management.dependencies import expected, out, owner
from app.modules.maintenance_management.recurrence import accumulated, threshold_page
from app.modules.maintenance_management.schemas import Number
from app.modules.portfolio_review.router import _idempotency_key

router=APIRouter(prefix="/projects/{workspace_id}/counter")


class Replacement(ReasonIn):
    asset_id:Identity
    original_meter:Identity
    old_meter:Identity
    new_meter:Identity
    final_value:Number
    initial_value:Number
    effective_at:AwareDatetime
    uom:str=Field(min_length=1,max_length=40)
    evidence_documents:list[DocumentPinIn]=Field(min_length=1,max_length=30)


class Reading(ReasonIn):
    observed_at:AwareDatetime
    value:Number
    uom:str=Field(min_length=1,max_length=40)
    evidence_documents:list[DocumentPinIn]=Field(min_length=1,max_length=30)


def _params(s,w,asset,original,cut):
    return {"t":s.tenant_id,"w":w,"asset":asset,"meter":original,"cut":cut}


def segments(s,params):
    return s.db.execute(text("SELECT * FROM maintenance_counter_segments WHERE tenant_id=:t AND workspace_id=:w "
        "AND asset_id=:asset AND original_meter=:meter AND recorded_at<=:cut AND effective_at<=:cut ORDER BY effective_at,id"),
        params).mappings().all()


def observations(s,params,unit):
    segs=segments(s,params)
    base=s.db.execute(text("SELECT id,observed_at,reading_value,uom FROM maintenance_meter_readings WHERE tenant_id=:t "
        "AND project_workspace_id=:w AND asset_id=:asset AND meter_definition_id=:meter "
        "AND uom=:unit AND created_at<=timezone('UTC',CAST(:cut AS timestamptz)) "
        "AND observed_at<=timezone('UTC',CAST(:cut AS timestamptz)) ORDER BY observed_at,id"),params|{"unit":unit})
    for r in base:
        at=r.observed_at.replace(tzinfo=UTC)
        if segs and at>segs[0]["effective_at"]:break
        yield at,r.reading_value,f"o4b:{r.id}",r.reading_value
    for idx,seg in enumerate(segs):
        yield seg["effective_at"],seg["balance"],f"segment:{seg['id']}",seg["initial_value"]
        rows=s.db.execute(text("SELECT id,observed_at,value FROM maintenance_segment_readings "
            "WHERE segment_id=:id AND recorded_at<=:cut AND observed_at<=:cut ORDER BY observed_at,id"),
            {"id":seg["id"],"cut":params["cut"]})
        for r in rows:
            if idx+1<len(segs) and r.observed_at>segs[idx+1]["effective_at"]:break
            yield r.observed_at,accumulated(seg["balance"],seg["initial_value"],r.value,seg["uom"],unit),f"reading:{r.id}",r.value


def meter_page(s,w,r,src,start,end,after,limit,cut):
    params=_params(s,w,src.asset_id,r["meter_id"],cut)
    prev=None; items=[]; observed=0
    for at,total,ref,_ in observations(s,params,r["uom"]):
        if at>end:break
        observed+=1
        if prev is not None and start<=at:
            p=threshold_page(prev,total,r["step"],r["anchor"],after=max(0,after),limit=limit+1-len(items) if len(items) else limit)
            for entry in p["items"]:
                if len(items)==limit:return {"items":items,"next_after":items[-1]["ordinal"],"insufficient":False}
                items.append(entry|{"due_at":at.astimezone(UTC).isoformat(),"local":at.astimezone(ZoneInfo(r["zone"])).isoformat(),"source":ref})
            if p["next_after"] is not None:return {"items":items,"next_after":items[-1]["ordinal"],"insufficient":False}
        prev=total
    return {"items":items,"next_after":None,"insufficient":observed<2}


@router.post("/segments",status_code=201)
def replace(workspace_id:int,data:Replacement,response:Response,version=Depends(expected),key=Depends(_idempotency_key),
            s=Depends(owner("pm.approve"))):
    w=workspace_id
    def apply():
        s._ready(w,"pm.approve")
        s._version(0,version)
        s._subject(w,data.asset_id)
        asset=s._get(AssetEquipment,w,data.asset_id)
        for meter in {data.original_meter,data.old_meter,data.new_meter}:
            if s._foundation_for_asset(w,MeterDefinition,meter,asset).uom!=data.uom:s._error(422,"PM_INCOMPATIBLE_UNIT")
        now=utc_now().replace(tzinfo=UTC)
        if data.effective_at>now:s._error(422,"PM_FUTURE_REPLACEMENT")
        params=_params(s,w,asset.id,data.original_meter,now)
        chain=segments(s,params)
        previous=chain[-1] if chain else None
        if data.old_meter!=(previous["new_meter"] if previous else data.original_meter):s._error(409,"PM_STALE_SEGMENT")
        last=None
        for last in observations(s,params,data.uom):pass
        if last is None or data.effective_at<=last[0] or data.final_value!=last[3]:s._error(409,"PM_FINAL_OBSERVATION_REQUIRED")
        evidence=s._documents(w,data.evidence_documents)
        identity=s.db.scalar(text("INSERT INTO maintenance_counter_segments(tenant_id,workspace_id,asset_id,"
            "original_meter,old_meter,new_meter,final_value,initial_value,balance,prior_segment,uom,effective_at,author,reason,evidence) "
            "VALUES(:t,:w,:asset,:meter,:old,:new,:f,:i,:b,:p,:unit,:at,:actor,:reason,CAST(:docs AS jsonb)) RETURNING id"),
            params|{"old":data.old_meter,"new":data.new_meter,"f":data.final_value,"i":data.initial_value,"b":last[1],
                    "p":previous["id"] if previous else None,"unit":data.uom,"at":data.effective_at,"actor":s.actor_id,
                    "reason":data.reason,"docs":json.dumps(evidence,default=str)})
        return {"id":identity,"balance":str(last[1]),"version":1}
    return out(response,s._write("counter.replace",w,data,key,apply,None,version))


@router.post("/segments/{identity}/readings",status_code=201)
def observe(workspace_id:int,identity:int,data:Reading,response:Response,version=Depends(expected),
            key=Depends(_idempotency_key),s=Depends(owner("reading.record"))):
    w=workspace_id
    def apply():
        s._ready(w,"reading.record")
        s._version(0,version)
        seg=s.db.execute(text("SELECT * FROM maintenance_counter_segments WHERE id=:id AND tenant_id=:t AND workspace_id=:w"),
            {"id":identity,"t":s.tenant_id,"w":w}).mappings().first()
        if not seg:s._error(404,"PM_SEGMENT_NOT_FOUND")
        now=utc_now().replace(tzinfo=UTC)
        p=_params(s,w,seg["asset_id"],seg["original_meter"],now)
        if segments(s,p)[-1]["id"]!=identity:s._error(409,"PM_SEGMENT_CLOSED")
        s._subject(w,seg["asset_id"])
        asset=s._get(AssetEquipment,w,seg["asset_id"])
        if s._foundation_for_asset(w,MeterDefinition,seg["new_meter"],asset).uom!=data.uom:s._error(422,"PM_INCOMPATIBLE_UNIT")
        last=None
        for last in observations(s,p,seg["uom"]):pass
        if data.uom!=seg["uom"] or data.observed_at>now or data.observed_at<=last[0] or data.value<last[3]:
            s._error(422,"PM_INVALID_SEGMENT_OBSERVATION")
        try: total=accumulated(seg["balance"],seg["initial_value"],data.value,seg["uom"],data.uom)
        except ValueError as exc:s._error(422,str(exc))
        evidence=s._documents(w,data.evidence_documents)
        row=s.db.scalar(text("INSERT INTO maintenance_segment_readings(segment_id,observed_at,value,author,reason,evidence) "
            "VALUES(:id,:at,:v,:a,:r,CAST(:docs AS jsonb)) RETURNING id"),{"id":identity,"at":data.observed_at,
            "v":data.value,"a":s.actor_id,"r":data.reason,"docs":json.dumps(evidence,default=str)})
        return {"id":row,"accumulated":str(total),"version":1}
    return out(response,s._write("counter.observe",w,data,key,apply,identity,version))

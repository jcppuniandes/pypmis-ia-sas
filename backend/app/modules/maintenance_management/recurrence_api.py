"""Explicit, project-scoped calendar planning commands; no background dispatch."""

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime, Field, model_validator
from sqlalchemy import inspect, text

from app.core.time import utc_now
from app.modules.asset_information.contracts import Code, Identity, ReasonIn
from app.modules.asset_information.models import AssetEquipment
from app.modules.asset_information.foundation_models import MeterDefinition
from app.modules.maintenance_management.counter import meter_page
from app.modules.maintenance_management.schemas import Number, Positive
from app.modules.maintenance_management.dependencies import expected, out, owner
from app.modules.maintenance_management.models import PreventiveMaintenanceSchedule
from app.modules.maintenance_management.recurrence import monthly_page, obligation_compliance
from app.modules.portfolio_review.router import _idempotency_key

router = APIRouter(prefix="/projects/{workspace_id}/recurrence")


@router.get("/calendar-compliance")
def compliance(workspace_id: int, start: AwareDatetime, end: AwareDatetime, cutoff: AwareDatetime,
               offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), s=Depends(owner())):
    s._ready(workspace_id, "read")
    if end < start or (end-start).days > 366 or cutoff > utc_now().replace(tzinfo=UTC):
        s._error(422, "PM_INVALID_REPORTING_WINDOW")
    params = _scope(s, workspace_id) | {"a":start, "b":min(end,cutoff),"c":cutoff}
    rules_at_cut=s.db.execute(text("SELECT r.*,p.due_at calendar_anchor,p.asset_id FROM maintenance_recurrence_rules r JOIN "
        "maintenance_pm_schedules p ON p.id=r.schedule_id WHERE r.tenant_id=:t AND r.workspace_id=:w AND "
        "r.approved_at<=:c AND r.ends_at>=:a AND r.starts_at<=:b ORDER BY r.series,r.revision"),params).mappings()
    obligations=[]
    insufficient=[]
    for r in rules_at_cut:
        a,b=max(start,r["starts_at"]),min(end,cutoff,r["ends_at"])
        if a<=b:
            cursor=-1
            while True:
                page=(meter_page(s,workspace_id,r,SimpleNamespace(asset_id=r["asset_id"]),a,b,cursor,200,cutoff)
                      if r["meter_id"] else monthly_page(r["calendar_anchor"].replace(tzinfo=UTC),r["zone"],r["months"],a,b,after=cursor))
                if page.get("insufficient"): insufficient.append(r["id"])
                for item in page["items"]:
                    instant_value = datetime.fromisoformat(item["due_at"])
                    key=str(Decimal(item["threshold"]).normalize()) if r["meter_id"] else item["due_at"]
                    obligations.append(((r["series"],r["revision"],r["zone"],key),instant_value))
                cursor=page["next_after"]
                if cursor is None:break
    closed=s.db.execute(text("SELECT r.series,r.revision,r.zone,o.threshold,o.due_at,c.observed_at FROM "
        "maintenance_recurrence_occurrences o JOIN maintenance_recurrence_rules r ON r.id=o.rule_id "
        "JOIN maintenance_work_orders w ON "
        "(w.origin_snapshot->>'occurrence_id')::bigint=o.id AND w.tenant_id=o.tenant_id "
        "AND w.project_workspace_id=o.workspace_id JOIN maintenance_work_completions c ON c.work_order_id=w.id "
        "WHERE o.tenant_id=:t AND o.workspace_id=:w AND o.due_at BETWEEN :a AND :b AND "
        "c.created_at <= timezone('UTC',CAST(:c AS timestamptz))"),params)
    closures=[((r.series,r.revision,r.zone,str(r.threshold.normalize()) if r.threshold is not None else r.due_at.astimezone(UTC).isoformat()),r.observed_at.replace(tzinfo=UTC)) for r in closed]
    result=obligation_compliance(obligations,closures,start,end,cutoff)
    items=result["items"]
    return result | {"items":items[offset:offset+limit],"next_offset":offset+limit if len(items)>offset+limit else None,
                     "basis":"CALENDAR_AND_COUNTER","insufficient_rules":insufficient,"cutoff":cutoff,"period_start":start,"period_end":end}


class RuleIn(ReasonIn):
    schedule_id: Identity
    series: Code
    months: int | None = Field(None, ge=1, le=120)
    meter_id: Identity | None = None
    step: Positive | None = None
    anchor: Number | None = None
    zone: str = Field(min_length=1, max_length=100)
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @model_validator(mode="after")
    def single_basis(self):
        values=(self.meter_id,self.step,self.anchor)
        if ((self.months is None and any(v is None for v in values)) or
            (self.months is not None and any(v is not None for v in values)) or self.starts_at>self.ends_at):
            raise ValueError("Provide one complete basis and a valid effective window")
        return self


class SelectionIn(ReasonIn):
    ordinals: list[int] = Field(min_length=1, max_length=200)


class EvaluateIn(SelectionIn):
    cutoff: AwareDatetime


def _scope(s, w):
    if not inspect(s.db.connection()).has_table("maintenance_counter_segments"):
        s._error(409, "PM_RECURRENCE_MIGRATION_REQUIRED")
    return {"t": s.tenant_id, "w": w}


def _rule(s, w, identity):
    row = s.db.execute(text("SELECT * FROM maintenance_recurrence_rules WHERE tenant_id=:t AND workspace_id=:w "
                            "AND id=:id"), _scope(s, w) | {"id": identity}).mappings().first()
    if not row:
        s._error(404, "PM_RULE_NOT_FOUND")
    return row


def _source(s, w, schedule_id):
    source = s._get(PreventiveMaintenanceSchedule, w, schedule_id)
    if source.status != "APPROVED":
        s._error(409, "PM_APPROVED_SCHEDULE_REQUIRED")
    s._fresh_subject(source)
    asset = s._get(AssetEquipment, w, source.asset_id)
    if s._template(w, source.template_id, asset) != source.template_snapshot:
        s._error(409, "MAINTENANCE_TEMPLATE_STALE")
    return source


def _project_page(s, source, zone, months, start, end, after, limit):
    try:
        return monthly_page(source.due_at.replace(tzinfo=UTC), zone, months, start, end, after=after, limit=limit)
    except (ValueError, OverflowError) as exc:
        s._error(422, str(exc))


def _command(s, w, action, duty, data, version, key, identity, operation):
    def apply():
        s._ready(w, duty)
        return operation()
    return s._write("recurrence." + action, w, data, key, apply, identity, version)


@router.get("/rules")
def rules(workspace_id: int, after: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), s=Depends(owner())):
    s._ready(workspace_id, "read")
    rows = s.db.execute(text("SELECT * FROM maintenance_recurrence_rules WHERE tenant_id=:t AND workspace_id=:w "
                             "AND id>:after ORDER BY id LIMIT :n"), _scope(s, workspace_id) |
                        {"after": after, "n": limit + 1}).mappings().all()
    return {"items": rows[:limit], "next_after": rows[limit-1]["id"] if len(rows)>limit else None}


@router.post("/rules", status_code=201)
def prepare(workspace_id: int, data: RuleIn, response: Response, version=Depends(expected),
            key=Depends(_idempotency_key), s=Depends(owner("pm.prepare"))):
    w = workspace_id

    def apply():
        s._version(0, version)
        src = _source(s, w, data.schedule_id)
        _project_page(s, src, data.zone, data.months or 1, data.starts_at, data.ends_at, -1, 1)
        meter = (s._foundation_for_asset(w,MeterDefinition,data.meter_id,s._get(AssetEquipment,w,src.asset_id))
                 if data.meter_id else None)
        params = _scope(s, w) | {"series": data.series.upper(), "a": data.starts_at, "b": data.ends_at}
        last = s.db.execute(text("SELECT revision,ends_at,schedule_id,meter_id FROM maintenance_recurrence_rules "
                                 "WHERE tenant_id=:t AND workspace_id=:w AND series=:series "
                                 "ORDER BY revision DESC LIMIT 1"), params).mappings().first()
        if last and (data.starts_at <= last["ends_at"] or data.starts_at <= utc_now().replace(tzinfo=UTC)
                     or last["schedule_id"] != src.id or last["meter_id"]!=data.meter_id):
            s._error(409, "PM_PROSPECTIVE_NONOVERLAPPING_REVISION_REQUIRED")
        row = s.db.execute(text("INSERT INTO maintenance_recurrence_rules "
            "(tenant_id,workspace_id,series,revision,schedule_id,source_version,source_hash,months,zone,starts_at,"
            "ends_at,author,reason,meter_id,meter_hash,uom,step,anchor) VALUES (:t,:w,:series,:rev,:sid,:sv,:hash,:months,:z,:a,:b,:actor,:reason,:meter,:mh,:u,:step,:anchor) "
            "RETURNING id,version"), params | {"rev": last["revision"]+1 if last else 1, "sid": src.id,
            "sv": src.version, "hash": src.source_hash, "months": data.months, "z": data.zone,
            "actor": s.actor_id, "reason": data.reason,"meter":data.meter_id,"mh":meter.source_hash if meter else None,
            "u":meter.uom if meter else None,"step":data.step,"anchor":data.anchor}).mappings().one()
        return dict(row)
    return out(response, _command(s, w, "prepare", "pm.prepare", data, version, key, None, apply))


@router.post("/rules/{identity}/approve")
def approve(workspace_id: int, identity: int, data: ReasonIn, response: Response, version=Depends(expected),
            key=Depends(_idempotency_key), s=Depends(owner("pm.approve"))):
    def apply():
        r = _rule(s, workspace_id, identity)
        s._version(r["version"], version)
        src = _source(s, workspace_id, r["schedule_id"])
        if r["version"] != 1 or (src.version, src.source_hash) != (r["source_version"], r["source_hash"]):
            s._error(409, "PM_RULE_OR_SOURCE_STALE")
        s._independent(r["author"])
        s.db.execute(text("UPDATE maintenance_recurrence_rules SET approver=:actor, approved_at=CURRENT_TIMESTAMP,"
                          "approval_reason=:reason,version=2 WHERE id=:id"),
                     {"actor": s.actor_id, "reason": data.reason, "id": identity})
        return {"id": identity, "version": 2}
    return out(response, _command(s, workspace_id, "approve", "pm.approve", data, version, key, identity, apply))


def _approved(s, w, identity):
    r = _rule(s, w, identity)
    src = _source(s, w, r["schedule_id"])
    if r["version"] != 2 or (src.version, src.source_hash) != (r["source_version"], r["source_hash"]):
        s._error(409, "PM_APPROVED_CURRENT_RULE_REQUIRED")
    if r["meter_id"]:
        meter=s._foundation_for_asset(w,MeterDefinition,r["meter_id"],s._get(AssetEquipment,w,src.asset_id))
        if meter.source_hash!=r["meter_hash"] or meter.uom!=r["uom"]:s._error(409,"PM_METER_STALE")
    return r, src


def _page(s,w,r,src,start,end,after,limit,cut=None):
    if r["meter_id"]:
        return meter_page(s,w,r,src,start,end,after,limit,cut or utc_now().replace(tzinfo=UTC))
    return _project_page(s,src,r["zone"],r["months"],start,end,after,limit)


@router.get("/rules/{identity}/preview")
def preview(workspace_id: int, identity: int, start: AwareDatetime, end: AwareDatetime,
            after: int = Query(-1, ge=-1), limit: int = Query(100, ge=1, le=200), s=Depends(owner())):
    s._ready(workspace_id, "read")
    r, src = _approved(s, workspace_id, identity)
    if start > end:
        s._error(422, "PM_INVALID_WINDOW")
    a, b = max(start, r["starts_at"]), min(end, r["ends_at"])
    page = _page(s,workspace_id,r,src,a,b,after,limit) if a<=b else {"items": [], "next_after": None}
    return {"rule_id": identity, "version": r["version"], **page}


@router.post("/rules/{identity}/materialize")
def materialize(workspace_id: int, identity: int, data: SelectionIn, response: Response, version=Depends(expected),
                key=Depends(_idempotency_key), s=Depends(owner("pm.prepare"))):
    def apply():
        r, src = _approved(s, workspace_id, identity)
        s._version(r["version"], version)
        counts = {"new": 0, "existing": 0, "rejected": 0}
        items = []
        for n in data.ordinals:
            rows = _page(s,workspace_id,r,src,r["starts_at"],r["ends_at"],n-1,1)["items"] if n>=0 else []
            if not rows or rows[0]["ordinal"] != n:
                state, reason = "rejected", "OUTSIDE_RULE"
            else:
                rec = rows[0]
                inserted = s.db.scalar(text("INSERT INTO maintenance_recurrence_occurrences "
                    "(tenant_id,workspace_id,series,rule_id,due_at,local_due,created_by,reason,threshold,reading_reference) VALUES "
                    "(:t,:w,:series,:id,:due,:local,:actor,:reason,:threshold,:ref) ON CONFLICT "
                    "DO NOTHING RETURNING id"), _scope(s, workspace_id) | {"series": r["series"], "id": identity,
                    "due": rec["due_at"], "local": rec["local"], "actor": s.actor_id, "reason": data.reason,
                    "threshold":rec.get("threshold"),"ref":rec.get("source")})
                state, reason = ("new", "CONFIRMED") if inserted else ("existing", "SAME_OBLIGATION")
            counts[state] += 1
            occurrence = (inserted or s.db.scalar(text("SELECT id FROM maintenance_recurrence_occurrences WHERE rule_id=:r AND due_at=:d AND threshold IS NOT DISTINCT FROM CAST(:v AS numeric)"),
                          {"r":identity,"d":rec["due_at"],"v":rec.get("threshold")})) if state!="rejected" else None
            items.append({"ordinal": n, "state": state, "reason": reason, "occurrence_id":occurrence})
        return {"rule_id": identity, "version": version, "items": items, **counts}
    return out(response, _command(s, workspace_id, "materialize", "pm.prepare", data, version, key, identity, apply))


@router.post("/rules/{identity}/evaluate")
def evaluate(workspace_id: int, identity: int, data: EvaluateIn, response: Response, version=Depends(expected),
             key=Depends(_idempotency_key), s=Depends(owner("pm.prepare"))):
    def apply():
        r, src = _approved(s, workspace_id, identity)
        s._version(r["version"], version)
        if data.cutoff > utc_now().replace(tzinfo=UTC):
            s._error(422, "PM_FUTURE_CUTOFF")
        items = []
        for n in data.ordinals:
            rows = _page(s,workspace_id,r,src,r["starts_at"],min(r["ends_at"],data.cutoff),
                         n-1,1,data.cutoff)["items"] if n>=0 and data.cutoff>=r["starts_at"] else []
            value = {"ordinal": n, "state": "rejected", "reason": "NOT_DUE"}
            if rows and rows[0]["ordinal"] == n:
                occ = s.db.scalar(text("SELECT id FROM maintenance_recurrence_occurrences WHERE rule_id=:r "
                                       "AND due_at=:d AND threshold IS NOT DISTINCT FROM CAST(:v AS numeric)"),
                                  {"r":identity, "d":rows[0]["due_at"],"v":rows[0].get("threshold")})
                if occ:
                    due = s.db.scalar(text("INSERT INTO maintenance_recurrence_dues "
                        "(occurrence_id,effective_at,cutoff,actor,reason) VALUES(:o,:d,:c,:a,:reason) "
                        "ON CONFLICT(occurrence_id) DO NOTHING RETURNING id"), {"o":occ,"d":rows[0]["due_at"],
                        "c":data.cutoff,"a":s.actor_id,"reason":data.reason})
                    value = {"ordinal":n,"state":"new" if due else "existing","due_id":due or s.db.scalar(text(
                        "SELECT id FROM maintenance_recurrence_dues WHERE occurrence_id=:o"), {"o":occ})}
                else:
                    value["reason"]="NOT_MATERIALIZED"
            items.append(value)
        return {"items":items,"version":version}
    return out(response, _command(s, workspace_id, "evaluate", "pm.prepare", data, version, key, identity, apply))

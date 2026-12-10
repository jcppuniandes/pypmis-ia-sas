"""Independent December cut: reconcile every displayed key against PostgreSQL source facts."""
import json
import os
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine, text

out = Path(__file__).resolve().parents[2] / "outputs/.qa/o4b1-pending"
data = json.loads((out/"mixed.json").read_text())
r = data["report"]
start, stop = (datetime.fromisoformat(r[k]) for k in ("period_start", "cutoff"))
assert start.year == stop.year == 2026 and start.month == stop.month == 12
engine = create_engine(os.environ["PYPMIS_TEST_DATABASE_URL"])
assert (engine.url.host, engine.url.port, engine.url.database)==("127.0.0.1",5571,"o4b1_validation_1210")
with engine.connect() as db:
    db.exec_driver_sql("SET TRANSACTION READ ONLY")
    params={"start":start, "cut":stop}
    def query(sql):
        return db.execute(text(sql),params).mappings().all()
    rules=query("""SELECT r.*,p.asset_id,p.due_at AT TIME ZONE 'UTC' AS first_date
        FROM maintenance_recurrence_rules r JOIN maintenance_pm_schedules p ON r.schedule_id=p.id
        WHERE r.workspace_id=177375994 AND r.tenant_id=11 AND r.approved_at<=:cut
        AND r.starts_at<=:cut AND r.ends_at>=:start""")
    expected={}
    basis={}
    for rule in rules:
        series=rule["series"]
        params.update(rule=rule["id"],meter=rule["meter_id"],asset=rule["asset_id"])
        a,b=max(start,rule["starts_at"]),min(stop,rule["ends_at"])
        if not rule["meter_id"]:
            assert rule["first_date"].year==2026 and rule["first_date"].month==12
            dates=[(rule["first_date"].isoformat(),rule["first_date"])]
            basis[series]="calendario"
        else:
            rows=query("""SELECT observed_at AT TIME ZONE 'UTC' AS at,reading_value AS total
                FROM maintenance_meter_readings WHERE project_workspace_id=177375994 AND tenant_id=11
                AND asset_id=:asset AND meter_definition_id=:meter AND created_at<=(:cut AT TIME ZONE 'UTC')
                UNION ALL SELECT x.observed_at,s.balance+x.value-s.initial_value FROM maintenance_segment_readings x
                JOIN maintenance_counter_segments s ON s.id=x.segment_id WHERE s.workspace_id=177375994
                AND s.tenant_id=11 AND s.asset_id=:asset AND s.original_meter=:meter
                AND x.recorded_at<=:cut AND s.recorded_at<=:cut ORDER BY at""")
            dates=[]
            for prev,cur in zip(rows,rows[1:]):
                first=int((prev["total"]-rule["anchor"])//rule["step"])+1
                last=int((cur["total"]-rule["anchor"])//rule["step"])
                for n in range(max(1,first),last+1):
                    dates.append((str((rule["anchor"]+n*rule["step"]).normalize()),cur["at"]))
            basis[series]="contador"
        for identity,due in dates:
            if not a<=due<=b:continue
            params.update(due=due)
            params["threshold"]=Decimal(identity) if rule["meter_id"] else None
            closed=query("""SELECT min(c.observed_at AT TIME ZONE 'UTC') AS at FROM maintenance_work_completions c
                JOIN maintenance_work_orders w ON w.id=c.work_order_id JOIN maintenance_recurrence_occurrences o
                ON w.origin_snapshot->>'occurrence_id'=o.id::text WHERE o.rule_id=:rule AND o.due_at=:due
                AND w.tenant_id=11 AND w.project_workspace_id=177375994 AND c.created_at<=(:cut AT TIME ZONE 'UTC')
                AND c.observed_at<=(:cut AT TIME ZONE 'UTC') AND o.threshold IS NOT DISTINCT FROM CAST(:threshold AS numeric)""")[0]["at"]
            expected[series,rule["revision"],rule["zone"],identity]="pending" if closed is None else "on_time" if closed<=due else "late"
    actual={tuple(i["key"]):i["state"] for i in r["items"]}
    assert r["next_offset"] is None and len(actual)==len(r["items"])==r["denominator"] and actual==expected
    counts=Counter(expected.values())
    assert all(counts[k]==r[k] for k in ("pending","on_time","late"))
    breakdown={b:dict(Counter(v for k,v in expected.items() if basis[k[0]]==b)) for b in set(basis.values())}
    assert all(breakdown.get(b) for b in ["contador","calendario"])
    (out/"conciliacion.json").write_text(json.dumps({"total":len(expected),"estados":breakdown,"corte":r["cutoff"]},indent=2))
    print(breakdown)

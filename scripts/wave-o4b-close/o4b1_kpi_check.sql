-- The March population below is the specification example, not persisted user activity.
BEGIN READ ONLY;
SET LOCAL TIME ZONE 'America/Bogota';
WITH sample(id,due,closed) AS (
 VALUES ('PM-01',date '2027-03-05',date '2027-03-04'),
        ('PM-02',date '2027-03-10',date '2027-03-10'),
        ('PM-03',date '2027-03-15',date '2027-03-17'),
        ('PM-04',date '2027-03-20',NULL),
        ('PM-05',date '2027-04-05',NULL)
), eligible AS (SELECT * FROM sample WHERE due BETWEEN date '2027-03-01' AND date '2027-03-31')
SELECT count(*) AS denominator, count(*) FILTER(WHERE closed<=due) AS timely,
 count(*) FILTER(WHERE closed<=date '2027-03-31') AS executed,
 round(100.0*count(*) FILTER(WHERE closed<=due)/nullif(count(*),0),2) AS timely_pct,
 round(100.0*count(*) FILTER(WHERE closed<=date '2027-03-31')/nullif(count(*),0),2) AS executed_pct FROM eligible;
-- Actual local lineage for the bounded synthetic project, kept distinct from March.
SELECT r.series,r.revision,o.id occurrence,d.id due,w.id work_order,w.status,c.observed_at closed_at
FROM maintenance_recurrence_rules r
JOIN maintenance_recurrence_occurrences o ON o.rule_id=r.id
LEFT JOIN maintenance_recurrence_dues d ON d.occurrence_id=o.id
LEFT JOIN maintenance_work_orders w ON w.tenant_id=r.tenant_id AND w.project_workspace_id=r.workspace_id
 AND w.origin_snapshot->>'recurrence_due_id'=d.id::text
LEFT JOIN maintenance_work_completions c ON c.work_order_id=w.id
WHERE r.tenant_id=11 AND r.workspace_id=177375994 ORDER BY r.id,o.id,w.id;
ROLLBACK;

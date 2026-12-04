CREATE FUNCTION o4b_record_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE payload jsonb; previous jsonb; ref record; parent jsonb; identity text;
  old_state text; new_state text; allowed text[]; asset_row jsonb; location_row jsonb; work jsonb;
BEGIN
  IF TG_OP='DELETE' THEN RAISE EXCEPTION 'O4B facts cannot be deleted'; END IF;
  payload := to_jsonb(NEW);
  IF payload->>'reading_value' IN ('NaN','Infinity','-Infinity')
    OR payload->>'quantity' IN ('NaN','Infinity','-Infinity')
    OR payload->>'measured_value' IN ('NaN','Infinity','-Infinity') THEN
    RAISE EXCEPTION 'O4B finite physical readings and quantities required';
  END IF;
  PERFORM 1 FROM tenants WHERE id=NEW.tenant_id FOR UPDATE;
  IF NEW.version<1 OR NEW.source_hash !~ '^[a-f0-9]{64}$' OR NEW.configuration_hash !~ '^[a-f0-9]{64}$' THEN
    RAISE EXCEPTION 'O4B exact hashes and positive version required';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM enterprise_workspaces WHERE id=NEW.project_workspace_id
    AND tenant_id=NEW.tenant_id AND workspace_type_code='project' AND lower(status)='active') THEN
    RAISE EXCEPTION 'O4B active canonical project required';
  END IF;
  IF TG_OP='INSERT' THEN
    IF NEW.version<>1 OR (TG_TABLE_NAME IN ('maintenance_work_orders','maintenance_pm_schedules')
      AND payload->>'status'<>'DRAFT') THEN RAISE EXCEPTION 'O4B initial draft/version required'; END IF;
  ELSE
    IF TG_TABLE_NAME NOT IN ('maintenance_work_orders','maintenance_pm_schedules') THEN
      RAISE EXCEPTION 'O4B append-only fact is immutable';
    END IF;
    previous := to_jsonb(OLD); old_state := previous->>'status'; new_state := payload->>'status';
    IF NOT ((old_state='DRAFT' AND new_state='APPROVED') OR
      (TG_TABLE_NAME='maintenance_work_orders' AND (
        (old_state='APPROVED' AND new_state='IN_PROGRESS') OR
        (old_state='IN_PROGRESS' AND new_state='COMPLETED') OR
        (old_state='COMPLETED' AND new_state='RETURNED_TO_SERVICE') OR
        (old_state IN ('DRAFT','APPROVED') AND new_state='CANCELLED')))) THEN
      RAISE EXCEPTION 'O4B invalid explicit lifecycle transition';
    END IF;
    allowed := ARRAY['status','version','source_hash','updated_by','updated_at'];
    allowed := allowed || CASE new_state WHEN 'APPROVED' THEN ARRAY['approved_by','approved_at']
      WHEN 'IN_PROGRESS' THEN ARRAY['started_by','started_at'] WHEN 'COMPLETED' THEN ARRAY['completed_by','completed_at']
      WHEN 'RETURNED_TO_SERVICE' THEN ARRAY['returned_by','returned_at'] ELSE ARRAY[]::text[] END;
    IF payload-allowed IS DISTINCT FROM previous-allowed OR NEW.version<>OLD.version+1 THEN
      RAISE EXCEPTION 'O4B frozen intent or consecutive version violated'; END IF;
  END IF;
  FOR ref IN
    SELECT c.confrelid::regclass AS target, a.attname AS local_column, p.attname AS parent_column
    FROM pg_constraint c JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=c.conkey[1]
    JOIN pg_attribute p ON p.attrelid=c.confrelid AND p.attnum=c.confkey[1]
    WHERE c.conrelid=TG_RELID AND c.contype='f' AND cardinality(c.conkey)=1
  LOOP
    identity := payload->>ref.local_column;
    IF identity IS NOT NULL THEN
      EXECUTE format('SELECT to_jsonb(p) FROM %s p WHERE %I=$1::integer',ref.target,ref.parent_column)
        INTO parent USING identity;
      IF parent IS NULL OR (parent ? 'tenant_id' AND (parent->>'tenant_id')::integer<>NEW.tenant_id)
        OR (parent->>'project_workspace_id' IS NOT NULL AND
          (parent->>'project_workspace_id')::integer<>NEW.project_workspace_id) THEN
        RAISE EXCEPTION 'O4B parent tenant/workspace mismatch';
      END IF;
      IF ref.local_column='configuration_id' AND (parent->>'kind' IS DISTINCT FROM 'asset_information_profile'
        OR parent->>'content_hash' IS DISTINCT FROM NEW.configuration_hash
        OR parent->>'status' IS DISTINCT FROM 'published') THEN
        RAISE EXCEPTION 'O4B published O4A profile provenance pin invalid';
      END IF;
    END IF;
  END LOOP;
  IF TG_TABLE_NAME='maintenance_history' THEN RETURN NEW; END IF;
  IF TG_TABLE_NAME='maintenance_pm_due_events' THEN
    SELECT to_jsonb(s) INTO parent FROM maintenance_pm_schedules s WHERE id=NEW.schedule_id FOR UPDATE;
    IF parent->>'status' IS DISTINCT FROM 'APPROVED' OR NEW.due_at>timezone('UTC',clock_timestamp())
      OR NEW.due_at IS DISTINCT FROM (parent->>'due_at')::timestamp
      OR NEW.schedule_reference->>'id' IS DISTINCT FROM parent->>'id'
      OR NEW.schedule_reference->>'version' IS DISTINCT FROM parent->>'version'
      OR NEW.schedule_reference->>'source_hash' IS DISTINCT FROM parent->>'source_hash'
      OR NEW.subject_snapshot::jsonb IS DISTINCT FROM parent->'subject_snapshot' THEN
      RAISE EXCEPTION 'O4B due event requires exact approved schedule and real due date';
    END IF;
  END IF;
  IF TG_TABLE_NAME='maintenance_work_orders' THEN
    FOR ref IN SELECT * FROM (VALUES ('request_id','maintenance_requests'),('due_event_id','maintenance_pm_due_events'),
      ('failure_event_id','maintenance_failure_events')) AS origins(field,source) LOOP
      IF payload->>ref.field IS NOT NULL THEN
        EXECUTE format('SELECT to_jsonb(p) FROM %I p WHERE id=$1',ref.source) INTO parent USING (payload->>ref.field)::integer;
        IF parent->'subject_snapshot' IS DISTINCT FROM payload->'subject_snapshot' THEN
          RAISE EXCEPTION 'O4B work origin must have exact same canonical subject';
        END IF;
      END IF;
    END LOOP;
  END IF;
  IF payload ? 'subject_snapshot' THEN
    IF payload->>'asset_id' IS NOT NULL THEN
      SELECT to_jsonb(a) INTO asset_row FROM asset_equipment a WHERE id=(payload->>'asset_id')::integer;
      IF asset_row->>'status' IS DISTINCT FROM 'ACTIVE' OR asset_row->>'current_version_id' IS NULL
        OR asset_row->>'functional_location_id' IS DISTINCT FROM payload->>'functional_location_id'
        OR payload->'subject_snapshot'->'asset'->>'id' IS DISTINCT FROM asset_row->>'id'
        OR payload->'subject_snapshot'->'asset'->>'version' IS DISTINCT FROM asset_row->>'version'
        OR payload->'subject_snapshot'->'asset'->>'source_hash' IS DISTINCT FROM asset_row->>'source_hash' THEN
        RAISE EXCEPTION 'O4B active asset subject pin invalid';
      END IF;
    END IF;
    SELECT to_jsonb(l) INTO location_row FROM asset_functional_locations l
      WHERE id=(payload->>'functional_location_id')::integer;
    IF location_row IS NULL OR location_row->>'status' IS DISTINCT FROM 'APPROVED'
      OR location_row->>'current_version_id' IS NULL
      OR payload->'subject_snapshot'->'location'->>'id' IS DISTINCT FROM location_row->>'id'
      OR payload->'subject_snapshot'->'location'->>'version' IS DISTINCT FROM location_row->>'version'
      OR payload->'subject_snapshot'->'location'->>'source_hash' IS DISTINCT FROM location_row->>'source_hash' THEN
      RAISE EXCEPTION 'O4B approved location subject pin invalid';
    END IF;
  END IF;
  IF payload ? 'work_order_reference' THEN
    SELECT to_jsonb(w) INTO work FROM maintenance_work_orders w WHERE id=(payload->>'work_order_id')::integer FOR UPDATE;
    IF payload->'work_order_reference'->>'id' IS DISTINCT FROM work->>'id'
      OR payload->'work_order_reference'->>'version' IS DISTINCT FROM work->>'version'
      OR payload->'work_order_reference'->>'source_hash' IS DISTINCT FROM work->>'source_hash'
      OR (payload->>'observed_at')::timestamp > timezone('UTC',clock_timestamp())
      OR (payload->>'observed_at')::timestamp < (work->>'started_at')::timestamp THEN
      RAISE EXCEPTION 'O4B current executed work reference and real observation required';
    END IF;
    IF TG_TABLE_NAME='maintenance_service_returns' THEN
      SELECT to_jsonb(c) INTO parent FROM maintenance_work_completions c WHERE id=(payload->>'completion_id')::integer;
      IF payload->'completion_reference'->>'id' IS DISTINCT FROM parent->>'id'
        OR payload->'completion_reference'->>'version' IS DISTINCT FROM parent->>'version'
        OR payload->'completion_reference'->>'source_hash' IS DISTINCT FROM parent->>'source_hash' THEN
        RAISE EXCEPTION 'O4B exact completion pin required for return';
      END IF;
      IF work->>'status'<>'COMPLETED' OR NEW.created_by IN ((work->>'started_by')::integer,(work->>'completed_by')::integer)
        OR NOT EXISTS (SELECT 1 FROM maintenance_work_completions c WHERE c.id=(payload->>'completion_id')::integer
          AND c.work_order_id=(payload->>'work_order_id')::integer) THEN
        RAISE EXCEPTION 'O4B independent return requires exact technical completion';
      END IF;
    ELSIF work->>'status'<>'IN_PROGRESS' THEN RAISE EXCEPTION 'O4B explicit work start required'; END IF;
  END IF;
  IF TG_TABLE_NAME IN ('maintenance_meter_readings','maintenance_condition_readings','maintenance_failure_events')
    AND (COALESCE(payload->>'observed_at',payload->>'occurred_at'))::timestamp > timezone('UTC',clock_timestamp()) THEN
    RAISE EXCEPTION 'O4B future observations forbidden';
  END IF;
  IF TG_TABLE_NAME='maintenance_meter_readings' THEN
    IF EXISTS (
    SELECT 1 FROM maintenance_meter_readings r WHERE r.tenant_id=NEW.tenant_id AND r.asset_id=NEW.asset_id
      AND r.meter_definition_id=NEW.meter_definition_id
      AND (r.observed_at>=NEW.observed_at OR r.reading_value>NEW.reading_value)) THEN
      RAISE EXCEPTION 'O4B counter must advance monotonically in observation order';
    END IF;
    SELECT to_jsonb(d) INTO parent FROM asset_meter_definitions d WHERE id=NEW.meter_definition_id;
    IF parent->>'uom' IS DISTINCT FROM NEW.uom
      OR NOT COALESCE((parent->>'asset_id')::integer=NEW.asset_id OR
        (parent->>'candidate_id')::integer=(asset_row->>'activated_candidate_id')::integer,false)
      OR NEW.definition_snapshot->>'id' IS DISTINCT FROM parent->>'id'
      OR NEW.definition_snapshot->>'version' IS DISTINCT FROM parent->>'version'
      OR NEW.definition_snapshot->>'source_hash' IS DISTINCT FROM parent->>'source_hash'
      OR (parent->>'effective_from')::timestamp>timezone('UTC',clock_timestamp())
      OR (parent->>'effective_to')::timestamp<=timezone('UTC',clock_timestamp()) THEN
      RAISE EXCEPTION 'O4B meter definition subject, unit, effectivity or pin invalid';
    END IF;
  END IF;
  IF TG_TABLE_NAME='maintenance_work_orders' AND payload->>'status'='COMPLETED'
    AND NOT EXISTS (SELECT 1 FROM maintenance_work_completions WHERE work_order_id=NEW.id) THEN
    RAISE EXCEPTION 'O4B explicit completion evidence required';
  END IF;
  IF TG_TABLE_NAME='maintenance_work_orders' AND payload->>'status'='RETURNED_TO_SERVICE'
    AND NOT EXISTS (SELECT 1 FROM maintenance_service_returns WHERE work_order_id=NEW.id) THEN
    RAISE EXCEPTION 'O4B explicit return evidence required';
  END IF;
  RETURN NEW;
END $$;

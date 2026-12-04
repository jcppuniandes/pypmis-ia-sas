"""Add governed systems completion, commissioning and turnover, without backfill."""

from hashlib import sha256
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "20261122_0082"
down_revision = "20261120_0081"
branch_labels = None
depends_on = None

TABLES = [
    "completion_systemization_plans",
    "completion_check_sheet_templates",
    "completion_history",
    "completion_consumer_decisions",
    "completion_systems",
    "completion_subsystems",
    "completion_boundaries",
    "completion_mappings",
    "completion_packages",
    "completion_readiness_assessments",
    "completion_items",
    "completion_check_sheet_executions",
    "completion_punch_items",
    "mechanical_completion_certificates",
    "completion_requirements",
    "precommissioning_packages",
    "precommissioning_procedures",
    "ready_for_commissioning_certificates",
    "precommissioning_executions",
    "commissioning_packages",
    "energization_authorizations",
    "commissioning_procedures",
    "commissioning_events",
    "ready_for_startup_certificates",
    "energization_events",
    "commissioning_executions",
    "commissioning_tests",
    "commissioning_deficiencies",
    "startup_events",
    "turnover_packages",
    "commissioning_test_executions",
    "turnover_dossiers",
    "completion_vendor_document_requirements",
    "turnover_acceptances",
]
APPEND_ONLY = {
    "completion_boundaries",
    "completion_mappings",
    "mechanical_completion_certificates",
    "completion_history",
    "commissioning_events",
    "ready_for_commissioning_certificates",
    "ready_for_startup_certificates",
    "energization_authorizations",
    "energization_events",
    "startup_events",
    "completion_vendor_document_requirements",
    "turnover_acceptances",
    "completion_readiness_assessments",
    "completion_consumer_decisions",
}
TERMINAL = {
    "completion_systemization_plans": "APPROVED",
    "completion_systems": "APPROVED",
    "completion_subsystems": "APPROVED",
    "completion_packages": "APPROVED",
    "completion_check_sheet_templates": "APPROVED",
    "completion_check_sheet_executions": "ACCEPTED,REJECTED",
    "completion_punch_items": "CLOSED",
    "precommissioning_packages": "APPROVED",
    "precommissioning_procedures": "APPROVED",
    "precommissioning_executions": "PASSED,FAILED,CONDITIONAL",
    "commissioning_packages": "APPROVED",
    "commissioning_procedures": "APPROVED",
    "commissioning_executions": "PASSED,FAILED,CONDITIONAL",
    "commissioning_tests": "APPROVED",
    "commissioning_test_executions": "PASSED,FAILED,CONDITIONAL",
    "commissioning_deficiencies": "CLOSED",
    "turnover_packages": "APPROVED",
    "turnover_dossiers": "VERIFIED,REJECTED",
}


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        raise RuntimeError("Governed O3C facts require PostgreSQL")
    ddl = Path(__file__).with_suffix(".sql").read_bytes().replace(b"\r\n", b"\n")
    if sha256(ddl).hexdigest() != "19c655d8e64cb15c3c6ffbe0f9a82dfad4567da8a671a428e433878b1858f31f":
        raise RuntimeError("Frozen O3C migration DDL changed")
    for statement in ddl.decode("utf-8").strip().split(";\n\n"):
        op.execute(statement.rstrip(";"))
    op.execute("""
    CREATE FUNCTION o3c_record_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE ref record; parent jsonb; identity text; payload jsonb; k text;
    BEGIN
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'O3C governed facts cannot be deleted'; END IF;
      payload := to_jsonb(NEW);
      IF TG_OP='UPDATE' THEN
        IF TG_ARGV[0]='*' OR (to_jsonb(OLD)->>'status')=ANY(string_to_array(TG_ARGV[0],',')) THEN
          RAISE EXCEPTION 'O3C terminal or append-only fact is immutable';
        END IF;
        IF NEW.tenant_id<>OLD.tenant_id OR NEW.project_workspace_id<>OLD.project_workspace_id
           OR NEW.created_by<>OLD.created_by OR NEW.created_at<>OLD.created_at THEN
          RAISE EXCEPTION 'O3C canonical identity is immutable';
        END IF;
      END IF;
      IF NOT EXISTS (SELECT 1 FROM enterprise_workspaces w WHERE w.id=NEW.project_workspace_id
        AND w.tenant_id=NEW.tenant_id AND w.workspace_type_code='project') THEN
        RAISE EXCEPTION 'O3C canonical project scope mismatch';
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
          IF parent IS NULL THEN RAISE EXCEPTION 'O3C canonical parent missing'; END IF;
          IF (parent ? 'tenant_id' AND (parent->>'tenant_id')::integer<>NEW.tenant_id)
            OR (parent ? 'project_workspace_id' AND (parent->>'project_workspace_id')::integer<>NEW.project_workspace_id) THEN
            RAISE EXCEPTION 'O3C parent tenant or workspace mismatch';
          END IF;
          FOREACH k IN ARRAY ARRAY['system_id','subsystem_id','package_id'] LOOP
            IF parent ? k AND payload ? k AND (parent->>k) IS DISTINCT FROM (payload->>k) THEN
              RAISE EXCEPTION 'O3C parent structural target mismatch';
            END IF;
          END LOOP;
          IF ref.local_column='configuration_id' AND (parent->>'kind'<>'systems_completion_profile'
            OR parent->>'status'<>'published' OR parent->>'content_hash'<>payload->>'configuration_hash') THEN
            RAISE EXCEPTION 'O3C published profile pin invalid';
          END IF;
        END IF;
      END LOOP;
      RETURN NEW;
    END $$;
    """)
    for table in TABLES:
        guard = "*" if table in APPEND_ONLY else TERMINAL.get(table, "")
        op.execute(
            f"CREATE TRIGGER tr_o3c_record_guard BEFORE INSERT OR UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION o3c_record_guard('{guard}')"
        )
    op.execute("""
    CREATE FUNCTION o3c_package_child_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM completion_packages p WHERE p.id=NEW.package_id
        AND p.tenant_id=NEW.tenant_id AND p.project_workspace_id=NEW.project_workspace_id AND p.status='DRAFT') THEN
        RAISE EXCEPTION 'O3C approved or submitted package children are frozen';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER tr_o3c_package_item BEFORE INSERT OR UPDATE ON completion_items
      FOR EACH ROW EXECUTE FUNCTION o3c_package_child_guard();
    CREATE TRIGGER tr_o3c_package_requirement BEFORE INSERT OR UPDATE ON completion_requirements
      FOR EACH ROW EXECUTE FUNCTION o3c_package_child_guard();
    """)
    op.execute("""
    CREATE FUNCTION o3c_consumer_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE source_table text; native_table text; source_row jsonb; linked jsonb; previous jsonb;
            root jsonb; root_id integer; seen integer[] := ARRAY[]::integer[];
    BEGIN
      source_table := CASE NEW.source_entity_type
        WHEN 'MC' THEN 'mechanical_completion_certificates' WHEN 'RFC' THEN 'ready_for_commissioning_certificates'
        WHEN 'RFSU' THEN 'ready_for_startup_certificates' WHEN 'TURNOVER_ACCEPTANCE' THEN 'turnover_acceptances'
        WHEN 'PRECOMMISSIONING_EXECUTION' THEN 'precommissioning_executions'
        WHEN 'COMMISSIONING_EXECUTION' THEN 'commissioning_executions' ELSE NULL END;
      IF NEW.consumer='FORECAST' AND NEW.source_entity_type IN (
        'COMPLETION_TARGET','SYSTEM_TARGET','PRECOMMISSIONING_TARGET','COMMISSIONING_TARGET','TURNOVER_TARGET'
      ) THEN
        source_table := CASE NEW.source_entity_type
          WHEN 'COMPLETION_TARGET' THEN 'completion_packages' WHEN 'SYSTEM_TARGET' THEN 'completion_systems'
          WHEN 'PRECOMMISSIONING_TARGET' THEN 'precommissioning_packages'
          WHEN 'COMMISSIONING_TARGET' THEN 'commissioning_packages' WHEN 'TURNOVER_TARGET' THEN 'turnover_packages' END;
      END IF;
      IF source_table IS NULL THEN RAISE EXCEPTION 'O3C typed consumer source required'; END IF;
      EXECUTE format('SELECT to_jsonb(s) FROM %I s WHERE id=$1',source_table) INTO source_row USING NEW.source_entity_id;
      IF source_row IS NULL OR (source_row->>'tenant_id')::integer<>NEW.tenant_id
        OR (source_row->>'project_workspace_id')::integer<>NEW.project_workspace_id
        OR (source_row->>'version')::integer<>NEW.source_version OR source_row->>'source_hash'<>NEW.source_hash THEN
        RAISE EXCEPTION 'O3C consumer source pin mismatch';
      END IF;
      root := source_row; root_id := NEW.source_entity_id;
      WHILE root->>'supersedes_id' IS NOT NULL LOOP
        IF root_id=ANY(seen) THEN RAISE EXCEPTION 'O3C source lineage cycle'; END IF;
        seen := array_append(seen,root_id); root_id := (root->>'supersedes_id')::integer;
        EXECUTE format('SELECT to_jsonb(s) FROM %I s WHERE id=$1',source_table) INTO root USING root_id;
        IF root IS NULL OR (root->>'tenant_id')::integer<>NEW.tenant_id
          OR (root->>'project_workspace_id')::integer<>NEW.project_workspace_id THEN
          RAISE EXCEPTION 'O3C source lineage scope mismatch';
        END IF;
      END LOOP;
      IF root_id<>NEW.source_root_id OR NEW.source_snapshot->>'source_type'<>NEW.source_entity_type
        OR (NEW.source_snapshot->>'source_id')::integer<>NEW.source_entity_id
        OR NEW.source_snapshot->>'source_hash'<>NEW.source_hash THEN
        RAISE EXCEPTION 'O3C source root or projection mismatch';
      END IF;
      native_table := CASE WHEN NEW.consumer='PROGRESS' AND NEW.linked_entity_type='ProgressMeasurement'
        THEN 'progress_measurements' WHEN NEW.consumer='FORECAST' AND NEW.linked_entity_type='ForecastVersion'
        THEN 'forecast_versions' ELSE NULL END;
      IF native_table IS NULL THEN RAISE EXCEPTION 'O3C native link kind invalid'; END IF;
      EXECUTE format('SELECT to_jsonb(n) FROM %I n WHERE id=$1',native_table) INTO linked USING NEW.linked_entity_id;
      IF linked IS NULL OR (linked->>'tenant_id')::integer<>NEW.tenant_id
        OR (linked->>'project_workspace_id')::integer<>NEW.project_workspace_id THEN
        RAISE EXCEPTION 'O3C native object scope mismatch';
      END IF;
      IF NEW.previous_decision_id IS NOT NULL THEN
        SELECT to_jsonb(p) INTO previous FROM completion_consumer_decisions p WHERE p.id=NEW.previous_decision_id;
        IF previous->>'consumer'<>NEW.consumer OR previous->>'linked_entity_type'<>NEW.linked_entity_type
          OR (previous->>'linked_entity_id')::integer<>NEW.linked_entity_id
          OR previous->>'source_entity_type'<>NEW.source_entity_type
          OR (previous->>'source_root_id')::integer<>NEW.source_root_id
          OR (previous->>'version')::integer+1<>NEW.version THEN
          RAISE EXCEPTION 'O3C native adoption stream mismatch';
        END IF;
      ELSIF NEW.version<>1 THEN RAISE EXCEPTION 'O3C initial consumer version must be one'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER tr_o3c_consumer BEFORE INSERT ON completion_consumer_decisions
      FOR EACH ROW EXECUTE FUNCTION o3c_consumer_guard();
    """)


def downgrade():
    for table in TABLES:
        if op.get_bind().scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table})")):
            raise RuntimeError(f"Refusing to discard governed O3C facts from {table}")
    constraints = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT c.conrelid::regclass::text, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid WHERE c.contype='f' AND t.relname=ANY(:tables)"
            ),
            {"tables": TABLES},
        )
        .all()
    )
    for table, constraint in constraints:
        op.drop_constraint(constraint, table, type_="foreignkey")
    for table in reversed(TABLES):
        op.drop_table(table)
    for function in ("o3c_consumer_guard", "o3c_package_child_guard", "o3c_record_guard"):
        op.execute(f"DROP FUNCTION {function}()")

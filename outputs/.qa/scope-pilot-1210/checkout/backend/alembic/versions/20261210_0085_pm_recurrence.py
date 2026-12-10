"""Add governed calendar rule revisions and occurrence identity without changing O4B facts."""

import sqlalchemy as sa
from alembic import op

revision = "20261210_0085"
down_revision = "20261129_0084"
branch_labels = None
depends_on = None

TABLES = ("maintenance_recurrence_rules", "maintenance_recurrence_occurrences")


def upgrade():
    op.execute("""
        CREATE TABLE maintenance_recurrence_rules (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          tenant_id integer NOT NULL REFERENCES tenants(id),
          workspace_id integer NOT NULL REFERENCES enterprise_workspaces(id),
          schedule_id integer NOT NULL REFERENCES maintenance_pm_schedules(id),
          source_version integer NOT NULL, source_hash text NOT NULL,
          series text NOT NULL, revision integer NOT NULL CHECK (revision>0),
          months integer NOT NULL CHECK (months BETWEEN 1 AND 120),
          zone text NOT NULL, starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL,
          author integer NOT NULL REFERENCES user_accounts(id), reason text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
          approver integer REFERENCES user_accounts(id), approved_at timestamptz, approval_reason text,
          version integer NOT NULL DEFAULT 1,
          CHECK (starts_at <= ends_at),
          CHECK ((version=1 AND approver IS NULL AND approved_at IS NULL AND approval_reason IS NULL) OR
                 (version=2 AND approver IS NOT NULL AND approver<>author AND approved_at IS NOT NULL
                  AND approval_reason IS NOT NULL)),
          UNIQUE(tenant_id,workspace_id,series,revision),
          UNIQUE(tenant_id,workspace_id,series,id)
        )
    """)
    op.execute("""
        CREATE TABLE maintenance_recurrence_occurrences (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          tenant_id integer NOT NULL, workspace_id integer NOT NULL, series text NOT NULL,
          rule_id bigint NOT NULL, due_at timestamptz NOT NULL, local_due text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
          created_by integer NOT NULL REFERENCES user_accounts(id), reason text NOT NULL,
          FOREIGN KEY(tenant_id,workspace_id,series,rule_id)
            REFERENCES maintenance_recurrence_rules(tenant_id,workspace_id,series,id),
          UNIQUE(tenant_id,workspace_id,series,due_at)
        )
    """)
    op.execute("""
        CREATE FUNCTION o4b1_calendar_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP='DELETE' THEN RAISE EXCEPTION 'O4B.1 historical fact'; END IF;
          IF TG_TABLE_NAME='maintenance_recurrence_rules' THEN
            IF TG_OP='INSERT' THEN
              IF NEW.version<>1 OR NOT EXISTS (SELECT 1 FROM maintenance_pm_schedules s WHERE s.id=NEW.schedule_id
                AND s.tenant_id=NEW.tenant_id AND s.project_workspace_id=NEW.workspace_id AND s.status='APPROVED'
                AND s.version=NEW.source_version AND s.source_hash=NEW.source_hash)
              THEN RAISE EXCEPTION 'O4B.1 approved source required'; END IF;
            ELSIF OLD.version<>1 OR NEW.version<>2 OR
              (to_jsonb(NEW)-ARRAY['approver','approved_at','approval_reason','version']) IS DISTINCT FROM
              (to_jsonb(OLD)-ARRAY['approver','approved_at','approval_reason','version'])
            THEN RAISE EXCEPTION 'O4B.1 frozen rule'; END IF;
          ELSIF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'O4B.1 immutable occurrence';
          ELSIF NOT EXISTS (SELECT 1 FROM maintenance_recurrence_rules r WHERE r.id=NEW.rule_id AND r.version=2
             AND NEW.due_at BETWEEN r.starts_at AND r.ends_at)
          THEN RAISE EXCEPTION 'O4B.1 approved rule required'; END IF;
          RETURN NEW;
        END $$;
    """)
    for table in TABLES:
        op.execute(f"CREATE TRIGGER o4b1_guard BEFORE INSERT OR UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION o4b1_calendar_guard()")


def downgrade():
    bind = op.get_bind()
    bind.execute(sa.text("LOCK TABLE " + ", ".join(TABLES) + " IN ACCESS EXCLUSIVE MODE"))
    if any(bind.scalar(sa.text(f"SELECT EXISTS(SELECT 1 FROM {table})")) for table in TABLES):
        raise RuntimeError("Refusing to discard governed O4B.1 facts")
    for table in reversed(TABLES):
        op.drop_table(table)
    op.execute("DROP FUNCTION o4b1_calendar_guard()")

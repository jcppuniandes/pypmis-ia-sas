"""Separate due recognition and order preparation; preserve cancelled order lineage."""

import sqlalchemy as sa
from alembic import op

revision = "20261210_0086"
down_revision = "20261210_0085"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE maintenance_recurrence_dues (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        occurrence_id bigint NOT NULL UNIQUE REFERENCES maintenance_recurrence_occurrences(id),
        effective_at timestamptz NOT NULL, cutoff timestamptz NOT NULL,
        recorded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
        actor integer NOT NULL REFERENCES user_accounts(id), reason text NOT NULL,
        CHECK (effective_at<=cutoff AND cutoff<=recorded_at))""")
    op.execute("""CREATE FUNCTION o4b1_due_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'immutable due event'; END IF;
          IF NOT EXISTS (SELECT 1 FROM maintenance_recurrence_occurrences o JOIN user_accounts u
            ON u.tenant_id=o.tenant_id WHERE o.id=NEW.occurrence_id AND o.due_at=NEW.effective_at AND u.id=NEW.actor)
          THEN RAISE EXCEPTION 'invalid recurring due source'; END IF;
          RETURN NEW;
        END $$""")
    op.execute("""CREATE TRIGGER o4b1_due_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_recurrence_dues
                  FOR EACH ROW EXECUTE FUNCTION o4b1_due_guard()""")
    op.execute("""CREATE UNIQUE INDEX uq_o4b1_non_cancelled_order ON maintenance_work_orders
                  (tenant_id,project_workspace_id,((origin_snapshot->>'recurrence_due_id')::bigint))
                  WHERE status<>'CANCELLED' AND origin_snapshot->>'recurrence_due_id' IS NOT NULL""")


def downgrade():
    bind = op.get_bind()
    bind.execute(sa.text("LOCK TABLE maintenance_recurrence_dues, maintenance_work_orders IN ACCESS EXCLUSIVE MODE"))
    if bind.scalar(sa.text("SELECT EXISTS(SELECT 1 FROM maintenance_recurrence_dues) OR EXISTS("
                           "SELECT 1 FROM maintenance_work_orders WHERE origin_snapshot->>'recurrence_due_id' IS NOT NULL)")):
        raise RuntimeError("Refusing to discard governed recurring due events")
    op.execute("DROP INDEX uq_o4b1_non_cancelled_order")
    op.drop_table("maintenance_recurrence_dues")
    op.execute("DROP FUNCTION o4b1_due_guard()")

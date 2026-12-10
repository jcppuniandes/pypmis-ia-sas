"""Immutable authorization/result chain rooted in the original O4B task execution."""
import sqlalchemy as sa
from alembic import op

revision = "20261210_0087"
down_revision = "20261210_0086"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE maintenance_task_successors (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        root_id integer NOT NULL REFERENCES maintenance_task_executions(id),
        parent_id bigint UNIQUE REFERENCES maintenance_task_successors(id),
        sequence integer NOT NULL CHECK(sequence>0),
        kind text NOT NULL CHECK(kind IN ('AUTHORIZE','PASS','FAIL')),
        actor integer NOT NULL REFERENCES user_accounts(id), reason text NOT NULL,
        evidence jsonb NOT NULL CHECK(jsonb_typeof(evidence)='array' AND jsonb_array_length(evidence)>0),
        recorded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(root_id,sequence))""")
    op.execute("""CREATE FUNCTION o4b1_task_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE original maintenance_task_executions; prior maintenance_task_successors; work maintenance_work_orders;
        BEGIN
          IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'immutable recovery history'; END IF;
          SELECT * INTO STRICT original FROM maintenance_task_executions WHERE id=NEW.root_id;
          SELECT * INTO STRICT work FROM maintenance_work_orders WHERE id=original.work_order_id FOR UPDATE;
          IF work.status<>'IN_PROGRESS' OR original.result<>'FAIL' OR NOT EXISTS
             (SELECT 1 FROM user_accounts WHERE id=NEW.actor AND tenant_id=work.tenant_id)
          THEN RAISE EXCEPTION 'recovery requires in-progress failed task'; END IF;
          IF NEW.parent_id IS NULL THEN
            IF NEW.sequence<>1 OR NEW.kind<>'AUTHORIZE' OR NEW.actor=original.created_by
              THEN RAISE EXCEPTION 'independent initial authorization required'; END IF;
          ELSE
            SELECT * INTO STRICT prior FROM maintenance_task_successors WHERE id=NEW.parent_id;
            IF prior.root_id<>NEW.root_id OR prior.sequence+1<>NEW.sequence OR prior.actor=NEW.actor OR
               NOT ((prior.kind='FAIL' AND NEW.kind='AUTHORIZE') OR
                    (prior.kind='AUTHORIZE' AND NEW.kind IN ('PASS','FAIL')))
              THEN RAISE EXCEPTION 'invalid task successor'; END IF;
          END IF;
          RETURN NEW;
        END $$""")
    op.execute("""CREATE TRIGGER o4b1_task_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_task_successors
                  FOR EACH ROW EXECUTE FUNCTION o4b1_task_guard()""")


def downgrade():
    bind = op.get_bind()
    bind.execute(sa.text("LOCK TABLE maintenance_task_successors IN ACCESS EXCLUSIVE MODE"))
    if bind.scalar(sa.text("SELECT EXISTS(SELECT 1 FROM maintenance_task_successors)")):
        raise RuntimeError("Refusing to discard governed O4B.1 recovery facts")
    op.drop_table("maintenance_task_successors")
    op.execute("DROP FUNCTION o4b1_task_guard()")

"""Keep one non-cancelled preventive order per occurrence, before or after it is due."""
from alembic import op
import sqlalchemy as sa

revision = "20261210_0089"
down_revision = "20261210_0088"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE UNIQUE INDEX uq_o4b1_occurrence_order ON maintenance_work_orders
        (tenant_id,project_workspace_id,((origin_snapshot->>'occurrence_id')::bigint))
        WHERE status<>'CANCELLED' AND origin_snapshot->>'occurrence_id' IS NOT NULL""")


def downgrade():
    db = op.get_bind()
    db.execute(sa.text("LOCK TABLE maintenance_work_orders IN ACCESS EXCLUSIVE MODE"))
    if db.scalar(sa.text("""SELECT EXISTS(SELECT 1 FROM maintenance_work_orders
        WHERE origin_snapshot->>'occurrence_id' IS NOT NULL AND origin_snapshot->>'recurrence_due_id' IS NULL)""")):
        raise RuntimeError("Refusing to discard preventive order lineage")
    op.execute("DROP INDEX uq_o4b1_occurrence_order")

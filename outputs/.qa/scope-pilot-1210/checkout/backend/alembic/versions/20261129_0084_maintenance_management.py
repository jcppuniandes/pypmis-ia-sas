"""Additive O4B maintenance facts; PostgreSQL only; no backfill or native writes."""

from hashlib import sha256
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "20261129_0084"
down_revision = "20261124_0083"
branch_labels = None
depends_on = None
DDL_SHA256 = "838d0e90c428b80b4bc6b75fa826d24ed0c4aedbf30871073fc660fd1965aaa0"
TABLES = ['maintenance_condition_readings', 'maintenance_failure_events', 'maintenance_requests', 'maintenance_meter_readings', 'maintenance_pm_schedules', 'maintenance_pm_due_events', 'maintenance_work_orders', 'maintenance_history', 'maintenance_resource_usages', 'maintenance_task_executions', 'maintenance_work_completions', 'maintenance_service_returns']
STATEMENT_SEPARATOR = "\n-- O4B STATEMENT --\n"


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        raise RuntimeError("O4B requires PostgreSQL")
    ddl = Path(__file__).with_suffix(".sql").read_bytes().replace(b"\r\n", b"\n")
    if sha256(ddl).hexdigest() != DDL_SHA256:
        raise RuntimeError("Frozen O4B DDL changed")
    for statement in ddl.decode("utf-8").strip().split(STATEMENT_SEPARATOR):
        if statement.strip():
            op.execute(sa.text(statement.rstrip(";")))


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("O4B requires PostgreSQL")
    quote = bind.dialect.identifier_preparer.quote
    schema = bind.scalar(sa.text("SELECT current_schema()"))
    qualified = {table: f"{quote(schema)}.{quote(table)}" for table in TABLES}
    bind.execute(sa.text("LOCK TABLE " + ", ".join(qualified.values()) + " IN ACCESS EXCLUSIVE MODE"))
    populated = [table for table in TABLES if bind.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {qualified[table]})"))]
    if populated:
        raise RuntimeError("Refusing to discard governed O4B facts: " + ", ".join(populated))
    for table in reversed(TABLES):
        op.drop_table(table, schema=schema)
    op.execute(sa.text(f"DROP FUNCTION {quote(schema)}.o4b_record_guard()"))

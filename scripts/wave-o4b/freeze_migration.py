"""Print a patch freezing additive O4B DDL from the owned SQLAlchemy metadata."""

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import (
    main,  # noqa: F401 -- load all canonical FK metadata, no startup lifecycle
)
from app.database.session import Base
from app.modules.maintenance_management.migration_schema import (
    MAINTENANCE_MIGRATION_TABLE_NAMES,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

tables = [table for table in Base.metadata.sorted_tables if table.name in MAINTENANCE_MIGRATION_TABLE_NAMES]
assert len(tables) == 12
separator = "\n-- O4B STATEMENT --\n"
statements = []
for table in tables:
    statements.append(str(CreateTable(table).compile(dialect=postgresql.dialect())).strip() + ";")
    for index in sorted(table.indexes, key=lambda item: item.name):
        statements.append(str(CreateIndex(index).compile(dialect=postgresql.dialect())).strip() + ";")
statements.append((Path(__file__).with_name("record_guard.sql")).read_text("utf-8").strip())
for table in tables:
    statements.append(f"CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON {table.name} "
                      "FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();")
ddl = separator.join(statements) + "\n"
sha = hashlib.sha256(ddl.encode()).hexdigest()
names = repr([table.name for table in tables])
py = '''"""Additive O4B maintenance facts; PostgreSQL only; no backfill or native writes."""

from hashlib import sha256
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "20261129_0084"
down_revision = "20261124_0083"
branch_labels = None
depends_on = None
DDL_SHA256 = "__HASH__"
TABLES = NAMES
STATEMENT_SEPARATOR = "\\n-- O4B STATEMENT --\\n"


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        raise RuntimeError("O4B requires PostgreSQL")
    ddl = Path(__file__).with_suffix(".sql").read_bytes().replace(b"\\r\\n", b"\\n")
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
'''.replace("__HASH__", sha).replace("NAMES", names)
base = "backend/alembic/versions/20261129_0084_maintenance_management"
patch = "*** Begin Patch\n"
for suffix, content in ((".sql", ddl), (".py", py)):
    patch += f"*** Add File: {base}{suffix}\n" + "\n".join("+" + line for line in content.splitlines()) + "\n"
print(patch + "*** End Patch")

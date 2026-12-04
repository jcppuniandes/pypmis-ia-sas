"""Print deterministic O3C-owned PostgreSQL DDL without connecting to any database."""

import app.main  # noqa: F401
from app.database.session import Base
from app.modules.systems_completion.migration_schema import MODELS
from sqlalchemy import create_mock_engine


def emit(statement, *_args, **_kwargs):
    result = str(statement.compile(dialect=engine.dialect)).strip()
    if result.startswith("CREATE TYPE"):
        return
    print(result + ";\n")


engine = create_mock_engine("postgresql://", emit)
Base.metadata.create_all(
    engine, tables=[model.__table__ for model in MODELS], checkfirst=False
)

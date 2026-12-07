"""Actual O4B ORM, routed API, RBAC and installed PostgreSQL inventory."""

import argparse
import hashlib
import inspect
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"
os.environ.update(DATABASE_URL=URL, AUTO_CREATE_SCHEMA="false", SEED_DEMO_DATA="false")
sys.path.insert(0, str(ROOT / "backend"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    from app.database.session import engine
    from app.main import app
    from app.modules.maintenance_management import migration_schema as guards
    from app.modules.maintenance_management.models import COLLECTIONS, MODELS
    from app.modules.maintenance_management.permissions import ACTIONS, ROLE_ACTIONS
    from app.modules.maintenance_management.policy import WORK_TRANSITIONS
    from fastapi.routing import APIRoute
    from sqlalchemy import event, text

    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert args.cut.replace("-", "").isalnum()
    target = QA / "release" / args.cut / "inventory.json"
    target.parent.mkdir(parents=True, exist_ok=False)
    prefix = "/api/v1/maintenance-management"
    routes = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith(prefix):
            continue
        duty = None
        for dependency in route.dependant.dependencies:
            if dependency.name == "service":
                duty = inspect.getclosurevars(dependency.call).nonlocals.get("action")
        body = route.body_field.type_.__name__ if route.body_field else None
        routes.append({"path": route.path, "methods": sorted(route.methods), "operation": route.name,
                       "permission": "maintenance_management." + duty if duty else None,
                       "request_schema": body, "success_status": route.status_code or 200,
                       "source_file": Path(inspect.getsourcefile(route.endpoint)).relative_to(ROOT).as_posix(),
                       "source_line": inspect.getsourcelines(route.endpoint)[1]})
    assert len(routes) == 22
    tables = []
    for model in MODELS:
        table = model.__table__
        tables.append({"table": table.name, "class": model.__name__,
                       "collection": next(name for name, value in COLLECTIONS.items() if value is model),
                       "mutable": table.name in guards.MUTABLE,
                       "orm_guards": {name: event.contains(model, name, callback) for name, callback in
                                      (("before_insert", guards._insert), ("before_update", guards._update),
                                       ("before_delete", guards._delete))},
                       "columns": [{"name": column.name, "type": str(column.type), "nullable": column.nullable,
                                    "primary_key": column.primary_key,
                                    "references": sorted(str(foreign.target_fullname) for foreign in column.foreign_keys)}
                                   for column in table.columns],
                       "constraints": [{"name": c.name, "type": type(c).__name__, "expression": str(getattr(c, "sqltext", ""))}
                                       for c in table.constraints]})
    assert len(tables) == 12 and all(all(row["orm_guards"].values()) for row in tables)
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        assert (engine.url.host, engine.url.port, engine.url.database) == ("127.0.0.1", 5571, "o4a")
        head = connection.scalar(text("SELECT version_num FROM alembic_version"))
        assert head == "20261129_0084"
        actual_tables = connection.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename=ANY(:owned) ORDER BY 1"),
                                          {"owned": sorted(guards.MAINTENANCE_MIGRATION_TABLE_NAMES)}).all()
        assert set(actual_tables) == guards.MAINTENANCE_MIGRATION_TABLE_NAMES
        foreign_keys = [dict(row) for row in connection.execute(text(
            "SELECT t.relname AS table_name,c.conname AS constraint_name,p.relname AS target_table,c.convalidated "
            "FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid JOIN pg_class p ON p.oid=c.confrelid "
            "WHERE c.contype='f' AND t.relname=ANY(:owned) ORDER BY 1,2"
        ), {"owned": actual_tables}).mappings()]
        triggers = [dict(row) for row in connection.execute(text(
            "SELECT t.relname AS table_name,g.tgname AS trigger_name,g.tgenabled FROM pg_trigger g "
            "JOIN pg_class t ON t.oid=g.tgrelid WHERE NOT g.tgisinternal AND t.relname=ANY(:owned) ORDER BY 1,2"
        ), {"owned": actual_tables}).mappings()]
        body = connection.scalar(text("SELECT prosrc FROM pg_proc WHERE oid='public.o4b_record_guard()'::regprocedure"))
        counts = {table: connection.scalar(text(f'SELECT count(*) FROM "{table}"')) for table in actual_tables}
        connection.rollback()
    ddl_path = ROOT / "backend/alembic/versions/20261129_0084_maintenance_management.sql"
    frozen_body = ddl_path.read_text("utf-8").split("CREATE FUNCTION o4b_record_guard()", 1)[1].split("AS $$", 1)[1].split("$$;", 1)[0]
    assert body == frozen_body and len(triggers) == 12 and all(row["convalidated"] for row in foreign_keys)
    evidence = {"status": "PASS", "observed_at_utc": datetime.now(UTC).isoformat(), "database": "o4a@127.0.0.1:5571",
                "database_access": "READ ONLY", "effective_head": head, "tables": tables, "routes": routes,
                "collection_routes_are_templates": True, "owned_table_count": len(tables), "routed_template_count": len(routes),
                "actions": ["maintenance_management." + action for action in ACTIONS], "role_actions": ROLE_ACTIONS,
                "workflow_transitions": WORK_TRANSITIONS, "additional_transitions": {"cancel": ["DRAFT|APPROVED", "CANCELLED"],
                    "pm_approve": ["DRAFT", "APPROVED"], "generate_due_event": "APPROVED schedule; append a due fact, not a work order"},
                "statuses": {"requests": ["OPEN"], "work-orders": ["DRAFT", "APPROVED", "IN_PROGRESS", "COMPLETED", "RETURNED_TO_SERVICE", "CANCELLED"],
                             "schedules": ["DRAFT", "APPROVED"], "facts": "Append-only records without workflow status"},
                "validated_foreign_keys": foreign_keys, "installed_triggers": triggers, "observed_counts": counts,
                "source_sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in
                                  [*(ROOT / "backend/app/modules/maintenance_management").glob("*.py"), ddl_path, ddl_path.with_suffix(".py")]},
                "sql_guard_matches_frozen_ddl": True, "normal_database_used": False}
    with target.open("x", encoding="utf-8") as stream:
        json.dump(evidence, stream, indent=2)
    print(json.dumps({"path": str(target), "tables": len(tables), "routes": len(routes), "foreign_keys": len(foreign_keys),
                      "sql_guard_matches_frozen_ddl": True}), flush=True)


if __name__ == "__main__":
    main()

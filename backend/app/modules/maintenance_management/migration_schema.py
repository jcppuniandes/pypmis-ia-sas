"""O4B-owned persistence guards. Importing never provisions or mutates data."""

from sqlalchemy import event, select

from app.modules.asset_information.migration_schema import _scope_parents, materialize_record
from app.modules.maintenance_management.models import MODELS
from app.modules.maintenance_management.policy import next_work_status

MAINTENANCE_MIGRATION_TABLE_NAMES = {model.__tablename__ for model in MODELS}
MUTABLE = {"maintenance_work_orders", "maintenance_pm_schedules"}
AUDIT = {"version", "updated_by", "updated_at", "source_hash", "status"}
ACTION_FIELDS = {
    "APPROVED": {"approved_by", "approved_at"},
    "IN_PROGRESS": {"started_by", "started_at"},
    "COMPLETED": {"completed_by", "completed_at"},
    "RETURNED_TO_SERVICE": {"returned_by", "returned_at"},
    "CANCELLED": set(),
}


def validate_update(table, previous, current):
    if table not in MUTABLE:
        raise ValueError("MAINTENANCE_APPEND_ONLY_RECORD")
    old, new = previous["status"], current["status"]
    if table == "maintenance_pm_schedules":
        valid = (old, new) == ("DRAFT", "APPROVED")
    else:
        valid = any(
            next_work_status_safe(old, action) == new
            for action in ("approve", "start", "complete", "return-service", "cancel")
        )
    if not valid:
        raise ValueError("MAINTENANCE_STATE_TRANSITION_INVALID")
    changed = {key for key in previous.keys() | current.keys() if previous.get(key) != current.get(key)}
    if changed - AUDIT - ACTION_FIELDS[new]:
        raise ValueError("MAINTENANCE_FROZEN_WORK_INTENT")
    if current["version"] != previous["version"] + 1:
        raise ValueError("MAINTENANCE_CONSECUTIVE_VERSION_REQUIRED")


def next_work_status_safe(status, action):
    try:
        return next_work_status(status, action)
    except ValueError:
        return None


def _insert(mapper, connection, row):
    materialize_record(mapper, connection, row)
    if row.version != 1:
        raise ValueError("MAINTENANCE_INITIAL_VERSION_REQUIRED")
    if row.__tablename__ in MUTABLE and row.status != "DRAFT":
        raise ValueError("MAINTENANCE_DRAFT_CREATION_REQUIRED")
    _scope_parents(connection, row)


def _update(mapper, connection, row):
    table = row.__table__
    previous = dict(connection.execute(select(table).where(table.c.id == row.id)).mappings().one())
    current = {column.key: getattr(row, column.key) for column in table.columns}
    validate_update(table.name, previous, current)
    _scope_parents(connection, row)
    materialize_record(mapper, connection, row)


def _delete(*_):
    raise ValueError("MAINTENANCE_FACT_DELETE_FORBIDDEN")


for model in MODELS:
    # Deterministic constraint names permit an empty-only downgrade without CASCADE.
    for fk in model.__table__.foreign_key_constraints:
        if fk.name is None:
            fk.name = f"fk_mm_{model.__tablename__.removeprefix('maintenance_')}_{next(iter(fk.columns)).name}"
    event.listen(model, "before_insert", _insert)
    event.listen(model, "before_update", _update)
    event.listen(model, "before_delete", _delete)

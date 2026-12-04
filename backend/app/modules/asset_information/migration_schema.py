"""O4A migration ownership and ORM equivalents of the PostgreSQL fact guards.

Importing this module registers only O4A listeners. It never creates a schema,
opens a connection, migrates/backfills native facts or changes another module.
"""

from copy import deepcopy
from datetime import datetime
from hashlib import sha256

from sqlalchemy import event, select

from app.modules.asset_information.base_models import asset_hash
from app.modules.asset_information.foundation_models import MODELS as FOUNDATION_MODELS
from app.modules.asset_information.infrastructure_models import AssetHistory
from app.modules.asset_information.models import (
    AssetAttributeValue,
    AssetCandidate,
    AssetClass,
    AssetClassAttributeDefinition,
    AssetCriticalityAssessment,
    AssetDataConflict,
    AssetEquipment,
    AssetSourceMapping,
    AssetTechnicalData,
    AssetVersion,
    FunctionalLocation,
    FunctionalLocationVersion,
)
from app.modules.asset_information.operations_models import APPEND_ONLY_MODELS as OPERATIONS_APPEND_ONLY
from app.modules.asset_information.operations_models import MODELS as OPERATIONS_MODELS
from app.modules.systems_completion.migration_schema import MODELS as _NATIVE_COMPLETION_MODELS  # noqa: F401

CORE_MODELS = (
    FunctionalLocation,
    FunctionalLocationVersion,
    AssetClass,
    AssetClassAttributeDefinition,
    AssetCandidate,
    AssetEquipment,
    AssetVersion,
    AssetSourceMapping,
    AssetTechnicalData,
    AssetAttributeValue,
    AssetDataConflict,
    AssetCriticalityAssessment,
)
MODELS = (*CORE_MODELS, *FOUNDATION_MODELS, *OPERATIONS_MODELS, AssetHistory)
ASSET_MIGRATION_TABLE_NAMES = {model.__tablename__ for model in MODELS}
MODEL_BY_TABLE = {model.__tablename__: model for model in MODELS}
STABLE_IDENTITIES = {"asset_equipment", "asset_functional_locations"}
APPROVAL_FOUNDATION = {
    "asset_maintenance_strategies",
    "asset_maintenance_task_templates",
    "asset_maintenance_plan_templates",
}
FOUNDATION_TABLES = {model.__tablename__ for model in FOUNDATION_MODELS}
APPEND_ONLY = {
    "asset_versions",
    "asset_source_mappings",
    "asset_attribute_values",
    "asset_history",
    "cmms_field_mappings",
    *(model.__tablename__ for model in OPERATIONS_APPEND_ONLY),
    *(FOUNDATION_TABLES - APPROVAL_FOUNDATION),
}
TERMINAL = {
    "asset_functional_location_versions": {"APPROVED"},
    "asset_classes": {"PUBLISHED"},
    "asset_candidates": {"ACTIVATED"},
    "asset_technical_data": {"ADOPTED", "REJECTED"},
    "asset_data_conflicts": {"RESOLVED"},
    "asset_criticality_assessments": {"APPROVED"},
    "cmms_integration_profiles": {"PUBLISHED"},
    **{name: {"APPROVED", "READY_FOR_CMMS"} for name in APPROVAL_FOUNDATION},
}
AUDIT_CHANGES = {"version", "updated_by", "updated_at", "source_hash"}
IDENTITY_FIELDS = {
    "id",
    "tenant_id",
    "project_workspace_id",
    "created_by",
    "created_at",
    "configuration_id",
    "configuration_hash",
}
TRANSITIONS = {
    "asset_functional_locations": {("DRAFT", "APPROVED")},
    "asset_functional_location_versions": {("DRAFT", "APPROVED")},
    "asset_classes": {("DRAFT", "PUBLISHED")},
    "asset_candidates": {("DRAFT", "SUBMITTED"), ("SUBMITTED", "VALIDATED"), ("VALIDATED", "ACTIVATED")},
    "asset_technical_data": {("PROPOSED", "ADOPTED"), ("PROPOSED", "REJECTED")},
    "asset_data_conflicts": {("OPEN", "RESOLVED")},
    "asset_criticality_assessments": {("DRAFT", "APPROVED")},
    "cmms_integration_profiles": {("DRAFT", "PUBLISHED")},
    "cmms_handover_packages": {
        ("DRAFT", "VALIDATING"),
        ("VALIDATING", "READY"),
        ("READY", "APPROVED"),
        ("APPROVED", "EXPORTED"),
        ("APPROVED", "ADOPTED"),
        ("APPROVED", "REJECTED"),
        ("EXPORTED", "ADOPTED"),
        ("EXPORTED", "REJECTED"),
        *((state, "SUPERSEDED") for state in ("APPROVED", "EXPORTED", "ADOPTED", "REJECTED")),
    },
    **{name: {("DRAFT", "APPROVED")} for name in APPROVAL_FOUNDATION},
}
TRANSITIONS["asset_maintenance_plan_templates"].add(("APPROVED", "READY_FOR_CMMS"))
STABLE_SNAPSHOT_FIELDS = {
    "asset_equipment": (
        "asset_code",
        "code_key",
        "title",
        "asset_type",
        "asset_class_id",
        "functional_location_id",
        "parent_asset_id",
        "manufacturer",
        "model",
        "serial_number",
        "serial_key",
        "activated_candidate_id",
        "activated_by",
        "activated_at",
    ),
    "asset_functional_locations": (
        "title",
        "location_type",
        "discipline",
        "area",
        "parent_location_id",
        "facility_workspace_id",
        "geographic_workspace_id",
        "system_id",
        "subsystem_id",
        "scope_id",
    ),
}


def changed_fields(previous, current):
    return {key for key in previous.keys() | current.keys() if previous.get(key) != current.get(key)}


def validate_update(table, previous, current):
    """Pure update policy; versioned stable pointers are not append-only rows."""
    changed = changed_fields(previous, current)
    if changed & IDENTITY_FIELDS:
        raise ValueError("ASSET_CANONICAL_IDENTITY_IMMUTABLE")
    if table in APPEND_ONLY:
        raise ValueError("ASSET_APPEND_ONLY_RECORD")
    old, new = previous.get("status"), current.get("status")
    plan_ready = table == "asset_maintenance_plan_templates" and (old, new) == ("APPROVED", "READY_FOR_CMMS")
    if old in TERMINAL.get(table, set()) and not plan_ready:
        raise ValueError("ASSET_TERMINAL_RECORD_IMMUTABLE")
    if old != new and table in TRANSITIONS and (old, new) not in TRANSITIONS[table]:
        raise ValueError("ASSET_STATE_TRANSITION_INVALID")
    if table in STABLE_IDENTITIES:
        code = "asset_code" if table == "asset_equipment" else "location_code"
        if changed & {code, "code_key"}:
            raise ValueError("ASSET_STABLE_IDENTITY_IMMUTABLE")
        initialization = previous.get("current_version_id") is None and current.get("current_version_id") is not None
        if initialization and previous["version"] == current["version"]:
            if changed - {"current_version_id", "source_hash"}:
                raise ValueError("ASSET_INITIAL_POINTER_ONLY")
            return
        if previous.get("current_version_id") == current.get("current_version_id"):
            raise ValueError("ASSET_SUCCESSOR_VERSION_POINTER_REQUIRED")
    if current["version"] != previous["version"] + 1:
        raise ValueError("ASSET_CONSECUTIVE_VERSION_REQUIRED")
    if table == "asset_candidates" and old == "VALIDATED":
        if changed - (AUDIT_CHANGES | {"status", "activated_asset_id"}):
            raise ValueError("ASSET_VALIDATED_CANDIDATE_FROZEN")
    if plan_ready and changed - (AUDIT_CHANGES | {"status"}):
        raise ValueError("ASSET_MAINTENANCE_READY_STATUS_ONLY")
    if table == "cmms_handover_packages" and old not in {"DRAFT", "VALIDATING"}:
        allowed = AUDIT_CHANGES | {"status"}
        if old == "READY" and new == "APPROVED":
            allowed |= {"approved_by", "approved_at", "readiness_assessment_id"}
        if changed - allowed:
            raise ValueError("CMMS_FROZEN_PACKAGE_SNAPSHOT_IMMUTABLE")
        if old == new:
            raise ValueError("CMMS_FROZEN_PACKAGE_WORKFLOW_ONLY")


def materialize_record(_mapper, _connection, row):
    for column in row.__table__.columns:
        if getattr(row, column.key, None) is None and column.default is not None:
            if column.default.is_scalar:
                setattr(row, column.key, deepcopy(column.default.arg))
            elif column.default.is_callable:
                setattr(row, column.key, column.default.arg(None))
    row.source_hash = asset_hash(row)


def configuration_pin_valid(row, parent):
    """Draft profiles authorize only their own explicit administrative audit.

    Operational facts must continue to pin an exact published O4A profile.
    A profile's creation/edit/successor history is not operational adoption.
    """
    if (
        parent["id"] != row.configuration_id
        or parent["tenant_id"] != row.tenant_id
        or parent["kind"] != "asset_information_profile"
        or parent["content_hash"] != row.configuration_hash
    ):
        return False
    if parent["status"] == "published":
        return True
    return (
        isinstance(row, AssetHistory)
        and parent["status"] == "draft"
        and row.entity_type == "AdminConfiguration"
        and row.entity_id == row.configuration_id
        and row.project_workspace_id is None
        and row.entity_version == parent["version"]
        and row.new_state == "draft"
        and row.event_type in {"PROFILE_CREATED", "PROFILE_UPDATED", "PROFILE_SUCCESSOR_CREATED"}
    )


def _scope_parents(connection, row):
    for constraint in row.__table__.foreign_key_constraints:
        for foreign in constraint.elements:
            value = getattr(row, foreign.parent.name)
            if value is None:
                continue
            parent = connection.execute(select(foreign.column.table).where(foreign.column == value)).mappings().first()
            if parent is None:
                raise ValueError("ASSET_CANONICAL_PARENT_MISSING")
            if "tenant_id" in parent and parent["tenant_id"] != row.tenant_id:
                raise ValueError("ASSET_PARENT_TENANT_MISMATCH")
            workspace = getattr(row, "project_workspace_id", None)
            if (
                "project_workspace_id" in parent
                and parent["project_workspace_id"] is not None
                and parent["project_workspace_id"] != workspace
            ):
                raise ValueError("ASSET_PARENT_WORKSPACE_MISMATCH")
            if foreign.parent.name == "configuration_id" and not configuration_pin_valid(row, parent):
                raise ValueError("ASSET_PUBLISHED_PROFILE_PIN_INVALID")
            if foreign.parent.name == "project_workspace_id" and parent.get("workspace_type_code") != "project":
                raise ValueError("ASSET_CANONICAL_PROJECT_REQUIRED")


def _hierarchy(connection, row):
    table = row.__table__
    field = "parent_asset_id" if table.name == "asset_equipment" else "parent_location_id"
    parent, seen = getattr(row, field), {row.id} if row.id is not None else set()
    while parent is not None:
        if parent in seen:
            raise ValueError("ASSET_HIERARCHY_CYCLE")
        seen.add(parent)
        existing = (
            connection.execute(
                select(table).where(
                    table.c.id == parent,
                    table.c.tenant_id == row.tenant_id,
                    table.c.project_workspace_id == row.project_workspace_id,
                )
            )
            .mappings()
            .first()
        )
        if existing is None:
            raise ValueError("ASSET_HIERARCHY_PARENT_NOT_FOUND")
        parent = existing[field]


def _stable_pointer(connection, row, previous):
    if row.current_version_id is None:
        if previous is not None and previous.get("current_version_id") is not None:
            raise ValueError("ASSET_VERSION_POINTER_CANNOT_BE_CLEARED")
        if isinstance(row, FunctionalLocation) and row.status == "APPROVED":
            raise ValueError("ASSET_APPROVED_LOCATION_VERSION_REQUIRED")
        return
    equipment = isinstance(row, AssetEquipment)
    model = AssetVersion if equipment else FunctionalLocationVersion
    version = connection.execute(select(model.__table__).where(model.id == row.current_version_id)).mappings().first()
    field = "asset_id" if equipment else "functional_location_id"
    if (
        version is None
        or version[field] != row.id
        or version["tenant_id"] != row.tenant_id
        or version["project_workspace_id"] != row.project_workspace_id
    ):
        raise ValueError("ASSET_VERSION_POINTER_SUBJECT_MISMATCH")
    if equipment and version["candidate_id"] != row.activated_candidate_id:
        raise ValueError("ASSET_CURRENT_CANDIDATE_MISMATCH")
    if not equipment and version["status"] != "APPROVED":
        raise ValueError("ASSET_APPROVED_LOCATION_VERSION_REQUIRED")
    if previous is not None and previous.get("current_version_id") is not None:
        if version["supersedes_id"] != previous["current_version_id"]:
            raise ValueError("ASSET_EXACT_SUCCESSOR_POINTER_REQUIRED")
    elif version["revision"] != 1:
        raise ValueError("ASSET_INITIAL_VERSION_REQUIRED")
    snapshot = dict(version["identity_snapshot"]) if equipment else version
    if equipment and isinstance(snapshot.get("activated_at"), str):
        snapshot["activated_at"] = datetime.fromisoformat(snapshot["activated_at"])
    if any(getattr(row, field) != snapshot.get(field) for field in STABLE_SNAPSHOT_FIELDS[row.__tablename__]):
        raise ValueError("ASSET_STABLE_METADATA_SNAPSHOT_MISMATCH")


def _orm_insert(_mapper, connection, row):
    materialize_record(_mapper, connection, row)
    if row.version < 1:
        raise ValueError("ASSET_POSITIVE_VERSION_REQUIRED")
    _scope_parents(connection, row)
    if row.__tablename__ in STABLE_IDENTITIES:
        _hierarchy(connection, row)
        _stable_pointer(connection, row, None)


def _orm_update(_mapper, connection, row):
    table = row.__table__
    previous = connection.execute(select(table).where(table.c.id == row.id)).mappings().one()
    current = {column.key: getattr(row, column.key) for column in table.columns}
    validate_update(table.name, dict(previous), current)
    if row.source_hash != asset_hash(row):
        raise ValueError("ASSET_SOURCE_HASH_MISMATCH")
    _scope_parents(connection, row)
    if table.name in STABLE_IDENTITIES:
        _hierarchy(connection, row)
        _stable_pointer(connection, row, previous)


def _orm_delete(_mapper, _connection, _row):
    raise ValueError("ASSET_HISTORY_CANNOT_BE_DELETED")


# Named owned foreign keys permit both ALTER creation and safe, non-CASCADE removal.
for _model in MODELS:
    for _constraint in _model.__table__.foreign_key_constraints:
        if _constraint.name is None:
            _columns = "_".join(element.parent.name for element in _constraint.elements)
            _name = f"fk_o4a_{_model.__tablename__}_{_columns}"
            _constraint.name = _name if len(_name) <= 63 else _name[:50] + "_" + sha256(_name.encode()).hexdigest()[:12]
    event.listen(_model, "before_insert", _orm_insert)
    event.listen(_model, "before_update", _orm_update)
    event.listen(_model, "before_delete", _orm_delete)

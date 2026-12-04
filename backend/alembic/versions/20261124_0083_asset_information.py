"""Add the governed O4A layer after O3C; PostgreSQL-only, additive, no backfill."""

from hashlib import sha256
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "20261124_0083"
down_revision = "20261122_0082"
branch_labels = None
depends_on = None

DDL_SHA256 = "251ca57d0172f724fccaf27428f5ea56ba6b8f977e583467678baba6317fd443"
STATEMENT_SEPARATOR = "\n-- O4A STATEMENT --\n"
TABLES = [
    "asset_classes",
    "asset_functional_locations",
    "asset_history",
    "cmms_integration_profiles",
    "asset_candidates",
    "asset_class_attribute_definitions",
    "asset_functional_location_versions",
    "cmms_field_mappings",
    "cmms_handover_packages",
    "asset_criticality_assessments",
    "asset_equipment",
    "asset_readiness_assessments",
    "asset_technical_data",
    "cmms_activation_decisions",
    "cmms_export_artifacts",
    "cmms_handover_readiness_assessments",
    "cmms_handover_validations",
    "asset_attribute_values",
    "asset_boms",
    "asset_data_conflicts",
    "asset_document_requirements",
    "asset_maintenance_plan_templates",
    "asset_maintenance_strategies",
    "asset_meter_definitions",
    "asset_operating_procedure_requirements",
    "asset_source_mappings",
    "asset_spare_part_requirements",
    "asset_staffing_gaps",
    "asset_training_requirements",
    "asset_versions",
    "asset_warranties",
    "operations_readiness_assessments",
    "asset_document_mappings",
    "asset_maintenance_task_templates",
    "asset_spare_mappings",
    "asset_training_evidence",
    "operations_acceptance_preparations",
    "operations_acceptances",
]
FUNCTIONS = [
    "o4a_record_guard",
    "o4a_parent_draft_guard",
    "o4a_hierarchy_guard",
    "o4a_stable_pointer_guard",
    "o4a_foundation_stream_guard",
    "o4a_version_stream_guard",
    "o4a_source_mapping_guard",
    "o4a_activation_version_guard",
    "o4a_asset_activation_complete",
    "o4a_child_candidate_guard",
    "o4a_location_reference_guard",
]


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        raise RuntimeError("Governed O4A facts require PostgreSQL")
    ddl = Path(__file__).with_suffix(".sql").read_bytes().replace(b"\r\n", b"\n")
    if sha256(ddl).hexdigest() != DDL_SHA256:
        raise RuntimeError("Frozen O4A migration DDL changed")
    for statement in ddl.decode("utf-8").strip().split(STATEMENT_SEPARATOR):
        if statement.strip():
            op.execute(sa.text(statement.rstrip(";")))


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("Governed O4A facts require PostgreSQL")
    schema = bind.scalar(sa.text("SELECT current_schema()"))
    quote = bind.dialect.identifier_preparer.quote
    qualified = {table: f"{quote(schema)}.{quote(table)}" for table in TABLES}
    # Serialize against concurrent writers before checking whether facts exist.
    # LOCK is transactional and performs no schema or data mutation.
    bind.execute(sa.text("LOCK TABLE " + ", ".join(qualified.values()) + " IN ACCESS EXCLUSIVE MODE"))
    # Complete the read-only preflight over EVERY owned table before ANY DDL.
    populated = [table for table in TABLES if bind.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {qualified[table]})"))]
    if populated:
        raise RuntimeError("Refusing to discard governed O4A facts from " + ", ".join(populated))
    triggers = bind.execute(
        sa.text(
            "SELECT t.relname, g.tgname FROM pg_trigger g JOIN pg_class t ON t.oid=g.tgrelid "
            "JOIN pg_namespace n ON n.oid=t.relnamespace WHERE NOT g.tgisinternal "
            "AND n.nspname=:schema AND t.relname=ANY(:tables)"
        ),
        {"schema": schema, "tables": TABLES},
    ).all()
    for table, trigger in triggers:
        op.execute(sa.text(f"DROP TRIGGER {quote(trigger)} ON {quote(schema)}.{quote(table)}"))
    constraints = bind.execute(
        sa.text(
            "SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid "
            "JOIN pg_namespace n ON n.oid=t.relnamespace WHERE c.contype='f' "
            "AND n.nspname=:schema AND t.relname=ANY(:tables)"
        ),
        {"schema": schema, "tables": TABLES},
    ).all()
    for table, constraint in constraints:
        op.drop_constraint(constraint, table, schema=schema, type_="foreignkey")
    for function in reversed(FUNCTIONS):
        op.execute(sa.text(f"DROP FUNCTION {quote(schema)}.{quote(function)}()"))
    for table in reversed(TABLES):
        op.drop_table(table, schema=schema)

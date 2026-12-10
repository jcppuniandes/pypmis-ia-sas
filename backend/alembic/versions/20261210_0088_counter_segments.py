"""Counter revisions, observation provenance and immutable continuity events."""
import sqlalchemy as sa
from alembic import op

revision = "20261210_0088"
down_revision = "20261210_0087"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""ALTER TABLE maintenance_recurrence_rules ALTER COLUMN months DROP NOT NULL,
        ADD COLUMN meter_id integer REFERENCES asset_meter_definitions(id),
        ADD COLUMN meter_hash text, ADD COLUMN uom text, ADD COLUMN step numeric(24,8), ADD COLUMN anchor numeric(24,8),
        ADD CHECK ((months IS NOT NULL AND meter_id IS NULL AND step IS NULL AND anchor IS NULL AND uom IS NULL)
           OR (months IS NULL AND meter_id IS NOT NULL AND meter_hash IS NOT NULL AND uom IS NOT NULL AND
               step IS NOT NULL AND step>0 AND anchor IS NOT NULL AND anchor>=0))""")
    op.execute("""ALTER TABLE maintenance_recurrence_occurrences ADD COLUMN threshold numeric(24,8),
               ADD COLUMN reading_reference text""")
    # PostgreSQL generated the original UNIQUE name; resolve it by its columns, not a truncated identifier.
    op.execute("""DO $$ DECLARE n text; BEGIN SELECT conname INTO STRICT n FROM pg_constraint
        WHERE conrelid='maintenance_recurrence_occurrences'::regclass AND contype='u'
        AND pg_get_constraintdef(oid)='UNIQUE (tenant_id, workspace_id, series, due_at)';
        EXECUTE format('ALTER TABLE maintenance_recurrence_occurrences DROP CONSTRAINT %I',n); END $$""")
    op.execute("""CREATE UNIQUE INDEX o4b1_calendar_key ON maintenance_recurrence_occurrences
        (tenant_id,workspace_id,series,due_at) WHERE threshold IS NULL""")
    op.execute("""CREATE UNIQUE INDEX o4b1_counter_key ON maintenance_recurrence_occurrences
        (tenant_id,workspace_id,series,threshold) WHERE threshold IS NOT NULL""")
    op.execute("""CREATE TABLE maintenance_counter_segments (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, tenant_id integer NOT NULL REFERENCES tenants(id),
        workspace_id integer NOT NULL REFERENCES enterprise_workspaces(id), asset_id integer NOT NULL REFERENCES asset_equipment(id),
        original_meter integer NOT NULL REFERENCES asset_meter_definitions(id), old_meter integer NOT NULL REFERENCES asset_meter_definitions(id),
        new_meter integer NOT NULL REFERENCES asset_meter_definitions(id), final_value numeric(24,8) NOT NULL CHECK(final_value>=0),
        initial_value numeric(24,8) NOT NULL CHECK(initial_value>=0), balance numeric(24,8) NOT NULL CHECK(balance>=0),
        prior_segment bigint UNIQUE REFERENCES maintenance_counter_segments(id), uom text NOT NULL,
        effective_at timestamptz NOT NULL, recorded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
        author integer NOT NULL REFERENCES user_accounts(id), reason text NOT NULL, evidence jsonb NOT NULL,
        CHECK(effective_at<=recorded_at AND jsonb_array_length(evidence)>0),
        UNIQUE(tenant_id,workspace_id,asset_id,original_meter,effective_at))""")
    op.execute("""CREATE UNIQUE INDEX o4b1_segment_start ON maintenance_counter_segments
        (tenant_id,workspace_id,asset_id,original_meter) WHERE prior_segment IS NULL""")
    op.execute("""CREATE TABLE maintenance_segment_readings (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, segment_id bigint NOT NULL REFERENCES maintenance_counter_segments(id),
        observed_at timestamptz NOT NULL, recorded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
        value numeric(24,8) NOT NULL CHECK(value>=0), author integer NOT NULL REFERENCES user_accounts(id),
        reason text NOT NULL,evidence jsonb NOT NULL, CHECK(observed_at<=recorded_at AND jsonb_array_length(evidence)>0),
        UNIQUE(segment_id,observed_at))""")
    op.execute("""CREATE FUNCTION o4b1_no_rewrite() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'O4B.1 append-only history'; END $$""")
    for table in ("maintenance_counter_segments","maintenance_segment_readings"):
        op.execute(f"CREATE TRIGGER o4b1_no_rewrite BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION o4b1_no_rewrite()")


def downgrade():
    bind=op.get_bind()
    bind.execute(sa.text("LOCK TABLE maintenance_recurrence_rules,maintenance_recurrence_occurrences,"
                         "maintenance_counter_segments,maintenance_segment_readings IN ACCESS EXCLUSIVE MODE"))
    if bind.scalar(sa.text("SELECT EXISTS(SELECT 1 FROM maintenance_counter_segments) OR "
                           "EXISTS(SELECT 1 FROM maintenance_recurrence_rules WHERE meter_id IS NOT NULL) OR "
                           "EXISTS(SELECT 1 FROM maintenance_recurrence_occurrences WHERE threshold IS NOT NULL)")):
        raise RuntimeError("Refusing to discard counter history")
    op.drop_table("maintenance_segment_readings")
    op.drop_table("maintenance_counter_segments")
    op.execute("DROP FUNCTION o4b1_no_rewrite()")
    op.execute("DROP INDEX o4b1_calendar_key")
    op.execute("DROP INDEX o4b1_counter_key")
    op.execute("ALTER TABLE maintenance_recurrence_occurrences DROP COLUMN threshold,DROP COLUMN reading_reference,"
               "ADD UNIQUE(tenant_id,workspace_id,series,due_at)")
    op.execute("ALTER TABLE maintenance_recurrence_rules DROP COLUMN meter_id,DROP COLUMN meter_hash,DROP COLUMN uom,"
               "DROP COLUMN step,DROP COLUMN anchor,ALTER COLUMN months SET NOT NULL")

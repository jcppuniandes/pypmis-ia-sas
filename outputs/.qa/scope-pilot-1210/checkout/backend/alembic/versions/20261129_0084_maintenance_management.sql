CREATE TABLE maintenance_condition_readings (
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	condition_code VARCHAR(120) NOT NULL, 
	severity VARCHAR(16) NOT NULL, 
	observation TEXT NOT NULL, 
	measured_value NUMERIC(24, 8), 
	uom VARCHAR(40), 
	evidence_documents JSON NOT NULL, 
	asset_id INTEGER, 
	functional_location_id INTEGER, 
	subject_snapshot JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_mm_condition_subject CHECK (asset_id IS NOT NULL OR functional_location_id IS NOT NULL), 
	CONSTRAINT ck_mm_condition_version CHECK (version>0), 
	CONSTRAINT ck_mm_condition_severity CHECK (severity IN ('NORMAL','WARNING','CRITICAL')), 
	CONSTRAINT ck_mm_condition_unit CHECK ((measured_value IS NULL)=(uom IS NULL)), 
	CONSTRAINT fk_mm_condition_readings_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_condition_readings_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_mm_condition_readings_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_condition_readings_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_condition_readings_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_condition_readings_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_condition_readings_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_condition_readings_asset_id ON maintenance_condition_readings (asset_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_condition_readings_functional_location_id ON maintenance_condition_readings (functional_location_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_condition_readings_project_workspace_id ON maintenance_condition_readings (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_condition_readings_tenant_id ON maintenance_condition_readings (tenant_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_failure_events (
	code VARCHAR(120) NOT NULL, 
	occurred_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	symptom TEXT NOT NULL, 
	failure_mode VARCHAR(160) NOT NULL, 
	effect TEXT NOT NULL, 
	evidence_documents JSON NOT NULL, 
	asset_id INTEGER, 
	functional_location_id INTEGER, 
	subject_snapshot JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_mm_failure_subject CHECK (asset_id IS NOT NULL OR functional_location_id IS NOT NULL), 
	CONSTRAINT ck_mm_failure_version CHECK (version>0), 
	CONSTRAINT uq_mm_failure_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT fk_mm_failure_events_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_failure_events_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_mm_failure_events_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_failure_events_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_failure_events_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_failure_events_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_failure_events_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_failure_events_asset_id ON maintenance_failure_events (asset_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_failure_events_functional_location_id ON maintenance_failure_events (functional_location_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_failure_events_project_workspace_id ON maintenance_failure_events (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_failure_events_tenant_id ON maintenance_failure_events (tenant_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_requests (
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	priority VARCHAR(16) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	asset_id INTEGER, 
	functional_location_id INTEGER, 
	subject_snapshot JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_mm_request_subject CHECK (asset_id IS NOT NULL OR functional_location_id IS NOT NULL), 
	CONSTRAINT ck_mm_request_version CHECK (version>0), 
	CONSTRAINT uq_mm_request_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_mm_request_status CHECK (status='OPEN'), 
	CONSTRAINT ck_mm_request_priority CHECK (priority IN ('LOW','NORMAL','HIGH','CRITICAL')), 
	CONSTRAINT fk_mm_requests_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_requests_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_mm_requests_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_requests_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_requests_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_requests_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_requests_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_requests_asset_id ON maintenance_requests (asset_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_requests_functional_location_id ON maintenance_requests (functional_location_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_requests_project_workspace_id ON maintenance_requests (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_requests_tenant_id ON maintenance_requests (tenant_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_meter_readings (
	meter_definition_id INTEGER NOT NULL, 
	definition_snapshot JSON NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	reading_value NUMERIC(24, 8) NOT NULL, 
	uom VARCHAR(40) NOT NULL, 
	evidence_documents JSON NOT NULL, 
	asset_id INTEGER, 
	functional_location_id INTEGER, 
	subject_snapshot JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_mm_meter_subject CHECK (asset_id IS NOT NULL OR functional_location_id IS NOT NULL), 
	CONSTRAINT ck_mm_meter_version CHECK (version>0), 
	CONSTRAINT uq_mm_meter_observed UNIQUE (tenant_id, asset_id, meter_definition_id, observed_at), 
	CONSTRAINT ck_mm_meter_value CHECK (reading_value>=0 AND asset_id IS NOT NULL), 
	CONSTRAINT fk_mm_meter_readings_meter_definition_id FOREIGN KEY(meter_definition_id) REFERENCES asset_meter_definitions (id), 
	CONSTRAINT fk_mm_meter_readings_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_meter_readings_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_mm_meter_readings_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_meter_readings_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_meter_readings_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_meter_readings_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_meter_readings_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_meter_readings_asset_id ON maintenance_meter_readings (asset_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_meter_readings_functional_location_id ON maintenance_meter_readings (functional_location_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_meter_readings_project_workspace_id ON maintenance_meter_readings (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_meter_readings_tenant_id ON maintenance_meter_readings (tenant_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_pm_schedules (
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	template_id INTEGER NOT NULL, 
	template_snapshot JSON NOT NULL, 
	due_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	asset_id INTEGER, 
	functional_location_id INTEGER, 
	subject_snapshot JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_mm_schedule_subject CHECK (asset_id IS NOT NULL OR functional_location_id IS NOT NULL), 
	CONSTRAINT ck_mm_schedule_version CHECK (version>0), 
	CONSTRAINT uq_mm_pm_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_mm_pm_status CHECK (status IN ('DRAFT','APPROVED')), 
	CONSTRAINT ck_mm_pm_approval CHECK (status='DRAFT' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)), 
	CONSTRAINT fk_mm_pm_schedules_template_id FOREIGN KEY(template_id) REFERENCES asset_maintenance_plan_templates (id), 
	CONSTRAINT fk_mm_pm_schedules_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_pm_schedules_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_pm_schedules_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_mm_pm_schedules_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_pm_schedules_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_pm_schedules_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_pm_schedules_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_pm_schedules_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_pm_schedules_asset_id ON maintenance_pm_schedules (asset_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_pm_schedules_functional_location_id ON maintenance_pm_schedules (functional_location_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_pm_schedules_project_workspace_id ON maintenance_pm_schedules (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_pm_schedules_tenant_id ON maintenance_pm_schedules (tenant_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_pm_due_events (
	schedule_id INTEGER NOT NULL, 
	schedule_reference JSON NOT NULL, 
	due_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	asset_id INTEGER, 
	functional_location_id INTEGER, 
	subject_snapshot JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_mm_due_subject CHECK (asset_id IS NOT NULL OR functional_location_id IS NOT NULL), 
	CONSTRAINT ck_mm_due_version CHECK (version>0), 
	CONSTRAINT uq_mm_pm_due UNIQUE (tenant_id, schedule_id, due_at), 
	CONSTRAINT fk_mm_pm_due_events_schedule_id FOREIGN KEY(schedule_id) REFERENCES maintenance_pm_schedules (id), 
	CONSTRAINT fk_mm_pm_due_events_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_pm_due_events_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_mm_pm_due_events_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_pm_due_events_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_pm_due_events_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_pm_due_events_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_pm_due_events_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_pm_due_events_asset_id ON maintenance_pm_due_events (asset_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_pm_due_events_functional_location_id ON maintenance_pm_due_events (functional_location_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_pm_due_events_project_workspace_id ON maintenance_pm_due_events (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_pm_due_events_tenant_id ON maintenance_pm_due_events (tenant_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_work_orders (
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	priority VARCHAR(16) NOT NULL, 
	request_id INTEGER, 
	due_event_id INTEGER, 
	failure_event_id INTEGER, 
	origin_snapshot JSON NOT NULL, 
	responsible_user_id INTEGER NOT NULL, 
	planned_start TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	planned_finish TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	started_by INTEGER, 
	started_at TIMESTAMP WITHOUT TIME ZONE, 
	completed_by INTEGER, 
	completed_at TIMESTAMP WITHOUT TIME ZONE, 
	returned_by INTEGER, 
	returned_at TIMESTAMP WITHOUT TIME ZONE, 
	asset_id INTEGER, 
	functional_location_id INTEGER, 
	subject_snapshot JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_mm_wo_subject CHECK (asset_id IS NOT NULL OR functional_location_id IS NOT NULL), 
	CONSTRAINT ck_mm_wo_version CHECK (version>0), 
	CONSTRAINT uq_mm_work_order_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_mm_work_priority CHECK (priority IN ('LOW','NORMAL','HIGH','CRITICAL')), 
	CONSTRAINT ck_mm_work_dates CHECK (planned_finish>planned_start), 
	CONSTRAINT ck_mm_work_state CHECK (status IN ('DRAFT','APPROVED','IN_PROGRESS','COMPLETED','RETURNED_TO_SERVICE','CANCELLED')), 
	CONSTRAINT ck_mm_work_approval CHECK (status IN ('DRAFT','CANCELLED') OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)), 
	CONSTRAINT ck_mm_work_start CHECK (status NOT IN ('IN_PROGRESS','COMPLETED','RETURNED_TO_SERVICE') OR (started_by IS NOT NULL AND started_at IS NOT NULL AND started_at>=approved_at)), 
	CONSTRAINT ck_mm_work_completion CHECK (status NOT IN ('COMPLETED','RETURNED_TO_SERVICE') OR (completed_by IS NOT NULL AND completed_at IS NOT NULL AND completed_at>=started_at)), 
	CONSTRAINT ck_mm_work_return CHECK (status<>'RETURNED_TO_SERVICE' OR (returned_by IS NOT NULL AND returned_at IS NOT NULL AND returned_at>=completed_at AND returned_by<>completed_by AND returned_by<>started_by)), 
	CONSTRAINT fk_mm_work_orders_request_id FOREIGN KEY(request_id) REFERENCES maintenance_requests (id), 
	UNIQUE (due_event_id), 
	CONSTRAINT fk_mm_work_orders_due_event_id FOREIGN KEY(due_event_id) REFERENCES maintenance_pm_due_events (id), 
	CONSTRAINT fk_mm_work_orders_failure_event_id FOREIGN KEY(failure_event_id) REFERENCES maintenance_failure_events (id), 
	CONSTRAINT fk_mm_work_orders_responsible_user_id FOREIGN KEY(responsible_user_id) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_orders_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_orders_started_by FOREIGN KEY(started_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_orders_completed_by FOREIGN KEY(completed_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_orders_returned_by FOREIGN KEY(returned_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_orders_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_work_orders_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_mm_work_orders_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_work_orders_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_work_orders_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_orders_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_orders_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_work_orders_asset_id ON maintenance_work_orders (asset_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_work_orders_functional_location_id ON maintenance_work_orders (functional_location_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_work_orders_project_workspace_id ON maintenance_work_orders (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_work_orders_tenant_id ON maintenance_work_orders (tenant_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_history (
	asset_id INTEGER, 
	functional_location_id INTEGER, 
	work_order_id INTEGER, 
	entity_type VARCHAR(80) NOT NULL, 
	entity_id INTEGER NOT NULL, 
	entity_version INTEGER NOT NULL, 
	event_type VARCHAR(80) NOT NULL, 
	reason TEXT NOT NULL, 
	snapshot_json JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT fk_mm_history_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_history_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_mm_history_work_order_id FOREIGN KEY(work_order_id) REFERENCES maintenance_work_orders (id), 
	CONSTRAINT fk_mm_history_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_history_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_history_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_history_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_history_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_history_asset_id ON maintenance_history (asset_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_history_functional_location_id ON maintenance_history (functional_location_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_history_project_workspace_id ON maintenance_history (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_history_tenant_id ON maintenance_history (tenant_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_history_work_order_id ON maintenance_history (work_order_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_resource_usages (
	usage_kind VARCHAR(16) NOT NULL, 
	quantity NUMERIC(24, 8) NOT NULL, 
	uom VARCHAR(40) NOT NULL, 
	resource_user_id INTEGER, 
	equipment_asset_id INTEGER, 
	material_item_id INTEGER, 
	resource_snapshot JSON NOT NULL, 
	work_order_id INTEGER NOT NULL, 
	work_order_reference JSON NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	evidence_documents JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_mm_usage_quantity CHECK (quantity>0), 
	CONSTRAINT ck_mm_usage_typed_resource CHECK ((usage_kind='LABOR' AND resource_user_id IS NOT NULL AND equipment_asset_id IS NULL AND material_item_id IS NULL) OR (usage_kind='EQUIPMENT' AND resource_user_id IS NULL AND equipment_asset_id IS NOT NULL AND material_item_id IS NULL) OR (usage_kind='MATERIAL' AND resource_user_id IS NULL AND equipment_asset_id IS NULL AND material_item_id IS NOT NULL)), 
	CONSTRAINT fk_mm_resource_usages_resource_user_id FOREIGN KEY(resource_user_id) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_resource_usages_equipment_asset_id FOREIGN KEY(equipment_asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_mm_resource_usages_material_item_id FOREIGN KEY(material_item_id) REFERENCES procurement_material_items (id), 
	CONSTRAINT fk_mm_resource_usages_work_order_id FOREIGN KEY(work_order_id) REFERENCES maintenance_work_orders (id), 
	CONSTRAINT fk_mm_resource_usages_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_resource_usages_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_resource_usages_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_resource_usages_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_resource_usages_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_resource_usages_project_workspace_id ON maintenance_resource_usages (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_resource_usages_tenant_id ON maintenance_resource_usages (tenant_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_resource_usages_work_order_id ON maintenance_resource_usages (work_order_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_task_executions (
	task_code VARCHAR(120) NOT NULL, 
	sequence INTEGER NOT NULL, 
	result VARCHAR(24) NOT NULL, 
	observation TEXT NOT NULL, 
	work_order_id INTEGER NOT NULL, 
	work_order_reference JSON NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	evidence_documents JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_mm_task_execution UNIQUE (tenant_id, work_order_id, task_code), 
	CONSTRAINT uq_mm_task_sequence UNIQUE (tenant_id, work_order_id, sequence), 
	CONSTRAINT ck_mm_task_result CHECK (sequence>0 AND result IN ('PASS','FAIL','NOT_APPLICABLE')), 
	CONSTRAINT fk_mm_task_executions_work_order_id FOREIGN KEY(work_order_id) REFERENCES maintenance_work_orders (id), 
	CONSTRAINT fk_mm_task_executions_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_task_executions_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_task_executions_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_task_executions_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_task_executions_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_task_executions_project_workspace_id ON maintenance_task_executions (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_task_executions_tenant_id ON maintenance_task_executions (tenant_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_task_executions_work_order_id ON maintenance_task_executions (work_order_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_work_completions (
	completion_summary TEXT NOT NULL, 
	execution_snapshot JSON NOT NULL, 
	work_order_id INTEGER NOT NULL, 
	work_order_reference JSON NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	evidence_documents JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_mm_work_completion UNIQUE (tenant_id, work_order_id), 
	CONSTRAINT fk_mm_work_completions_work_order_id FOREIGN KEY(work_order_id) REFERENCES maintenance_work_orders (id), 
	CONSTRAINT fk_mm_work_completions_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_work_completions_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_work_completions_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_completions_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_work_completions_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_work_completions_project_workspace_id ON maintenance_work_completions (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_work_completions_tenant_id ON maintenance_work_completions (tenant_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_work_completions_work_order_id ON maintenance_work_completions (work_order_id);
-- O4B STATEMENT --
CREATE TABLE maintenance_service_returns (
	completion_id INTEGER NOT NULL, 
	completion_reference JSON NOT NULL, 
	service_observation TEXT NOT NULL, 
	work_order_id INTEGER NOT NULL, 
	work_order_reference JSON NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	evidence_documents JSON NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_mm_service_return UNIQUE (tenant_id, work_order_id), 
	CONSTRAINT fk_mm_service_returns_completion_id FOREIGN KEY(completion_id) REFERENCES maintenance_work_completions (id), 
	CONSTRAINT fk_mm_service_returns_work_order_id FOREIGN KEY(work_order_id) REFERENCES maintenance_work_orders (id), 
	CONSTRAINT fk_mm_service_returns_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_mm_service_returns_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_mm_service_returns_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_service_returns_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_mm_service_returns_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_service_returns_project_workspace_id ON maintenance_service_returns (project_workspace_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_service_returns_tenant_id ON maintenance_service_returns (tenant_id);
-- O4B STATEMENT --
CREATE INDEX ix_maintenance_service_returns_work_order_id ON maintenance_service_returns (work_order_id);
-- O4B STATEMENT --
CREATE FUNCTION o4b_record_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE payload jsonb; previous jsonb; ref record; parent jsonb; identity text;
  old_state text; new_state text; allowed text[]; asset_row jsonb; location_row jsonb; work jsonb;
BEGIN
  IF TG_OP='DELETE' THEN RAISE EXCEPTION 'O4B facts cannot be deleted'; END IF;
  payload := to_jsonb(NEW);
  IF payload->>'reading_value' IN ('NaN','Infinity','-Infinity')
    OR payload->>'quantity' IN ('NaN','Infinity','-Infinity')
    OR payload->>'measured_value' IN ('NaN','Infinity','-Infinity') THEN
    RAISE EXCEPTION 'O4B finite physical readings and quantities required';
  END IF;
  PERFORM 1 FROM tenants WHERE id=NEW.tenant_id FOR UPDATE;
  IF NEW.version<1 OR NEW.source_hash !~ '^[a-f0-9]{64}$' OR NEW.configuration_hash !~ '^[a-f0-9]{64}$' THEN
    RAISE EXCEPTION 'O4B exact hashes and positive version required';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM enterprise_workspaces WHERE id=NEW.project_workspace_id
    AND tenant_id=NEW.tenant_id AND workspace_type_code='project' AND lower(status)='active') THEN
    RAISE EXCEPTION 'O4B active canonical project required';
  END IF;
  IF TG_OP='INSERT' THEN
    IF NEW.version<>1 OR (TG_TABLE_NAME IN ('maintenance_work_orders','maintenance_pm_schedules')
      AND payload->>'status'<>'DRAFT') THEN RAISE EXCEPTION 'O4B initial draft/version required'; END IF;
  ELSE
    IF TG_TABLE_NAME NOT IN ('maintenance_work_orders','maintenance_pm_schedules') THEN
      RAISE EXCEPTION 'O4B append-only fact is immutable';
    END IF;
    previous := to_jsonb(OLD); old_state := previous->>'status'; new_state := payload->>'status';
    IF NOT ((old_state='DRAFT' AND new_state='APPROVED') OR
      (TG_TABLE_NAME='maintenance_work_orders' AND (
        (old_state='APPROVED' AND new_state='IN_PROGRESS') OR
        (old_state='IN_PROGRESS' AND new_state='COMPLETED') OR
        (old_state='COMPLETED' AND new_state='RETURNED_TO_SERVICE') OR
        (old_state IN ('DRAFT','APPROVED') AND new_state='CANCELLED')))) THEN
      RAISE EXCEPTION 'O4B invalid explicit lifecycle transition';
    END IF;
    allowed := ARRAY['status','version','source_hash','updated_by','updated_at'];
    allowed := allowed || CASE new_state WHEN 'APPROVED' THEN ARRAY['approved_by','approved_at']
      WHEN 'IN_PROGRESS' THEN ARRAY['started_by','started_at'] WHEN 'COMPLETED' THEN ARRAY['completed_by','completed_at']
      WHEN 'RETURNED_TO_SERVICE' THEN ARRAY['returned_by','returned_at'] ELSE ARRAY[]::text[] END;
    IF payload-allowed IS DISTINCT FROM previous-allowed OR NEW.version<>OLD.version+1 THEN
      RAISE EXCEPTION 'O4B frozen intent or consecutive version violated'; END IF;
  END IF;
  FOR ref IN
    SELECT c.confrelid::regclass AS target, a.attname AS local_column, p.attname AS parent_column
    FROM pg_constraint c JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=c.conkey[1]
    JOIN pg_attribute p ON p.attrelid=c.confrelid AND p.attnum=c.confkey[1]
    WHERE c.conrelid=TG_RELID AND c.contype='f' AND cardinality(c.conkey)=1
  LOOP
    identity := payload->>ref.local_column;
    IF identity IS NOT NULL THEN
      EXECUTE format('SELECT to_jsonb(p) FROM %s p WHERE %I=$1::integer',ref.target,ref.parent_column)
        INTO parent USING identity;
      IF parent IS NULL OR (parent ? 'tenant_id' AND (parent->>'tenant_id')::integer<>NEW.tenant_id)
        OR (parent->>'project_workspace_id' IS NOT NULL AND
          (parent->>'project_workspace_id')::integer<>NEW.project_workspace_id) THEN
        RAISE EXCEPTION 'O4B parent tenant/workspace mismatch';
      END IF;
      IF ref.local_column='configuration_id' AND (parent->>'kind' IS DISTINCT FROM 'asset_information_profile'
        OR parent->>'content_hash' IS DISTINCT FROM NEW.configuration_hash
        OR parent->>'status' IS DISTINCT FROM 'published') THEN
        RAISE EXCEPTION 'O4B published O4A profile provenance pin invalid';
      END IF;
    END IF;
  END LOOP;
  IF TG_TABLE_NAME='maintenance_history' THEN RETURN NEW; END IF;
  IF TG_TABLE_NAME='maintenance_pm_due_events' THEN
    SELECT to_jsonb(s) INTO parent FROM maintenance_pm_schedules s WHERE id=NEW.schedule_id FOR UPDATE;
    IF parent->>'status' IS DISTINCT FROM 'APPROVED' OR NEW.due_at>timezone('UTC',clock_timestamp())
      OR NEW.due_at IS DISTINCT FROM (parent->>'due_at')::timestamp
      OR NEW.schedule_reference->>'id' IS DISTINCT FROM parent->>'id'
      OR NEW.schedule_reference->>'version' IS DISTINCT FROM parent->>'version'
      OR NEW.schedule_reference->>'source_hash' IS DISTINCT FROM parent->>'source_hash'
      OR NEW.subject_snapshot::jsonb IS DISTINCT FROM parent->'subject_snapshot' THEN
      RAISE EXCEPTION 'O4B due event requires exact approved schedule and real due date';
    END IF;
  END IF;
  IF TG_TABLE_NAME='maintenance_work_orders' THEN
    FOR ref IN SELECT * FROM (VALUES ('request_id','maintenance_requests'),('due_event_id','maintenance_pm_due_events'),
      ('failure_event_id','maintenance_failure_events')) AS origins(field,source) LOOP
      IF payload->>ref.field IS NOT NULL THEN
        EXECUTE format('SELECT to_jsonb(p) FROM %I p WHERE id=$1',ref.source) INTO parent USING (payload->>ref.field)::integer;
        IF parent->'subject_snapshot' IS DISTINCT FROM payload->'subject_snapshot' THEN
          RAISE EXCEPTION 'O4B work origin must have exact same canonical subject';
        END IF;
      END IF;
    END LOOP;
  END IF;
  IF payload ? 'subject_snapshot' THEN
    IF payload->>'asset_id' IS NOT NULL THEN
      SELECT to_jsonb(a) INTO asset_row FROM asset_equipment a WHERE id=(payload->>'asset_id')::integer;
      IF asset_row->>'status' IS DISTINCT FROM 'ACTIVE' OR asset_row->>'current_version_id' IS NULL
        OR asset_row->>'functional_location_id' IS DISTINCT FROM payload->>'functional_location_id'
        OR payload->'subject_snapshot'->'asset'->>'id' IS DISTINCT FROM asset_row->>'id'
        OR payload->'subject_snapshot'->'asset'->>'version' IS DISTINCT FROM asset_row->>'version'
        OR payload->'subject_snapshot'->'asset'->>'source_hash' IS DISTINCT FROM asset_row->>'source_hash' THEN
        RAISE EXCEPTION 'O4B active asset subject pin invalid';
      END IF;
    END IF;
    SELECT to_jsonb(l) INTO location_row FROM asset_functional_locations l
      WHERE id=(payload->>'functional_location_id')::integer;
    IF location_row IS NULL OR location_row->>'status' IS DISTINCT FROM 'APPROVED'
      OR location_row->>'current_version_id' IS NULL
      OR payload->'subject_snapshot'->'location'->>'id' IS DISTINCT FROM location_row->>'id'
      OR payload->'subject_snapshot'->'location'->>'version' IS DISTINCT FROM location_row->>'version'
      OR payload->'subject_snapshot'->'location'->>'source_hash' IS DISTINCT FROM location_row->>'source_hash' THEN
      RAISE EXCEPTION 'O4B approved location subject pin invalid';
    END IF;
  END IF;
  IF payload ? 'work_order_reference' THEN
    SELECT to_jsonb(w) INTO work FROM maintenance_work_orders w WHERE id=(payload->>'work_order_id')::integer FOR UPDATE;
    IF payload->'work_order_reference'->>'id' IS DISTINCT FROM work->>'id'
      OR payload->'work_order_reference'->>'version' IS DISTINCT FROM work->>'version'
      OR payload->'work_order_reference'->>'source_hash' IS DISTINCT FROM work->>'source_hash'
      OR (payload->>'observed_at')::timestamp > timezone('UTC',clock_timestamp())
      OR (payload->>'observed_at')::timestamp < (work->>'started_at')::timestamp THEN
      RAISE EXCEPTION 'O4B current executed work reference and real observation required';
    END IF;
    IF TG_TABLE_NAME='maintenance_service_returns' THEN
      SELECT to_jsonb(c) INTO parent FROM maintenance_work_completions c WHERE id=(payload->>'completion_id')::integer;
      IF payload->'completion_reference'->>'id' IS DISTINCT FROM parent->>'id'
        OR payload->'completion_reference'->>'version' IS DISTINCT FROM parent->>'version'
        OR payload->'completion_reference'->>'source_hash' IS DISTINCT FROM parent->>'source_hash' THEN
        RAISE EXCEPTION 'O4B exact completion pin required for return';
      END IF;
      IF work->>'status'<>'COMPLETED' OR NEW.created_by IN ((work->>'started_by')::integer,(work->>'completed_by')::integer)
        OR NOT EXISTS (SELECT 1 FROM maintenance_work_completions c WHERE c.id=(payload->>'completion_id')::integer
          AND c.work_order_id=(payload->>'work_order_id')::integer) THEN
        RAISE EXCEPTION 'O4B independent return requires exact technical completion';
      END IF;
    ELSIF work->>'status'<>'IN_PROGRESS' THEN RAISE EXCEPTION 'O4B explicit work start required'; END IF;
  END IF;
  IF TG_TABLE_NAME IN ('maintenance_meter_readings','maintenance_condition_readings','maintenance_failure_events')
    AND (COALESCE(payload->>'observed_at',payload->>'occurred_at'))::timestamp > timezone('UTC',clock_timestamp()) THEN
    RAISE EXCEPTION 'O4B future observations forbidden';
  END IF;
  IF TG_TABLE_NAME='maintenance_meter_readings' THEN
    IF EXISTS (
    SELECT 1 FROM maintenance_meter_readings r WHERE r.tenant_id=NEW.tenant_id AND r.asset_id=NEW.asset_id
      AND r.meter_definition_id=NEW.meter_definition_id
      AND (r.observed_at>=NEW.observed_at OR r.reading_value>NEW.reading_value)) THEN
      RAISE EXCEPTION 'O4B counter must advance monotonically in observation order';
    END IF;
    SELECT to_jsonb(d) INTO parent FROM asset_meter_definitions d WHERE id=NEW.meter_definition_id;
    IF parent->>'uom' IS DISTINCT FROM NEW.uom
      OR NOT COALESCE((parent->>'asset_id')::integer=NEW.asset_id OR
        (parent->>'candidate_id')::integer=(asset_row->>'activated_candidate_id')::integer,false)
      OR NEW.definition_snapshot->>'id' IS DISTINCT FROM parent->>'id'
      OR NEW.definition_snapshot->>'version' IS DISTINCT FROM parent->>'version'
      OR NEW.definition_snapshot->>'source_hash' IS DISTINCT FROM parent->>'source_hash'
      OR (parent->>'effective_from')::timestamp>timezone('UTC',clock_timestamp())
      OR (parent->>'effective_to')::timestamp<=timezone('UTC',clock_timestamp()) THEN
      RAISE EXCEPTION 'O4B meter definition subject, unit, effectivity or pin invalid';
    END IF;
  END IF;
  IF TG_TABLE_NAME='maintenance_work_orders' AND payload->>'status'='COMPLETED'
    AND NOT EXISTS (SELECT 1 FROM maintenance_work_completions WHERE work_order_id=NEW.id) THEN
    RAISE EXCEPTION 'O4B explicit completion evidence required';
  END IF;
  IF TG_TABLE_NAME='maintenance_work_orders' AND payload->>'status'='RETURNED_TO_SERVICE'
    AND NOT EXISTS (SELECT 1 FROM maintenance_service_returns WHERE work_order_id=NEW.id) THEN
    RAISE EXCEPTION 'O4B explicit return evidence required';
  END IF;
  RETURN NEW;
END $$;
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_condition_readings FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_failure_events FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_requests FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_meter_readings FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_pm_schedules FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_pm_due_events FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_work_orders FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_history FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_resource_usages FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_task_executions FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_work_completions FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();
-- O4B STATEMENT --
CREATE TRIGGER tr_o4b_record_guard BEFORE INSERT OR UPDATE OR DELETE ON maintenance_service_returns FOR EACH ROW EXECUTE FUNCTION o4b_record_guard();

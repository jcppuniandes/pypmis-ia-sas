CREATE TABLE completion_systemization_plans (
	code VARCHAR(120) NOT NULL, 
	mapping_strategy TEXT NOT NULL, 
	supersedes_id INTEGER, 
	revision INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	effective_date DATE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	document_references JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_systemization_revision UNIQUE (tenant_id, project_workspace_id, code, revision), 
	CONSTRAINT ck_completion_systemization_state CHECK (revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES completion_systemization_plans (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_systemization_plans_project_workspace_id ON completion_systemization_plans (project_workspace_id);

CREATE INDEX ix_completion_systemization_plans_tenant_id ON completion_systemization_plans (tenant_id);

CREATE TABLE completion_check_sheet_templates (
	code VARCHAR(120) NOT NULL, 
	sheet_type VARCHAR(80) NOT NULL, 
	items JSON NOT NULL, 
	supersedes_id INTEGER, 
	revision INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	effective_date DATE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	document_references JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_check_template_revision UNIQUE (tenant_id, project_workspace_id, code, revision), 
	CONSTRAINT ck_completion_check_template_state CHECK (revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES completion_check_sheet_templates (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_check_sheet_templates_project_workspace_id ON completion_check_sheet_templates (project_workspace_id);

CREATE INDEX ix_completion_check_sheet_templates_tenant_id ON completion_check_sheet_templates (tenant_id);

CREATE TABLE completion_history (
	entity_type VARCHAR(100) NOT NULL, 
	entity_id INTEGER NOT NULL, 
	entity_version INTEGER NOT NULL, 
	previous_version INTEGER, 
	previous_state VARCHAR(32), 
	new_state VARCHAR(32), 
	event_type VARCHAR(120) NOT NULL, 
	reason TEXT NOT NULL, 
	snapshot_json JSON NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_history_tenant_id ON completion_history (tenant_id);

CREATE INDEX ix_completion_history_entity ON completion_history (tenant_id, project_workspace_id, entity_type, entity_id);

CREATE INDEX ix_completion_history_project_workspace_id ON completion_history (project_workspace_id);

CREATE TABLE completion_consumer_decisions (
	consumer VARCHAR(30) NOT NULL, 
	source_entity_type VARCHAR(60) NOT NULL, 
	source_entity_id INTEGER NOT NULL, 
	source_root_id INTEGER NOT NULL, 
	source_version INTEGER NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	decision VARCHAR(20) NOT NULL, 
	linked_entity_type VARCHAR(70) NOT NULL, 
	linked_entity_id INTEGER NOT NULL, 
	source_snapshot JSON NOT NULL, 
	previous_decision_id INTEGER, 
	reason TEXT NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_consumer_stream UNIQUE (tenant_id, project_workspace_id, consumer, linked_entity_type, linked_entity_id, source_entity_type, source_root_id, version), 
	CONSTRAINT ck_completion_consumer_source CHECK (consumer IN ('PROGRESS','FORECAST') AND decision IN ('ADOPT','REJECT','RECONCILE') AND source_version>0 AND length(source_hash)=64), 
	FOREIGN KEY(previous_decision_id) REFERENCES completion_consumer_decisions (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_consumer_decisions_project_workspace_id ON completion_consumer_decisions (project_workspace_id);

CREATE INDEX ix_completion_consumer_decisions_tenant_id ON completion_consumer_decisions (tenant_id);

CREATE INDEX ix_completion_consumer_native_link ON completion_consumer_decisions (tenant_id, project_workspace_id, consumer, linked_entity_type, linked_entity_id);

CREATE TABLE completion_systems (
	systemization_plan_id INTEGER NOT NULL, 
	system_code VARCHAR(120) NOT NULL, 
	system_type VARCHAR(80) NOT NULL, 
	discipline VARCHAR(80) NOT NULL, 
	responsible_user_id INTEGER NOT NULL, 
	location_reference JSON, 
	parent_system_id INTEGER, 
	planned_completion_date DATE, 
	planned_startup_date DATE, 
	supersedes_id INTEGER, 
	revision INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	effective_date DATE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	document_references JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_system_revision UNIQUE (tenant_id, project_workspace_id, system_code, revision), 
	CONSTRAINT ck_completion_system_state CHECK (revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')), 
	CONSTRAINT ck_completion_system_parent CHECK (parent_system_id IS NULL OR parent_system_id<>id), 
	FOREIGN KEY(systemization_plan_id) REFERENCES completion_systemization_plans (id), 
	FOREIGN KEY(responsible_user_id) REFERENCES user_accounts (id), 
	FOREIGN KEY(parent_system_id) REFERENCES completion_systems (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_systems_project_workspace_id ON completion_systems (project_workspace_id);

CREATE INDEX ix_completion_systems_tenant_id ON completion_systems (tenant_id);

CREATE TABLE completion_subsystems (
	system_id INTEGER NOT NULL, 
	subsystem_code VARCHAR(120) NOT NULL, 
	discipline VARCHAR(80) NOT NULL, 
	responsible_user_id INTEGER NOT NULL, 
	location_reference JSON, 
	planned_completion_date DATE, 
	supersedes_id INTEGER, 
	revision INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	effective_date DATE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	document_references JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_subsystem_revision UNIQUE (tenant_id, project_workspace_id, system_id, subsystem_code, revision), 
	CONSTRAINT ck_completion_subsystem_state CHECK (revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(responsible_user_id) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_subsystems_tenant_id ON completion_subsystems (tenant_id);

CREATE INDEX ix_completion_subsystems_project_workspace_id ON completion_subsystems (project_workspace_id);

CREATE TABLE completion_boundaries (
	boundary_code VARCHAR(120) NOT NULL, 
	boundary_type VARCHAR(80) NOT NULL, 
	description TEXT NOT NULL, 
	interface_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_boundary_stream UNIQUE (tenant_id, project_workspace_id, system_id, boundary_code, version), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES completion_boundaries (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_boundaries_project_workspace_id ON completion_boundaries (project_workspace_id);

CREATE INDEX ix_completion_boundaries_tenant_id ON completion_boundaries (tenant_id);

CREATE TABLE completion_mappings (
	mapping_code VARCHAR(120) NOT NULL, 
	mapping_type VARCHAR(80) NOT NULL, 
	target_reference JSON NOT NULL, 
	quantity NUMERIC(24, 8), 
	uom VARCHAR(40), 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	action VARCHAR(12) NOT NULL, 
	reason TEXT NOT NULL, 
	document_references JSON NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_mapping_stream UNIQUE (tenant_id, project_workspace_id, system_id, mapping_code, version), 
	CONSTRAINT ck_completion_mapping_values CHECK (action IN ('SET','REMOVE') AND (quantity IS NULL OR quantity>0)), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES completion_mappings (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_mappings_tenant_id ON completion_mappings (tenant_id);

CREATE INDEX ix_completion_mappings_project_workspace_id ON completion_mappings (project_workspace_id);

CREATE TABLE completion_packages (
	package_code VARCHAR(120) NOT NULL, 
	discipline VARCHAR(80) NOT NULL, 
	responsible_user_id INTEGER NOT NULL, 
	completion_type VARCHAR(80) NOT NULL, 
	planned_date DATE, 
	requirements_snapshot JSON NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	revision INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	effective_date DATE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	document_references JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_package_revision UNIQUE (tenant_id, project_workspace_id, package_code, revision), 
	CONSTRAINT ck_completion_package_state CHECK (revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')), 
	FOREIGN KEY(responsible_user_id) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES completion_packages (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_packages_project_workspace_id ON completion_packages (project_workspace_id);

CREATE INDEX ix_completion_packages_tenant_id ON completion_packages (tenant_id);

CREATE TABLE completion_readiness_assessments (
	stage VARCHAR(24) NOT NULL, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	target_key VARCHAR(300) NOT NULL, 
	target_json JSON NOT NULL, 
	as_of TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	readiness_state VARCHAR(30) NOT NULL, 
	snapshot_json JSON NOT NULL, 
	reason TEXT NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_readiness_stream UNIQUE (tenant_id, project_workspace_id, stage, target_key, version), 
	CONSTRAINT ck_completion_readiness_state CHECK (stage IN ('COMPLETION','RFC','RFSU','TURNOVER','DOSSIER','AS_BUILT') AND readiness_state IN ('READY','PARTIALLY_READY','NOT_READY','STALE','BROKEN_REFERENCE')), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_readiness_assessments_project_workspace_id ON completion_readiness_assessments (project_workspace_id);

CREATE INDEX ix_completion_readiness_assessments_tenant_id ON completion_readiness_assessments (tenant_id);

CREATE TABLE completion_items (
	package_id INTEGER NOT NULL, 
	item_code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	item_type VARCHAR(80) NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_item_code UNIQUE (tenant_id, project_workspace_id, package_id, item_code), 
	CONSTRAINT ck_completion_item_state CHECK (status='ACTIVE'), 
	FOREIGN KEY(package_id) REFERENCES completion_packages (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_items_tenant_id ON completion_items (tenant_id);

CREATE INDEX ix_completion_items_project_workspace_id ON completion_items (project_workspace_id);

CREATE TABLE completion_check_sheet_executions (
	package_id INTEGER NOT NULL, 
	template_id INTEGER NOT NULL, 
	template_version INTEGER NOT NULL, 
	template_hash VARCHAR(64) NOT NULL, 
	template_snapshot JSON NOT NULL, 
	execution_code VARCHAR(120) NOT NULL, 
	executed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	responses JSON NOT NULL, 
	requirement_ids JSON NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	result VARCHAR(24) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	verified_by INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	accepted_by INTEGER, 
	accepted_at TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_check_execution_code UNIQUE (tenant_id, project_workspace_id, execution_code), 
	CONSTRAINT ck_completion_check_execution_state CHECK (status IN ('DRAFT','READY','IN_PROGRESS','SUBMITTED','VERIFIED','ACCEPTED','REJECTED') AND result IN ('PENDING','PASS','FAIL')), 
	CONSTRAINT ck_completion_check_execution_accepted CHECK (status<>'ACCEPTED' OR (result='PASS' AND accepted_by IS NOT NULL AND accepted_at IS NOT NULL)), 
	FOREIGN KEY(package_id) REFERENCES completion_packages (id), 
	FOREIGN KEY(template_id) REFERENCES completion_check_sheet_templates (id), 
	FOREIGN KEY(verified_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(accepted_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES completion_check_sheet_executions (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_check_sheet_executions_tenant_id ON completion_check_sheet_executions (tenant_id);

CREATE INDEX ix_completion_check_sheet_executions_project_workspace_id ON completion_check_sheet_executions (project_workspace_id);

CREATE TABLE completion_punch_items (
	package_id INTEGER, 
	punch_code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	category VARCHAR(80) NOT NULL, 
	responsible_user_id INTEGER NOT NULL, 
	due_date DATE, 
	quality_reference JSON, 
	document_references JSON NOT NULL, 
	completion_document_references JSON NOT NULL, 
	verification_reference JSON, 
	status VARCHAR(32) NOT NULL, 
	completed_by INTEGER, 
	completed_at TIMESTAMP WITHOUT TIME ZONE, 
	closed_by INTEGER, 
	closed_at TIMESTAMP WITHOUT TIME ZONE, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_punch_code UNIQUE (tenant_id, project_workspace_id, punch_code), 
	CONSTRAINT ck_completion_punch_state CHECK (status IN ('OPEN','IN_PROGRESS','READY_FOR_VERIFICATION','CLOSED')), 
	CONSTRAINT ck_completion_punch_closed CHECK (status<>'CLOSED' OR (closed_by IS NOT NULL AND closed_at IS NOT NULL AND verification_reference IS NOT NULL)), 
	FOREIGN KEY(package_id) REFERENCES completion_packages (id), 
	FOREIGN KEY(responsible_user_id) REFERENCES user_accounts (id), 
	FOREIGN KEY(completed_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(closed_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_punch_items_project_workspace_id ON completion_punch_items (project_workspace_id);

CREATE INDEX ix_completion_punch_items_tenant_id ON completion_punch_items (tenant_id);

CREATE TABLE mechanical_completion_certificates (
	package_id INTEGER, 
	certificate_code VARCHAR(120) NOT NULL, 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	scope_boundary JSON NOT NULL, 
	snapshot_json JSON NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER NOT NULL, 
	approved_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_mechanical_completion_code UNIQUE (tenant_id, project_workspace_id, certificate_code), 
	CONSTRAINT ck_mechanical_completion_issued CHECK (status='ISSUED' AND effective_at<=approved_at), 
	FOREIGN KEY(package_id) REFERENCES completion_packages (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES mechanical_completion_certificates (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_mechanical_completion_certificates_project_workspace_id ON mechanical_completion_certificates (project_workspace_id);

CREATE INDEX ix_mechanical_completion_certificates_tenant_id ON mechanical_completion_certificates (tenant_id);

CREATE TABLE completion_requirements (
	package_id INTEGER NOT NULL, 
	item_id INTEGER, 
	requirement_code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	requirement_type VARCHAR(80) NOT NULL, 
	acceptance_criterion TEXT NOT NULL, 
	evidence_kind VARCHAR(24) NOT NULL, 
	source_reference JSON, 
	document_reference JSON, 
	quantity NUMERIC(24, 8), 
	uom VARCHAR(40), 
	mandatory BOOLEAN NOT NULL, 
	responsible_role VARCHAR(120) NOT NULL, 
	sequence INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_requirement_code UNIQUE (tenant_id, project_workspace_id, package_id, requirement_code), 
	CONSTRAINT uq_completion_requirement_sequence UNIQUE (tenant_id, project_workspace_id, package_id, sequence), 
	CONSTRAINT ck_completion_requirement_values CHECK (status='ACTIVE' AND sequence>0 AND evidence_kind IN ('SOURCE','CHECK_SHEET','DOCUMENT','ATTESTATION') AND (quantity IS NULL OR quantity>0)), 
	FOREIGN KEY(package_id) REFERENCES completion_packages (id), 
	FOREIGN KEY(item_id) REFERENCES completion_items (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_requirements_tenant_id ON completion_requirements (tenant_id);

CREATE INDEX ix_completion_requirements_project_workspace_id ON completion_requirements (project_workspace_id);

CREATE TABLE precommissioning_packages (
	mechanical_completion_id INTEGER NOT NULL, 
	activity_types JSON NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	revision INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	description TEXT NOT NULL, 
	responsible_user_id INTEGER NOT NULL, 
	planned_start DATE, 
	planned_finish DATE, 
	source_references JSON NOT NULL, 
	prerequisites JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_precommissioning_package_revision UNIQUE (tenant_id, project_workspace_id, code, revision), 
	CONSTRAINT ck_precommissioning_package_state CHECK (status IN ('DRAFT','SUBMITTED','APPROVED') AND revision>0), 
	FOREIGN KEY(mechanical_completion_id) REFERENCES mechanical_completion_certificates (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES precommissioning_packages (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(responsible_user_id) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_precommissioning_packages_tenant_id ON precommissioning_packages (tenant_id);

CREATE INDEX ix_precommissioning_packages_system_id ON precommissioning_packages (system_id);

CREATE INDEX ix_precommissioning_packages_subsystem_id ON precommissioning_packages (subsystem_id);

CREATE INDEX ix_precommissioning_packages_project_workspace_id ON precommissioning_packages (project_workspace_id);

CREATE TABLE precommissioning_procedures (
	package_id INTEGER NOT NULL, 
	activity_type VARCHAR(80) NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	revision INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	purpose TEXT NOT NULL, 
	method TEXT NOT NULL, 
	steps JSON NOT NULL, 
	criteria JSON NOT NULL, 
	engineering_references JSON NOT NULL, 
	vendor_document_references JSON NOT NULL, 
	safety_references JSON NOT NULL, 
	instrument_references JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_precommissioning_procedure_revision UNIQUE (tenant_id, project_workspace_id, code, revision), 
	CONSTRAINT ck_precommissioning_procedure_state CHECK (status IN ('DRAFT','SUBMITTED','APPROVED') AND revision>0), 
	FOREIGN KEY(package_id) REFERENCES precommissioning_packages (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES precommissioning_procedures (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_precommissioning_procedures_project_workspace_id ON precommissioning_procedures (project_workspace_id);

CREATE INDEX ix_precommissioning_procedures_tenant_id ON precommissioning_procedures (tenant_id);

CREATE INDEX ix_precommissioning_procedures_system_id ON precommissioning_procedures (system_id);

CREATE INDEX ix_precommissioning_procedures_subsystem_id ON precommissioning_procedures (subsystem_id);

CREATE INDEX ix_precommissioning_procedures_package_id ON precommissioning_procedures (package_id);

CREATE TABLE ready_for_commissioning_certificates (
	package_id INTEGER NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	snapshot_json JSON NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_rfc_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_rfc_explicit_fact CHECK (status='ISSUED'), 
	FOREIGN KEY(package_id) REFERENCES precommissioning_packages (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES ready_for_commissioning_certificates (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_ready_for_commissioning_certificates_package_id ON ready_for_commissioning_certificates (package_id);

CREATE INDEX ix_ready_for_commissioning_certificates_tenant_id ON ready_for_commissioning_certificates (tenant_id);

CREATE INDEX ix_ready_for_commissioning_certificates_project_workspace_id ON ready_for_commissioning_certificates (project_workspace_id);

CREATE INDEX ix_ready_for_commissioning_certificates_system_id ON ready_for_commissioning_certificates (system_id);

CREATE INDEX ix_ready_for_commissioning_certificates_subsystem_id ON ready_for_commissioning_certificates (subsystem_id);

CREATE TABLE precommissioning_executions (
	procedure_id INTEGER NOT NULL, 
	package_id INTEGER NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	planned_for TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	executed_at TIMESTAMP WITHOUT TIME ZONE, 
	participants JSON NOT NULL, 
	conditions TEXT NOT NULL, 
	measurements JSON NOT NULL, 
	completed_step_codes JSON NOT NULL, 
	exceptions TEXT NOT NULL, 
	procedure_reference JSON NOT NULL, 
	procedure_snapshot JSON NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	verified_by INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_precommissioning_execution_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_precommissioning_execution_state CHECK (status IN ('PLANNED','READY','IN_PROGRESS','SUBMITTED','PASSED','FAILED','CONDITIONAL')), 
	CONSTRAINT ck_precommissioning_execution_review CHECK (status NOT IN ('PASSED','FAILED','CONDITIONAL') OR (verified_by IS NOT NULL AND executed_at IS NOT NULL)), 
	FOREIGN KEY(procedure_id) REFERENCES precommissioning_procedures (id), 
	FOREIGN KEY(package_id) REFERENCES precommissioning_packages (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES precommissioning_executions (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(verified_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_precommissioning_executions_system_id ON precommissioning_executions (system_id);

CREATE INDEX ix_precommissioning_executions_package_id ON precommissioning_executions (package_id);

CREATE INDEX ix_precommissioning_executions_subsystem_id ON precommissioning_executions (subsystem_id);

CREATE INDEX ix_precommissioning_executions_project_workspace_id ON precommissioning_executions (project_workspace_id);

CREATE INDEX ix_precommissioning_executions_tenant_id ON precommissioning_executions (tenant_id);

CREATE INDEX ix_precommissioning_executions_procedure_id ON precommissioning_executions (procedure_id);

CREATE TABLE commissioning_packages (
	rfc_id INTEGER NOT NULL, 
	scope TEXT NOT NULL, 
	system_targets JSON NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	revision INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	description TEXT NOT NULL, 
	responsible_user_id INTEGER NOT NULL, 
	planned_start DATE, 
	planned_finish DATE, 
	source_references JSON NOT NULL, 
	prerequisites JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_commissioning_package_revision UNIQUE (tenant_id, project_workspace_id, code, revision), 
	CONSTRAINT ck_commissioning_package_state CHECK (status IN ('DRAFT','SUBMITTED','APPROVED') AND revision>0), 
	FOREIGN KEY(rfc_id) REFERENCES ready_for_commissioning_certificates (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES commissioning_packages (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(responsible_user_id) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_commissioning_packages_project_workspace_id ON commissioning_packages (project_workspace_id);

CREATE INDEX ix_commissioning_packages_tenant_id ON commissioning_packages (tenant_id);

CREATE INDEX ix_commissioning_packages_system_id ON commissioning_packages (system_id);

CREATE INDEX ix_commissioning_packages_subsystem_id ON commissioning_packages (subsystem_id);

CREATE TABLE energization_authorizations (
	rfc_id INTEGER NOT NULL, 
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	operating_mode VARCHAR(120) NOT NULL, 
	safety_reference JSON NOT NULL, 
	permit_reference JSON NOT NULL, 
	isolation_reference JSON NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	snapshot_json JSON NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_energization_authorization_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_energization_window CHECK (status='ISSUED' AND expires_at>effective_at), 
	FOREIGN KEY(rfc_id) REFERENCES ready_for_commissioning_certificates (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES energization_authorizations (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_energization_authorizations_system_id ON energization_authorizations (system_id);

CREATE INDEX ix_energization_authorizations_tenant_id ON energization_authorizations (tenant_id);

CREATE INDEX ix_energization_authorizations_project_workspace_id ON energization_authorizations (project_workspace_id);

CREATE INDEX ix_energization_authorizations_subsystem_id ON energization_authorizations (subsystem_id);

CREATE TABLE commissioning_procedures (
	package_id INTEGER NOT NULL, 
	procedure_type VARCHAR(80) NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	revision INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	purpose TEXT NOT NULL, 
	method TEXT NOT NULL, 
	steps JSON NOT NULL, 
	criteria JSON NOT NULL, 
	engineering_references JSON NOT NULL, 
	vendor_document_references JSON NOT NULL, 
	safety_references JSON NOT NULL, 
	instrument_references JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_commissioning_procedure_revision UNIQUE (tenant_id, project_workspace_id, code, revision), 
	CONSTRAINT ck_commissioning_procedure_state CHECK (status IN ('DRAFT','SUBMITTED','APPROVED') AND revision>0), 
	FOREIGN KEY(package_id) REFERENCES commissioning_packages (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES commissioning_procedures (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_commissioning_procedures_tenant_id ON commissioning_procedures (tenant_id);

CREATE INDEX ix_commissioning_procedures_subsystem_id ON commissioning_procedures (subsystem_id);

CREATE INDEX ix_commissioning_procedures_package_id ON commissioning_procedures (package_id);

CREATE INDEX ix_commissioning_procedures_project_workspace_id ON commissioning_procedures (project_workspace_id);

CREATE INDEX ix_commissioning_procedures_system_id ON commissioning_procedures (system_id);

CREATE TABLE commissioning_events (
	code VARCHAR(120) NOT NULL, 
	package_id INTEGER, 
	event_type VARCHAR(80) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_commissioning_event_code UNIQUE (tenant_id, project_workspace_id, code), 
	FOREIGN KEY(package_id) REFERENCES commissioning_packages (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_commissioning_events_tenant_id ON commissioning_events (tenant_id);

CREATE INDEX ix_commissioning_events_project_workspace_id ON commissioning_events (project_workspace_id);

CREATE INDEX ix_commissioning_events_system_id ON commissioning_events (system_id);

CREATE INDEX ix_commissioning_events_subsystem_id ON commissioning_events (subsystem_id);

CREATE TABLE ready_for_startup_certificates (
	package_id INTEGER NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	snapshot_json JSON NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_rfsu_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_rfsu_explicit_fact CHECK (status='ISSUED'), 
	FOREIGN KEY(package_id) REFERENCES commissioning_packages (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES ready_for_startup_certificates (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_ready_for_startup_certificates_system_id ON ready_for_startup_certificates (system_id);

CREATE INDEX ix_ready_for_startup_certificates_project_workspace_id ON ready_for_startup_certificates (project_workspace_id);

CREATE INDEX ix_ready_for_startup_certificates_tenant_id ON ready_for_startup_certificates (tenant_id);

CREATE INDEX ix_ready_for_startup_certificates_package_id ON ready_for_startup_certificates (package_id);

CREATE INDEX ix_ready_for_startup_certificates_subsystem_id ON ready_for_startup_certificates (subsystem_id);

CREATE TABLE energization_events (
	code VARCHAR(120) NOT NULL, 
	authorization_id INTEGER NOT NULL, 
	authorization_reference JSON NOT NULL, 
	actual_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	operating_mode VARCHAR(120) NOT NULL, 
	initial_conditions TEXT NOT NULL, 
	document_references JSON NOT NULL, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_energization_event_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT uq_energization_event_authorization UNIQUE (authorization_id), 
	FOREIGN KEY(authorization_id) REFERENCES energization_authorizations (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_energization_events_tenant_id ON energization_events (tenant_id);

CREATE INDEX ix_energization_events_subsystem_id ON energization_events (subsystem_id);

CREATE INDEX ix_energization_events_project_workspace_id ON energization_events (project_workspace_id);

CREATE INDEX ix_energization_events_system_id ON energization_events (system_id);

CREATE TABLE commissioning_executions (
	procedure_id INTEGER NOT NULL, 
	package_id INTEGER NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	planned_for TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	executed_at TIMESTAMP WITHOUT TIME ZONE, 
	participants JSON NOT NULL, 
	conditions TEXT NOT NULL, 
	measurements JSON NOT NULL, 
	completed_step_codes JSON NOT NULL, 
	exceptions TEXT NOT NULL, 
	procedure_reference JSON NOT NULL, 
	procedure_snapshot JSON NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	verified_by INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_commissioning_execution_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_commissioning_execution_state CHECK (status IN ('PLANNED','READY','IN_PROGRESS','SUBMITTED','PASSED','FAILED','CONDITIONAL')), 
	CONSTRAINT ck_commissioning_execution_review CHECK (status NOT IN ('PASSED','FAILED','CONDITIONAL') OR (verified_by IS NOT NULL AND executed_at IS NOT NULL)), 
	FOREIGN KEY(procedure_id) REFERENCES commissioning_procedures (id), 
	FOREIGN KEY(package_id) REFERENCES commissioning_packages (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES commissioning_executions (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(verified_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_commissioning_executions_system_id ON commissioning_executions (system_id);

CREATE INDEX ix_commissioning_executions_package_id ON commissioning_executions (package_id);

CREATE INDEX ix_commissioning_executions_subsystem_id ON commissioning_executions (subsystem_id);

CREATE INDEX ix_commissioning_executions_project_workspace_id ON commissioning_executions (project_workspace_id);

CREATE INDEX ix_commissioning_executions_tenant_id ON commissioning_executions (tenant_id);

CREATE INDEX ix_commissioning_executions_procedure_id ON commissioning_executions (procedure_id);

CREATE TABLE commissioning_tests (
	package_id INTEGER NOT NULL, 
	procedure_id INTEGER NOT NULL, 
	test_kind VARCHAR(40) NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	criteria JSON NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	revision INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	document_references JSON NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_commissioning_test_revision UNIQUE (tenant_id, project_workspace_id, code, revision), 
	CONSTRAINT ck_commissioning_test_state CHECK (status IN ('DRAFT','SUBMITTED','APPROVED') AND revision>0), 
	CONSTRAINT ck_commissioning_test_kind CHECK (test_kind IN ('FUNCTIONAL','PERFORMANCE','RELIABILITY_RUN')), 
	FOREIGN KEY(package_id) REFERENCES commissioning_packages (id), 
	FOREIGN KEY(procedure_id) REFERENCES commissioning_procedures (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES commissioning_tests (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_commissioning_tests_system_id ON commissioning_tests (system_id);

CREATE INDEX ix_commissioning_tests_subsystem_id ON commissioning_tests (subsystem_id);

CREATE INDEX ix_commissioning_tests_package_id ON commissioning_tests (package_id);

CREATE INDEX ix_commissioning_tests_project_workspace_id ON commissioning_tests (project_workspace_id);

CREATE INDEX ix_commissioning_tests_tenant_id ON commissioning_tests (tenant_id);

CREATE TABLE commissioning_deficiencies (
	code VARCHAR(120) NOT NULL, 
	package_id INTEGER, 
	event_id INTEGER, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	deficiency_type VARCHAR(80) NOT NULL, 
	blocking BOOLEAN NOT NULL, 
	responsible_user_id INTEGER NOT NULL, 
	due_date DATE NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	completion_document_references JSON NOT NULL, 
	verification_document_references JSON NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	completed_by INTEGER, 
	completed_at TIMESTAMP WITHOUT TIME ZONE, 
	verified_by INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_commissioning_deficiency_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_commissioning_deficiency_state CHECK (status IN ('OPEN','IN_PROGRESS','READY_FOR_VERIFICATION','CLOSED')), 
	CONSTRAINT ck_commissioning_deficiency_review CHECK (status <> 'CLOSED' OR (verified_by IS NOT NULL AND completed_by IS NOT NULL)), 
	FOREIGN KEY(package_id) REFERENCES commissioning_packages (id), 
	FOREIGN KEY(event_id) REFERENCES commissioning_events (id), 
	FOREIGN KEY(responsible_user_id) REFERENCES user_accounts (id), 
	FOREIGN KEY(completed_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(verified_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_commissioning_deficiencies_tenant_id ON commissioning_deficiencies (tenant_id);

CREATE INDEX ix_commissioning_deficiencies_subsystem_id ON commissioning_deficiencies (subsystem_id);

CREATE INDEX ix_commissioning_deficiencies_project_workspace_id ON commissioning_deficiencies (project_workspace_id);

CREATE INDEX ix_commissioning_deficiencies_system_id ON commissioning_deficiencies (system_id);

CREATE TABLE startup_events (
	code VARCHAR(120) NOT NULL, 
	rfsu_id INTEGER NOT NULL, 
	rfsu_reference JSON NOT NULL, 
	actual_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	operating_mode VARCHAR(120) NOT NULL, 
	initial_conditions TEXT NOT NULL, 
	document_references JSON NOT NULL, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_startup_event_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT uq_startup_event_rfsu UNIQUE (rfsu_id), 
	FOREIGN KEY(rfsu_id) REFERENCES ready_for_startup_certificates (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_startup_events_subsystem_id ON startup_events (subsystem_id);

CREATE INDEX ix_startup_events_tenant_id ON startup_events (tenant_id);

CREATE INDEX ix_startup_events_project_workspace_id ON startup_events (project_workspace_id);

CREATE INDEX ix_startup_events_system_id ON startup_events (system_id);

CREATE TABLE turnover_packages (
	package_code VARCHAR(120) NOT NULL, 
	rfsu_id INTEGER NOT NULL, 
	rfsu_reference JSON NOT NULL, 
	required_document_types JSON NOT NULL, 
	as_built_required BOOLEAN NOT NULL, 
	planned_date DATE, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	revision INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	effective_date DATE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	document_references JSON NOT NULL, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_turnover_package_revision UNIQUE (tenant_id, project_workspace_id, package_code, revision), 
	CONSTRAINT ck_turnover_package_state CHECK (status IN ('DRAFT','SUBMITTED','APPROVED') AND revision>0), 
	FOREIGN KEY(rfsu_id) REFERENCES ready_for_startup_certificates (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES turnover_packages (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_turnover_packages_project_workspace_id ON turnover_packages (project_workspace_id);

CREATE INDEX ix_turnover_packages_tenant_id ON turnover_packages (tenant_id);

CREATE TABLE commissioning_test_executions (
	test_id INTEGER NOT NULL, 
	procedure_id INTEGER NOT NULL, 
	package_id INTEGER NOT NULL, 
	test_reference JSON NOT NULL, 
	test_snapshot JSON NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	code VARCHAR(120) NOT NULL, 
	planned_for TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	executed_at TIMESTAMP WITHOUT TIME ZONE, 
	participants JSON NOT NULL, 
	conditions TEXT NOT NULL, 
	measurements JSON NOT NULL, 
	completed_step_codes JSON NOT NULL, 
	exceptions TEXT NOT NULL, 
	procedure_reference JSON NOT NULL, 
	procedure_snapshot JSON NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	verified_by INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_commissioning_test_execution_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_commissioning_test_execution_state CHECK (status IN ('PLANNED','READY','IN_PROGRESS','SUBMITTED','PASSED','FAILED','CONDITIONAL')), 
	CONSTRAINT ck_commissioning_test_execution_review CHECK (status NOT IN ('PASSED','FAILED','CONDITIONAL') OR (verified_by IS NOT NULL AND executed_at IS NOT NULL)), 
	FOREIGN KEY(test_id) REFERENCES commissioning_tests (id), 
	FOREIGN KEY(procedure_id) REFERENCES commissioning_procedures (id), 
	FOREIGN KEY(package_id) REFERENCES commissioning_packages (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES commissioning_test_executions (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(verified_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_commissioning_test_executions_package_id ON commissioning_test_executions (package_id);

CREATE INDEX ix_commissioning_test_executions_test_id ON commissioning_test_executions (test_id);

CREATE INDEX ix_commissioning_test_executions_project_workspace_id ON commissioning_test_executions (project_workspace_id);

CREATE INDEX ix_commissioning_test_executions_system_id ON commissioning_test_executions (system_id);

CREATE INDEX ix_commissioning_test_executions_subsystem_id ON commissioning_test_executions (subsystem_id);

CREATE INDEX ix_commissioning_test_executions_tenant_id ON commissioning_test_executions (tenant_id);

CREATE TABLE turnover_dossiers (
	package_id INTEGER NOT NULL, 
	dossier_code VARCHAR(120) NOT NULL, 
	package_reference JSON NOT NULL, 
	document_entries JSON NOT NULL, 
	source_references JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	verified_by INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_turnover_dossier_code UNIQUE (tenant_id, project_workspace_id, dossier_code), 
	CONSTRAINT ck_turnover_dossier_state CHECK (status IN ('DRAFT','SUBMITTED','VERIFIED','REJECTED')), 
	CONSTRAINT ck_turnover_dossier_verified CHECK (status<>'VERIFIED' OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)), 
	FOREIGN KEY(package_id) REFERENCES turnover_packages (id), 
	FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(verified_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES turnover_dossiers (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_turnover_dossiers_project_workspace_id ON turnover_dossiers (project_workspace_id);

CREATE INDEX ix_turnover_dossiers_tenant_id ON turnover_dossiers (tenant_id);

CREATE TABLE completion_vendor_document_requirements (
	package_id INTEGER NOT NULL, 
	requirement_code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	procurement_reference JSON NOT NULL, 
	document_type VARCHAR(80) NOT NULL, 
	document_reference JSON NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_completion_vendor_doc_requirement UNIQUE (tenant_id, project_workspace_id, package_id, requirement_code), 
	FOREIGN KEY(package_id) REFERENCES turnover_packages (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_completion_vendor_document_requirements_project_workspace_id ON completion_vendor_document_requirements (project_workspace_id);

CREATE INDEX ix_completion_vendor_document_requirements_tenant_id ON completion_vendor_document_requirements (tenant_id);

CREATE TABLE turnover_acceptances (
	package_id INTEGER NOT NULL, 
	dossier_id INTEGER NOT NULL, 
	acceptance_code VARCHAR(120) NOT NULL, 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	from_party VARCHAR(300) NOT NULL, 
	to_party VARCHAR(300) NOT NULL, 
	accepted_by INTEGER NOT NULL, 
	conditions TEXT NOT NULL, 
	open_punch_accepted JSON NOT NULL, 
	snapshot_json JSON NOT NULL, 
	document_references JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	supersedes_id INTEGER, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	updated_by INTEGER NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	configuration_id INTEGER NOT NULL, 
	configuration_hash VARCHAR(64) NOT NULL, 
	source_hash VARCHAR(64) NOT NULL, 
	id SERIAL NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	project_workspace_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_turnover_acceptance_code UNIQUE (tenant_id, project_workspace_id, acceptance_code), 
	CONSTRAINT ck_turnover_explicit_acceptance CHECK (status='ACCEPTED'), 
	FOREIGN KEY(package_id) REFERENCES turnover_packages (id), 
	FOREIGN KEY(dossier_id) REFERENCES turnover_dossiers (id), 
	FOREIGN KEY(accepted_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	FOREIGN KEY(supersedes_id) REFERENCES turnover_acceptances (id), 
	FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES user_accounts (id)
);

CREATE INDEX ix_turnover_acceptances_tenant_id ON turnover_acceptances (tenant_id);

CREATE INDEX ix_turnover_acceptances_project_workspace_id ON turnover_acceptances (project_workspace_id);

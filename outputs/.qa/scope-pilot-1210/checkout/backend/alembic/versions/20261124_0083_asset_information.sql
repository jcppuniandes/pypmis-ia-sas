-- Frozen O4A PostgreSQL-only additive schema; no native writes or backfill.
CREATE TABLE asset_classes (
	class_code VARCHAR(120) NOT NULL, 
	code_key VARCHAR(120) NOT NULL, 
	revision INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	asset_type VARCHAR(80) NOT NULL, 
	description TEXT NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	published_by INTEGER, 
	published_at TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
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
	CONSTRAINT uq_asset_class_revision UNIQUE (tenant_id, code_key, revision), 
	CONSTRAINT ck_asset_class_state CHECK (revision>0 AND status IN ('DRAFT','PUBLISHED')), 
	CONSTRAINT ck_asset_class_independent_publish CHECK (status<>'PUBLISHED' OR (published_by IS NOT NULL AND published_at IS NOT NULL AND published_by<>created_by)), 
	CONSTRAINT fk_o4a_asset_classes_published_by FOREIGN KEY(published_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	CONSTRAINT fk_o4a_asset_classes_supersedes_id FOREIGN KEY(supersedes_id) REFERENCES asset_classes (id), 
	CONSTRAINT fk_o4a_asset_classes_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_classes_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_classes_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_classes_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_classes_tenant_id ON asset_classes (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_functional_locations (
	location_code VARCHAR(120) NOT NULL, 
	code_key VARCHAR(120) NOT NULL, 
	current_version_id INTEGER, 
	parent_location_id INTEGER, 
	facility_workspace_id INTEGER, 
	geographic_workspace_id INTEGER, 
	system_id INTEGER, 
	subsystem_id INTEGER, 
	scope_id INTEGER, 
	title VARCHAR(300) NOT NULL, 
	location_type VARCHAR(80) NOT NULL, 
	discipline VARCHAR(80) NOT NULL, 
	area VARCHAR(300) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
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
	CONSTRAINT uq_asset_location_code UNIQUE (tenant_id, project_workspace_id, code_key), 
	CONSTRAINT ck_asset_location_parent CHECK (parent_location_id IS NULL OR parent_location_id<>id), 
	CONSTRAINT ck_asset_location_status CHECK (status IN ('DRAFT','APPROVED')), 
	CONSTRAINT fk_o4a_asset_functional_locations_parent_location_id FOREIGN KEY(parent_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_facility_workspace_id FOREIGN KEY(facility_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_geographic_workspace_id FOREIGN KEY(geographic_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_system_id FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_subsystem_id FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_scope_id FOREIGN KEY(scope_id) REFERENCES scope_items (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_functional_locations_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_functional_locations_project_workspace_id ON asset_functional_locations (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_functional_locations_tenant_id ON asset_functional_locations (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_history (
	project_workspace_id INTEGER, 
	entity_type VARCHAR(100) NOT NULL, 
	entity_id INTEGER NOT NULL, 
	entity_version INTEGER NOT NULL, 
	previous_version INTEGER, 
	previous_state VARCHAR(40), 
	new_state VARCHAR(40), 
	event_type VARCHAR(120) NOT NULL, 
	reason TEXT NOT NULL, 
	snapshot_json JSON NOT NULL, 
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
	CONSTRAINT fk_o4a_asset_history_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_history_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_history_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_history_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_history_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_history_project_workspace_id ON asset_history (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_history_subject ON asset_history (tenant_id, project_workspace_id, entity_type, entity_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_history_tenant_id ON asset_history (tenant_id);
-- O4A STATEMENT --
CREATE TABLE cmms_integration_profiles (
	code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	target_system VARCHAR(120) NOT NULL, 
	revision INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	rules JSON NOT NULL, 
	mapping_snapshot JSON NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	published_by INTEGER, 
	published_at TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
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
	CONSTRAINT uq_cmms_profile_revision UNIQUE (tenant_id, code, revision), 
	CONSTRAINT ck_cmms_profile_state CHECK (status IN ('DRAFT','PUBLISHED') AND revision > 0), 
	CONSTRAINT ck_cmms_profile_independent_publisher CHECK (status <> 'PUBLISHED' OR (published_by IS NOT NULL AND published_at IS NOT NULL AND published_by <> created_by)), 
	CONSTRAINT fk_o4a_cmms_integration_profiles_published_by FOREIGN KEY(published_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_integration_profiles_supersedes_id FOREIGN KEY(supersedes_id) REFERENCES cmms_integration_profiles (id), 
	CONSTRAINT fk_o4a_cmms_integration_profiles_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_cmms_integration_profiles_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_integration_profiles_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_integration_profiles_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_integration_profiles_tenant_id ON cmms_integration_profiles (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_candidates (
	candidate_code VARCHAR(120) NOT NULL, 
	asset_code VARCHAR(120) NOT NULL, 
	code_key VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	asset_class_id INTEGER NOT NULL, 
	functional_location_id INTEGER NOT NULL, 
	parent_asset_id INTEGER, 
	manufacturer VARCHAR(300) NOT NULL, 
	model VARCHAR(300) NOT NULL, 
	serial_number VARCHAR(160), 
	scope_id INTEGER NOT NULL, 
	system_id INTEGER NOT NULL, 
	subsystem_id INTEGER, 
	turnover_acceptance_reference JSON NOT NULL, 
	source_references JSON NOT NULL, 
	document_references JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	validated_by INTEGER, 
	validated_at TIMESTAMP WITHOUT TIME ZONE, 
	successor_of_asset_id INTEGER, 
	supersedes_candidate_id INTEGER, 
	activated_asset_id INTEGER, 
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
	CONSTRAINT uq_asset_candidate_code UNIQUE (tenant_id, project_workspace_id, candidate_code), 
	CONSTRAINT ck_asset_candidate_state CHECK (status IN ('DRAFT','SUBMITTED','VALIDATED','ACTIVATED')), 
	CONSTRAINT ck_asset_candidate_independent CHECK (status NOT IN ('VALIDATED','ACTIVATED') OR (validated_by IS NOT NULL AND validated_at IS NOT NULL AND validated_by<>created_by)), 
	CONSTRAINT ck_asset_candidate_explicit_activation CHECK (status<>'ACTIVATED' OR activated_asset_id IS NOT NULL), 
	CONSTRAINT fk_o4a_asset_candidates_asset_class_id FOREIGN KEY(asset_class_id) REFERENCES asset_classes (id), 
	CONSTRAINT fk_o4a_asset_candidates_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_o4a_asset_candidates_scope_id FOREIGN KEY(scope_id) REFERENCES scope_items (id), 
	CONSTRAINT fk_o4a_asset_candidates_system_id FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	CONSTRAINT fk_o4a_asset_candidates_subsystem_id FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	CONSTRAINT fk_o4a_asset_candidates_submitted_by FOREIGN KEY(submitted_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_candidates_validated_by FOREIGN KEY(validated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_candidates_supersedes_candidate_id FOREIGN KEY(supersedes_candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_candidates_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_candidates_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_candidates_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_candidates_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_candidates_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_candidates_project_workspace_id ON asset_candidates (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_candidates_tenant_id ON asset_candidates (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_class_attribute_definitions (
	asset_class_id INTEGER NOT NULL, 
	attribute_code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	data_type VARCHAR(32) NOT NULL, 
	required BOOLEAN NOT NULL, 
	unit_code VARCHAR(40), 
	enum_values JSON NOT NULL, 
	reference_types JSON NOT NULL, 
	lower_limit NUMERIC(24, 8), 
	upper_limit NUMERIC(24, 8), 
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
	CONSTRAINT uq_asset_class_attribute UNIQUE (tenant_id, asset_class_id, attribute_code), 
	CONSTRAINT ck_asset_attribute_type CHECK (data_type IN ('TEXT','INTEGER','DECIMAL','DATE','BOOLEAN','ENUM','UNIT_NUMERIC','REFERENCE','DOCUMENT_REFERENCE')), 
	CONSTRAINT ck_asset_attribute_limits CHECK (lower_limit IS NULL OR upper_limit IS NULL OR lower_limit<=upper_limit), 
	CONSTRAINT fk_o4a_asset_class_attribute_definitions_asset_class_id FOREIGN KEY(asset_class_id) REFERENCES asset_classes (id), 
	CONSTRAINT fk_o4a_asset_class_attribute_definitions_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_class_attribute_definitions_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_class_attribute_definitions_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_class_attribute_definitions_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_class_attribute_definitions_tenant_id ON asset_class_attribute_definitions (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_functional_location_versions (
	functional_location_id INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	location_type VARCHAR(80) NOT NULL, 
	discipline VARCHAR(80) NOT NULL, 
	area VARCHAR(300) NOT NULL, 
	description TEXT NOT NULL, 
	parent_location_id INTEGER, 
	facility_workspace_id INTEGER, 
	geographic_workspace_id INTEGER, 
	system_id INTEGER, 
	subsystem_id INTEGER, 
	scope_id INTEGER, 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	document_references JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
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
	CONSTRAINT uq_asset_location_revision UNIQUE (tenant_id, functional_location_id, revision), 
	CONSTRAINT ck_asset_location_revision_state CHECK (revision>0 AND status IN ('DRAFT','APPROVED')), 
	CONSTRAINT ck_asset_location_independent CHECK (status<>'APPROVED' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_function_2e52bddcf5d6 FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_parent_location_id FOREIGN KEY(parent_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_facility_workspace_id FOREIGN KEY(facility_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_geograph_831b44a60e9c FOREIGN KEY(geographic_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_system_id FOREIGN KEY(system_id) REFERENCES completion_systems (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_subsystem_id FOREIGN KEY(subsystem_id) REFERENCES completion_subsystems (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_scope_id FOREIGN KEY(scope_id) REFERENCES scope_items (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_supersedes_id FOREIGN KEY(supersedes_id) REFERENCES asset_functional_location_versions (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_functional_location_versions_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_functional_location_versions_project_workspace_id ON asset_functional_location_versions (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_functional_location_versions_tenant_id ON asset_functional_location_versions (tenant_id);
-- O4A STATEMENT --
CREATE TABLE cmms_field_mappings (
	profile_id INTEGER NOT NULL, 
	entity VARCHAR(40) NOT NULL, 
	source_path VARCHAR(240) NOT NULL, 
	target_field VARCHAR(120) NOT NULL, 
	required BOOLEAN NOT NULL, 
	format VARCHAR(24) NOT NULL, 
	max_length INTEGER, 
	enum_values JSON NOT NULL, 
	uom VARCHAR(40), 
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
	CONSTRAINT uq_cmms_mapping_target UNIQUE (profile_id, entity, target_field), 
	CONSTRAINT ck_cmms_mapping_length CHECK (max_length IS NULL OR max_length > 0), 
	CONSTRAINT fk_o4a_cmms_field_mappings_profile_id FOREIGN KEY(profile_id) REFERENCES cmms_integration_profiles (id), 
	CONSTRAINT fk_o4a_cmms_field_mappings_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_cmms_field_mappings_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_field_mappings_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_field_mappings_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_field_mappings_profile_id ON cmms_field_mappings (profile_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_field_mappings_tenant_id ON cmms_field_mappings (tenant_id);
-- O4A STATEMENT --
CREATE TABLE cmms_handover_packages (
	code VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	profile_id INTEGER NOT NULL, 
	asset_ids JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	prepared_by INTEGER NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	latest_validation_id INTEGER, 
	readiness_assessment_id INTEGER, 
	frozen_snapshot JSON NOT NULL, 
	snapshot_hash VARCHAR(64) NOT NULL, 
	supersedes_id INTEGER, 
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
	CONSTRAINT uq_cmms_package_code UNIQUE (tenant_id, project_workspace_id, code), 
	CONSTRAINT ck_cmms_package_state CHECK (status IN ('DRAFT','VALIDATING','READY','APPROVED','EXPORTED','ADOPTED','REJECTED','SUPERSEDED')), 
	CONSTRAINT fk_o4a_cmms_handover_packages_profile_id FOREIGN KEY(profile_id) REFERENCES cmms_integration_profiles (id), 
	CONSTRAINT fk_o4a_cmms_handover_packages_prepared_by FOREIGN KEY(prepared_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_handover_packages_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	CONSTRAINT fk_o4a_cmms_handover_packages_supersedes_id FOREIGN KEY(supersedes_id) REFERENCES cmms_handover_packages (id), 
	CONSTRAINT fk_o4a_cmms_handover_packages_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_cmms_handover_packages_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_cmms_handover_packages_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_handover_packages_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_handover_packages_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_handover_packages_project_workspace_id ON cmms_handover_packages (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_handover_packages_tenant_id ON cmms_handover_packages (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_criticality_assessments (
	candidate_id INTEGER NOT NULL, 
	assessment_code VARCHAR(120) NOT NULL, 
	criteria_snapshot JSON NOT NULL, 
	scores JSON NOT NULL, 
	weighted_score NUMERIC(24, 8) NOT NULL, 
	band VARCHAR(80) NOT NULL, 
	document_references JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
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
	CONSTRAINT uq_asset_criticality_code UNIQUE (tenant_id, project_workspace_id, candidate_id, assessment_code), 
	CONSTRAINT ck_asset_criticality_state CHECK (status IN ('DRAFT','APPROVED')), 
	CONSTRAINT ck_asset_criticality_independent CHECK (status<>'APPROVED' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)), 
	CONSTRAINT fk_o4a_asset_criticality_assessments_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_criticality_assessments_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	CONSTRAINT fk_o4a_asset_criticality_assessments_supersedes_id FOREIGN KEY(supersedes_id) REFERENCES asset_criticality_assessments (id), 
	CONSTRAINT fk_o4a_asset_criticality_assessments_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_criticality_assessments_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_criticality_assessments_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_criticality_assessments_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_criticality_assessments_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_criticality_assessments_project_workspace_id ON asset_criticality_assessments (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_criticality_assessments_tenant_id ON asset_criticality_assessments (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_equipment (
	asset_code VARCHAR(120) NOT NULL, 
	code_key VARCHAR(120) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	asset_type VARCHAR(80) NOT NULL, 
	current_version_id INTEGER, 
	asset_class_id INTEGER NOT NULL, 
	functional_location_id INTEGER NOT NULL, 
	parent_asset_id INTEGER, 
	manufacturer VARCHAR(300) NOT NULL, 
	model VARCHAR(300) NOT NULL, 
	serial_number VARCHAR(160), 
	serial_key VARCHAR(160), 
	status VARCHAR(24) NOT NULL, 
	activated_candidate_id INTEGER NOT NULL, 
	activated_by INTEGER NOT NULL, 
	activated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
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
	CONSTRAINT uq_asset_equipment_code UNIQUE (tenant_id, project_workspace_id, code_key), 
	CONSTRAINT ck_asset_equipment_parent CHECK (parent_asset_id IS NULL OR parent_asset_id<>id), 
	CONSTRAINT ck_asset_equipment_state CHECK (status IN ('ACTIVE','INACTIVE','RETIRED')), 
	CONSTRAINT fk_o4a_asset_equipment_asset_class_id FOREIGN KEY(asset_class_id) REFERENCES asset_classes (id), 
	CONSTRAINT fk_o4a_asset_equipment_functional_location_id FOREIGN KEY(functional_location_id) REFERENCES asset_functional_locations (id), 
	CONSTRAINT fk_o4a_asset_equipment_parent_asset_id FOREIGN KEY(parent_asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_equipment_activated_candidate_id FOREIGN KEY(activated_candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_equipment_activated_by FOREIGN KEY(activated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_equipment_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_equipment_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_equipment_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_equipment_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_equipment_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_equipment_project_workspace_id ON asset_equipment (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_equipment_tenant_id ON asset_equipment (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_readiness_assessments (
	candidate_id INTEGER NOT NULL, 
	subject_version INTEGER NOT NULL, 
	subject_hash VARCHAR(64) NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	checks JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	evidence_hash VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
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
	CONSTRAINT fk_o4a_asset_readiness_assessments_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_readiness_assessments_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_readiness_assessments_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_readiness_assessments_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_readiness_assessments_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_readiness_assessments_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_readiness_assessments_candidate_id ON asset_readiness_assessments (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_readiness_assessments_project_workspace_id ON asset_readiness_assessments (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_readiness_assessments_tenant_id ON asset_readiness_assessments (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_technical_data (
	candidate_id INTEGER NOT NULL, 
	data_code VARCHAR(120) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	source_reference JSON, 
	document_references JSON NOT NULL, 
	adopted_by INTEGER, 
	adopted_at TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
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
	CONSTRAINT uq_asset_technical_code UNIQUE (tenant_id, project_workspace_id, candidate_id, data_code), 
	CONSTRAINT ck_asset_technical_state CHECK (status IN ('PROPOSED','ADOPTED','REJECTED')), 
	CONSTRAINT ck_asset_technical_independent_adoption CHECK (status<>'ADOPTED' OR (adopted_by IS NOT NULL AND adopted_at IS NOT NULL AND adopted_by<>created_by)), 
	CONSTRAINT fk_o4a_asset_technical_data_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_technical_data_adopted_by FOREIGN KEY(adopted_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	CONSTRAINT fk_o4a_asset_technical_data_supersedes_id FOREIGN KEY(supersedes_id) REFERENCES asset_technical_data (id), 
	CONSTRAINT fk_o4a_asset_technical_data_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_technical_data_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_technical_data_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_technical_data_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_technical_data_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_technical_data_project_workspace_id ON asset_technical_data (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_technical_data_tenant_id ON asset_technical_data (tenant_id);
-- O4A STATEMENT --
CREATE TABLE cmms_activation_decisions (
	package_id INTEGER NOT NULL, 
	package_version INTEGER NOT NULL, 
	package_snapshot_hash VARCHAR(64) NOT NULL, 
	profile_id INTEGER NOT NULL, 
	profile_hash VARCHAR(64) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	external_system_reference VARCHAR(300) NOT NULL, 
	decided_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	document_references JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	evidence_hash VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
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
	CONSTRAINT ck_cmms_activation_decision_state CHECK (status IN ('ADOPTED','REJECTED')), 
	UNIQUE (package_id), 
	CONSTRAINT fk_o4a_cmms_activation_decisions_package_id FOREIGN KEY(package_id) REFERENCES cmms_handover_packages (id), 
	CONSTRAINT fk_o4a_cmms_activation_decisions_profile_id FOREIGN KEY(profile_id) REFERENCES cmms_integration_profiles (id), 
	CONSTRAINT fk_o4a_cmms_activation_decisions_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_cmms_activation_decisions_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_cmms_activation_decisions_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_activation_decisions_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_activation_decisions_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_activation_decisions_project_workspace_id ON cmms_activation_decisions (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_activation_decisions_tenant_id ON cmms_activation_decisions (tenant_id);
-- O4A STATEMENT --
CREATE TABLE cmms_export_artifacts (
	package_id INTEGER NOT NULL, 
	package_version INTEGER NOT NULL, 
	snapshot_hash VARCHAR(64) NOT NULL, 
	media_type VARCHAR(80) NOT NULL, 
	filename VARCHAR(180) NOT NULL, 
	byte_count INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	manifest JSON NOT NULL, 
	content BYTEA NOT NULL, 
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
	CONSTRAINT ck_cmms_export_size CHECK (byte_count > 0 AND byte_count <= 5242880), 
	CONSTRAINT fk_o4a_cmms_export_artifacts_package_id FOREIGN KEY(package_id) REFERENCES cmms_handover_packages (id), 
	CONSTRAINT fk_o4a_cmms_export_artifacts_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_cmms_export_artifacts_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_cmms_export_artifacts_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_export_artifacts_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_export_artifacts_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_export_artifacts_package_id ON cmms_export_artifacts (package_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_export_artifacts_project_workspace_id ON cmms_export_artifacts (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_export_artifacts_tenant_id ON cmms_export_artifacts (tenant_id);
-- O4A STATEMENT --
CREATE TABLE cmms_handover_readiness_assessments (
	package_id INTEGER NOT NULL, 
	subject_version INTEGER NOT NULL, 
	subject_hash VARCHAR(64) NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	checks JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	evidence_hash VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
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
	CONSTRAINT fk_o4a_cmms_handover_readiness_assessments_package_id FOREIGN KEY(package_id) REFERENCES cmms_handover_packages (id), 
	CONSTRAINT fk_o4a_cmms_handover_readiness_assessments_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_cmms_handover_readiness_assessments_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_cmms_handover_readiness_assessments_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_handover_readiness_assessments_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_handover_readiness_assessments_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_handover_readiness_assessments_package_id ON cmms_handover_readiness_assessments (package_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_handover_readiness_assessments_project_workspace_id ON cmms_handover_readiness_assessments (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_handover_readiness_assessments_tenant_id ON cmms_handover_readiness_assessments (tenant_id);
-- O4A STATEMENT --
CREATE TABLE cmms_handover_validations (
	package_id INTEGER NOT NULL, 
	profile_id INTEGER NOT NULL, 
	profile_hash VARCHAR(64) NOT NULL, 
	mapping_hash VARCHAR(64) NOT NULL, 
	issues JSON NOT NULL, 
	subject_version INTEGER NOT NULL, 
	subject_hash VARCHAR(64) NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	checks JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	evidence_hash VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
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
	CONSTRAINT fk_o4a_cmms_handover_validations_package_id FOREIGN KEY(package_id) REFERENCES cmms_handover_packages (id), 
	CONSTRAINT fk_o4a_cmms_handover_validations_profile_id FOREIGN KEY(profile_id) REFERENCES cmms_integration_profiles (id), 
	CONSTRAINT fk_o4a_cmms_handover_validations_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_cmms_handover_validations_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_cmms_handover_validations_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_handover_validations_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_cmms_handover_validations_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_handover_validations_package_id ON cmms_handover_validations (package_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_handover_validations_project_workspace_id ON cmms_handover_validations (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_cmms_handover_validations_tenant_id ON cmms_handover_validations (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_attribute_values (
	technical_data_id INTEGER NOT NULL, 
	attribute_definition_id INTEGER NOT NULL, 
	attribute_code VARCHAR(120) NOT NULL, 
	data_type VARCHAR(32) NOT NULL, 
	value_json JSON NOT NULL, 
	unit_code VARCHAR(40), 
	effective_date DATE, 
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
	CONSTRAINT uq_asset_attribute_value UNIQUE (tenant_id, technical_data_id, attribute_code), 
	CONSTRAINT fk_o4a_asset_attribute_values_technical_data_id FOREIGN KEY(technical_data_id) REFERENCES asset_technical_data (id), 
	CONSTRAINT fk_o4a_asset_attribute_values_attribute_definition_id FOREIGN KEY(attribute_definition_id) REFERENCES asset_class_attribute_definitions (id), 
	CONSTRAINT fk_o4a_asset_attribute_values_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_attribute_values_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_attribute_values_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_attribute_values_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_attribute_values_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_attribute_values_project_workspace_id ON asset_attribute_values (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_attribute_values_tenant_id ON asset_attribute_values (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_boms (
	revision INTEGER NOT NULL, 
	components_json JSON NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_bom_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_bom_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_bom_version CHECK (version>0), 
	CONSTRAINT fk_o4a_asset_boms_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_boms_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_boms_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_boms_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_boms_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_boms_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_boms_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_boms_asset_id ON asset_boms (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_boms_candidate_id ON asset_boms (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_boms_project_workspace_id ON asset_boms (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_boms_tenant_id ON asset_boms (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_bom_candidate_version ON asset_boms (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_bom_equipment_version ON asset_boms (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_data_conflicts (
	candidate_id INTEGER NOT NULL, 
	attribute_code VARCHAR(120) NOT NULL, 
	proposed_data_id INTEGER NOT NULL, 
	existing_data_id INTEGER NOT NULL, 
	competing_values JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	resolution VARCHAR(24), 
	resolved_by INTEGER, 
	resolved_at TIMESTAMP WITHOUT TIME ZONE, 
	resolution_reason TEXT, 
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
	CONSTRAINT uq_asset_data_conflict UNIQUE (tenant_id, candidate_id, proposed_data_id, existing_data_id, attribute_code), 
	CONSTRAINT ck_asset_conflict_state CHECK (status IN ('OPEN','RESOLVED')), 
	CONSTRAINT ck_asset_conflict_resolution CHECK (status<>'RESOLVED' OR (resolution IN ('KEEP_EXISTING','ADOPT_PROPOSED') AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL)), 
	CONSTRAINT fk_o4a_asset_data_conflicts_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_data_conflicts_proposed_data_id FOREIGN KEY(proposed_data_id) REFERENCES asset_technical_data (id), 
	CONSTRAINT fk_o4a_asset_data_conflicts_existing_data_id FOREIGN KEY(existing_data_id) REFERENCES asset_technical_data (id), 
	CONSTRAINT fk_o4a_asset_data_conflicts_resolved_by FOREIGN KEY(resolved_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_data_conflicts_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_data_conflicts_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_data_conflicts_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_data_conflicts_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_data_conflicts_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_data_conflicts_project_workspace_id ON asset_data_conflicts (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_data_conflicts_tenant_id ON asset_data_conflicts (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_document_requirements (
	category VARCHAR(80) NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_document_requirement_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_document_requirement_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_document_requirement_version CHECK (version>0), 
	CONSTRAINT fk_o4a_asset_document_requirements_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_document_requirements_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_document_requirements_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_document_requirements_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_document_requirements_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_document_requirements_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_document_requirements_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_requirements_asset_id ON asset_document_requirements (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_requirements_candidate_id ON asset_document_requirements (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_requirements_project_workspace_id ON asset_document_requirements (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_requirements_tenant_id ON asset_document_requirements (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_document_requirement_candidate_version ON asset_document_requirements (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_document_requirement_equipment_version ON asset_document_requirements (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_maintenance_plan_templates (
	task_references JSON NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_plan_template_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_plan_template_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_plan_template_version CHECK (version>0), 
	CONSTRAINT ck_asset_plan_template_state CHECK (status IN ('DRAFT','APPROVED','READY_FOR_CMMS')), 
	CONSTRAINT ck_asset_plan_template_independent_approval CHECK (status='DRAFT' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)), 
	CONSTRAINT fk_o4a_asset_maintenance_plan_templates_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_plan_templates_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_maintenance_plan_templates_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_maintenance_plan_templates_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_maintenance_plan_templates_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_maintenance_plan_templates_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_plan_templates_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_plan_templates_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_plan_templates_asset_id ON asset_maintenance_plan_templates (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_plan_templates_candidate_id ON asset_maintenance_plan_templates (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_plan_templates_project_workspace_id ON asset_maintenance_plan_templates (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_plan_templates_tenant_id ON asset_maintenance_plan_templates (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_plan_template_candidate_version ON asset_maintenance_plan_templates (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_plan_template_equipment_version ON asset_maintenance_plan_templates (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_maintenance_strategies (
	strategy_code VARCHAR(120) NOT NULL, 
	class_reference JSON, 
	scope_reference JSON, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_maintenance_strategy_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_maintenance_strategy_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_maintenance_strategy_version CHECK (version>0), 
	CONSTRAINT ck_asset_maintenance_strategy_state CHECK (status IN ('DRAFT','APPROVED','READY_FOR_CMMS')), 
	CONSTRAINT ck_asset_maintenance_strategy_independent_approval CHECK (status='DRAFT' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)), 
	CONSTRAINT fk_o4a_asset_maintenance_strategies_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_strategies_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_maintenance_strategies_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_maintenance_strategies_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_maintenance_strategies_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_maintenance_strategies_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_strategies_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_strategies_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_strategies_asset_id ON asset_maintenance_strategies (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_strategies_candidate_id ON asset_maintenance_strategies (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_strategies_project_workspace_id ON asset_maintenance_strategies (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_strategies_tenant_id ON asset_maintenance_strategies (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_maintenance_strategy_candidate_version ON asset_maintenance_strategies (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_maintenance_strategy_equipment_version ON asset_maintenance_strategies (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_meter_definitions (
	meter_type VARCHAR(80) NOT NULL, 
	uom VARCHAR(40) NOT NULL, 
	measurement_basis VARCHAR(240) NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_meter_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_meter_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_meter_version CHECK (version>0), 
	CONSTRAINT fk_o4a_asset_meter_definitions_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_meter_definitions_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_meter_definitions_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_meter_definitions_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_meter_definitions_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_meter_definitions_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_meter_definitions_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_meter_definitions_asset_id ON asset_meter_definitions (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_meter_definitions_candidate_id ON asset_meter_definitions (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_meter_definitions_project_workspace_id ON asset_meter_definitions (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_meter_definitions_tenant_id ON asset_meter_definitions (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_meter_candidate_version ON asset_meter_definitions (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_meter_equipment_version ON asset_meter_definitions (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_operating_procedure_requirements (
	target_role_reference INTEGER NOT NULL, 
	vendor_id INTEGER, 
	required_date DATE NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	document_references JSON NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_operating_procedure_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_operating_procedure_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_operating_procedure_version CHECK (version>0), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_targ_30753d7e42c1 FOREIGN KEY(target_role_reference) REFERENCES security_roles (id), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_vendor_id FOREIGN KEY(vendor_id) REFERENCES procurement_vendors (id), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_proj_33342497fbf6 FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_operating_procedure_requirements_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_operating_procedure_requirements_asset_id ON asset_operating_procedure_requirements (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_operating_procedure_requirements_candidate_id ON asset_operating_procedure_requirements (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_operating_procedure_requirements_project_workspace_id ON asset_operating_procedure_requirements (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_operating_procedure_requirements_tenant_id ON asset_operating_procedure_requirements (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_operating_procedure_candidate_version ON asset_operating_procedure_requirements (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_operating_procedure_equipment_version ON asset_operating_procedure_requirements (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_source_mappings (
	candidate_id INTEGER NOT NULL, 
	asset_id INTEGER, 
	mapping_code VARCHAR(120) NOT NULL, 
	relationship VARCHAR(80) NOT NULL, 
	source_type VARCHAR(80) NOT NULL, 
	source_id INTEGER NOT NULL, 
	source_version INTEGER NOT NULL, 
	pinned_source_hash VARCHAR(64) NOT NULL, 
	source_reference JSON NOT NULL, 
	document_references JSON NOT NULL, 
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
	CONSTRAINT uq_asset_mapping_code UNIQUE (tenant_id, project_workspace_id, candidate_id, mapping_code), 
	CONSTRAINT uq_asset_mapping_source UNIQUE (tenant_id, candidate_id, source_type, source_id, source_version, relationship), 
	CONSTRAINT ck_asset_mapping_exact_pin CHECK (source_id>0 AND source_version>0), 
	CONSTRAINT fk_o4a_asset_source_mappings_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_source_mappings_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_source_mappings_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_source_mappings_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_source_mappings_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_source_mappings_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_source_mappings_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_source_mappings_project_workspace_id ON asset_source_mappings (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_source_mappings_tenant_id ON asset_source_mappings (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_spare_part_requirements (
	part_number VARCHAR(160) NOT NULL, 
	spare_type VARCHAR(80) NOT NULL, 
	critical BOOLEAN NOT NULL, 
	recommended_quantity NUMERIC(24, 8) NOT NULL, 
	uom VARCHAR(40) NOT NULL, 
	technical_references JSON NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_spare_requirement_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_spare_requirement_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_spare_requirement_version CHECK (version>0), 
	CONSTRAINT ck_asset_spare_recommended_quantity CHECK (recommended_quantity>0), 
	CONSTRAINT fk_o4a_asset_spare_part_requirements_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_spare_part_requirements_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_spare_part_requirements_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_spare_part_requirements_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_spare_part_requirements_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_spare_part_requirements_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_spare_part_requirements_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_part_requirements_asset_id ON asset_spare_part_requirements (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_part_requirements_candidate_id ON asset_spare_part_requirements (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_part_requirements_project_workspace_id ON asset_spare_part_requirements (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_part_requirements_tenant_id ON asset_spare_part_requirements (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_spare_requirement_candidate_version ON asset_spare_part_requirements (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_spare_requirement_equipment_version ON asset_spare_part_requirements (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_staffing_gaps (
	role_reference INTEGER NOT NULL, 
	required_capacity NUMERIC(24, 8) NOT NULL, 
	available_capacity NUMERIC(24, 8) NOT NULL, 
	capacity_uom VARCHAR(40) NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_staffing_gap_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_staffing_gap_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_staffing_gap_version CHECK (version>0), 
	CONSTRAINT ck_asset_staffing_capacity CHECK (required_capacity>=0 AND available_capacity>=0), 
	CONSTRAINT fk_o4a_asset_staffing_gaps_role_reference FOREIGN KEY(role_reference) REFERENCES security_roles (id), 
	CONSTRAINT fk_o4a_asset_staffing_gaps_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_staffing_gaps_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_staffing_gaps_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_staffing_gaps_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_staffing_gaps_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_staffing_gaps_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_staffing_gaps_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_staffing_gaps_asset_id ON asset_staffing_gaps (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_staffing_gaps_candidate_id ON asset_staffing_gaps (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_staffing_gaps_project_workspace_id ON asset_staffing_gaps (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_staffing_gaps_tenant_id ON asset_staffing_gaps (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_staffing_gap_candidate_version ON asset_staffing_gaps (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_staffing_gap_equipment_version ON asset_staffing_gaps (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_training_requirements (
	target_role_reference INTEGER NOT NULL, 
	vendor_id INTEGER, 
	required_date DATE NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_training_requirement_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_training_requirement_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_training_requirement_version CHECK (version>0), 
	CONSTRAINT fk_o4a_asset_training_requirements_target_role_reference FOREIGN KEY(target_role_reference) REFERENCES security_roles (id), 
	CONSTRAINT fk_o4a_asset_training_requirements_vendor_id FOREIGN KEY(vendor_id) REFERENCES procurement_vendors (id), 
	CONSTRAINT fk_o4a_asset_training_requirements_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_training_requirements_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_training_requirements_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_training_requirements_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_training_requirements_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_training_requirements_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_training_requirements_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_training_requirements_asset_id ON asset_training_requirements (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_training_requirements_candidate_id ON asset_training_requirements (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_training_requirements_project_workspace_id ON asset_training_requirements (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_training_requirements_tenant_id ON asset_training_requirements (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_training_requirement_candidate_version ON asset_training_requirements (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_training_requirement_equipment_version ON asset_training_requirements (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_versions (
	asset_id INTEGER NOT NULL, 
	candidate_id INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	approved_by INTEGER NOT NULL, 
	class_snapshot JSON NOT NULL, 
	technical_snapshot JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	identity_snapshot JSON NOT NULL, 
	assessment_reference JSON NOT NULL, 
	supersedes_id INTEGER, 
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
	CONSTRAINT uq_asset_version_revision UNIQUE (tenant_id, asset_id, revision), 
	CONSTRAINT ck_asset_version_state CHECK (revision>0 AND status='ACTIVE'), 
	CONSTRAINT fk_o4a_asset_versions_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	UNIQUE (candidate_id), 
	CONSTRAINT fk_o4a_asset_versions_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_versions_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	UNIQUE (supersedes_id), 
	CONSTRAINT fk_o4a_asset_versions_supersedes_id FOREIGN KEY(supersedes_id) REFERENCES asset_versions (id), 
	CONSTRAINT fk_o4a_asset_versions_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_versions_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_versions_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_versions_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_versions_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_versions_project_workspace_id ON asset_versions (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_versions_tenant_id ON asset_versions (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_warranties (
	vendor_id INTEGER NOT NULL, 
	start_basis VARCHAR(80) NOT NULL, 
	start_reference JSON, 
	start_date DATE, 
	end_date DATE, 
	duration_days INTEGER, 
	terms TEXT NOT NULL, 
	document_references JSON NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_warranty_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_warranty_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_warranty_version CHECK (version>0), 
	CONSTRAINT ck_asset_warranty_duration CHECK (duration_days IS NULL OR duration_days>0), 
	CONSTRAINT ck_asset_warranty_dates CHECK (end_date IS NULL OR start_date IS NULL OR end_date>=start_date), 
	CONSTRAINT fk_o4a_asset_warranties_vendor_id FOREIGN KEY(vendor_id) REFERENCES procurement_vendors (id), 
	CONSTRAINT fk_o4a_asset_warranties_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_warranties_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_warranties_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_warranties_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_warranties_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_warranties_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_warranties_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_warranties_asset_id ON asset_warranties (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_warranties_candidate_id ON asset_warranties (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_warranties_project_workspace_id ON asset_warranties (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_warranties_tenant_id ON asset_warranties (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_warranty_candidate_version ON asset_warranties (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_warranty_equipment_version ON asset_warranties (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE operations_readiness_assessments (
	asset_id INTEGER NOT NULL, 
	subject_version INTEGER NOT NULL, 
	subject_hash VARCHAR(64) NOT NULL, 
	observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	checks JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	evidence_hash VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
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
	CONSTRAINT fk_o4a_operations_readiness_assessments_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_operations_readiness_assessments_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_operations_readiness_assessments_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_operations_readiness_assessments_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_operations_readiness_assessments_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_operations_readiness_assessments_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_operations_readiness_assessments_asset_id ON operations_readiness_assessments (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_operations_readiness_assessments_project_workspace_id ON operations_readiness_assessments (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_operations_readiness_assessments_tenant_id ON operations_readiness_assessments (tenant_id);
-- O4A STATEMENT --
CREATE TABLE asset_document_mappings (
	requirement_id INTEGER NOT NULL, 
	document_reference JSON NOT NULL, 
	engineering_reference JSON, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_document_mapping_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_document_mapping_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_document_mapping_version CHECK (version>0), 
	CONSTRAINT fk_o4a_asset_document_mappings_requirement_id FOREIGN KEY(requirement_id) REFERENCES asset_document_requirements (id), 
	CONSTRAINT fk_o4a_asset_document_mappings_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_document_mappings_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_document_mappings_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_document_mappings_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_document_mappings_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_document_mappings_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_document_mappings_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_mappings_asset_id ON asset_document_mappings (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_mappings_candidate_id ON asset_document_mappings (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_mappings_project_workspace_id ON asset_document_mappings (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_mappings_requirement_id ON asset_document_mappings (requirement_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_document_mappings_tenant_id ON asset_document_mappings (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_document_mapping_candidate_version ON asset_document_mappings (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_document_mapping_equipment_version ON asset_document_mappings (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_maintenance_task_templates (
	strategy_id INTEGER NOT NULL, 
	strategy_reference JSON NOT NULL, 
	frequency_basis VARCHAR(80) NOT NULL, 
	frequency_interval NUMERIC(24, 8) NOT NULL, 
	time_uom VARCHAR(40) NOT NULL, 
	skill_role_reference INTEGER NOT NULL, 
	duration NUMERIC(24, 8) NOT NULL, 
	duration_uom VARCHAR(40) NOT NULL, 
	safety_procedure_references JSON NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_task_template_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_task_template_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_task_template_version CHECK (version>0), 
	CONSTRAINT ck_asset_task_template_state CHECK (status IN ('DRAFT','APPROVED','READY_FOR_CMMS')), 
	CONSTRAINT ck_asset_task_template_independent_approval CHECK (status='DRAFT' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)), 
	CONSTRAINT ck_asset_task_intervals CHECK (frequency_interval>0 AND duration>0), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_strategy_id FOREIGN KEY(strategy_id) REFERENCES asset_maintenance_strategies (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_skill_role_reference FOREIGN KEY(skill_role_reference) REFERENCES security_roles (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_approved_by FOREIGN KEY(approved_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_maintenance_task_templates_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_task_templates_asset_id ON asset_maintenance_task_templates (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_task_templates_candidate_id ON asset_maintenance_task_templates (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_task_templates_project_workspace_id ON asset_maintenance_task_templates (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_maintenance_task_templates_tenant_id ON asset_maintenance_task_templates (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_task_template_candidate_version ON asset_maintenance_task_templates (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_task_template_equipment_version ON asset_maintenance_task_templates (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_spare_mappings (
	requirement_id INTEGER NOT NULL, 
	material_item_id INTEGER NOT NULL, 
	material_reference JSON NOT NULL, 
	uom VARCHAR(40) NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_spare_mapping_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_spare_mapping_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_spare_mapping_version CHECK (version>0), 
	CONSTRAINT fk_o4a_asset_spare_mappings_requirement_id FOREIGN KEY(requirement_id) REFERENCES asset_spare_part_requirements (id), 
	CONSTRAINT fk_o4a_asset_spare_mappings_material_item_id FOREIGN KEY(material_item_id) REFERENCES procurement_material_items (id), 
	CONSTRAINT fk_o4a_asset_spare_mappings_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_spare_mappings_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_spare_mappings_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_spare_mappings_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_spare_mappings_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_spare_mappings_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_spare_mappings_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_mappings_asset_id ON asset_spare_mappings (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_mappings_candidate_id ON asset_spare_mappings (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_mappings_project_workspace_id ON asset_spare_mappings (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_mappings_requirement_id ON asset_spare_mappings (requirement_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_spare_mappings_tenant_id ON asset_spare_mappings (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_spare_mapping_candidate_version ON asset_spare_mappings (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_spare_mapping_equipment_version ON asset_spare_mappings (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE asset_training_evidence (
	requirement_id INTEGER NOT NULL, 
	target_role_reference INTEGER NOT NULL, 
	vendor_id INTEGER, 
	completed_date DATE NOT NULL, 
	evidence_status VARCHAR(80) NOT NULL, 
	document_references JSON NOT NULL, 
	code VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	applicability JSON NOT NULL, 
	subject_snapshot JSON NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	supersedes_id INTEGER, 
	status VARCHAR(24) NOT NULL, 
	candidate_id INTEGER, 
	asset_id INTEGER, 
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
	CONSTRAINT ck_asset_training_evidence_subject CHECK ((candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)), 
	CONSTRAINT ck_asset_training_evidence_effectivity CHECK (effective_to IS NULL OR effective_to>effective_from), 
	CONSTRAINT ck_asset_training_evidence_version CHECK (version>0), 
	CONSTRAINT fk_o4a_asset_training_evidence_requirement_id FOREIGN KEY(requirement_id) REFERENCES asset_training_requirements (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_target_role_reference FOREIGN KEY(target_role_reference) REFERENCES security_roles (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_vendor_id FOREIGN KEY(vendor_id) REFERENCES procurement_vendors (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_candidate_id FOREIGN KEY(candidate_id) REFERENCES asset_candidates (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_asset_training_evidence_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_asset_training_evidence_asset_id ON asset_training_evidence (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_training_evidence_candidate_id ON asset_training_evidence (candidate_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_training_evidence_project_workspace_id ON asset_training_evidence (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_asset_training_evidence_tenant_id ON asset_training_evidence (tenant_id);
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_training_evidence_candidate_version ON asset_training_evidence (tenant_id, project_workspace_id, candidate_id, code, version) WHERE candidate_id IS NOT NULL;
-- O4A STATEMENT --
CREATE UNIQUE INDEX uq_asset_training_evidence_equipment_version ON asset_training_evidence (tenant_id, project_workspace_id, asset_id, code, version) WHERE asset_id IS NOT NULL;
-- O4A STATEMENT --
CREATE TABLE operations_acceptance_preparations (
	asset_id INTEGER NOT NULL, 
	assessment_id INTEGER NOT NULL, 
	from_party VARCHAR(300) NOT NULL, 
	to_party VARCHAR(300) NOT NULL, 
	accepted_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	conditions JSON NOT NULL, 
	document_references JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	evidence_hash VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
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
	CONSTRAINT fk_o4a_operations_acceptance_preparations_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_operations_acceptance_preparations_assessment_id FOREIGN KEY(assessment_id) REFERENCES operations_readiness_assessments (id), 
	CONSTRAINT fk_o4a_operations_acceptance_preparations_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_operations_acceptance_preparations_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_operations_acceptance_preparations_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_operations_acceptance_preparations_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_operations_acceptance_preparations_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_operations_acceptance_preparations_asset_id ON operations_acceptance_preparations (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_operations_acceptance_preparations_project_workspace_id ON operations_acceptance_preparations (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_operations_acceptance_preparations_tenant_id ON operations_acceptance_preparations (tenant_id);
-- O4A STATEMENT --
CREATE TABLE operations_acceptances (
	asset_id INTEGER NOT NULL, 
	assessment_id INTEGER NOT NULL, 
	preparation_id INTEGER NOT NULL, 
	from_party VARCHAR(300) NOT NULL, 
	to_party VARCHAR(300) NOT NULL, 
	accepted_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	prepared_by INTEGER NOT NULL, 
	accepted_by INTEGER NOT NULL, 
	conditions JSON NOT NULL, 
	document_references JSON NOT NULL, 
	source_snapshot JSON NOT NULL, 
	evidence_hash VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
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
	CONSTRAINT ck_operations_acceptance_sod CHECK (prepared_by <> accepted_by), 
	CONSTRAINT fk_o4a_operations_acceptances_asset_id FOREIGN KEY(asset_id) REFERENCES asset_equipment (id), 
	CONSTRAINT fk_o4a_operations_acceptances_assessment_id FOREIGN KEY(assessment_id) REFERENCES operations_readiness_assessments (id), 
	UNIQUE (preparation_id), 
	CONSTRAINT fk_o4a_operations_acceptances_preparation_id FOREIGN KEY(preparation_id) REFERENCES operations_acceptance_preparations (id), 
	CONSTRAINT fk_o4a_operations_acceptances_prepared_by FOREIGN KEY(prepared_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_operations_acceptances_accepted_by FOREIGN KEY(accepted_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_operations_acceptances_project_workspace_id FOREIGN KEY(project_workspace_id) REFERENCES enterprise_workspaces (id), 
	CONSTRAINT fk_o4a_operations_acceptances_tenant_id FOREIGN KEY(tenant_id) REFERENCES tenants (id), 
	CONSTRAINT fk_o4a_operations_acceptances_created_by FOREIGN KEY(created_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_operations_acceptances_updated_by FOREIGN KEY(updated_by) REFERENCES user_accounts (id), 
	CONSTRAINT fk_o4a_operations_acceptances_configuration_id FOREIGN KEY(configuration_id) REFERENCES admin_configurations (id)
);
-- O4A STATEMENT --
CREATE INDEX ix_operations_acceptances_asset_id ON operations_acceptances (asset_id);
-- O4A STATEMENT --
CREATE INDEX ix_operations_acceptances_project_workspace_id ON operations_acceptances (project_workspace_id);
-- O4A STATEMENT --
CREATE INDEX ix_operations_acceptances_tenant_id ON operations_acceptances (tenant_id);
-- O4A STATEMENT --
ALTER TABLE asset_candidates ADD CONSTRAINT fk_o4a_asset_candidates_activated_asset_id FOREIGN KEY(activated_asset_id) REFERENCES asset_equipment (id);
-- O4A STATEMENT --
ALTER TABLE asset_candidates ADD CONSTRAINT fk_o4a_asset_candidates_parent_asset_id FOREIGN KEY(parent_asset_id) REFERENCES asset_equipment (id);
-- O4A STATEMENT --
ALTER TABLE asset_candidates ADD CONSTRAINT fk_o4a_asset_candidates_successor_of_asset_id FOREIGN KEY(successor_of_asset_id) REFERENCES asset_equipment (id);
-- O4A STATEMENT --
ALTER TABLE asset_equipment ADD CONSTRAINT fk_o4a_asset_equipment_current_version_id FOREIGN KEY(current_version_id) REFERENCES asset_versions (id);
-- O4A STATEMENT --
ALTER TABLE asset_functional_locations ADD CONSTRAINT fk_o4a_asset_functional_locations_current_version_id FOREIGN KEY(current_version_id) REFERENCES asset_functional_location_versions (id);
-- O4A STATEMENT --
ALTER TABLE cmms_handover_packages ADD CONSTRAINT fk_o4a_cmms_handover_packages_latest_validation_id FOREIGN KEY(latest_validation_id) REFERENCES cmms_handover_validations (id);
-- O4A STATEMENT --
ALTER TABLE cmms_handover_packages ADD CONSTRAINT fk_o4a_cmms_handover_packages_readiness_assessment_id FOREIGN KEY(readiness_assessment_id) REFERENCES cmms_handover_readiness_assessments (id);
-- O4A STATEMENT --
CREATE FUNCTION o4a_record_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE payload jsonb; previous jsonb; ref record; parent jsonb; identity text;
        workspace integer; old_state text; new_state text; initialization boolean; allowed text[];
BEGIN
  IF TG_OP='DELETE' THEN RAISE EXCEPTION 'O4A history cannot be deleted'; END IF;
  payload := to_jsonb(NEW); workspace := (payload->>'project_workspace_id')::integer;
  PERFORM 1 FROM tenants WHERE id=NEW.tenant_id FOR UPDATE;
  IF NEW.version<1 OR NEW.source_hash !~ '^[a-f0-9]{64}$'
    OR NEW.configuration_hash !~ '^[a-f0-9]{64}$' THEN
    RAISE EXCEPTION 'O4A positive version and exact hashes required';
  END IF;
  IF workspace IS NOT NULL AND NOT EXISTS (SELECT 1 FROM enterprise_workspaces w
    WHERE w.id=workspace AND w.tenant_id=NEW.tenant_id AND w.workspace_type_code='project') THEN
    RAISE EXCEPTION 'O4A canonical project scope mismatch';
  END IF;
  IF TG_OP='UPDATE' THEN
    previous := to_jsonb(OLD); old_state := previous->>'status'; new_state := payload->>'status';
    IF (payload-ARRAY['version','updated_by','updated_at','source_hash','status','current_version_id'])
      IS DISTINCT FROM (previous-ARRAY['version','updated_by','updated_at','source_hash','status','current_version_id'])
      AND (payload->>'tenant_id' IS DISTINCT FROM previous->>'tenant_id'
        OR payload->>'project_workspace_id' IS DISTINCT FROM previous->>'project_workspace_id'
        OR payload->>'id' IS DISTINCT FROM previous->>'id'
        OR payload->>'created_by' IS DISTINCT FROM previous->>'created_by'
        OR payload->>'created_at' IS DISTINCT FROM previous->>'created_at'
        OR payload->>'configuration_id' IS DISTINCT FROM previous->>'configuration_id'
        OR payload->>'configuration_hash' IS DISTINCT FROM previous->>'configuration_hash') THEN
      RAISE EXCEPTION 'O4A canonical identity and configuration pins are immutable';
    END IF;
    IF TG_ARGV[0]='*' THEN RAISE EXCEPTION 'O4A append-only fact is immutable'; END IF;
    IF old_state=ANY(string_to_array(TG_ARGV[1],','))
      AND NOT (TG_TABLE_NAME='asset_maintenance_plan_templates' AND old_state='APPROVED' AND new_state='READY_FOR_CMMS') THEN
      RAISE EXCEPTION 'O4A terminal fact is immutable';
    END IF;
    initialization := TG_TABLE_NAME IN ('asset_equipment','asset_functional_locations')
      AND previous->>'current_version_id' IS NULL AND payload->>'current_version_id' IS NOT NULL
      AND NEW.version=OLD.version;
    IF initialization THEN
      IF payload-ARRAY['current_version_id','source_hash'] IS DISTINCT FROM previous-ARRAY['current_version_id','source_hash'] THEN
        RAISE EXCEPTION 'O4A first stable pointer initialization only';
      END IF;
    ELSIF NEW.version<>OLD.version+1 THEN RAISE EXCEPTION 'O4A consecutive version required'; END IF;
    IF TG_TABLE_NAME IN ('asset_equipment','asset_functional_locations') THEN
      IF payload->>'code_key' IS DISTINCT FROM previous->>'code_key'
        OR payload->>'asset_code' IS DISTINCT FROM previous->>'asset_code'
        OR payload->>'location_code' IS DISTINCT FROM previous->>'location_code' THEN
        RAISE EXCEPTION 'O4A stable public code is immutable';
      END IF;
      IF payload->>'current_version_id' IS NOT DISTINCT FROM previous->>'current_version_id' THEN
        RAISE EXCEPTION 'O4A stable identity requires a new version pointer';
      END IF;
    END IF;
    IF TG_TABLE_NAME='asset_candidates' AND old_state='VALIDATED' AND
      payload-ARRAY['status','activated_asset_id','version','source_hash','updated_by','updated_at']
      IS DISTINCT FROM previous-ARRAY['status','activated_asset_id','version','source_hash','updated_by','updated_at'] THEN
      RAISE EXCEPTION 'O4A validated candidate is frozen except explicit activation';
    END IF;
    IF TG_TABLE_NAME='asset_maintenance_plan_templates' AND old_state='APPROVED' AND
      payload-ARRAY['status','version','source_hash','updated_by','updated_at']
      IS DISTINCT FROM previous-ARRAY['status','version','source_hash','updated_by','updated_at'] THEN
      RAISE EXCEPTION 'O4A maintenance ready transition is status only';
    END IF;
    IF old_state IS DISTINCT FROM new_state THEN
      IF (TG_TABLE_NAME='asset_candidates' AND NOT ((old_state='DRAFT' AND new_state='SUBMITTED')
        OR (old_state='SUBMITTED' AND new_state='VALIDATED') OR (old_state='VALIDATED' AND new_state='ACTIVATED')))
        OR (TG_TABLE_NAME IN ('asset_functional_locations','asset_functional_location_versions','asset_criticality_assessments',
          'asset_maintenance_strategies','asset_maintenance_task_templates') AND NOT (old_state='DRAFT' AND new_state='APPROVED'))
        OR (TG_TABLE_NAME='asset_maintenance_plan_templates' AND NOT ((old_state='DRAFT' AND new_state='APPROVED')
          OR (old_state='APPROVED' AND new_state='READY_FOR_CMMS')))
        OR (TG_TABLE_NAME IN ('asset_classes','cmms_integration_profiles') AND NOT (old_state='DRAFT' AND new_state='PUBLISHED'))
        OR (TG_TABLE_NAME='asset_technical_data' AND NOT (old_state='PROPOSED' AND new_state IN ('ADOPTED','REJECTED')))
        OR (TG_TABLE_NAME='asset_data_conflicts' AND NOT (old_state='OPEN' AND new_state='RESOLVED')) THEN
        RAISE EXCEPTION 'O4A invalid explicit state transition';
      END IF;
    END IF;
    IF TG_TABLE_NAME='cmms_handover_packages' THEN
      IF NOT ((old_state='DRAFT' AND new_state='VALIDATING') OR (old_state='VALIDATING' AND new_state='READY')
        OR (old_state='READY' AND new_state='APPROVED') OR (old_state='APPROVED' AND new_state IN ('EXPORTED','ADOPTED','REJECTED','SUPERSEDED'))
        OR (old_state='EXPORTED' AND new_state IN ('ADOPTED','REJECTED','SUPERSEDED'))
        OR (old_state IN ('ADOPTED','REJECTED') AND new_state='SUPERSEDED')
        OR (old_state=new_state AND old_state IN ('DRAFT','VALIDATING'))) THEN
        RAISE EXCEPTION 'O4A invalid CMMS package workflow transition';
      END IF;
      IF old_state NOT IN ('DRAFT','VALIDATING') THEN
        allowed := ARRAY['status','version','source_hash','updated_by','updated_at'];
        IF old_state='READY' AND new_state='APPROVED' THEN
          allowed := allowed || ARRAY['approved_by','approved_at','readiness_assessment_id'];
        END IF;
        IF payload-allowed IS DISTINCT FROM previous-allowed THEN
          RAISE EXCEPTION 'O4A frozen CMMS snapshot cannot be rewritten';
        END IF;
      END IF;
    END IF;
    IF payload-ARRAY['id','source_hash','version','status','created_at','updated_at','updated_by',
      'approved_by','approved_at','submitted_by','submitted_at','reviewed_by','reviewed_at',
      'verified_by','verified_at','issued_by','issued_at','closed_by','closed_at']
      IS DISTINCT FROM previous-ARRAY['id','source_hash','version','status','created_at','updated_at','updated_by',
      'approved_by','approved_at','submitted_by','submitted_at','reviewed_by','reviewed_at',
      'verified_by','verified_at','issued_by','issued_at','closed_by','closed_at']
      AND NEW.source_hash=OLD.source_hash THEN RAISE EXCEPTION 'O4A changed content requires a new source hash'; END IF;
  END IF;
  FOR ref IN
    SELECT c.confrelid::regclass AS target, a.attname AS local_column, p.attname AS parent_column
    FROM pg_constraint c JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=c.conkey[1]
    JOIN pg_attribute p ON p.attrelid=c.confrelid AND p.attnum=c.confkey[1]
    WHERE c.conrelid=TG_RELID AND c.contype='f' AND cardinality(c.conkey)=1
  LOOP
    identity := payload->>ref.local_column;
    IF identity IS NOT NULL THEN
      EXECUTE format('SELECT to_jsonb(p) FROM %s p WHERE %I=$1::integer',ref.target,ref.parent_column) INTO parent USING identity;
      IF parent IS NULL THEN RAISE EXCEPTION 'O4A canonical parent missing'; END IF;
      IF (parent ? 'tenant_id' AND (parent->>'tenant_id')::integer<>NEW.tenant_id)
        OR (parent->>'project_workspace_id' IS NOT NULL AND (parent->>'project_workspace_id')::integer IS DISTINCT FROM workspace) THEN
        RAISE EXCEPTION 'O4A parent tenant or workspace mismatch';
      END IF;
      IF ref.local_column='configuration_id' AND (parent->>'kind' IS DISTINCT FROM 'asset_information_profile'
        OR parent->>'content_hash' IS DISTINCT FROM NEW.configuration_hash
        OR (parent->>'status' IS DISTINCT FROM 'published' AND NOT COALESCE(
          TG_TABLE_NAME='asset_history' AND parent->>'status'='draft'
          AND payload->>'entity_type'='AdminConfiguration'
          AND (payload->>'entity_id')::integer=NEW.configuration_id
          AND workspace IS NULL
          AND (payload->>'entity_version')::integer=(parent->>'version')::integer
          AND payload->>'new_state'='draft'
          AND payload->>'event_type' IN ('PROFILE_CREATED','PROFILE_UPDATED','PROFILE_SUCCESSOR_CREATED'), false))) THEN
        RAISE EXCEPTION 'O4A published governance profile pin invalid';
      END IF;
    END IF;
  END LOOP;
  IF TG_TABLE_NAME IN ('asset_maintenance_strategies','asset_maintenance_task_templates','asset_maintenance_plan_templates')
    AND payload->>'status' IN ('APPROVED','READY_FOR_CMMS')
    AND (payload->>'approved_by' IS NULL OR payload->>'approved_at' IS NULL OR payload->>'approved_by'=payload->>'created_by') THEN
    RAISE EXCEPTION 'O4A independent maintenance approval required';
  END IF;
  IF TG_TABLE_NAME='cmms_handover_packages' AND payload->>'status' IN ('APPROVED','EXPORTED','ADOPTED','REJECTED','SUPERSEDED')
    AND (payload->>'approved_by' IS NULL OR payload->>'approved_at' IS NULL OR payload->>'approved_by'=payload->>'prepared_by') THEN
    RAISE EXCEPTION 'O4A independent package approval required';
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_parent_draft_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent_status text; parent_tenant integer; parent_identity integer;
BEGIN
  IF TG_TABLE_NAME='asset_class_attribute_definitions' THEN
    SELECT status,tenant_id INTO parent_status,parent_tenant FROM asset_classes WHERE id=NEW.asset_class_id FOR UPDATE;
  ELSE
    SELECT status,tenant_id INTO parent_status,parent_tenant FROM cmms_integration_profiles WHERE id=NEW.profile_id FOR UPDATE;
  END IF;
  IF parent_status IS DISTINCT FROM 'DRAFT' OR parent_tenant IS DISTINCT FROM NEW.tenant_id THEN
    RAISE EXCEPTION 'O4A published parent definitions are frozen';
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_hierarchy_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent_identity integer; chain integer[] := ARRAY[NEW.id]; parent_row jsonb; parent_field text;
BEGIN
  parent_field := CASE TG_TABLE_NAME WHEN 'asset_equipment' THEN 'parent_asset_id' ELSE 'parent_location_id' END;
  parent_identity := (to_jsonb(NEW)->>parent_field)::integer;
  WHILE parent_identity IS NOT NULL LOOP
    IF parent_identity=ANY(chain) THEN RAISE EXCEPTION 'O4A hierarchy cycle'; END IF;
    chain := array_append(chain,parent_identity);
    EXECUTE format('SELECT to_jsonb(p) FROM %I p WHERE id=$1 AND tenant_id=$2 AND project_workspace_id=$3',TG_TABLE_NAME)
      INTO parent_row USING parent_identity,NEW.tenant_id,NEW.project_workspace_id;
    IF parent_row IS NULL THEN RAISE EXCEPTION 'O4A hierarchy parent scope mismatch'; END IF;
    parent_identity := (parent_row->>parent_field)::integer;
  END LOOP;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_stable_pointer_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE version_row jsonb; previous jsonb; field text; k text; payload jsonb;
BEGIN
  payload := to_jsonb(NEW);
  IF NEW.current_version_id IS NULL THEN
    IF TG_OP='UPDATE' AND OLD.current_version_id IS NOT NULL THEN
      RAISE EXCEPTION 'O4A stable version pointer cannot be cleared';
    END IF;
    IF TG_TABLE_NAME='asset_functional_locations' AND NEW.status='APPROVED' THEN
      RAISE EXCEPTION 'O4A approved location requires an approved version';
    END IF;
    RETURN NEW;
  END IF;
  IF TG_TABLE_NAME='asset_equipment' THEN
    SELECT to_jsonb(v) INTO version_row FROM asset_versions v WHERE id=NEW.current_version_id;
    field := 'asset_id';
  ELSE
    SELECT to_jsonb(v) INTO version_row FROM asset_functional_location_versions v WHERE id=NEW.current_version_id;
    field := 'functional_location_id';
  END IF;
  IF version_row IS NULL OR (version_row->>field)::integer<>NEW.id
    OR (version_row->>'tenant_id')::integer<>NEW.tenant_id
    OR (version_row->>'project_workspace_id')::integer<>NEW.project_workspace_id THEN
    RAISE EXCEPTION 'O4A stable pointer version subject mismatch';
  END IF;
  IF TG_OP='UPDATE' THEN
    previous := to_jsonb(OLD);
    IF previous->>'current_version_id' IS NOT NULL THEN
      IF version_row->>'supersedes_id' IS DISTINCT FROM previous->>'current_version_id' THEN
        RAISE EXCEPTION 'O4A exact successor version pointer required';
      END IF;
    ELSIF (version_row->>'revision')::integer<>1 THEN RAISE EXCEPTION 'O4A initial version must be first'; END IF;
  ELSIF (version_row->>'revision')::integer<>1 THEN RAISE EXCEPTION 'O4A initial version must be first'; END IF;
  IF TG_TABLE_NAME='asset_equipment' THEN
    IF (version_row->>'candidate_id')::integer<>NEW.activated_candidate_id THEN
      RAISE EXCEPTION 'O4A current candidate and asset version mismatch';
    END IF;
    FOREACH k IN ARRAY ARRAY['asset_code','code_key','title','asset_type','asset_class_id','functional_location_id',
      'parent_asset_id','manufacturer','model','serial_number','serial_key','activated_candidate_id','activated_by'] LOOP
      IF payload->>k IS DISTINCT FROM version_row->'identity_snapshot'->>k THEN
        RAISE EXCEPTION 'O4A equipment metadata differs from its frozen version';
      END IF;
    END LOOP;
    IF (version_row->'identity_snapshot'->>'activated_at')::timestamp IS DISTINCT FROM NEW.activated_at THEN
      RAISE EXCEPTION 'O4A activation time differs from its frozen version';
    END IF;
  ELSE
    IF version_row->>'status'<>'APPROVED' THEN RAISE EXCEPTION 'O4A approved location version required'; END IF;
    FOREACH k IN ARRAY ARRAY['title','location_type','discipline','area','parent_location_id','facility_workspace_id','geographic_workspace_id','system_id','subsystem_id','scope_id'] LOOP
      IF payload->>k IS DISTINCT FROM version_row->>k THEN
        RAISE EXCEPTION 'O4A location metadata differs from its approved version';
      END IF;
    END LOOP;
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_foundation_stream_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE previous jsonb; successor_exists boolean; payload jsonb;
BEGIN
  payload := to_jsonb(NEW);
  IF NEW.supersedes_id IS NULL THEN
    IF NEW.version<>1 THEN RAISE EXCEPTION 'O4A first foundation version must be one'; END IF;
  ELSE
    EXECUTE format('SELECT to_jsonb(p) FROM %I p WHERE id=$1',TG_TABLE_NAME) INTO previous USING NEW.supersedes_id;
    IF previous IS NULL OR (previous->>'tenant_id')::integer<>NEW.tenant_id
      OR (previous->>'project_workspace_id')::integer<>NEW.project_workspace_id
      OR previous->>'candidate_id' IS DISTINCT FROM payload->>'candidate_id'
      OR previous->>'asset_id' IS DISTINCT FROM payload->>'asset_id'
      OR previous->>'code'<>NEW.code OR (previous->>'version')::integer+1<>NEW.version THEN
      RAISE EXCEPTION 'O4A exact same-subject foundation successor required';
    END IF;
    EXECUTE format('SELECT EXISTS (SELECT 1 FROM %I p WHERE supersedes_id=$1)',TG_TABLE_NAME)
      INTO successor_exists USING NEW.supersedes_id;
    IF successor_exists THEN RAISE EXCEPTION 'O4A foundation successor already exists'; END IF;
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_version_stream_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE previous jsonb; payload jsonb; identity_field text; revision_field text;
BEGIN
  payload := to_jsonb(NEW);
  identity_field := CASE TG_TABLE_NAME WHEN 'asset_versions' THEN 'asset_id'
    WHEN 'asset_functional_location_versions' THEN 'functional_location_id'
    WHEN 'asset_classes' THEN 'class_code' ELSE 'code' END;
  revision_field := 'revision';
  IF NEW.supersedes_id IS NULL THEN
    IF NEW.revision<>1 THEN RAISE EXCEPTION 'O4A first revision must be one'; END IF;
  ELSE
    EXECUTE format('SELECT to_jsonb(p) FROM %I p WHERE id=$1',TG_TABLE_NAME) INTO previous USING NEW.supersedes_id;
    IF previous IS NULL OR (previous->>'tenant_id')::integer<>NEW.tenant_id
      OR previous->>'project_workspace_id' IS DISTINCT FROM payload->>'project_workspace_id'
      OR previous->>identity_field IS DISTINCT FROM payload->>identity_field
      OR (previous->>'revision')::integer+1<>NEW.revision THEN
      RAISE EXCEPTION 'O4A exact same-identity revision successor required';
    END IF;
    IF payload ? 'effective_at' AND (payload->>'effective_at')::timestamp<(previous->>'effective_at')::timestamp THEN
      RAISE EXCEPTION 'O4A successor effectivity cannot precede its predecessor';
    END IF;
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_source_mapping_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE target text; native jsonb; candidate asset_candidates%ROWTYPE; role_allowed boolean;
BEGIN
  SELECT * INTO candidate FROM asset_candidates WHERE id=NEW.candidate_id;
  IF candidate.status NOT IN ('DRAFT','SUBMITTED') OR NOT candidate.source_references::jsonb @> jsonb_build_array(NEW.source_reference::jsonb) THEN
    RAISE EXCEPTION 'O4A explicit editable candidate source mapping required';
  END IF;
  IF NEW.source_reference::jsonb IS DISTINCT FROM jsonb_build_object('source_type',NEW.source_type,
    'source_id',NEW.source_id,'source_version',NEW.source_version,'source_hash',NEW.pinned_source_hash) THEN
    RAISE EXCEPTION 'O4A exact mapping pin fields mismatch';
  END IF;
  role_allowed := CASE NEW.relationship
    WHEN 'ENGINEERING' THEN NEW.source_type IN ('ENGINEERING_MAPPING','ENGINEERING_REVISION','IFC_RELEASE','SCOPE_BIM_OBJECT')
    WHEN 'PROCUREMENT' THEN NEW.source_type IN ('MATERIAL_ITEM','MATERIAL_REQUIREMENT','PROCUREMENT_PO')
    WHEN 'SYSTEM' THEN NEW.source_type IN ('SYSTEM_TARGET','SUBSYSTEM')
    WHEN 'TURNOVER' THEN NEW.source_type='TURNOVER_ACCEPTANCE'
    WHEN 'TAG' THEN NEW.source_type IN ('SCOPE_BIM_OBJECT','FIELD_EQUIPMENT_REFERENCE','MATERIAL_ITEM')
    WHEN 'SCOPE' THEN NEW.source_type='SCOPE' ELSE false END;
  IF NOT role_allowed THEN RAISE EXCEPTION 'O4A revision evidence is not a tag identity'; END IF;
  target := CASE NEW.source_type WHEN 'ENGINEERING_MAPPING' THEN 'engineering_mappings'
    WHEN 'ENGINEERING_REVISION' THEN 'engineering_revisions' WHEN 'IFC_RELEASE' THEN 'engineering_releases'
    WHEN 'SCOPE_BIM_OBJECT' THEN 'scope_bim_objects' WHEN 'FIELD_EQUIPMENT_REFERENCE' THEN 'field_equipment_references'
    WHEN 'MATERIAL_ITEM' THEN 'procurement_material_items' WHEN 'MATERIAL_REQUIREMENT' THEN 'procurement_material_requirements'
    WHEN 'PROCUREMENT_PO' THEN 'procurement_purchase_orders' WHEN 'SYSTEM_TARGET' THEN 'completion_systems'
    WHEN 'SUBSYSTEM' THEN 'completion_subsystems' WHEN 'TURNOVER_ACCEPTANCE' THEN 'turnover_acceptances'
    WHEN 'SCOPE' THEN 'scope_items' ELSE NULL END;
  IF target IS NULL THEN RAISE EXCEPTION 'O4A typed native source required'; END IF;
  EXECUTE format('SELECT to_jsonb(s) FROM %I s WHERE id=$1',target) INTO native USING NEW.source_id;
  IF native IS NULL OR (native->>'tenant_id')::integer<>NEW.tenant_id
    OR (native->>'project_workspace_id')::integer<>NEW.project_workspace_id
    OR (native->>'version')::integer<>NEW.source_version THEN
    RAISE EXCEPTION 'O4A native source identity version or scope mismatch';
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_activation_version_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE candidate asset_candidates%ROWTYPE; classification asset_classes%ROWTYPE;
        assessment asset_readiness_assessments%ROWTYPE; snapshot jsonb;
BEGIN
  SELECT * INTO candidate FROM asset_candidates WHERE id=NEW.candidate_id;
  SELECT * INTO classification FROM asset_classes WHERE id=candidate.asset_class_id;
  SELECT * INTO assessment FROM asset_readiness_assessments WHERE id=(NEW.assessment_reference->>'id')::integer;
  snapshot := NEW.source_snapshot::jsonb;
  IF candidate.status<>'VALIDATED' OR candidate.created_by=NEW.approved_by
    OR candidate.submitted_by=NEW.approved_by OR NEW.created_by<>NEW.approved_by THEN
    RAISE EXCEPTION 'O4A independently validated explicit activation required';
  END IF;
  IF classification.status<>'PUBLISHED'
    OR (NEW.class_snapshot->'class'->>'id')::integer IS DISTINCT FROM classification.id
    OR (NEW.class_snapshot->'class'->>'version')::integer IS DISTINCT FROM classification.version
    OR NEW.class_snapshot->'class'->>'source_hash' IS DISTINCT FROM classification.source_hash THEN
    RAISE EXCEPTION 'O4A published frozen class version pin required';
  END IF;
  IF assessment.id IS NULL OR assessment.candidate_id<>candidate.id OR assessment.state<>'READY'
    OR assessment.tenant_id<>NEW.tenant_id OR assessment.project_workspace_id<>NEW.project_workspace_id
    OR assessment.subject_version<>candidate.version OR assessment.subject_hash<>candidate.source_hash
    OR (NEW.assessment_reference->>'version')::integer IS DISTINCT FROM assessment.version
    OR NEW.assessment_reference->>'source_hash' IS DISTINCT FROM assessment.source_hash THEN
    RAISE EXCEPTION 'O4A persisted exact READY assessment required';
  END IF;
  IF (snapshot->'candidate'->>'id')::integer IS DISTINCT FROM candidate.id
    OR (snapshot->'candidate'->>'version')::integer IS DISTINCT FROM candidate.version
    OR snapshot->'candidate'->>'source_hash' IS DISTINCT FROM candidate.source_hash
    OR (snapshot->>'adopted_candidate_id')::integer IS DISTINCT FROM candidate.id
    OR snapshot->'adopted_foundation' IS DISTINCT FROM snapshot->'foundation'
    OR NEW.technical_snapshot::jsonb IS DISTINCT FROM snapshot->'technical' THEN
    RAISE EXCEPTION 'O4A explicit owner adoption snapshot required';
  END IF;
  IF NEW.revision>1 AND candidate.successor_of_asset_id IS DISTINCT FROM NEW.asset_id THEN
    RAISE EXCEPTION 'O4A successor proposal must target the existing stable asset';
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_asset_activation_complete() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE equipment asset_equipment%ROWTYPE; candidate asset_candidates%ROWTYPE; version_row asset_versions%ROWTYPE;
BEGIN
  SELECT * INTO equipment FROM asset_equipment WHERE id=NEW.id;
  SELECT * INTO version_row FROM asset_versions WHERE id=equipment.current_version_id;
  SELECT * INTO candidate FROM asset_candidates WHERE id=equipment.activated_candidate_id;
  IF equipment.current_version_id IS NULL OR version_row.id IS NULL OR candidate.status<>'ACTIVATED'
    OR candidate.activated_asset_id IS DISTINCT FROM equipment.id
    OR version_row.asset_id<>equipment.id OR version_row.candidate_id<>candidate.id
    OR version_row.approved_by<>equipment.activated_by OR candidate.created_by=equipment.activated_by
    OR candidate.submitted_by=equipment.activated_by THEN
    RAISE EXCEPTION 'O4A incomplete or automatic asset activation cannot commit';
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_child_candidate_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE identity integer; candidate_status text; data_row jsonb; existing_row jsonb;
BEGIN
  IF TG_TABLE_NAME='asset_attribute_values' THEN
    SELECT to_jsonb(d) INTO data_row FROM asset_technical_data d WHERE id=NEW.technical_data_id;
    identity := (data_row->>'candidate_id')::integer;
    IF data_row->>'status'<>'PROPOSED' THEN RAISE EXCEPTION 'O4A adopted technical values are frozen'; END IF;
    IF NOT EXISTS (SELECT 1 FROM asset_class_attribute_definitions a JOIN asset_candidates c ON c.asset_class_id=a.asset_class_id
      WHERE a.id=NEW.attribute_definition_id AND c.id=identity AND a.attribute_code=NEW.attribute_code AND a.data_type=NEW.data_type) THEN
      RAISE EXCEPTION 'O4A attribute definition must match the candidate class';
    END IF;
  ELSE identity := NEW.candidate_id; END IF;
  SELECT status INTO candidate_status FROM asset_candidates WHERE id=identity;
  IF candidate_status NOT IN ('DRAFT','SUBMITTED') THEN RAISE EXCEPTION 'O4A accepted candidate preparation facts are frozen'; END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE FUNCTION o4a_location_reference_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE native enterprise_workspaces%ROWTYPE; at_time timestamp := clock_timestamp() AT TIME ZONE 'UTC'; identity integer; field text;
BEGIN
  FOREACH field IN ARRAY ARRAY['facility_workspace_id','geographic_workspace_id'] LOOP
    identity := (to_jsonb(NEW)->>field)::integer;
    IF identity IS NOT NULL THEN
      SELECT * INTO native FROM enterprise_workspaces WHERE id=identity AND tenant_id=NEW.tenant_id;
      IF native.id IS NULL OR lower(native.status)<>'active'
        OR (field='facility_workspace_id' AND native.workspace_type_code<>'facility')
        OR (field='geographic_workspace_id' AND native.workspace_type_code NOT IN ('region','district','site','linear-asset')) THEN
        RAISE EXCEPTION 'O4A canonical active location master type required';
      END IF;
      IF NOT EXISTS (SELECT 1 FROM enterprise_workspace_links l WHERE l.tenant_id=NEW.tenant_id
        AND l.source_workspace_id=NEW.project_workspace_id AND l.target_workspace_id=identity
        AND l.relationship_type='LOCATED_AT' AND l.status='active'
        AND l.created_at<=at_time AND (l.valid_from IS NULL OR l.valid_from<=at_time)
        AND (l.valid_to IS NULL OR at_time<l.valid_to)) THEN
        RAISE EXCEPTION 'O4A explicit current project location membership required';
      END IF;
    END IF;
  END LOOP;
  IF NEW.subsystem_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM completion_subsystems s
    WHERE s.id=NEW.subsystem_id AND s.system_id=NEW.system_id AND s.tenant_id=NEW.tenant_id
      AND s.project_workspace_id=NEW.project_workspace_id) THEN
    RAISE EXCEPTION 'O4A native subsystem parent mismatch';
  END IF;
  RETURN NEW;
END $$;
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_classes FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','PUBLISHED');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_functional_locations FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_history FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON cmms_integration_profiles FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','PUBLISHED');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_candidates FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','ACTIVATED');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_class_attribute_definitions FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_functional_location_versions FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','APPROVED');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON cmms_field_mappings FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON cmms_handover_packages FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_criticality_assessments FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','APPROVED');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_equipment FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_readiness_assessments FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_technical_data FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','ADOPTED,REJECTED');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON cmms_activation_decisions FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON cmms_export_artifacts FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON cmms_handover_readiness_assessments FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON cmms_handover_validations FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_attribute_values FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_boms FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_data_conflicts FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','RESOLVED');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_document_requirements FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_maintenance_plan_templates FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','APPROVED,READY_FOR_CMMS');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_maintenance_strategies FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','APPROVED,READY_FOR_CMMS');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_meter_definitions FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_operating_procedure_requirements FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_source_mappings FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_spare_part_requirements FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_staffing_gaps FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_training_requirements FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_versions FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_warranties FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON operations_readiness_assessments FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_document_mappings FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_maintenance_task_templates FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('','APPROVED,READY_FOR_CMMS');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_spare_mappings FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON asset_training_evidence FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON operations_acceptance_preparations FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_record_guard BEFORE INSERT OR UPDATE OR DELETE ON operations_acceptances FOR EACH ROW EXECUTE FUNCTION o4a_record_guard('*','');
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_parent_draft_guard BEFORE INSERT OR UPDATE ON asset_class_attribute_definitions FOR EACH ROW EXECUTE FUNCTION o4a_parent_draft_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_parent_draft_guard BEFORE INSERT OR UPDATE ON cmms_field_mappings FOR EACH ROW EXECUTE FUNCTION o4a_parent_draft_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_hierarchy_guard BEFORE INSERT OR UPDATE ON asset_equipment FOR EACH ROW EXECUTE FUNCTION o4a_hierarchy_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_stable_pointer_guard BEFORE INSERT OR UPDATE ON asset_equipment FOR EACH ROW EXECUTE FUNCTION o4a_stable_pointer_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_hierarchy_guard BEFORE INSERT OR UPDATE ON asset_functional_locations FOR EACH ROW EXECUTE FUNCTION o4a_hierarchy_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_stable_pointer_guard BEFORE INSERT OR UPDATE ON asset_functional_locations FOR EACH ROW EXECUTE FUNCTION o4a_stable_pointer_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_boms FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_document_requirements FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_maintenance_plan_templates FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_maintenance_strategies FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_meter_definitions FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_operating_procedure_requirements FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_spare_part_requirements FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_staffing_gaps FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_training_requirements FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_warranties FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_document_mappings FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_maintenance_task_templates FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_spare_mappings FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_foundation_stream_guard BEFORE INSERT ON asset_training_evidence FOR EACH ROW EXECUTE FUNCTION o4a_foundation_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_version_stream_guard BEFORE INSERT ON asset_versions FOR EACH ROW EXECUTE FUNCTION o4a_version_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_version_stream_guard BEFORE INSERT ON asset_functional_location_versions FOR EACH ROW EXECUTE FUNCTION o4a_version_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_version_stream_guard BEFORE INSERT ON asset_classes FOR EACH ROW EXECUTE FUNCTION o4a_version_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_version_stream_guard BEFORE INSERT ON cmms_integration_profiles FOR EACH ROW EXECUTE FUNCTION o4a_version_stream_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_source_mapping_guard BEFORE INSERT ON asset_source_mappings FOR EACH ROW EXECUTE FUNCTION o4a_source_mapping_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_activation_version_guard BEFORE INSERT ON asset_versions FOR EACH ROW EXECUTE FUNCTION o4a_activation_version_guard();
-- O4A STATEMENT --
CREATE CONSTRAINT TRIGGER tr_o4a_asset_activation_complete AFTER INSERT OR UPDATE ON asset_equipment DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION o4a_asset_activation_complete();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_child_candidate_guard BEFORE INSERT OR UPDATE ON asset_technical_data FOR EACH ROW EXECUTE FUNCTION o4a_child_candidate_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_child_candidate_guard BEFORE INSERT OR UPDATE ON asset_attribute_values FOR EACH ROW EXECUTE FUNCTION o4a_child_candidate_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_child_candidate_guard BEFORE INSERT OR UPDATE ON asset_data_conflicts FOR EACH ROW EXECUTE FUNCTION o4a_child_candidate_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_child_candidate_guard BEFORE INSERT OR UPDATE ON asset_criticality_assessments FOR EACH ROW EXECUTE FUNCTION o4a_child_candidate_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_location_reference_guard BEFORE INSERT OR UPDATE ON asset_functional_locations FOR EACH ROW EXECUTE FUNCTION o4a_location_reference_guard();
-- O4A STATEMENT --
CREATE TRIGGER tr_o4a_location_reference_guard BEFORE INSERT OR UPDATE ON asset_functional_location_versions FOR EACH ROW EXECUTE FUNCTION o4a_location_reference_guard();


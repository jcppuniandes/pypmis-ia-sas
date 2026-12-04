"""Explicit O4A clause-to-source/test catalog, never a release result.

All 100 PDF clauses are mapped individually. Tests identify required evidence,
not successful outcomes. ``catalog()`` validates source/test names without
importing the application or opening a database. ``observe_junit`` only reports
matching recorded cases; callers must additionally validate source freshness,
proof hashes, fixture provenance and the mandatory gates.

SOURCE_ONLY/ARTIFACT/GOVERNANCE entries need the indicated inspection/review;
FUNCTIONAL entries additionally require their named real PostgreSQL tests.
BOUNDARY entries distinguish absence/prohibition from implemented functionality.
In particular CONTRACT_ACCEPTANCE is NOT an available native acceptance source.
"""

import argparse
import ast
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
SOURCES = {
    "models": "backend/app/modules/asset_information/models.py",
    "core": "backend/app/modules/asset_information/core_service.py",
    "policy": "backend/app/modules/asset_information/policy.py",
    "schemas": "backend/app/modules/asset_information/schemas.py",
    "sources": "backend/app/modules/asset_information/sources.py",
    "subject": "backend/app/modules/asset_information/native_subjects.py",
    "foundation": "backend/app/modules/asset_information/foundation_service.py",
    "foundation_models": "backend/app/modules/asset_information/foundation_models.py",
    "foundation_schemas": "backend/app/modules/asset_information/foundation_schemas.py",
    "operations": "backend/app/modules/asset_information/operations_service.py",
    "operations_models": "backend/app/modules/asset_information/operations_models.py",
    "operations_schemas": "backend/app/modules/asset_information/operations_schemas.py",
    "base": "backend/app/modules/asset_information/base.py",
    "profiles": "backend/app/modules/asset_information/profiles.py",
    "permissions": "backend/app/modules/asset_information/permissions.py",
    "queries": "backend/app/modules/asset_information/queries.py",
    "router": "backend/app/modules/asset_information/router.py",
    "core_router": "backend/app/modules/asset_information/core_router.py",
    "foundation_router": "backend/app/modules/asset_information/foundation_router.py",
    "operations_router": "backend/app/modules/asset_information/operations_router.py",
    "migration_py": "backend/alembic/versions/20261124_0083_asset_information.py",
    "migration_sql": "backend/alembic/versions/20261124_0083_asset_information.sql",
    "ui": "frontend/src/features/asset-information/AssetInformationWorkspace.tsx",
    "admin_ui": "frontend/src/features/asset-information/AssetProfilesAdminView.tsx",
    "forms": "frontend/src/features/asset-information/forms.ts",
    "api": "frontend/src/features/asset-information/api.ts",
    "shell": "frontend/src/features/workspace-context/WorkspaceOperationalPage.tsx",
    "navigation": "backend/app/modules/workspace_context/navigator.py",
    "fixture": "backend/tests/asset_information_release_fixture.py",
    "api_probes": "backend/tests/asset_information_api_assertions.py",
    "pg_probes": "backend/tests/asset_information_pg_assertions.py",
    "browser": "frontend/e2e/asset-information.spec.ts",
    "inventory": "scripts/wave-o4a/inventory.py",
    "baseline": "scripts/wave-o4a/baseline.py",
    "project14": "scripts/wave-o4a/preservation.py",
    "backend_qa": "scripts/wave-o4a/backend_validation.py",
    "frontend_qa": "scripts/wave-o4a/frontend_validation.py",
    "migration_qa": "scripts/wave-o4a/migration_validation.py",
    "context": "scripts/wave-o4a/evidence_context.py",
    "matrix": "scripts/wave-o4a/build_matrix_data.py",
    "matrix_render": "scripts/wave-o4a/build_matrix.mjs",
    "report": "scripts/wave-o4a/report_content.py",
    "report_build": "scripts/wave-o4a/build_report.py",
    "artifact_review": "scripts/wave-o4a/artifact_review.py",
    "backend_runtime": "scripts/wave-o4a/serve_backend.py",
}
MODULES = {
    "core": "backend/tests/test_asset_information_core_policy.py",
    "foundation": "backend/tests/test_asset_information_foundation_policy.py",
    "operations": "backend/tests/test_asset_information_operations_policy.py",
    "source": "backend/tests/test_asset_information_source_subject_policy.py",
    "integration": "backend/tests/test_asset_information_integration_policy.py",
    "reference": "backend/tests/test_asset_information_reference_policy.py",
    "migration": "backend/tests/test_asset_information_migration_policy.py",
    "pg": "backend/tests/test_asset_information_release.py",
    "report": "scripts/wave-o4a/test_report_contract.py",
}
UNITS = {
    "codes": ("core", "test_codes_follow_administrative_case_policy"),
    "tag": ("core", "test_native_tag_identity_cannot_be_inferred_from_an_engineering_revision"),
    "cycles": ("core", "test_proposed_and_preexisting_location_or_asset_cycles_fail_closed"),
    "hierarchy": ("core", "test_hierarchy_requires_resolved_parent_and_accepts_noncyclic_chains"),
    "attribute_types": ("core", "test_typed_attributes_preserve_owner_value_semantics"),
    "uom": ("core", "test_numeric_units_and_limits_are_exact_not_automatically_converted"),
    "references": ("core", "test_enum_and_native_reference_attributes_require_configured_exact_identities"),
    "criticality": ("core", "test_criticality_is_configured_weighted_average_and_not_a_hardcoded_taxonomy"),
    "criticality_scores": ("core", "test_criticality_rejects_missing_extra_out_of_range_or_nonfinite_scores"),
    "criticality_bands": ("core", "test_ambiguous_bands_or_unweighted_criticality_cannot_be_approved"),
    "readiness_states": ("core", "test_readiness_never_hides_stale_or_broken_evidence"),
    "attribute_definition": ("core", "test_attribute_definition_requires_distinct_enumerations_units_and_reference_types"),
    "technical_evidence": ("core", "test_technical_proposals_need_evidence_and_have_no_duplicate_values"),
    "no_auto": ("core", "test_commands_cannot_smuggle_automatic_activation_or_other_domain_authority"),
    "assessment_required": ("core", "test_activation_cannot_omit_a_persisted_readiness_assessment"),
    "candidate_pins": ("core", "test_candidate_requires_distinct_native_scope_system_and_turnover_pins"),
    "identities": ("core", "test_location_and_equipment_are_distinct_stable_identities_with_separate_versions"),
    "scope": ("core", "test_classes_are_tenant_wide_but_candidates_and_owner_adoption_are_workspace_scoped"),
    "one_subject": ("foundation", "test_exactly_one_candidate_or_asset"),
    "no_execution": ("foundation", "test_preparation_inputs_forbid_work_order_stock_and_live_meter_fields"),
    "effectivity": ("foundation", "test_foundation_effectivity_and_applicability_are_explicit"),
    "as_built": ("foundation", "test_as_built_requires_exact_approved_engineering_document_identity"),
    "warranty_basis": ("foundation", "test_warranty_native_event_and_explicit_date_cannot_be_confused"),
    "bom": ("foundation", "test_material_bom_requires_native_components_without_duplicate_catalog_or_stock"),
    "task_pins": ("foundation", "test_task_plan_pins_and_configurable_roles_are_explicit"),
    "document_states": ("foundation", "test_documentation_five_state_rollup"),
    "document_purity": ("foundation", "test_documentation_get_is_pure_and_does_not_invent_missing_as_built"),
    "document_subject": ("foundation", "test_unrelated_document_cannot_cover_another_requirement"),
    "mandatory_foundation": ("foundation", "test_operations_mandatory_foundation_cannot_pass_without_evidence"),
    "mandatory_policy": ("foundation", "test_required_flat_flags_cannot_be_waived_by_empty_stage_lists"),
    "canonical_roles": ("foundation", "test_foundation_role_references_are_canonical_ids_not_parallel_names"),
    "pure_reads": ("foundation", "test_readiness_functions_contain_no_write_path"),
    "model_subjects": ("foundation", "test_all_models_have_exact_subject_constraints_and_no_native_master_tables"),
    "frozen_subject": ("foundation", "test_adopted_foundation_still_requires_matching_semantic_subject"),
    "frozen_broken": ("foundation", "test_missing_frozen_foundation_is_broken_reference_not_silently_omitted"),
    "frozen_stale": ("foundation", "test_changed_frozen_foundation_is_stale_and_excluded"),
    "frozen_candidate": ("foundation", "test_activated_candidate_cannot_prepare_or_mutate_frozen_foundation"),
    "assessment_hash": ("operations", "test_readiness_evidence_hash_does_not_depend_on_clock_but_does_pin_source_versions"),
    "cmms_format": ("operations", "test_cmms_field_compatibility_records_real_errors"),
    "cmms_hierarchy": ("operations", "test_hierarchy_detects_duplicate_codes_wrong_parent_and_cycles"),
    "cmms_locations": ("operations", "test_location_hierarchy_uses_native_location_identity_and_parent"),
    "export": ("operations", "test_controlled_export_is_reproducible_and_does_not_claim_import_success"),
    "external_evidence": ("operations", "test_external_adoption_cannot_be_claimed_without_controlled_evidence"),
    "trusted_preparation": ("operations", "test_acceptance_uses_trusted_preparation_not_a_client_supplied_approver"),
    "cmms_independence": ("operations", "test_package_duplicate_assets_and_disabled_mandatory_independence_fail_closed"),
    "decision_append_only": ("operations", "test_every_assessment_and_business_decision_is_append_only"),
    "cmms_immutable": ("operations", "test_published_profile_and_frozen_package_snapshots_are_immutable"),
    "assessment_fresh": ("operations", "test_assessment_freshness_cannot_be_replaced_by_stored_ready_flag"),
    "operations_dimensions": ("operations", "test_operations_readiness_covers_all_fourteen_dimensions_without_writes"),
    "cmms_foundations": ("operations", "test_cmms_compatibility_uses_real_foundation_document_and_maintenance_shapes"),
    "cmms_invalid": ("operations", "test_cmms_validation_never_invents_ready_for_incompatible_required_fields_or_stale_sources"),
    "cmms_units": ("operations", "test_cmms_checks_meter_bom_and_maintenance_time_units_not_only_spare_units"),
    "cmms_export": ("operations", "test_cmms_export_projects_published_target_fields_and_deduplicates_shared_locations"),
    "cmms_stale": ("operations", "test_terminal_package_is_revalidated_against_exact_live_source_without_rewriting_frozen_snapshot"),
    "cmms_reject": ("operations", "test_stale_external_import_can_be_rejected_but_never_adopted_without_overwriting_original_snapshot"),
    "future": ("operations", "test_future_readiness_is_not_a_prediction_of_adoption_or_activation"),
    "etag": ("operations", "test_explicit_assessment_checks_subject_etag_and_stage_duty_before_any_insert"),
    "profile_read": ("operations", "test_read_only_profile_query_excludes_draft_admin_configuration_with_tenant_boundary"),
    "quality_subject": ("source", "test_quality_facts_reach_only_their_native_subject_reference_facts"),
    "field_subject": ("source", "test_field_production_and_rework_use_same_canonical_scope_column_without_changing_identity"),
    "exact_scope": ("source", "test_same_project_and_similar_code_cannot_cover_another_scope"),
    "not_document_subject": ("source", "test_context_document_or_readiness_evidence_is_never_promoted_to_subject_scope"),
    "native_projection": ("source", "test_projection_is_read_only_and_does_not_assert_current_or_passed_quality"),
    "current_cde": ("integration", "test_asset_document_requires_current_canonical_cde_state_after_native_checks"),
    "native_protocol": ("integration", "test_native_certificate_readiness_protocol_is_not_interpreted_as_an_asset_id"),
    "serial": ("integration", "test_serial_uniqueness_honors_allow_workspace_and_tenant_contract"),
    "definition_profile": ("integration", "test_define_attribute_uses_admin_configuration_row_not_pinned_content_dict"),
    "document_pin": ("integration", "test_document_attribute_persists_resolved_revision_pin_in_value_and_conflict_payload"),
    "plan_lineage": ("integration", "test_plan_only_engineering_lineage_uses_native_plan_scope_link_and_revalidates_mapping"),
    "plan_absent": ("integration", "test_plan_only_engineering_lineage_rejects_absent_exact_scope_link"),
    "physical_picker": ("reference", "test_canonical_physical_picker_uses_scoped_semijoin_not_json_distinct"),
    "migration_inventory": ("migration", "test_frozen_revision_checksum_and_exact_owned_inventory"),
    "migration_exact": ("migration", "test_every_orm_table_index_and_deferred_foreign_key_matches_frozen_postgresql_ddl"),
    "migration_native": ("migration", "test_migration_only_creates_or_alters_owned_schema_without_backfill_or_native_writes"),
    "migration_guards": ("migration", "test_every_owned_table_has_a_matching_append_only_and_terminal_guard"),
    "published_profile": ("migration", "test_every_operational_model_still_requires_a_published_profile"),
    "append_only": ("migration", "test_append_only_facts_reject_even_audit_only_or_noop_updates"),
    "terminal": ("migration", "test_terminal_facts_cannot_be_rewritten_even_with_new_audit_version"),
    "transitions": ("migration", "test_explicit_workflow_edges_are_allowed_with_a_consecutive_version"),
    "downgrade": ("migration", "test_downgrade_refuses_any_populated_owned_table_before_any_schema_mutation"),
    "report_chapters": ("report", "test_report_always_has_exactly_48_substantive_chapters"),
    "report_gates": ("report", "test_any_missing_or_nonpassing_mandatory_gate_retains_marker"),
    "report_critical": ("report", "test_zero_critical_defects_requires_explicit_integer_zero"),
    "report_visual": ("report", "test_marker_requires_visual_artifact_review_and_does_not_mutate_context"),
}
POSTGRES = {
    "candidate": "test_native_asset_candidate_readiness",
    "activation": "test_explicit_independent_asset_activation",
    "operations": "test_operations_readiness_does_not_imply_acceptance",
    "cmms": "test_generic_cmms_handover_export_and_external_adoption",
    "no_dml": "test_o4a_gets_do_not_issue_dml",
    "immutable": "test_pg_immutable_history_and_asset_frozen_versions",
    "scope_immutable": "test_pg_scope_and_operations_cmms_immutability",
    "downgrade": "test_pg_populated_downgrade_refused",
    "native_authorization": "test_read_only_roles_cannot_write_other_native_authorities",
    "no_workorders": "test_asset_actor_cannot_create_work_orders_outside_wave",
    "asset_neg": "test_asset_real_http_negative_families",
    "operations_neg": "test_operations_real_http_negative_decisions",
    "cmms_neg": "test_cmms_real_http_negative_target_contracts",
    "draft_profile": "test_pg_unpublished_profile_cannot_govern_operational_facts",
    "neg26": "test_all_twenty_six_required_negative_families_have_actual_evidence",
    "performance": "test_performance_observation_ten_reads_three_samples_no_sla",
}
FRONTEND_TEST = "frontend/src/features/asset-information/assetInformation.test.tsx"
FRONTEND = {
    "shell": "keeps all asset and operations workflows in one canonical module without maintenance execution",
    "rights": "does not infer asset rights from Completion, admin or Quality permissions",
    "typed": "normalizes only declared typed fields without weakening source pins or exact subject",
    "state": "exposes CMMS commands only in their backend-supported states",
    "relationships": "uses backend source relationships and validates the selected relationship/source pair",
    "detail": "renders unique detail facts without duplicate ID/Version keys",
    "query_errors": "surfaces a genuine collection 404 and never presents it as a successful empty list",
    "etag": "refreshes a stale action version after 412 and requires a renewed explicit submission",
    "navigation": "does not mutate on navigation and archived workspaces cannot expose mutation forms",
    "assessment": "uses subject version from GET when explicitly persisting operations readiness",
    "adoption": "offers independent CMMS commands and never labels export as external adoption",
    "forms": "reuses typed source/CDE forms rather than JSON textarea CRUD",
    "physical": "loads canonical Facility and geographic pickers and submits their numeric identities",
    "profile": "uses published tenant asset types for class creation while keeping defaults only as a new-profile seed",
    "defaults": "submits authoritative backend defaults and protects mandatory adoption boundaries",
}


def node(module, name):
    return f"{MODULES[module]}::{name}"


def words(value):
    return value.split() if isinstance(value, str) else list(value)


def requirement(kind, sources, units="", postgres="", gates="", checks="", frontend="", note=""):
    return {"classification": kind, "source_only": kind == "SOURCE_ONLY",
            "implementation": [SOURCES[key] for key in words(sources)],
            "policy_tests": [node(*UNITS[key]) for key in words(units)],
            "postgres_tests": [node("pg", POSTGRES[key]) for key in words(postgres)],
            "frontend_cases": [{"file": FRONTEND_TEST, "name": FRONTEND[key]} for key in words(frontend)],
            "required_gates": words(gates),
            "required_checks": [item.replace("negative:", "negatives:", 1) for item in words(checks)], "scope_note": note,
            "validation": "NOT_EVALUATED"}


R = requirement
CLAUSES = {
    1: R("FUNCTIONAL", "models core foundation operations", "no_auto no_execution", "activation operations cmms no_workorders",
         "policy postgres chromium preservation", "chains:asset_activation chains:operations_acceptance chains:cmms_handover boundaries:no_work_orders"),
    2: R("SOURCE_ONLY", "baseline fixture backend_qa", gates="preservation regression", checks="inspection:entry_authorities inspection:o3c_release",
         note="Inventario de entrada y regresión auxiliar; no afirma que 690 políticas sean 13 E2E nativos."),
    3: R("FUNCTIONAL", "inventory models core sources subject", "identities model_subjects tag", "candidate activation",
         "policy postgres preservation", "inspection:no_existing_asset_master chains:asset_activation"),
    4: R("SOURCE_ONLY", "baseline matrix report", gates="preservation artifacts", checks="inspection:inherited_debt_ids inspection:no_inferred_debt_closure"),
    5: R("BOUNDARY", "core sources subject foundation operations", "no_auto native_projection no_execution", "native_authorization no_workorders activation operations cmms",
         "policy postgres preservation", "inspection:authority_map boundaries:no_external_cmms_write"),
    6: R("BOUNDARY", "models core foundation operations", "identities no_auto no_execution export", "activation operations cmms native_authorization no_workorders",
         "policy postgres preservation", "boundaries:no_automatic_activation boundaries:no_work_orders"),
    7: R("FUNCTIONAL", "core foundation operations ui", "attribute_types operations_dimensions cmms_foundations", "activation operations cmms",
         "policy postgres chromium", "inspection:positive_scope_dimensions", frontend="shell"),
    8: R("BOUNDARY", "foundation_schemas operations_schemas router", "no_execution no_auto", "no_workorders native_authorization",
         "policy postgres preservation", "boundaries:no_work_orders boundaries:no_external_cmms_write", frontend="shell"),
    9: R("FUNCTIONAL", "models core migration_sql", "identities scope model_subjects", "activation immutable scope_immutable",
         "policy postgres migration", "inspection:canonical_asset_authority"),
    10: R("FUNCTIONAL", "models core queries", "cycles identities physical_picker", "candidate asset_neg immutable",
          "policy postgres chromium", "negative:location_cycle", frontend="physical"),
    11: R("FUNCTIONAL", "models core profiles", "identities no_auto assessment_required", "activation",
          "policy postgres chromium", "chains:asset_activation boundaries:no_automatic_activation"),
    12: R("FUNCTIONAL", "models schemas core policy", "codes serial candidate_pins scope", "candidate activation asset_neg",
          "policy postgres chromium", "negative:duplicate_code negative:duplicate_serial"),
    13: R("FUNCTIONAL", "models sources subject core", "tag plan_lineage exact_scope", "candidate asset_neg",
          "policy postgres chromium", "negative:wrong_engineering_tag negative:wrong_procurement_equipment", frontend="relationships"),
    14: R("FUNCTIONAL", "core operations base", "no_auto assessment_required assessment_fresh", "activation",
          "policy postgres chromium", "chains:asset_activation boundaries:no_automatic_activation"),
    15: R("FUNCTIONAL", "models core operations", "candidate_pins technical_evidence assessment_required", "candidate activation asset_neg",
          "policy postgres chromium", "negative:required_attribute negative:unresolved_conflict"),
    16: R("FUNCTIONAL", "models core profiles admin_ui", "attribute_definition definition_profile", "candidate draft_profile",
          "policy postgres chromium", "negative:required_class", frontend="profile"),
    17: R("FUNCTIONAL", "models core schemas", "attribute_types attribute_definition document_pin", "candidate immutable",
          "policy postgres chromium", "inspection:typed_attributes_preserve_versions", frontend="typed"),
    18: R("FUNCTIONAL", "core foundation operations", "uom references cmms_units", "asset_neg cmms_neg",
          "policy postgres", "negative:invalid_uom"),
    19: R("FUNCTIONAL", "models core migration_sql", "cycles hierarchy cmms_hierarchy", "asset_neg immutable scope_immutable",
          "policy postgres migration", "negative:asset_cycle negative:location_cycle"),
    20: R("FUNCTIONAL", "models core policy", "criticality criticality_scores criticality_bands", "candidate asset_neg",
          "policy postgres chromium", "negative:criticality_self_approval"),
    21: R("FUNCTIONAL", "policy profiles core admin_ui", "criticality criticality_scores criticality_bands", "candidate",
          "policy postgres chromium", "inspection:configured_not_hardcoded_rubric", note="Los criterios del PDF son ejemplos, no una taxonomía sectorial obligatoria."),
    22: R("BOUNDARY", "models core policy", "criticality no_auto", "candidate", "policy postgres preservation",
          "inspection:criticality_is_not_project_or_hse_risk"),
    23: R("FUNCTIONAL", "models core sources", "technical_evidence document_pin", "candidate activation asset_neg",
          "policy postgres chromium", "negative:unresolved_conflict"),
    24: R("FUNCTIONAL", "models core", "technical_evidence decision_append_only", "asset_neg immutable",
          "policy postgres", "negative:unresolved_conflict inspection:conflict_resolution_keeps_both_sources",
          note="Bloquear conflictos abiertos no prueba por sí solo el ciclo positivo completo KEEP_EXISTING/ADOPT_PROPOSED."),
    25: R("FUNCTIONAL", "sources core foundation", "model_subjects bom serial", "candidate asset_neg",
          "policy postgres", "inspection:native_vendor_material_reuse negative:wrong_procurement_equipment"),
    26: R("FUNCTIONAL", "foundation_models foundation foundation_schemas", "warranty_basis no_auto", "operations",
          "policy postgres chromium preservation", "inspection:warranty_not_claim"),
    27: R("FUNCTIONAL_WITH_LIMITATION", "foundation foundation_schemas sources policy", "warranty_basis", "operations",
          "policy postgres", "targeted:contract_acceptance_unsupported_422 inspection:warranty_bases",
          note="TURNOVER/RFSU/STARTUP/EXPLICIT_DATE son bases implementadas. CONTRACT_ACCEPTANCE falla cerrado con422: falta autoridad nativa consumible; no declarar integración contractual disponible. La prueba WarrantyIn citada no demuestra ese422 de servicio."),
    28: R("FUNCTIONAL", "foundation_models foundation sources", "as_built document_pin", "candidate operations",
          "policy postgres chromium", "inspection:cde_binary_authority", frontend="forms"),
    29: R("FUNCTIONAL", "foundation sources", "document_states document_purity document_subject current_cde", "candidate asset_neg no_dml",
          "policy postgres", "negative:stale_cde"),
    30: R("FUNCTIONAL", "foundation_models foundation sources", "bom no_execution", "operations cmms",
          "policy postgres chromium preservation", "inspection:spares_are_requirements_not_stock"),
    31: R("FUNCTIONAL", "foundation_models foundation_schemas foundation", "bom uom one_subject", "operations cmms",
          "policy postgres chromium", "inspection:spare_fields_and_applicability"),
    32: R("BOUNDARY", "foundation_models foundation_schemas foundation", "bom no_execution", "operations no_workorders",
          "policy postgres preservation", "inspection:no_stock_requisition_or_issue_authority"),
    33: R("FUNCTIONAL", "foundation_models foundation foundation_schemas", "bom effectivity frozen_subject", "operations cmms immutable",
          "policy postgres chromium", "inspection:versioned_native_material_bom"),
    34: R("FUNCTIONAL", "foundation_models foundation policy", "task_pins no_execution", "operations cmms no_workorders",
          "policy postgres chromium", "inspection:strategy_templates_only"),
    35: R("FUNCTIONAL", "foundation_models foundation foundation_schemas", "task_pins canonical_roles", "operations cmms",
          "policy postgres chromium", "inspection:task_fields_and_canonical_skill_role"),
    36: R("BOUNDARY", "foundation_schemas foundation router", "no_execution task_pins", "no_workorders operations",
          "policy postgres preservation", "boundaries:no_work_orders"),
    37: R("FUNCTIONAL", "foundation_models foundation migration_sql", "task_pins transitions", "operations cmms immutable",
          "policy postgres chromium migration", "inspection:approved_plan_ready_for_cmms_not_execution"),
    38: R("FUNCTIONAL", "foundation_models foundation_schemas foundation", "no_execution cmms_units", "operations cmms",
          "policy postgres chromium", "inspection:meter_metadata_only"),
    39: R("FUNCTIONAL", "operations_models operations", "operations_dimensions trusted_preparation", "operations operations_neg",
          "policy postgres chromium", "chains:operations_acceptance"),
    40: R("FUNCTIONAL", "operations policy foundation", "operations_dimensions mandatory_foundation mandatory_policy", "operations",
          "policy postgres chromium", "inspection:fourteen_operations_dimensions"),
    41: R("BOUNDARY", "operations operations_models", "no_auto assessment_required", "activation operations cmms",
          "policy postgres chromium", "boundaries:no_automatic_activation"),
    42: R("FUNCTIONAL", "foundation_models foundation_schemas foundation", "document_subject mandatory_foundation", "operations",
          "policy postgres chromium", "inspection:procedure_references_not_authoring"),
    43: R("FUNCTIONAL", "foundation_models foundation_schemas foundation", "canonical_roles effectivity mandatory_foundation", "operations",
          "policy postgres chromium", "inspection:training_references_not_lms"),
    44: R("FUNCTIONAL", "foundation_models foundation_schemas foundation", "canonical_roles operations_dimensions", "operations",
          "policy postgres chromium", "inspection:capacity_gap_not_staff_roster",
          note="Un perfil con staffing opcional no demuestra por sí solo el rechazo de un gap obligatorio."),
    45: R("FUNCTIONAL", "operations_models operations", "cmms_foundations cmms_immutable", "cmms scope_immutable",
          "policy postgres chromium", "chains:cmms_handover"),
    46: R("FUNCTIONAL", "operations_models operations migration_sql", "transitions cmms_reject cmms_immutable", "cmms cmms_neg scope_immutable",
          "policy postgres chromium migration", "inspection:cmms_successor_and_rejected_branches",
          note="El E2E ADOPTED no sustituye evidencia explícita del ramal REJECTED/SUPERSEDED."),
    47: R("FUNCTIONAL", "operations_models operations operations_schemas admin_ui", "cmms_format cmms_immutable profile_read", "cmms cmms_neg",
          "policy postgres chromium", "inspection:generic_target_contract", frontend="defaults"),
    48: R("FUNCTIONAL", "operations_models operations operations_schemas", "cmms_format cmms_export cmms_units", "cmms cmms_neg",
          "policy postgres chromium", "negative:cmms_required_field negative:target_enumeration"),
    49: R("FUNCTIONAL", "operations operations_schemas", "cmms_hierarchy cmms_locations cmms_invalid cmms_units", "cmms cmms_neg neg26",
          "policy postgres chromium", "negative:cmms_duplicate_hierarchy_key negative:target_enumeration negative:cmms_required_field",
          note="La evidencia de duplicado IDs en entrada no se describe como un archivo exportado duplicado; conservar el límite registrado por familia20."),
    50: R("FUNCTIONAL", "operations operations_models operations_router", "export cmms_export", "cmms",
          "policy postgres chromium", "inspection:download_sha256_and_import_success_false"),
    51: R("FUNCTIONAL", "operations_models operations operations_schemas", "external_evidence cmms_independence", "cmms cmms_neg",
          "policy postgres chromium", "chains:cmms_handover boundaries:no_external_cmms_write", frontend="adoption"),
    52: R("BOUNDARY", "operations operations_schemas", "export external_evidence no_execution", "cmms no_workorders",
          "policy postgres chromium", "inspection:export_is_not_import boundaries:no_work_orders"),
    53: R("FUNCTIONAL", "sources operations core", "native_protocol assessment_hash", "candidate activation asset_neg",
          "policy postgres preservation", "negative:turnover_stale negative:turnover_superseded inspection:current_punch_ncr"),
    54: R("FUNCTIONAL", "sources core foundation", "tag as_built plan_lineage plan_absent", "candidate asset_neg",
          "policy postgres preservation", "negative:wrong_engineering_tag inspection:explicit_scope_or_plan_lineage"),
    55: R("FUNCTIONAL", "sources core foundation", "bom model_subjects exact_scope", "candidate asset_neg native_authorization",
          "policy postgres preservation", "negative:wrong_procurement_equipment negative:asset_actor_procurement_write"),
    56: R("FUNCTIONAL", "sources subject core", "field_subject exact_scope native_projection", "candidate activation",
          "policy postgres preservation", "inspection:field_native_signature_unchanged inspection:equipment_native_lineage"),
    57: R("FUNCTIONAL", "sources subject operations", "quality_subject not_document_subject native_projection", "candidate activation asset_neg",
          "policy postgres preservation", "inspection:current_native_quality_and_ncr_subjects"),
    58: R("BOUNDARY_WITH_LIMITATION", "sources foundation", "warranty_basis no_auto", "operations native_authorization",
          "policy postgres preservation", "targeted:contract_acceptance_unsupported_422 inspection:no_contract_claim_notice",
          note="Referencia contractual no equivale a aceptación contractual; CONTRACT_ACCEPTANCE no disponible y422 fail-closed debe tener evidencia específica."),
    59: R("BOUNDARY", "sources foundation operations", "no_auto no_execution", "native_authorization activation operations cmms",
          "policy postgres preservation regression", "negative:asset_actor_cost_write inspection:cost_native_signature_unchanged"),
    60: R("BOUNDARY", "sources core", "no_auto identities", "native_authorization activation cmms",
          "policy postgres preservation regression", "negative:asset_actor_p6_write inspection:schedule_native_signature_unchanged"),
    61: R("BOUNDARY", "sources operations", "no_auto", "activation operations cmms",
          "policy postgres preservation regression", "inspection:forecast_native_signature_unchanged"),
    62: R("BOUNDARY", "sources foundation core", "current_cde document_pin as_built", "candidate asset_neg no_dml",
          "policy postgres preservation", "negative:stale_cde inspection:cde_native_signature_unchanged"),
    63: R("FUNCTIONAL", "operations_models operations core", "assessment_required assessment_hash assessment_fresh", "candidate activation asset_neg",
          "policy postgres chromium", "chains:asset_activation", frontend="assessment"),
    64: R("FUNCTIONAL", "operations core foundation policy", "readiness_states mandatory_foundation mandatory_policy", "candidate asset_neg",
          "policy postgres chromium", "negative:required_class negative:required_attribute negative:unresolved_conflict"),
    65: R("FUNCTIONAL", "operations_models operations", "cmms_foundations cmms_invalid cmms_units", "cmms cmms_neg",
          "policy postgres chromium", "chains:cmms_handover"),
    66: R("BOUNDARY", "operations core", "no_auto assessment_required export", "activation operations cmms",
          "policy postgres chromium", "boundaries:no_automatic_activation"),
    67: R("FUNCTIONAL", "operations_models operations operations_schemas", "trusted_preparation decision_append_only", "operations operations_neg scope_immutable",
          "policy postgres chromium", "chains:operations_acceptance"),
    68: R("FUNCTIONAL", "models foundation_models operations_models migration_sql", "append_only terminal frozen_candidate frozen_stale frozen_broken", "immutable scope_immutable",
          "policy postgres migration", "inspection:explicit_asset_and_location_successors"),
    69: R("FUNCTIONAL", "profiles policy core operations admin_ui", "definition_profile published_profile profile_read criticality", "candidate cmms draft_profile",
          "policy postgres chromium", "inspection:published_configuration_only", frontend="defaults profile"),
    70: R("FUNCTIONAL", "ui shell navigation", "scope", "candidate operations cmms", "policy postgres frontend chromium",
          "inspection:reuse_existing_shell", frontend="shell rights"),
    71: R("FUNCTIONAL", "ui forms admin_ui", "operations_dimensions cmms_foundations", "candidate operations cmms no_dml",
          "policy postgres frontend chromium", "inspection:all_eighteen_minimum_views", frontend="shell detail forms"),
    72: R("FUNCTIONAL", "permissions policy core operations", "trusted_preparation cmms_independence published_profile", "asset_neg operations_neg cmms_neg",
          "policy postgres chromium", "negative:criticality_self_approval negative:asset_self_activation inspection:both_duties_before_sod"),
    73: R("FUNCTIONAL", "permissions base core router migration_sql", "scope etag append_only", "asset_neg operations_neg cmms_neg scope_immutable",
          "policy postgres", "negative:cross_tenant negative:cross_workspace negative:stale_etag negative:idempotency_misuse", frontend="rights etag query_errors"),
    74: R("FUNCTIONAL", "models base operations", "decision_append_only append_only", "immutable scope_immutable",
          "policy postgres chromium", "inspection:trace_history_reason_actor_versions"),
    75: R("SOURCE_ONLY", "inventory models foundation_models operations_models migration_sql", "migration_inventory migration_exact model_subjects",
          gates="policy migration preservation", checks="inspection:38_owned_tables inspection:no_parallel_native_masters"),
    76: R("SOURCE_ONLY", "router core_router foundation_router operations_router inventory", gates="frontend postgres",
          checks="inspection:132_mounted_routes inspection:canonical_project_prefix",
          note="Inventario y firmas no afirman que las132rutas hayan sido ejecutadas individualmente."),
    77: R("FUNCTIONAL", "router core_router foundation_router operations_router queries", "pure_reads", "candidate operations cmms no_dml",
          "policy postgres chromium", "inspection:api_resource_equivalents", note="Recursos equivalentes siguen convención existente; la cobertura funcional se selecciona porendpoint/caso, no132PASS genéricos."),
    78: R("FUNCTIONAL", "base router core_router foundation_router operations_router", "pure_reads etag", "no_dml asset_neg operations_neg cmms_neg",
          "policy postgres", "boundaries:get_no_writes negative:stale_etag negative:idempotency_misuse", frontend="navigation"),
    79: R("FUNCTIONAL", "core operations fixture", "assessment_required no_auto", "candidate activation asset_neg",
          "policy postgres chromium", "chains:asset_activation inspection:conflict_resolution_positive_branch"),
    80: R("FUNCTIONAL", "foundation operations fixture", "operations_dimensions trusted_preparation", "operations operations_neg",
          "policy postgres chromium", "chains:operations_acceptance"),
    81: R("FUNCTIONAL", "operations fixture", "cmms_export external_evidence", "cmms cmms_neg",
          "policy postgres chromium", "chains:cmms_handover"),
    82: R("FUNCTIONAL", "api_probes pg_probes", "cycles uom cmms_hierarchy", "asset_neg operations_neg cmms_neg neg26 native_authorization no_workorders",
          "policy postgres", "coverage:all26_negative_families"),
    83: R("FUNCTIONAL", "sources foundation operations", "effectivity future assessment_hash assessment_fresh frozen_stale", "asset_neg cmms_neg",
          "policy postgres", "temporal:observed_at temporal:effective_at temporal:version_hash temporal:supersession temporal:no_future_historical_activation"),
    84: R("FUNCTIONAL_REGRESSION", "backend_qa baseline fixture", "native_protocol current_cde plan_lineage", "activation operations cmms native_authorization",
          "policy postgres regression preservation", "coverage:thirteen_domain_regressions",
          note="690 pruebas son23módulos auxiliares de política. O1 usa fundaciones Cost/Progress/Schedule/AWP/Forecast; CDE usa contratosEngineering. No son13E2E ni suiteEnterprise/CDEcompleta."),
    85: R("FUNCTIONAL", "migration_py migration_sql migration_qa", "migration_inventory migration_exact migration_native migration_guards downgrade", "downgrade",
          "policy postgres migration", "boundaries:populated_downgrade_refused inspection:empty_upgrade_downgrade_upgrade"),
    86: R("FUNCTIONAL", "backend_qa fixture backend_runtime", "migration_inventory", "activation operations cmms neg26",
          "postgres migration", "inspection:literal_postgresql5571_not_sqlite"),
    87: R("FUNCTIONAL", "browser ui admin_ui forms", "scope", "activation operations cmms",
          "frontend chromium postgres", "inspection:real_ui_only_actor_commands inspection:browser_provenance_continuation", frontend="shell forms adoption"),
    88: R("BOUNDARY", "project14 fixture backend_runtime", gates="project14 preservation postgres",
          checks="boundaries:project14_readonly inspection:independent_project14_before_after"),
    89: R("FUNCTIONAL", "backend_qa fixture", postgres="performance no_dml", gates="postgres performance",
          checks="performance:ten_reads_three_samples_bytes_sql_no_sla"),
    90: R("SOURCE_ONLY", "baseline matrix report", gates="preservation artifacts",
          checks="inspection:inherited_debt_ids inspection:new_s3_s4_disposition"),
    91: R("ARTIFACT", "matrix matrix_render artifact_review", gates="artifacts",
          checks="artifacts:xlsx23_ordered_sheets artifacts:100_clauses artifacts:representative_examples artifacts:all_tiles_reviewed"),
    92: R("ARTIFACT", "report report_build artifact_review", "report_chapters report_visual", gates="artifacts",
          checks="artifacts:word48_chapters artifacts:all_pages_reviewed"),
    93: R("BOUNDARY", "models core foundation operations", "no_auto no_execution identities export", "activation operations cmms no_workorders native_authorization",
          "policy postgres chromium preservation", "inspection:all_authority_separations"),
    94: R("BOUNDARY", "sources subject core foundation operations", "native_projection tag model_subjects", "activation operations cmms native_authorization",
          "policy postgres preservation regression", "inspection:native_authority_signatures"),
    95: R("GOVERNANCE", "context report artifact_review", "report_critical report_gates", gates="artifacts",
          checks="defects:review_completed defects:zero_open_s1_s2 defects:s3_s4_noncritical"),
    96: R("GOVERNANCE", "context report", "report_gates report_critical report_visual",
          gates="policy regression migration postgres frontend chromium project14 performance preservation artifacts",
          checks="release:all_mandatories_pass_before_marker"),
    97: R("BOUNDARY", "report context", gates="preservation artifacts", checks="inspection:no_next_wave_authorized"),
    98: R("BOUNDARY", "backend_runtime backend_qa fixture project14", "no_execution no_auto", "no_workorders native_authorization",
          "policy postgres project14 preservation", "inspection:no_production_operations boundaries:no_external_cmms_write boundaries:project14_readonly"),
    99: R("GOVERNANCE", "baseline inventory backend_qa frontend_qa migration_qa browser project14 context artifact_review",
          gates="policy regression migration postgres frontend chromium project14 performance preservation artifacts",
          checks="inspection:execution_sequence_and_immutable_proof_cuts"),
    100: R("FUNCTIONAL", "sources subject core foundation operations", "no_auto no_execution export", "activation operations cmms no_workorders native_authorization",
           "policy postgres chromium preservation", "chains:asset_activation chains:operations_acceptance chains:cmms_handover inspection:governed_authority_handoffs"),
}

# Specific native-policy selectors from the recorded 690-case regression cut.
# These are contract checks, not a claim that all native domain lifecycles ran.
NATIVE_REGRESSIONS = {
    "o1": ["backend/tests/test_progress_foundation_policy.py::test_weighted_coverage_uses_components_instead_of_parent_scope_label",
           "backend/tests/test_schedule_foundation_policy.py::test_mandatory_wbs_mappings_are_distinct_from_activity_mappings"],
    "engineering": ["backend/tests/test_engineering_integration_policy.py::test_engineering_readiness_future_and_superseded_sources_are_not_used_early"],
    "procurement": ["backend/tests/test_procurement_sourcing_policy.py::test_procurement_state_machines_never_advance_other_authorities"],
    "contracts": ["backend/tests/test_contracts_core_policy.py::test_contract_source_fingerprint_ignores_cost_mapping_without_changing_legacy_cost"],
    "field": ["backend/tests/test_field_operations_consumer_policy.py::test_pending_native_draft_blocks_a_second_field_adoption_before_any_write"],
    "quality": ["backend/tests/test_quality_consumer_policy.py::test_exact_source_pins_and_per_source_quantities_cannot_be_borrowed"],
    "o3c": ["backend/tests/test_systems_completion_turnover_policy.py::test_submitted_dossier_cannot_borrow_latest_complete_dossier_readiness"],
    "awp": ["backend/tests/test_awp_policy.py::test_tailored_types_are_ready_without_auto_release"],
    "progress": ["backend/tests/test_progress_integration_policy.py::test_earned_value_from_budgeted_value_and_approved_percentage"],
    "cost": ["backend/tests/test_cost_financial_policy.py::test_same_economic_origin_twice_fails_closed"],
    "forecast": ["backend/tests/test_forecast_reporting_policy.py::test_physical_variance_requires_matched_disjoint_complete_budget_weighted_authorities"],
    "schedule_p6": ["backend/tests/test_schedule_foundation_policy.py::test_schedule_commands_do_not_create_scope_plan_or_derived_authorities"],
    "cde": ["backend/tests/test_engineering_integration_policy.py::test_engineering_readiness_coverage_rejects_expiry_corruption_and_stale_cde"],
}


def functions(path):
    return {value.name for value in ast.walk(ast.parse(path.read_text("utf-8")))
            if isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef))}


def validate():
    assert set(CLAUSES) == set(range(1, 101))
    named = {item for row in CLAUSES.values() for key in ("policy_tests", "postgres_tests") for item in row[key]}
    named |= {item for rows in NATIVE_REGRESSIONS.values() for item in rows}
    for item in sorted(named):
        filename, name = item.split("::", 1)
        assert name in functions(ROOT / filename), item
    frontend = (ROOT / FRONTEND_TEST).read_text("utf-8")
    declared = set(re.findall(r'(?:it|test)\("([^"\n]+)"', frontend))
    for row in CLAUSES.values():
        assert row["implementation"] and row["required_gates"] and row["required_checks"]
        assert row["validation"] == "NOT_EVALUATED"
        for filename in row["implementation"]:
            assert (ROOT / filename).is_file(), filename
        for item in row["frontend_cases"]:
            assert item["name"] in declared, item
        if row["classification"] == "FUNCTIONAL":
            assert row["postgres_tests"], row
    assert len(NATIVE_REGRESSIONS) == 13
    return {"clauses": 100, "source_files": len({p for row in CLAUSES.values() for p in row["implementation"]}),
            "named_test_functions": len(named), "postgres_test_functions": len(POSTGRES),
            "native_regression_contracts": len(NATIVE_REGRESSIONS), "validation": "NOT_EVALUATED"}


def catalog(specification=None):
    validate()
    specification = specification or json.loads((QA / "specification.json").read_text("utf-8"))
    assert [row["id"] for row in specification["requirements"]] == list(range(1, 101))
    return [{"id": row["id"], "title": row["title"], "page": row["page"], **CLAUSES[row["id"]]}
            for row in specification["requirements"]]


def observe_junit(filename, selector):
    """Return recorded matching cases, without inferring a clause/gate PASS."""
    module, function = selector.split("::", 1)
    module = Path(module).stem
    root = ET.parse(filename).getroot()
    matches = [row for row in root.iter("testcase") if row.get("classname", "").rsplit(".", 1)[-1] == module
               and row.get("name", "").split("[", 1)[0] == function]
    return {"selector": selector, "matched_cases": len(matches),
            "failures": sum(row.find("failure") is not None for row in matches),
            "errors": sum(row.find("error") is not None for row in matches),
            "skipped": sum(row.find("skipped") is not None for row in matches),
            "recorded_names": [row.get("name") for row in matches]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", help="Optional read-only JUnit selector observation")
    args = parser.parse_args()
    result = validate()
    if args.junit:
        result["native_regression_observations"] = {
            domain: [observe_junit(args.junit, selector) for selector in selectors]
            for domain, selectors in NATIVE_REGRESSIONS.items()}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

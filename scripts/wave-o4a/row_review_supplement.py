"""Build granular review decisions for missing matrix rows, without SQL or artifacts."""

import argparse
import ast
import hashlib
import json
from pathlib import Path

import build_matrix_data as matrix
import coverage_catalog as catalog

ROOT, QA = catalog.ROOT, catalog.QA
DATA = "matrix-runtime2-review-20261128/data.json"
REVIEW = "root-reviewed-runtime2-20261128.json"
LIFECYCLE = "pg-release-lint-closed-20261128/lifecycle-evidence.json"
JUNITS = ("pg-release-lint-closed-20261128/junit.xml", "policy-lint-closed-20261128/junit.xml",
          "regression-lint-closed-20261128/junit.xml", "artifact-guard-tests-root-reviewed.xml")


def load(relative):
    return json.loads((QA / relative).read_text("utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pg(name):
    return catalog.node("pg", catalog.POSTGRES[name])


def unit(name):
    return catalog.node(*catalog.UNITS[name])


def build():
    data, review, life = load(DATA), load(REVIEW), load(LIFECYCLE)
    selected = life["selected"]
    root_checks = review["checks"]
    rows, observations = {}, {}
    browser = load("chromium-attempt04-20261127/summary.json")
    composer = load("browser-composed-lint-closed-20261128/result.json")
    assert composer["status"] == "PASS" and not composer["failed_checks"]
    browser_path = QA / "chromium-attempt04-20261127/summary.json"
    browser_pin = next(item for item in composer["artifacts"] if Path(item["path"]).name == "summary.json"
                       and "chromium-attempt04-20261127" in item["path"])
    assert sha(browser_path) == browser_pin["sha256"]

    def add(sheet, key, note, selectors, checks, *, scope, supported=True, evidence=None):
        record = next((row for row in data[sheet]["rows"] if matrix.validation_key(sheet, row) == key), None)
        assert record is not None and record[5] == "PENDIENTE", (sheet, key)
        selector_results = []
        for selector in dict.fromkeys(selectors):
            source, function = selector.split("::", 1)
            assert function in catalog.functions(ROOT / source), selector
            results = [catalog.observe_junit(QA / path, selector) for path in JUNITS if (QA / path).is_file()]
            results = [result for result in results if result["matched_cases"]]
            passed = bool(results) and all(not (value["failures"] or value["errors"] or value["skipped"]) for value in results)
            observations[selector] = {"passed": passed, "results": results}
            selector_results.append(passed)
        assert checks and all(key in root_checks for key in checks), (sheet, key, checks)
        approved = bool(supported and all(selector_results) and all(root_checks[key].get("approved") is True for key in checks))
        rows.setdefault(sheet, {})[key] = {"approved": approved, "note": note,
            "selectors": list(dict.fromkeys(selectors)), "checks": checks, "evidence_scope": scope,
            "evidence": evidence or {"path": LIFECYCLE, "sha256": sha(QA / LIFECYCLE)}}

    location = selected["asset_location"]
    assert location["status"] == "APPROVED" and location["id"] == 13
    add("04_FUNCTIONAL_LOCATIONS", "FunctionalLocation",
        "REAL PG: ubicación13 APPROVED apunta a versión13 y al System4/Subsystem4/Scope17. Se preparó y aprobó por actores diferentes; location_hierarchy_cycle devuelve422. No se afirma creación de todas las jerarquías posibles.",
        [pg("candidate"), pg("asset_neg"), unit("cycles")], ["inspection:canonical_asset_authority"], scope="REAL_STEP_AND_CONTRACT")
    add("04_FUNCTIONAL_LOCATIONS", "FunctionalLocationVersion",
        "REAL PG: aprobación explícita de /functional-location-versions/13 y puntero vigente13. El guard SQL/ORM protege versiones aprobadas; se ensayó inmutabilidad. No se presenta como un E2E positivo de todas las revisiones sucesoras.",
        [pg("candidate"), pg("immutable"), unit("terminal")], ["inspection:explicit_asset_and_location_successors"], scope="INITIAL_REAL_VERSION_AND_IMMUTABILITY")
    add("04_FUNCTIONAL_LOCATIONS", "Facility y geografía",
        "CONTRATO+LECTURA REAL: consulta EXISTS limitada a tenant/proyecto y vínculo LOCATED_AT vigente; dos casos de política y GET200 FACILITY/GEOGRAPHIC_WORKSPACE retestados en UI. La ubicación13 tiene ambos camposNULL: no se afirma un vínculo físico positivo insertado.",
        [unit("physical_picker")], ["inspection:real_ui_only_actor_commands", "inspection:authority_map"], scope="SOURCE_QUERY_CONTRACT_AND_BROWSER_READ")
    add("05_ASSET_MODEL", "AssetCandidate",
        "REAL PG: candidato22 fue DRAFT→SUBMITTED→VALIDATED antes de activar Asset9. selected.asset_candidate conserva el snapshot previo VALIDATED; el test consulta y verifica ACTIVATED después del comando201. No confundir snapshot anterior con estado final.",
        [pg("candidate"), pg("activation")], ["inspection:governed_authority_handoffs"], scope="REAL_CANDIDATE_LIFECYCLE")
    add("05_ASSET_MODEL", "AssetEquipment",
        "REAL PG: Asset9 ACTIVE, activated_candidate_id22 y current_version_id9. Crear/readiness no lo activó; se exigió decisión independiente. Código/serie duplicados fueron rechazados409; no es alta automática desdeTurnover4.",
        [pg("activation"), pg("asset_neg")], ["inspection:canonical_asset_authority", "inspection:governed_authority_handoffs"], scope="REAL_ASSET_ACTIVATION")
    add("05_ASSET_MODEL", "AssetVersion",
        "REAL PG+GUARDAS: versión9 de Asset9 congela clase, datos técnicos y fuente de adopción. Los intentos SQL/ORM de reescritura se rechazaron con rollback. No se afirma un ciclo positivo completo de revisión de todas las versiones de activo.",
        [pg("immutable"), unit("terminal")], ["inspection:explicit_asset_and_location_successors"], scope="REAL_FROZEN_VERSION")

    workflows = {
        "Perfil administrativo": ("REAL UI: perfil50 creado/publicado por configurador/publicador distintos. En PG se reutilizó el perfil96 publicado; no se afirma que ese perfil se creara de nuevo en el corte16. Publicación y perfil publicado tienen contratos propios.", [pg("candidate"), unit("published_profile")], ["inspection:published_configuration_only", "inspection:browser_provenance_continuation"], "REAL_UI_PROFILE_AND_PG_REUSE"),
        "Ubicación": ("REAL PG/UI: ubicación13 DRAFT→APPROVED mediante aprobación de versión13; la cadena UI usa otra ubicación5/tenant5. Son decisiones independientes, no una identidad mezclada entre pruebas.", [pg("candidate")], ["inspection:explicit_asset_and_location_successors"], "REAL_LOCATION_APPROVAL"),
        "Candidato": ("REAL PG: candidato22 se somete y valida antes de Asset9; ACTIVATED se comprueba después del201. El test confirma que una evaluaciónREADY no crea el activo y rechaza ETag obsoleto/actor no autorizado.", [pg("activation"), pg("asset_neg")], ["inspection:governed_authority_handoffs"], "REAL_CANDIDATE_ACTIVATION"),
        "Datos técnicos": ("REAL: propuesta/adopción técnica y dos resoluciones ADOPT_PROPOSED/KEEP_EXISTING en probesDRAFT; se conservan fuentes e historia. REJECTED está modelado/guardado, pero no hay acción API de rechazo general acreditada; no se certifica ese ramal como funcional.", [pg("candidate"), pg("asset_neg"), unit("transitions")], ["inspection:conflict_resolution_positive_branch", "inspection:typed_attributes_preserve_versions"], "REAL_ADOPTION_PLUS_STATE_CONTRACT_ONLY_FOR_REJECTED"),
        "Criticidad": ("REAL PG: evaluación13 APPROVED con preparador/aprobador distintos y rúbrica del perfil. El mismo autor autorizado para ambas tareas fue rechazado403; no es sólo un rechazo por falta depermiso.", [pg("candidate"), pg("asset_neg"), unit("criticality")], ["inspection:configured_not_hardcoded_rubric", "inspection:both_duties_before_sod"], "REAL_CRITICALITY_AND_SELF_APPROVAL_REJECTION"),
        "Mantenimiento": ("REAL PG: estrategia6 y tarea6 APPROVED; plan6 pasó DRAFT→APPROVED→READY_FOR_CMMS con autor327 y aprobador328. Son plantillas; no ejecución ni WorkOrders, cuya rutaPOST no existe.", [pg("operations"), pg("no_workorders"), unit("task_pins")], ["inspection:approved_plan_ready_for_cmms_not_execution"], "REAL_TEMPLATE_LIFECYCLE"),
        "Operación": ("REAL PG: assessment8 READY seguido de preparación y Acceptance6 para Asset9; prepared_by329≠accepted_by330. Readiness no aceptó automáticamente; autoaceptación con ambas facultades fue rechazada409.", [pg("operations"), pg("operations_neg")], ["inspection:governed_authority_handoffs", "inspection:both_duties_before_sod"], "REAL_OPERATIONS_ACCEPTANCE"),
        "CMMS": ("REAL PG: paquete12 recorrió preparación/validación/aprobación/exportación y ADOPTED por decisión5. Suplemento separado17 REJECTED→SUPERSEDED con sucesor18 EXPORTED. Exportar mantiene import_success=false; no hubo llamada aCMMS externo.", [pg("cmms"), pg("cmms_neg")], ["inspection:cmms_successor_and_rejected_branches", "inspection:export_is_not_import"], "REAL_MAIN_AND_SUPPLEMENTAL_CMMS_BRANCHES"),
    }
    for key, (note, selectors, checks, scope) in workflows.items():
        add("06_WORKFLOWS", key, note, selectors, checks, scope=scope)

    permissions_source = ROOT / "backend/app/modules/asset_information/permissions.py"
    parsed = ast.parse(permissions_source.read_text("utf-8"))
    assignments = {target.id: value.value for value in parsed.body if isinstance(value, ast.Assign)
                   for target in value.targets if isinstance(target, ast.Name)}
    actions = ast.literal_eval(assignments["ACTIONS"])
    role_node = assignments["ROLE_ACTIONS"]
    declared_roles = {ast.literal_eval(key): list(actions) if isinstance(value, ast.Call) else ast.literal_eval(value)
                      for key, value in zip(role_node.keys, role_node.values, strict=True)}
    role_cases = {
        "asset_preparer": ("REAL: preparó candidato22/datos/evidencia; escritura nativa Procurement/Cost/Schedule403. No se afirma un ensayo de cada permiso de su catálogo.", [pg("candidate"), pg("native_authorization")]),
        "asset_approver": ("REAL: aprobó ubicación13, adoptó datos, activó Asset9 y resolvió conflictos como actor independiente. asset.revise se conserva como contrato; no se ensayaron todas las revisiones positivas.", [pg("activation"), pg("asset_neg")]),
        "asset_criticality_approver": ("REAL: aprobó criticidad13 preparado por otro actor; permiso criticality.approve específico. No se deriva derecho de configuración oactivación.", [pg("candidate")]),
        "asset_maintenance_preparer": ("REAL: preparó estrategia/tarea/plan6 como actor327; su catálogo sólo prepara mantenimiento/documentos. No se afirma ejecución de mantenimiento.", [pg("operations")]),
        "asset_maintenance_approver": ("REAL: actor328 aprobó las definiciones preparadas por327 y marcó plan6 READY_FOR_CMMS. No se ensayó un rechazoHTTP de su propia preparación.", [pg("operations")]),
        "operations_preparer": ("REAL: actor329 registró fundamentos, assessment8 y preparación operacional; Acceptance6 fue decidida por330. No se infiere permiso operations.accept.", [pg("operations"), pg("operations_neg")]),
        "operations_acceptor": ("REAL: actor330 aceptó la preparación ajena, sin cambiar ni preparar retroactivamente sus fuentes. Permiso operations.accept específico.", [pg("operations")]),
        "cmms_preparer": ("REAL: actor331 preparó/validó/exportó paquete12; la aprobación fue de332 y adopción de333. No adquiere cmms.approve por preparar o exportar.", [pg("cmms"), pg("cmms_neg")]),
        "cmms_approver": ("REAL: actor332 aprobó paquete12 preparado por331. Autoaprobación de un actor con ambas facultades fue rechazada409; no son permisos de adopción automática.", [pg("cmms"), pg("cmms_neg")]),
        "cmms_adopter": ("REAL: actor333 registró adopción5 separada del preparador; suplemento registró rechazo6 con evidencia. Es decisión externa evidenciada, no una importación remota certificada.", [pg("cmms")]),
        "asset_configurator": ("REAL: preparó clase/atributos y perfil CMMS12; en UI preparó perfil50. No se infiere facultad de publicar su propia preparación.", [pg("candidate"), pg("cmms")]),
        "asset_publisher": ("REAL: publicó clase13/perfilCMMS12 y perfilUI50 ajenos. El catálogo incluye admin.configure y admin.publish; SoD sigue siendo obligatorio.", [pg("candidate"), pg("cmms")]),
        "organization_admin": ("CONTRATO SOURCE: ROLE_ACTIONS declara las27accionesO4A; no se acredita un ensayo de las27 para este rol. Los probes con actoradmin demuestran que tener ambas facultades no exime SoD; no se atribuye aquí su rol nativo por el mero aliasadmin.", [pg("asset_neg"), pg("operations_neg"), pg("cmms_neg")]),
        "operational_administrator": ("CONTRATO SOURCE: ROLE_ACTIONS declara las27accionesO4A. No hay actor dedicado que pruebe cada permiso de este rol; no se afirma queGET lo cree/asigne ni que se eliminen otras facultades nativas existentes.", [pg("no_dml")]),
    }
    for role, (note, selectors) in role_cases.items():
        record = next(row for row in data["08_PERMISSIONS"]["rows"] if row[0] == role)
        assert record[1] == ", ".join(declared_roles[role])
        add("08_PERMISSIONS", role, "CATÁLOGO EXACTO cotejado porAST; " + note, selectors,
            ["inspection:authority_map", "inspection:both_duties_before_sod"],
            scope="SOURCE_ROLE_CATALOG_WITH_RECORDED_ROLE_STEPS" if role not in {"organization_admin", "operational_administrator"} else "SOURCE_ROLE_CATALOG_NOT_ALL_ACTIONS_RUNTIME",
            evidence={"source": str(permissions_source.relative_to(ROOT)), "sha256": sha(permissions_source), "actions": declared_roles[role]})

    sod = {
        "author_cannot_publish": ("CONTRATO+POSITIVO: clave obligatoria del perfil y comparación de autores en publicación; enUI perfil50 se publicó por actor distinto. No se ejecutó un probeHTTP específico de autopublicación; no etiquetar como tal.", [pg("candidate"), unit("published_profile")], "SOURCE_RULE_AND_POSITIVE_INDEPENDENT_PUBLICATION"),
        "candidate_preparer_cannot_activate": ("REAL NEGATIVO: activation_same_author_with_both_duties devuelve403 ASSET_INDEPENDENT_DECISION_REQUIRED después de confirmar ambas facultades y preparar como eseautor. Asset9 fue activado por otro actor.", [pg("asset_neg"), pg("activation")], "REAL_AUTHORIZED_SELF_ACTIVATION_REJECTION"),
        "conflict_preparer_cannot_resolve": ("CONTRATO+POSITIVOS: core_resolve_conflict compara autores de las dos propuestas; ambos probesDRAFT resuelven por decisor distinto y conservan historia. No hay ensayoHTTP de autoresolución; el409 de VALIDATED acredita congelación, no SoD.", [pg("asset_neg")], "SOURCE_RULE_AND_INDEPENDENT_REAL_RESOLUTION"),
        "criticality_preparer_cannot_approve": ("REAL NEGATIVO: criticality_same_author_with_both_duties devuelve403 ASSET_INDEPENDENT_DECISION_REQUIRED con ambas facultades acreditadas. La aprobación normal usa autor/aprobador distintos.", [pg("asset_neg"), pg("candidate")], "REAL_AUTHORIZED_SELF_CRITICALITY_REJECTION"),
        "definition_author_cannot_approve": ("CONTRATO+POSITIVO: core_approve_location/core_candidate_action exigen independencia; ubicación13 fue aprobada por otro actor. No se ejecutó un probeHTTP dedicado de autoaprobación de definición.", [pg("candidate"), unit("terminal")], "SOURCE_RULE_AND_POSITIVE_INDEPENDENT_DEFINITION"),
        "handover_preparer_cannot_approve": ("REAL NEGATIVO: cmms_same_author_has_both_duties_but_cannot_approve devuelve409 CMMS_PACKAGE_INDEPENDENT_APPROVER_REQUIRED. Publicación/validación previa no autoriza la propia aprobación.", [pg("cmms_neg")], "REAL_AUTHORIZED_SELF_HANDOVER_REJECTION"),
        "maintenance_author_cannot_approve": ("CONTRATO+POSITIVO: foundation_action comprueba maintenance_author_cannot_approve; actor327 prepara y328 aprueba estrategia/tarea/plan6. No se ensayó rechazoHTTP de su propia preparación.", [pg("operations"), unit("task_pins")], "SOURCE_RULE_AND_POSITIVE_INDEPENDENT_MAINTENANCE"),
        "mapping_configurator_cannot_publish": ("CONTRATO+POSITIVO: publish_cmms_profile compara al publicador con autor delperfil y de todos sus mappings. Perfil12 fue preparado/publicado por actores distintos; no hay probeHTTP dedicado de autopublicación de mapping.", [pg("cmms"), unit("cmms_immutable")], "SOURCE_RULE_AND_POSITIVE_INDEPENDENT_MAPPING_PUBLICATION"),
        "operations_preparer_cannot_accept": ("REAL NEGATIVO: operations_same_author_has_both_duties_but_cannot_accept devuelve409 OPERATIONS_ACCEPTANCE_INDEPENDENT_ACCEPTOR_REQUIRED. Acceptance6 usa preparado329/aceptado330 desde preparación confiable del servidor.", [pg("operations_neg"), pg("operations"), unit("trusted_preparation")], "REAL_AUTHORIZED_SELF_OPERATIONS_REJECTION"),
        "technical_preparer_cannot_adopt": ("CONTRATO+POSITIVO: core_adopt_technical compara al actor con created_by; datos técnicos se adoptaron por actor distinto y los probes conservan ambas corrientes. No se ejecutó un probeHTTP dedicado de autoadopción.", [pg("candidate"), pg("asset_neg")], "SOURCE_RULE_AND_POSITIVE_INDEPENDENT_TECHNICAL_ADOPTION"),
    }
    for key, (note, selectors, scope) in sod.items():
        assert selected["asset_profile"]["content_json"]["separation_of_duties"][key] is True
        add("09_SOD", key, note, selectors, ["inspection:both_duties_before_sod", "inspection:published_configuration_only"], scope=scope)

    source_rows = {
        "11_O3C_TURNOVER_TRACEABILITY": ("O3C", selected["asset_candidate"]["turnover_acceptance_reference"], [pg("candidate"), pg("asset_neg")], ["inspection:current_punch_ncr"], "REAL: TurnoverAcceptance4/v1 fijado alSystem4/Subsystem4/Scope17; stale y superseded fueron rechazados409. Es consumo de O3C, no activación automática ni modificación de su aceptación."),
        "12_ENGINEERING_TRACEABILITY": ("Engineering", next(pin for pin in selected["asset_candidate"]["source_references"] if pin["source_type"] == "IFC_RELEASE"), [pg("candidate"), pg("asset_neg"), unit("plan_lineage")], ["inspection:explicit_scope_or_plan_lineage"], "REAL: IFC_RELEASE4/v1/hash del registro fijado en el candidato22; mapping Engineering conserva sujeto. Revisión no esTag. La cobertura PLAN→Scope adicional es de política, no un segundo E2E PG de otro modelo."),
        "13_PROCUREMENT_TRACEABILITY": ("Procurement", next(pin for pin in selected["asset_candidate"]["source_references"] if pin["source_type"] == "MATERIAL_ITEM"), [pg("candidate"), pg("asset_neg")], ["inspection:native_vendor_material_reuse", "inspection:equipment_native_lineage"], "REAL: MaterialItem4/v1/hash exactos; mapping de otro sujeto se rechazó422. Reutiliza catálogo nativo y no registra compras/inventario. El pin no se presenta como aceptación contractual ni identidad de activo."),
    }
    for sheet, (domain, pin, selectors, checks, note) in source_rows.items():
        record = data[sheet]["rows"][0]
        assert (record[1], record[2], record[3], record[4]) == (pin["source_type"], pin["source_id"], pin["source_version"], pin["source_hash"])
        add(sheet, matrix.validation_key(sheet, record), note, selectors, checks, scope="EXACT_REAL_SOURCE_PIN", evidence=pin)
    add("14_QUALITY_TRACEABILITY", "Quality",
        "REAL PIN: QUALITY_ACCEPTANCE4/v1/hashb458…5041 delScope17 en native_trace; las firmasQuality deltenant11 se conservaron. El adaptador releeNCR pertinente; no se afirma inspección final universal ni cierre deNCR porO4A.",
        [pg("candidate"), unit("quality_subject"), unit("native_projection")], ["inspection:current_native_quality_and_ncr_subjects", "inspection:native_authority_signatures"],
        scope="EXACT_REAL_QUALITY_PIN_AND_SOURCE_SUBJECT_CONTRACT", evidence=life["native_trace"]["quality_acceptance"])
    add("14_QUALITY_TRACEABILITY", "Field",
        "REAL PIN: FIELD_PRODUCTION4/v2/hashe324…5ba3 corresponde alScope17; no se infiere Scope de unITP/documento. Preservación de hechosField verificada; REWORK está cubierto por contrato de proyección, no por otro E2E positivo nuevo.",
        [pg("candidate"), unit("field_subject"), unit("not_document_subject")], ["inspection:field_native_signature_unchanged", "inspection:equipment_native_lineage"],
        scope="EXACT_REAL_FIELD_PIN_AND_REWORK_SOURCE_CONTRACT", evidence=life["native_trace"]["field_production"])

    foundation = selected["operations_assessment"]["source_snapshot"]["foundation"]
    mappings = {
        "AssetWarranty": (foundation["warranty"][0], "Garantía6 con vendor7, inicioTURNOVER4 y documentos; no claim ni recepción contractual.", [unit("warranty_basis")], ["inspection:warranty_not_claim", "inspection:warranty_bases"]),
        "SparePartRequirement": (foundation["spare_requirements"][0], "Requisito6: cantidad recomendada1EA y aplicabilidadAsset9; no stock físico.", [unit("bom"), unit("one_subject")], ["inspection:spares_are_requirements_not_stock"]),
        "AssetSpareMapping": (foundation["spares"][0], "Mapping6 enlaza requisito6 conMaterialItem4/UOM EA; no crea un maestro ni inventario.", [unit("bom"), unit("uom")], ["inspection:spare_fields_and_applicability"]),
        "AssetBOM": (foundation["boms"][0], "BOM6 versionada con componentes deMaterialItem4, cantidad1EA y alcanceAsset9; no transacción de almacén.", [unit("bom"), unit("effectivity")], ["inspection:versioned_native_material_bom"]),
        "MaintenanceStrategy": (foundation["maintenance"]["strategies"][0], "Estrategia6 PREVENTIVE APPROVED; autor327/aprobador328. No ejecuta mantenimiento.", [unit("task_pins")], ["inspection:strategy_templates_only"]),
        "TaskTemplate": (foundation["maintenance"]["tasks"][0], "Tarea6 APPROVED fija estrategia6, frecuencia1month/duración2h/rol canónico; sólo plantilla.", [unit("task_pins"), unit("canonical_roles")], ["inspection:task_fields_and_canonical_skill_role"]),
        "MaintenancePlanTemplate": (foundation["maintenance"]["plans"][0], "Plan6 READY_FOR_CMMS fija tarea6/v2/hash; preparación327/aprobación328; no WorkOrder programada.", [unit("task_pins")], ["inspection:approved_plan_ready_for_cmms_not_execution"]),
        "TrainingRequirement": (foundation["training_requirements"][0], "Requisito6 para rol784 fijado aAsset9; no catálogoHR/LMS.", [unit("canonical_roles")], ["inspection:training_references_not_lms"]),
        "TrainingEvidence": (foundation["training"][0], "Evidencia6 VERIFIED cubre requisito6 y rol784 con documento; evidencia de preparación, no certificaciónLMS.", [unit("canonical_roles"), unit("effectivity")], ["inspection:training_references_not_lms"]),
        "OperatingProcedureRequirement": (foundation["procedures"][0], "Procedimiento6 con rol784 y referenciasCDE; no autoría o copia del binario documental.", [unit("document_subject")], ["inspection:procedure_references_not_authoring"]),
    }
    for name, (fact, note, selectors, checks) in mappings.items():
        assert fact["asset_id"] == selected["active_asset"]["id"]
        add("15_MAINTENANCE_FOUNDATION", name, "REAL PG: " + note, [pg("operations"), *selectors], checks,
            scope="EXACT_REAL_OPERATIONAL_FOUNDATION", evidence={key: fact.get(key) for key in ("id", "version", "source_hash", "asset_id", "status")})
    for name, label, path, note, selectors, checks in (
        ("MeterDefinition", "Preparar metadatos del medidor", "/meters", "MetadataUI1 creada201 para Asset3/tenant5; PGAsset9 no contiene medidor. Es definición, no captura de lecturas ni mantenimiento ejecutado.", [unit("no_execution"), unit("cmms_units")], ["inspection:meter_metadata_only", "inspection:browser_provenance_continuation"]),
        ("StaffingGap", "Preparar capacidad de roles", "/staffing-gaps", "MetadataUI1 creada201 para Asset3/tenant5; PGAsset9 no contiene staffing y su perfil lo hace opcional. No se acredita un rechazo real de gap obligatorio ni un roster de personal.", [unit("canonical_roles"), unit("mandatory_policy")], ["inspection:capacity_gap_not_staff_roster", "inspection:browser_provenance_continuation"]),
    ):
        receipt = next(item for item in browser["steps"] if item["action"] == label)
        assert receipt["status"] == 201 and receipt["path"].endswith(path) and receipt["id"] == 1
        add("15_MAINTENANCE_FOUNDATION", name, "REAL UI+CONTRATO: " + note, selectors, checks,
            scope="REAL_OTHER_UI_CHAIN_METADATA_NOT_PG_ASSET9", evidence=receipt)

    dimension_notes = {
        "ASSET_ACTIVE_COMPLETE": "El assessment8 delAsset9 acredita su cadena de activación completa; no una nueva activación implícita.",
        "FUNCTIONAL_LOCATION": "El assessment8 verifica ubicación13 APPROVED y vigente para el sujeto exacto.",
        "CLASS_ATTRIBUTES": "Clase13 publicada y SERVICE adoptado satisfacen el perfil usado; no todas las taxonomías posibles.",
        "CRITICALITY_APPROVED": "Criticidad13 APPROVED se valida con rúbrica actual y aprobador independiente.",
        "O_M_MANUAL": "Categoría obligatoria satisfecha por mapping21 heredado de candidato22 y pinCDE exacto.",
        "AS_BUILT": "Categoría obligatoria satisfecha por mapping22 y EngineeringRevision8 AsBuilt/documento exacto.",
        "WARRANTY": "READY significa NO OBLIGATORIO en el perfil96; aunque existe garantía6, esta fila no demuestra un bloqueo de warranty obligatoria.",
        "SPARES": "Requisito6 cubierto por mapping6/material4 con unidad/aplicabilidad correctas.",
        "MAINTENANCE": "Plan6 aprobado/READY_FOR_CMMS y sus tareas/estrategia fijadas satisfacen la preparación exigida; sin ejecución.",
        "OPERATING_PROCEDURES": "Procedimiento6 obligatorio con rol y documentos actuales cubre el sujetoAsset9.",
        "TRAINING": "Requisito6 obligatorio cubierto por evidencia6 VERIFIED; no un LMS completo.",
        "STAFFING": "READY significa NO OBLIGATORIO por perfil96; listaPG vacía. No se afirma capacidad obligatoria demostrada ni ausencia general de gaps.",
        "DOCUMENT:21": "Documento/mapping21 corresponde aO_M_MANUAL; sólo el sujeto y referencias congeladas de esta evaluación.",
        "DOCUMENT:22": "Documento/mapping22 corresponde aAS_BUILT y su pinEngineering; no un documento por parecido de nombre.",
        "GAPS_PUNCH": "Se revalida la cadenaO3C fijada y su punch/NCR controlado; no una auditoría de todas las incidencias de la organización.",
        "CMMS_READINESS": "READY significa que CMMS no era obligatorio por política para esta aceptación; no prueba que el paqueteCMMS ya existiera al evaluar ni una activación externa.",
    }
    assessment = selected["operations_assessment"]
    for check in assessment["checks"]:
        assert check["state"] == "READY" and check["code"] in dimension_notes
        add("16_OPERATIONS_READINESS", check["code"], "REAL ASSESSMENT8: " + dimension_notes[check["code"]],
            [pg("operations"), unit("operations_dimensions")], ["inspection:fourteen_operations_dimensions"],
            scope="REAL_RECORDED_CHECK_WITH_POLICY_OPTIONALITY", evidence={"assessment_id": assessment["id"], "asset_id": assessment.get("asset_id", selected["active_asset"]["id"]), "check": check})

    cmms = {
        "Perfil destino": ("cmms_profile", "Perfil12 v3 PUBLISHED con mapping_snapshot y hash fijados; editor/publicador distintos. Contrato genérico, no producto comercial certificado.", [pg("cmms"), unit("cmms_immutable")], ["inspection:generic_target_contract"]),
        "Validación": ("cmms_validation", "Validación12 READY preservada, subject_version y hashes del paquete/perfil/mappings fijados. Es un resultado del corte, no validación ilimitada de cualquier sistema destino.", [pg("cmms"), pg("cmms_neg")], ["inspection:generic_target_contract"]),
        "Artefacto JSON": ("cmms_export", "Artefacto5 controlado, sin campo de estado propio; suSHA256/bytes se verificaron al descargar y manifest.import_success=false. No es tarea pendiente ni éxito de importación remota; source_hash es hash delregistro, noSHA delarchivo.", [pg("cmms"), unit("export")], ["inspection:download_sha256_and_import_success_false"]),
        "Decisión externa": ("cmms_adoption", "Decisión5 ADOPTED para paquete12, actor independiente y evidenciaCDE; representa aceptación externa registrada, sin llamada aCMMS ni ejecución de mantenimiento.", [pg("cmms"), unit("external_evidence")], ["inspection:export_is_not_import", "boundaries:no_external_cmms_write"]),
        "Paquete": ("cmms_package", "Paquete12 v6 ADOPTED conserva snapshot; no es el paquete17 usado en REJECTED/SUPERSEDED. El suplemento acredita ese ramal separado y preservó paquete12/Asset9.", [pg("cmms"), pg("scope_immutable")], ["inspection:cmms_successor_and_rejected_branches", "inspection:governed_authority_handoffs"]),
    }
    for key, (selected_key, note, selectors, checks) in cmms.items():
        fact = selected[selected_key]
        record = next(row for row in data["17_CMMS_HANDOVER"]["rows"] if row[0] == key)
        assert (record[1], record[2], record[4]) == (fact["id"], fact["version"], fact["source_hash"])
        add("17_CMMS_HANDOVER", key, "REAL PG: " + note, selectors, checks,
            scope="EXACT_RECORDED_CMMS_ENTITY_WITH_EXPLICIT_BOUNDARY", evidence={field: fact.get(field) for field in ("id", "version", "status", "source_hash", "sha256", "package_id")})
    expected = {(sheet, matrix.validation_key(sheet, row)) for sheet in rows for row in data[sheet]["rows"] if row[5] == "PENDIENTE"}
    actual = {(sheet, key) for sheet, entries in rows.items() for key in entries}
    assert actual == expected and len(actual) == 76
    return {"rows": rows, "scope": "Suplemento granular para revisión por raíz. No firma de negocio, no release ni aprobación visual de artefactos.",
            "input_sha256": {path: sha(QA / path) for path in (DATA, REVIEW, LIFECYCLE)},
            "junit_sha256": {path: sha(QA / path) for path in JUNITS if (QA / path).is_file()},
            "selector_observations": observations,
            "summary": {"rows": 76, "approved": sum(row["approved"] for sheet in rows.values() for row in sheet.values()),
                        "pending": sum(not row["approved"] for sheet in rows.values() for row in sheet.values()),
                        "sod_real_negative_rules": 4, "sod_source_plus_positive_rules": 6}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    value = build()
    print(json.dumps(value if args.json else value["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

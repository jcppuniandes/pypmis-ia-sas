"""Prepare a SOURCE/CONTRACT review proposal, not defect or release signoff.

No SQL, network or browser is opened. The optional JSON stdout is intended for
root review before it is used as a prepare_selection manual input. Runtime,
temporal, final rendering and defect decisions deliberately remain unapproved.
"""

import argparse
import ast
import hashlib
import json
import re
import subprocess

import build_matrix_data as matrix
import coverage_catalog as catalog

ROOT, QA = catalog.ROOT, catalog.QA


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def readable_notes(value):
    replacements = {
        "132E2E": "132 E2E", "13E2E": "13 E2E", "132rutas": "132 rutas", "38modelos": "38 modelos",
        "38CREATE": "38 CREATE", "38tablas": "38 tablas", "71guards": "71 guards", "0/0": "0/0",
        "de0083": "de 0083", "cadaendpoint": "cada endpoint", "cadaformulario": "cada formulario",
        "deestado": "de estado", "CONTRATO DEESTADO": "CONTRATO DE ESTADO", "diagramaO4A": "diagrama O4A",
        "no13": "no 13", "noCRUD": "no CRUD", "No se revisa aquí": "No se revisa aquí",
        "deO4A": "de O4A", "la siguienteWave": "la siguiente Wave",
        "delacta": "del acta", "elacta": "el acta", "unTag": "un Tag", "Maximo/SAP": "Maximo/SAP",
        "loopback5571": "loopback 5571", "SQLite": "SQLite", "porroot": "por root", "Project14": "Project 14",
        "evidenciaO4A": "evidencia O4A", "SHApy/sql": "SHA py/sql", "marcadorO3C": "marcador O3C",
        "cotejaORM": "coteja ORM", "70referenciaslegacy": "70 referencias legacy", "74canónicas": "74 canónicas",
        "COntenido": "Contenido", "modelosO4A": "modelos O4A", "móduloO4A": "módulo O4A",
        "No132": "No 132", "NO132": "NO 132", "preparaciónO4A": "preparación O4A",
        "con70": "con 70", "y74": "y 74", "porclase": "por clase", "metadataO4A": "metadata O4A",
        "asíel": "así el", "SQL ni": "SQL ni", "cadaentidad": "cada entidad",
        "plantillasO4A": "plantillas O4A", "de Scope": "de Scope", "contratoEXECUTED": "contrato EXECUTED",
        "no se codificó un conectorMaximo": "no se codificó un conector Maximo", "exportarJSON": "exportar JSON",
        "la fuente nativa o fecha explícita": "la fuente nativa o fecha explícita", "incidentesHSE": "incidentes HSE",
        "datosQuality": "datos Quality", "FKsecurity_roles": "FK security_roles", "nombresWBS": "nombres WBS",
        "eseensayo": "ese ensayo", "GETfuturo": "GET futuro", "ASSET_ACTIVATION": "ASSET_ACTIVATION",
        "deobservation": "de observation", "la base poblada": "la base poblada", "upgrade0083": "upgrade 0083",
        "downgradevacío0082": "downgrade vacío 0082", "Sólo declaración": "Sólo declaración",
        "lastransiciones": "las transiciones", "unenum": "un enum", "columnas inventariadas": " columnas inventariadas",
        "propias declaradas": " propias declaradas", "restricciones deestado": " restricciones de estado",
        "campo(s)": "campo(s) ", " y0": " y 0", " y1": " y 1", " y2": " y 2", " y3": " y 3",
        "NOsignoff": "NO signoff", "NORELEASE": "NO RELEASE", "NOcertificación": "NO certificación",
        "inspecciónfuente": "inspección fuente", "mejorasO4A": "mejoras O4A",
    }
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"note", "scope", "description"} and isinstance(item, str):
                for old, new in replacements.items():
                    item = item.replace(old, new)
                value[key] = item
            else:
                readable_notes(item)
    elif isinstance(value, list):
        for item in value:
            readable_notes(item)
    return value


# Each note records a particular source finding and its matching test selector.
# These are not assertions that a live command, branch or final release passed.
SOURCE_FINDINGS = {
    "inspection:entry_authorities": (
        "El fixture reutiliza EnterpriseWorkspace/Scope/Plan, Engineering, Procurement, Field, Quality y la cadena O3C; el backend O4A integra sus servicios por referencias, no introduce identidades sustitutas. Es inspección del código de entrada, no13E2E ejecutados.",
        "fixture sources subject baseline", "native_protocol model_subjects"),
    "inspection:authority_map": (
        "AssetEquipment/AssetVersion y FunctionalLocation son maestros O4A; AssetSourcesMixin consume autoridades nativas y OperationsAcceptance/CMMSActivationDecision son decisiones separadas. El mapa no concede permisos de escritura a los dominios consumidos.",
        "models sources subject operations_models permissions", "identities no_auto native_projection"),
    "inspection:all_authority_separations": (
        "Las identidades Scope/System/Subsystem, ubicación funcional, candidato, activo, plantillas, aceptación operativa y adopción CMMS son clases/objetos distintos. Los DTO excluyen ejecuciones, inventario y activación automática. La ejecución real exige sus gates específicos.",
        "models foundation_models operations_models schemas foundation_schemas operations_schemas", "identities no_auto no_execution export"),
    "inspection:canonical_asset_authority": (
        "models.py declara AssetEquipment con identidad estable y current_version_id, y AssetVersion con snapshot propio; core_activate_asset es el comando que crea/adopta el activo. Crear un candidato no inserta AssetEquipment.",
        "models core", "identities assessment_required"),
    "inspection:canonical_project_prefix": (
        "Las rutas operativas declaran /projects/{workspace_id} en los routers O4A; los perfiles y clases administrativas son de tenant y quedan bajo /admin. El prefijo API es /api/v1/asset-information; este juicio es de contrato montado, no ejecución de cadaendpoint.",
        "router core_router foundation_router operations_router inventory", "scope"),
    "inspection:api_resource_equivalents": (
        "Se revisaron los recursos equivalentes de locations/candidates/assets, technical-data, criticality, foundations, readiness, CMMS, trace/history y sus routers. Nombres equivalentes siguen la convención existente; el inventario132 no representa132E2E.",
        "router core_router foundation_router operations_router queries", "pure_reads"),
    "inspection:approved_plan_ready_for_cmms_not_execution": (
        "MaintenancePlanTemplate conserva task_references; foundation_action sólo permite aprobación y READY_FOR_CMMS según estado. El modelo no añade WorkOrder, backlog, fecha programada ejecutable ni un motor de mantenimiento.",
        "foundation foundation_models foundation_schemas migration_sql", "task_pins transitions no_execution"),
    "inspection:configured_not_hardcoded_rubric": (
        "Los criterios, pesos, límites y bandas proceden del perfil publicado; weighted_criticality valida pesos/rangos y bandas no ambiguas. SAFETY/ENVIRONMENT/SERVICE son valores semilla configurables, no una taxonomía sectorial obligatoria.",
        "policy profiles core", "criticality criticality_scores criticality_bands"),
    "inspection:criticality_is_not_project_or_hse_risk": (
        "AssetCriticalityAssessment almacena criteria_snapshot/scores/result/band como entidad O4A. core_assess_criticality no crea ni modifica entradas de riesgo del proyecto o incidentesHSE; su autoridad es la criticidad del activo.",
        "models core policy", "criticality no_auto"),
    "inspection:typed_attributes_preserve_versions": (
        "Las definiciones de clase tienen tipos y restricciones administrados; los valores técnicos preservan tipo/unidad y la versión activada fija classification_snapshot/technical_snapshot. Document references se enriquecen con el pin CDE resuelto antes de persistir.",
        "models core schemas", "attribute_types attribute_definition document_pin"),
    "inspection:conflict_resolution_keeps_both_sources": (
        "AssetDataConflict conserva existing/proposed data, valores y referencias; core_resolve_conflict registra KEEP_EXISTING o ADOPT_PROPOSED con SoD y motivo. Resolver no borra propuestas ni sustituye la adopción técnica explícita posterior.",
        "models core", "technical_evidence decision_append_only"),
    "inspection:native_vendor_material_reuse": (
        "sources.py/foundation_service.py consultan ProcurementVendor y ProcurementMaterialItem; AssetWarranty referencia vendor_id y repuestos/BOM guardan material_item_id/pins. No se declaró un segundo maestro de proveedor o materiales O4A.",
        "sources foundation foundation_models", "bom model_subjects"),
    "inspection:warranty_bases": (
        "El perfil ofrece TURNOVER/RFSU/STARTUP/EXPLICIT_DATE. _prepare_warranty resuelve la fuente nativa o fecha explícita y valida inicio/fin. CONTRACT_ACCEPTANCE se rechaza422 por falta de autoridad nativa: esta limitación no es integración contractual disponible.",
        "policy foundation foundation_schemas sources", "warranty_basis"),
    "inspection:warranty_not_claim": (
        "AssetWarranty sólo persiste cobertura, proveedor, términos, fechas y documentación. La rama de preparación no emite Claim/Notice/cambio contractual ni certificado de pago; fecha explícita y evento nativo no se confunden.",
        "foundation_models foundation foundation_schemas", "warranty_basis no_auto"),
    "inspection:no_contract_claim_notice": (
        "La garantía y la aceptación operacional no invocan comandos Contracts. El adaptador CONTRACT_ACCEPTANCE falla cerrado422 y no toma contratoEXECUTED o certificado de pago como aceptación contractual equivalente.",
        "sources foundation operations", "warranty_basis no_auto"),
    "inspection:cde_binary_authority": (
        "_document reutiliza controles canónicos CDE de binding, attachment, versión, hash y permisos; agrega rechazo de estados void/superseded. Las entidades O4A guardan referencias/snapshots; el JSON de exportación CMMS es un artefacto propio, no copia del binario CDE.",
        "base sources foundation core", "current_cde document_pin as_built"),
    "inspection:spares_are_requirements_not_stock": (
        "SparePartRequirement almacena cantidad recomendada y AssetSpareMapping identifica el material canónico. No hay stock_on_hand, movimiento, reserva ni recepción en los modelos o DTO O4A de repuestos.",
        "foundation_models foundation_schemas foundation", "bom no_execution"),
    "inspection:spare_fields_and_applicability": (
        "Se revisaron spare_type, descripción, recommended_quantity, uom, critical_spare, material_item_id, part_number y technical_references. FoundationSubject exige candidato o activo exacto y la aplicabilidad preserva Scope/clase/sistema cuando se declara.",
        "foundation_models foundation_schemas foundation", "one_subject effectivity bom uom"),
    "inspection:no_stock_requisition_or_issue_authority": (
        "Las ramas spare-requirements/spares/boms sólo preparan hechos O4A y consultan material/UOM nativos. Los DTO rechazan campos de stock y work_order; no se añaden requisiciones, compras, valorización o transacciones de almacén.",
        "foundation_models foundation_schemas foundation", "no_execution bom"),
    "inspection:versioned_native_material_bom": (
        "AssetBOM guarda components_json versionado y FoundationFact aporta effective_from/effective_to; cada componente resuelve material_item_id/UOM con _foundation_material. La BOM no duplica el catálogo nativo.",
        "foundation_models foundation_schemas foundation", "bom effectivity frozen_subject"),
    "inspection:strategy_templates_only": (
        "MaintenanceStrategy selecciona estrategia del perfil y requiere aprobación independiente; TaskTemplate/PlanTemplate son preparación versionada para transferencia. No existe en estos modelos ejecución de tareas ni creación de WorkOrders.",
        "foundation_models foundation foundation_schemas policy", "task_pins no_execution"),
    "inspection:task_fields_and_canonical_skill_role": (
        "TaskTemplate declara strategy_id/pin, frequency_basis/interval/time_uom, skill_role_reference FKsecurity_roles, duration/duration_uom y referencias de seguridad. El servicio valida rol configurado y task_references exactas para el plan.",
        "foundation_models foundation foundation_schemas", "task_pins canonical_roles"),
    "inspection:meter_metadata_only": (
        "MeterDefinition contiene meter_type/uom/measurement_basis como FoundationFact. El DTO no acepta lecturas ni work_order; la preparación valida UOM pero no incorpora captura operacional continua.",
        "foundation_models foundation_schemas foundation", "no_execution cmms_units"),
    "inspection:fourteen_operations_dimensions": (
        "_evaluate_operations_readiness y _foundation_readiness reúnen activo, ubicación, clase/atributos, criticidad, documentos, warranty, spares, mantenimiento, procedimientos, capacitación, staffing, punch/NCR y CMMS según perfil. La función de lectura no inserta la aceptación.",
        "operations foundation policy", "operations_dimensions mandatory_foundation mandatory_policy"),
    "inspection:procedure_references_not_authoring": (
        "OperatingProcedureRequirement contiene rol, proveedor opcional, fecha requerida, mandatory y document_references CDE. No hay editor/versionador de binarios de procedimientos ni un nuevo módulo documental de autoría O4A.",
        "foundation_models foundation_schemas foundation", "document_subject mandatory_foundation"),
    "inspection:training_references_not_lms": (
        "TrainingRequirement/TrainingEvidence usan rol canónico, proveedor, fecha, estado y documentos; se comprueba igualdad de rol/proveedor con el requisito. Son evidencia de readiness y no un maestro HR/LMS o empleados.",
        "foundation_models foundation_schemas foundation", "canonical_roles effectivity mandatory_foundation"),
    "inspection:capacity_gap_not_staff_roster": (
        "StaffingGap sólo referencia SecurityRole y capacidades requerida/disponible/UOM; cuando required_staffing=true el cálculo exige registros y available>=required. No hay nómina, empleado o roster. Esta inspección no afirma que el perfil opcional delhappy-path probara un gap obligatorio enPG.",
        "foundation_models foundation_schemas foundation policy", "canonical_roles mandatory_policy operations_dimensions"),
    "inspection:generic_target_contract": (
        "CMMSIntegrationProfile/CMMSFieldMapping modelan entidad/campo requerido, formato, longitud, enumeración y UOM del destino. La validación utiliza un vocabulario permitido; no se codificó un conectorMaximo/SAP ni se certifica compatibilidad comercial por exportarJSON.",
        "operations_models operations_schemas operations", "cmms_format cmms_units cmms_export"),
    "inspection:export_is_not_import": (
        "controlled_json_export y _cmms_export_payload fijan import_success=false; el comando export persiste contenido/manifiesto/SHA y deja EXPORTED. ADOPTED/REJECTED sólo aparecen en un comando explícito con evidencia externa y actor independiente.",
        "operations operations_models operations_schemas", "export external_evidence cmms_export"),
    "inspection:published_configuration_only": (
        "_asset_profile filtra AdminConfiguration published y alcance/ventana vigentes; clases y CMMSProfiles tienen publicación independiente. Drafts administrativos no autorizan hechos operativos; la excepción de historia draft queda limitada a su propio perfil.",
        "profiles policy core operations migration_sql", "published_profile definition_profile profile_read"),
    "inspection:reuse_existing_shell": (
        "WorkspaceOperationalPage y navigator agregan Asset Information/Operations Readiness al shell existente; no hay aplicación paralela. ADMIN utiliza AssetProfilesAdminView y USER el workspace con acciones derivadas de permisos backend.",
        "shell navigation ui admin_ui", "scope"),
    "inspection:all_eighteen_minimum_views": (
        "Se revisaron forms.ts/AssetInformationWorkspace: dashboard,locations,candidates,assets/detail,technical,criticality,docs,warranty,spares/BOM,strategies,tasks,Operations,CMMS packages/validation/mappings,trace/history están declarados. Es presencia de vistas, no prueba de cadaformulario; Chromium conserva su gate separado.",
        "ui forms admin_ui", "operations_dimensions cmms_foundations"),
    "inspection:positive_scope_dimensions": (
        "Los catálogos de colecciones, modelos y formularios cubren identidad, clasificación, documentación, foundations y CMMS del alcance positivo. La presencia estática no sustituye las tres cadenas PostgreSQL ni la UAT real requeridas por la cláusula7.",
        "models foundation_models operations_models forms ui", "attribute_types operations_dimensions cmms_foundations"),
    "inspection:both_duties_before_sod": (
        "El probe _has_duties consulta configuración y exige ambas autorizaciones antes de preparar como admin y rechazar la propia decisión. Así el ensayo distingue SoD de un403 por falta de permiso. La ejecución formal todavía debe acreditarse en su JUnit/negative_cases seleccionado.",
        "api_probes permissions core operations", "trusted_preparation cmms_independence"),
    "inspection:current_punch_ncr": (
        "_validate_candidate_lineage relee CompletionPunchItem y QualityNCR actuales al sujeto/instante; punch abierto necesita aceptación exacta no bloqueante y NCR pertinente debe estar cerrado. Un certificadoO3C anterior no basta para ocultar incidencias posteriores.",
        "sources subject operations", "native_protocol quality_subject exact_scope"),
    "inspection:current_native_quality_and_ncr_subjects": (
        "native_subjects.source_scope_id sólo sigue las relaciones nativas tipadas Quality→Field→Scope; documentos o readiness de contexto no se convierten en sujeto. sources.py comprueba NCR actual del Scope exacto sin modificar Quality.",
        "subject sources", "quality_subject not_document_subject native_projection"),
    "inspection:equipment_native_lineage": (
        "La fuente física debe ser MATERIAL_ITEM/MATERIAL_REQUIREMENT/FIELD_EQUIPMENT_REFERENCE/SCOPE_BIM_OBJECT admisible. Los mappings de sistema/subsistema/Scope eliminan coincidencias por nombre y ambigüedad; EngineeringRevision no se promociona a unTag físico.",
        "sources subject core", "tag exact_scope field_subject"),
    "inspection:explicit_scope_or_plan_lineage": (
        "EngineeringMapping efectivo debe tener target_kind SCOPE o PLAN; para PLAN se consulta PlanItemScopeLink con plan_item_id/scope_item_id canónicos y created_at<=observed_at. No se usa una columna inexistente Plan.scope_id ni nombresWBS.",
        "sources subject", "plan_lineage plan_absent exact_scope"),
    "inspection:trace_history_reason_actor_versions": (
        "AssetHistory registra entidad/id/versión/evento/estados/actor/motivo/snapshot; el ledger conserva idempotencia. queries.trace/history consultan esta procedencia sin generar aprobaciones. La inmutabilidad SQL/ORM tiene pruebas específicas separadas.",
        "base models queries operations migration_sql", "decision_append_only append_only"),
    "inspection:explicit_asset_and_location_successors": (
        "core_revise_location genera FunctionalLocationVersion; la sucesión del activo exige successor_of_asset_id/supersedes_candidate_id y versión previa exactos. AssetVersion fija snapshots y la identidad estable sólo avanza su puntero autorizado; no se sobrescriben versiones terminales.",
        "models core migration_sql", "terminal frozen_candidate append_only"),
    "inspection:no_parallel_native_masters": (
        "Los38CREATE TABLE de0083 pertenecen al namespaceO4A y referencian EnterpriseWorkspace, SecurityRole, ProcurementVendor/MaterialItem y autoridadesO3C existentes. No hay CREATE/ALTER de tablas nativas en la migraciónO4A.",
        "migration_sql migration_py models foundation_models operations_models", "migration_native migration_exact model_subjects"),
    "inspection:no_existing_asset_master": (
        "La búsqueda de clases Asset/Equipment/FunctionalLocation fuera de asset_information encontró FieldEquipmentReference/EquipmentUsage y DTOsQuality, no otro maestro mantenible con identidad estable y versiones. La conclusión es del checkout inspeccionado, no una afirmación histórica sobre otra rama.",
        "inventory models sources subject", "identities model_subjects tag"),
    "inspection:literal_postgresql5571_not_sqlite": (
        "backend_validation/serve_backend fijan postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a; el fixture comprueba dialecto/host/puerto/base y excluye14. No se usa SQLite como evidencia crítica. Esta inspección de aislamiento no autoriza operaciones de producción.",
        "backend_qa backend_runtime fixture migration_qa", "migration_inventory"),
    "inspection:no_next_wave_authorized": (
        "Esta propuesta sólo inspeccionaO4A y no concede autorización para la siguienteWave; los scripts de selección generanJSONQA y el informe exige decisión separada. No se incorpora mantenimiento ejecutable como consecuencia del cierre técnico.",
        "context report backend_qa", "no_execution report_gates"),
    "boundaries:no_external_cmms_write": (
        "El móduloO4A no importa clientesHTTP/red para el destino: export generaJSON controlado enDB y adoption-decisions registra referencia/documento externo mediante comandos internos. No hay credenciales de conexión ni llamada automática aCMMS; ADOPTED es evidencia declarada, no integración de escritura certificada.",
        "operations operations_models operations_schemas operations_router", "export external_evidence cmms_export"),
}


def proposal():
    catalog.validate()
    inventory = json.loads((QA / "source-inventory.json").read_text("utf-8"))
    baseline = json.loads((QA / "o3c-baseline-preservation.json").read_text("utf-8"))
    metadata_fresh = all((ROOT / p).is_file() and digest(ROOT / p) == value for p, value in inventory["source_sha256"].items())
    checks = {}
    for key, (note, sources, units) in SOURCE_FINDINGS.items():
        filenames = [catalog.SOURCES[source] for source in sources.split()]
        checks[key] = {"approved": True, "note": note, "review_scope": "SOURCE_OR_CONTRACT_ONLY",
                       "sources": filenames, "source_sha256": {p: digest(ROOT / p) for p in filenames},
                       "selectors": [catalog.node(*catalog.UNITS[name]) for name in units.split()]}
    # Actual saved proofs already available, independently rechecked read-only.
    baseline_current = bool(baseline["sha256"]) and all(digest(ROOT / p) == value for p, value in baseline["sha256"].items())
    checks["inspection:o3c_release"] = {"approved": baseline_current,
        "note": f"Se releyó o3c-baseline-preservation.json: marcadorO3C liberado y {len(baseline['sha256'])}hashes coinciden con los archivos actuales. Esto preserva ese corte; no liberaO4A.",
        "evidence": {"path": "o3c-baseline-preservation.json", "sha256": digest(QA / "o3c-baseline-preservation.json")}}
    checks["inspection:inherited_debt_ids"] = {"approved": True,
        "note": "Las seis identidades heredadas se conservan: " + ", ".join(baseline["inherited_debt"]) + ". No se revisa aquí su cierre ni la disposición de deuda nueva."}
    checks["inspection:no_inferred_debt_closure"] = {"approved": True,
        "note": "baseline.py/report_content.py y el driver mantienen las identidades heredadas; no se emite cierre automático por cambiosO4A. La disposición final requiere registro de defectos/deuda revisado porroot."}
    migration_path = QA / "migration-draft-audit-fixed/round-trip.json"
    migration = json.loads(migration_path.read_text("utf-8"))
    migration_fresh = all(digest(ROOT / f"backend/alembic/versions/20261124_0083_asset_information.{ext}") == migration[f"migration_{ext}_sha256"] for ext in ("py", "sql"))
    checks["inspection:empty_upgrade_downgrade_upgrade"] = {"approved": migration["status"] == "PASS" and migration_fresh,
        "note": "El proof real guardado registra upgrade0083(38tablas/71guards), downgradevacío0082(0/0) y upgrade0083(38/71), con conteos nativos conservados. Sus SHApy/sql siguen coincidiendo; no se volvió a ejecutar ni se permite downgrade de la base poblada.",
        "evidence": {"path": str(migration_path.relative_to(QA)), "sha256": digest(migration_path)}}
    before_path, after_path = QA / "project-14/preservation-before.json", QA / "project-14/preservation-after-final-20261128.json"
    before, after = (json.loads(path.read_text("utf-8")) for path in (before_path, after_path))
    checks["inspection:independent_project14_before_after"] = {"approved": before.get("read_only") is True and after.get("read_only") is True and before["observation"] == after["observation"],
        "note": "Se compararon exclusivamente archivos de observación independientes: read_only=true en ambos e igualdad exacta deobservation, con70referenciaslegacy y74canónicas. No se abrióSQL ni se escribióProject14 durante esta auditoría.",
        "evidence": [{"path": str(path.relative_to(QA)), "sha256": digest(path)} for path in (before_path, after_path)]}
    checks["inspection:132_mounted_routes"] = {"approved": metadata_fresh and len(inventory["routes"]) == 132,
        "note": "source-inventory.json contiene132pares método/ruta distintos, con fuentes actuales fijadas porSHA; los132nombres deendpoint resuelven medianteAST sus firmas. Es inventario/contrato, NO132rutas ejecutadas ni132E2E."}
    checks["inspection:38_owned_tables"] = {"approved": metadata_fresh and len(inventory["tables"]) == 38,
        "note": "Los38modelos del inventario se cotejan porclase/__tablename__/columnasdeclaradas y CREATE TABLE0083; los selectores de política comparanORM/DDL exacto. Este resultado es estructural, noCRUD completo de cadaentidad."}
    declared_manual = {value for row in catalog.CLAUSES.values() for value in row["required_checks"]
                       if value.startswith(("inspection:", "artifacts:", "defects:", "release:", "targeted:"))}
    for key in sorted(declared_manual - checks.keys()):
        checks[key] = {"approved": False,
                       "note": "PENDIENTE: requiere evidencia formal actual o revisión final específica; esta auditoría de código no acredita ejecución, render, aceptación ni cierre de defectos."}
    checks["temporal:no_future_historical_activation"] = {"approved": False,
        "note": "PENDIENTE proof real dedicado: candidatoREADY nuevo y activación histórica entre validated_at y assessment.created_at debe rechazarse422 ASSET_ACTIVATION_CANNOT_BACKDATE_APPROVAL, sinactivo ni cambios nativos. Rechazar GETfuturo no sustituye eseensayo."}
    checks["inspection:no_production_operations"] = {"approved": False,
        "note": "Los scripts inspeccionados están acotados aloopback5571/O4A, pero la atestación de ejecución real/no producción debe revisarse porroot con los manifiestos finales; no se firma desde una inspección de código."}
    checks["inspection:execution_sequence_and_immutable_proof_cuts"] = {"approved": False,
        "note": "PENDIENTE revisión de cronología/cortes realmente seleccionados. Se conservaron intentos fallidos y no se permite rebasar baselines, pero esta propuesta no certifica la secuencia final ni sustituye elacta."}
    rows = {name: {} for name in ("02_AUTHORITY", "03_DOMAIN_MODEL", "07_STATUSES", "10_INTEGRATIONS", "18_API")}
    sql_path = ROOT / catalog.SOURCES["migration_sql"]
    ddl = sql_path.read_text("utf-8")
    selectors = [catalog.node(*catalog.UNITS[name]) for name in ("migration_inventory", "migration_exact")]
    for item in inventory["tables"]:
        source = "backend/" + item["source"]
        tree = ast.parse((ROOT / source).read_text("utf-8"))
        matches = [value for value in tree.body if isinstance(value, ast.ClassDef) and value.name == item["entity"]]
        assert len(matches) == 1, item["entity"]
        cls = matches[0]
        table = [value.value.value for value in cls.body if isinstance(value, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == "__tablename__" for target in value.targets)
                 and isinstance(value.value, ast.Constant)]
        assert table == [item["table"]], item["entity"]
        declared = {value.target.id for value in cls.body if isinstance(value, ast.AnnAssign) and isinstance(value.target, ast.Name)}
        assert declared.issubset({field["name"] for field in item["fields"]}), item["entity"]
        assert re.search(r"CREATE TABLE " + re.escape(item["table"]) + r"\s*\(", ddl), item["table"]
        rows["03_DOMAIN_MODEL"][item["entity"]] = {"approved": True,
            "note": f"ESQUEMA: {item['entity']}→{item['table']}; {len(item['fields'])}columnas inventariadas, {len(declared)}propias declaradas y CREATE TABLE0083 cotejados. No acreditaCRUD/E2E completo de estaentidad.",
            "sources": [source, catalog.SOURCES["migration_sql"]], "selectors": selectors,
            "checks": ["inspection:38_owned_tables"], "review_scope": "SCHEMA_ONLY"}
        state = [value for value in item["constraints"] if re.search(r"\b(status|state)\b", value, re.IGNORECASE)]
        status_fields = [field["name"] for field in item["fields"] if field["name"] in {"status", "state"}]
        detail = (f"campo(s){','.join(status_fields)} y{len(state)}restricciones deestado ORM/DDL" if status_fields
                  else "sin campo status/state: hecho/versionado append-only, no se inventa unenum deestados")
        rows["07_STATUSES"][item["entity"]] = {"approved": True,
            "note": f"CONTRATO DEESTADO: {item['entity']}, {detail}. Sólo declaración/restricciones y guardas estructurales; no prueba todas lastransiciones reales.",
            "sources": [source, catalog.SOURCES["migration_sql"]],
            "selectors": [catalog.node(*catalog.UNITS[name]) for name in ("migration_exact", "migration_guards")],
            "checks": ["inspection:38_owned_tables"], "review_scope": "STATE_SCHEMA_ONLY"}
    for item in inventory["routes"]:
        headers = matrix.api_headers(item)
        assert not any(value.startswith("PENDIENTE") for value in headers), item
        key = item["method"] + " " + item["path"]
        rows["18_API"][key] = {"approved": True,
            "note": f"CONTRATOAST ({item['name']}): If-Match={headers[0]}; Idempotency-Key={headers[1]}. Ruta/firma fuente cotejada; NO ejecución individual ni132E2E. Autorización y resultados reales requieren casos específicos.",
            "sources": ["backend/" + item["source"]], "selectors": [],
            "checks": ["inspection:132_mounted_routes", "inspection:canonical_project_prefix"], "review_scope": "API_SIGNATURE_ONLY"}
    for domain, authority, integration, boundary in matrix.AUTHORITY:
        for sheet in ("02_AUTHORITY", "10_INTEGRATIONS"):
            rows[sheet][domain] = {"approved": False,
                "note": f"Mapa fuente: {domain} conserva {authority}; límite declarado: {boundary}. Falta vincular/revisar los pasos y hashes nativos del cortePG formal actual antes deaprobar esta fila; no se infiere integración completa.",
                "selectors": [], "checks": ["inspection:authority_map"], "review_scope": "AUTHORITY_PENDING_RUNTIME_REVIEW"}
    formal_path = QA / "pg-release-lint-closed-20261128/result.json"
    lifecycle_path = formal_path.parent / "lifecycle-evidence.json"
    formal = json.loads(formal_path.read_text("utf-8")) if formal_path.is_file() else {}
    complete = (formal.get("status") == "PASS" and formal.get("test_selection") == "complete"
                and formal.get("source_unchanged") is True
                and formal.get("counts") == {"tests": 16, "failures": 0, "errors": 0, "skipped": 0}
                and bool(formal.get("source_sha256"))
                and all(digest(ROOT / p) == sha for p, sha in formal["source_sha256"].items()))
    if complete and lifecycle_path.is_file():
        life = json.loads(lifecycle_path.read_text("utf-8"))
        complete = (life.get("native_unchanged") is True and bool(life.get("native_before"))
                    and life["native_before"] == life.get("native_after") and life.get("project_14_used") is False)
    if complete:
        selected, trace = life["selected"], life["native_trace"]
        proof = {"path": str(lifecycle_path.relative_to(QA)), "sha256": digest(lifecycle_path),
                 "result_path": str(formal_path.relative_to(QA)), "result_sha256": digest(formal_path)}
        native_groups = {
            "cost": [name for name in life["native_before"] if name.startswith("cost_")],
            "forecast": [name for name in life["native_before"] if name.startswith("forecast_")],
            "field": [name for name in life["native_before"] if name.startswith("field_")],
            "schedule": ["schedule_versions"],
            "cde": ["documents", "document_attachments"],
        }
        for domain, tables in native_groups.items():
            assert tables and all(life["native_before"][name] == life["native_after"][name] for name in tables)
            checks[f"inspection:{domain}_native_signature_unchanged"] = {"approved": False, "observed_result": "PASS", "requires_root_review": True,
                "note": f"En el corte formal de16pruebas PASS del tenant {life['tenant_id']}, los hashes MD5 deterministas por contenido de {', '.join(tables)} coinciden exactamente antes/después. Se observó conservación en ese ensayo, no una prueba de carga o regresión exhaustiva del dominio. Requiere revisión de root.",
                "evidence": proof, "native_table_hashes": {name: life["native_before"][name] for name in tables},
                "selectors": [catalog.node("pg", catalog.POSTGRES[name]) for name in ("activation", "operations", "cmms")]}
        checks["inspection:native_authority_signatures"] = {"approved": False, "observed_result": "PASS", "requires_root_review": True,
            "note": f"El corte formal completo registra {len(life['native_before'])} colecciones nativas del tenant {life['tenant_id']} idénticas por contenido antes/después de16pruebas O4A. Son hashes MD5 del harness, no SHA ni una atestación sobre todas las bases del usuario. Requiere revisión de root.",
            "evidence": proof, "native_table_hashes": life["native_before"]}
        cases = life["negative_cases"]
        positive = [row for row in cases if row["case"] in {"positive_conflict_resolution_adopt_proposed", "positive_conflict_resolution_keep_existing"}]
        checks["inspection:conflict_resolution_positive_branch"] = {"approved": False, "observed_result": "PASS" if len(positive) == 2 and all(row["status"] == 200 and row.get("evidence", {}).get("history") for row in positive) else "PENDIENTE", "requires_root_review": True,
            "note": "El corte formal contiene ambos probes positivos DRAFT, ADOPT_PROPOSED y KEEP_EXISTING, con IDs/versiones/hash, valores antes/después e historia; resuelven y adoptan por separado. No afirman activación/readiness completa de esos candidatos auxiliares. Requiere revisión de root.",
            "evidence": proof, "selectors": [catalog.node("pg", catalog.POSTGRES["asset_neg"])]}
        contract = [row for row in cases if row.get("code") == "ASSET_NATIVE_CONTRACT_ACCEPTANCE_AUTHORITY_UNAVAILABLE"]
        checks["targeted:contract_acceptance_unsupported_422"] = {"approved": False, "observed_result": "PASS" if bool(contract) and all(row["status"] == 422 for row in contract) else "PENDIENTE", "requires_root_review": True,
            "note": "El GET real del adaptador CONTRACT_ACCEPTANCE devolvió422 con el código específico de autoridad nativa no disponible. Se valida el límite fail-closed, NO la disponibilidad de una aceptación contractual canónica ni una integración comercial exitosa. Requiere revisión de root.",
            "evidence": proof, "selectors": [catalog.node("pg", catalog.POSTGRES["asset_neg"])]}
        export = selected["cmms_export"]
        checks["inspection:download_sha256_and_import_success_false"] = {"approved": False, "observed_result": "PASS" if export["manifest"].get("import_success") is False else "PENDIENTE", "requires_root_review": True,
            "note": f"test_generic_cmms_handover_export_and_external_adoption pasó en el corte formal: descarga del artefacto {export['id']} verificada contra SHA256 {export['sha256']} e import_success=false. El paquete {selected['cmms_package']['id']} ADOPTED exige una decisión externa distinta de exportar. Requiere revisión de root.",
            "evidence": proof, "selectors": [catalog.node("pg", catalog.POSTGRES["cmms"])]}
        domain_details = {
            "Asset Information": (f"Asset {selected['active_asset']['id']} ACTIVE deriva del candidato {selected['active_asset']['activated_candidate_id']} mediante activación explícita; identidad y versión propias de O4A.", "activation"),
            "Functional Locations": (f"FunctionalLocation {selected['asset_location']['id']} APPROVED y versión {selected['asset_location']['current_version_id']} se mantienen separadas de System {trace['system_id']} y Subsystem {trace['subsystem_id']}.", "candidate"),
            "Engineering": (f"IFC_RELEASE {next(pin['source_id'] for pin in selected['asset_candidate']['source_references'] if pin['source_type']=='IFC_RELEASE')} y AsBuilt EngineeringRevision {trace['engineering_as_built']['source_id']} se consumen mediante pins; hashes engineering_deliverables/revisions/releases no cambian.", "candidate"),
            "Procurement": (f"MaterialItem {trace['material_item_id']} se consume sin crear compras/inventario; hashes procurement_material_* preservados y el rol Asset obtiene403 en el comando nativo de MaterialItems.", "native_authorization"),
            "O3C": (f"TurnoverAcceptance {trace['turnover_acceptance']['source_id']} v{trace['turnover_acceptance']['source_version']} tiene pin exacto; completion/commissioning/turnover permanecen en las68firmas nativas inmutadas.", "activation"),
            "Quality": (f"QualityAcceptance {trace['quality_acceptance']['source_id']} v{trace['quality_acceptance']['source_version']} y FieldProduction {trace['field_production']['source_id']} v{trace['field_production']['source_version']} son linaje nativo de Scope {trace['scope_id']}; las firmas quality_* no cambian.", "candidate"),
            "Operations Readiness": (f"OperationsAcceptance {selected['operations_acceptance']['id']} del Asset {selected['active_asset']['id']}: prepared_by={selected['operations_acceptance']['prepared_by']} distinto de accepted_by={selected['operations_acceptance']['accepted_by']}; decisión O4A separada de Turnover.", "operations"),
            "CMMS Handover": (f"Paquete {selected['cmms_package']['id']} ADOPTED y decisión {selected['cmms_adoption']['id']} explícitos; artefacto {export['id']} verifica SHA256 y manifest import_success=false, sin conector de escritura externo.", "cmms"),
            "Contracts": ("Contratos/compromisos conservan sus hashes en el tenant; CONTRACT_ACCEPTANCE devuelve422 por autoridad no disponible. Límite validado, NO aceptación contractual implementada ni claim automático.", "asset_neg"),
            "Cost": ("cost_budget_versions/cost_commitment_references/cost_actual_entries conservan hashes; el POST real de Cost con rol Asset devolvió403. No acredita reconciliación financiera ni todos los flujos Cost.", "native_authorization"),
            "Schedule y P6": ("schedule_versions conserva su hash y el POST real /registers/{id}/versions con rol Asset devolvió403 (ruta montada, no404/405). No se ejercita una interfaz P6 externa.", "native_authorization"),
            "Forecast": ("forecast_versions/forecast_assumptions/forecast_components conservan hashes tras las16pruebas. Esto confirma no mutación por O4A en ese ensayo, no un nuevo consumidor o Forecast API implementado.", "cmms"),
            "CDE": ("documents/document_attachments conservan hashes; documentos se consumen por pins y AsBuilt exacto. Se valida reutilización y conservación, no copia de binarios ni132rutas documentales ejecutadas.", "candidate"),
        }
        for domain, (note, test) in domain_details.items():
            for sheet in ("02_AUTHORITY", "10_INTEGRATIONS"):
                rows[sheet][domain] = {"approved": False, "observed_result": "PASS", "requires_root_review": True,
                    "note": "PENDIENTE REVISIÓN DE ROOT. ALCANCE DEL CORTE AISLADO pg-release-lint-closed-20261128: " + note + " No representa integración exhaustiva del dominio ni una aprobación de negocio.",
                    "selectors": [catalog.node("pg", catalog.POSTGRES[test])],
                    "checks": ["inspection:authority_map", "inspection:native_authority_signatures"],
                    "review_scope": "EXACT_SAVED_RUNTIME_STEPS_PENDING_ROOT_REVIEW", "evidence": proof}
    temporal_path = QA / "temporal-lint-closed-20261128/result.json"
    if temporal_path.is_file():
        temporal = json.loads(temporal_path.read_text("utf-8"))
        temporal_current = bool(temporal.get("source_sha256")) and all(digest(ROOT / p) == sha for p, sha in temporal["source_sha256"].items())
        checks["temporal:no_future_historical_activation"] = {
            "approved": False, "requires_root_review": True, "observed_result": temporal.get("status", "PENDIENTE"),
            "note": "PENDIENTE INCORPORACIÓN Y REVISIÓN DE ROOT, no ejecución. El proof dedicado actual registra candidato READY, solicitud de activación efectiva anterior a la creación del assessment y rechazo real422 ASSET_ACTIVATION_CANNOT_BACKDATE_APPROVAL, sin crear activo ni cambiar candidato/fuentes nativas. No es un GET futuro renombrado ni una firma de cierre.",
            "evidence": {"path": str(temporal_path.relative_to(QA)), "sha256": digest(temporal_path)},
            "source_snapshot_matches_current_files": temporal_current,
            "actual_historical_activation_request": temporal.get("actual_historical_activation_request"),
            "response": temporal.get("response"), "candidate_id": temporal.get("candidate_id"),
            "assessment_id": temporal.get("assessment_id"), "current_assessment_state": temporal.get("current_assessment_state"),
            "candidate_validated_at": temporal.get("candidate_validated_at"),
            "proposed_effective_at": temporal.get("proposed_effective_at"),
            "assessment_created_at": temporal.get("assessment_created_at"),
            "candidate_unchanged": temporal.get("candidate_unchanged"), "native_unchanged": temporal.get("native_unchanged"),
            "no_automatic_activation": temporal.get("no_automatic_activation"), "source_unchanged": temporal.get("source_unchanged")}
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    sources = {path for row in checks.values() for path in row.get("sources", [])}
    sources |= {path for sheet in rows.values() for row in sheet.values() for path in row.get("sources", [])}
    return readable_notes({"proposal_only": True, "requires_root_review": True, "date": "28 de noviembre de 2026", "baseline_commit": head,
            "scope": "Propuesta auditable de inspecciónfuente/contrato. NOsignoff de defectos, NORELEASE, NOcertificación de producción ni132E2E.",
            "source_audit_sha256": {path: digest(ROOT / path) for path in sorted(sources)},
            "inventory_sha256": digest(QA / "source-inventory.json"), "inventory_source_maps_current": metadata_fresh,
            "checks": checks, "rows": rows, "requirements": {}, "extra_junit": [], "extra_proofs": {},
            "defects": {"review_completed": False, "s1_open": None, "s2_open": None,
                        "summary": "No se firma disposición de defectos en esta propuesta.", "records": []},
            "technical_debt": [{"id": identity, "origin": "Heredada", "severity": "S3", "state": "ABIERTA",
                                "description": "Deuda heredada retenida; no se declara cierre por mejorasO4A."} for identity in baseline["inherited_debt"]]})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    value = proposal()
    print(json.dumps(value if args.json else {"proposal_only": True, "checks": len(value["checks"]),
                     "source_checks_approved": sum(row["approved"] for row in value["checks"].values()),
                     "rows": {key: len(rows) for key, rows in value["rows"].items()}, "defect_signoff": False},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

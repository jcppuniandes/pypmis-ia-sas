"""Prepare the 23 requested traceability sheets from source and selected evidence."""

import argparse
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
SHEETS = [
    "00_README",
    "01_REQUIREMENTS",
    "02_AUTHORITY",
    "03_DOMAIN_MODEL",
    "04_FUNCTIONAL_LOCATIONS",
    "05_ASSET_MODEL",
    "06_WORKFLOWS",
    "07_STATUSES",
    "08_PERMISSIONS",
    "09_SOD",
    "10_INTEGRATIONS",
    "11_O3C_TURNOVER_TRACEABILITY",
    "12_ENGINEERING_TRACEABILITY",
    "13_PROCUREMENT_TRACEABILITY",
    "14_QUALITY_TRACEABILITY",
    "15_MAINTENANCE_FOUNDATION",
    "16_OPERATIONS_READINESS",
    "17_CMMS_HANDOVER",
    "18_API",
    "19_TESTS",
    "20_DEFECTS",
    "21_TECHNICAL_DEBT",
    "22_RELEASE_CRITERIA",
]
AUTHORITY = [
    (
        "Asset Information",
        "AssetEquipment y AssetVersion",
        "Activación explícita",
        "No Work Orders",
    ),
    (
        "Functional Locations",
        "FunctionalLocation y versiones",
        "Aprobación independiente",
        "No sustituye System ni Facility",
    ),
    (
        "Engineering",
        "EngineeringRevision y Mapping",
        "Referencia versionada a Scope o Plan",
        "Una revisión no es un Tag",
    ),
    (
        "Procurement",
        "MaterialItem y Vendor",
        "Vínculo material al sistema físico",
        "No órdenes ni inventario desde O4A",
    ),
    (
        "O3C",
        "MC RFC RFSU TurnoverAcceptance",
        "Base vigente y punch controlado",
        "Turnover no activa activos",
    ),
    (
        "Quality",
        "QualityAcceptance y NCR",
        "Conformidad nativa referenciada",
        "O4A no cierra NCR",
    ),
    (
        "Operations Readiness",
        "Evaluación y aceptación operacional",
        "Decisión independiente",
        "READY no es aceptación",
    ),
    (
        "CMMS Handover",
        "Paquete exportación y adopción",
        "Evidencia externa CDE",
        "Exportar no acredita importación",
    ),
    (
        "Contracts",
        "OperationalContract y versiones",
        "Referencia comercial cuando exista",
        "No hay maestro de recepción contractual",
    ),
    (
        "Cost",
        "CBS y presupuestos nativos",
        "Sólo referencias",
        "No asientos ni costos automáticos",
    ),
    (
        "Schedule y P6",
        "ScheduleVersion aceptada",
        "Sólo referencias",
        "No modifica fechas ni versiones",
    ),
    (
        "Forecast",
        "Versiones nativas",
        "Sin adopción automática",
        "No recalcula ni publica pronósticos",
    ),
    (
        "CDE",
        "Document y DocumentAttachment",
        "ID versión hash binding",
        "No copia binarios a un CDE paralelo",
    ),
]
WORKFLOWS = [
    (
        "Perfil administrativo",
        "draft → published",
        "Configurador distinto de publicador",
        "AdminConfiguration",
    ),
    (
        "Ubicación",
        "DRAFT → APPROVED",
        "Autor distinto de aprobador",
        "FunctionalLocationVersion",
    ),
    (
        "Candidato",
        "DRAFT → SUBMITTED → VALIDATED → ACTIVATED",
        "Validación y activación independientes",
        "AssetCandidate",
    ),
    (
        "Datos técnicos",
        "PROPOSED → ADOPTED o REJECTED",
        "Conflicto OPEN bloquea adopción",
        "AssetTechnicalData",
    ),
    (
        "Criticidad",
        "DRAFT → APPROVED",
        "Rúbrica configurada y SoD",
        "AssetCriticalityAssessment",
    ),
    (
        "Mantenimiento",
        "DRAFT → APPROVED → READY_FOR_CMMS",
        "Sólo plantillas preparatorias",
        "MaintenancePlanTemplate",
    ),
    (
        "Operación",
        "Evaluación → preparación → aceptación",
        "Aceptante distinto del preparador",
        "OperationsAcceptance",
    ),
    (
        "CMMS",
        "DRAFT → VALIDATING → READY → APPROVED → EXPORTED → ADOPTED o REJECTED",
        "Adopción externa explícita",
        "CMMSHandoverPackage",
    ),
]


def load(path):
    return json.loads(path.read_text("utf-8"))


def api_headers(route):
    """Read declared dependencies, never infer header contracts from the verb.

    Inventory route names differ from function names for the explicit factories.
    Resolve those known factories and leave unknown contracts pending instead of
    asserting that every command has the same dependencies.
    """
    source = (ROOT / "backend" / route["source"]).resolve()
    assert source.is_relative_to(
        (ROOT / "backend/app/modules/asset_information").resolve()
    )
    tree = ast.parse(source.read_text("utf-8"))
    name = route["name"]
    endpoint = (name,)
    if name.startswith("asset_profile_"):
        endpoint = ("profile_action", "command")
    elif name.startswith("asset_list_"):
        endpoint = ("collection_routes", "listing")
    elif name.startswith("asset_detail_"):
        endpoint = ("collection_routes", "detail")
    elif name.startswith("asset_foundation_"):
        suffix = name.rsplit("_", 1)[-1]
        endpoint = (
            ("_register_action", "action")
            if suffix == "action"
            else ("_register", suffix)
        )
    elif name.startswith("asset_cmms_"):
        endpoint = ("action_route", "command")
    scope = tree
    for part in endpoint:
        matches = [
            item
            for item in scope.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            and item.name == part
        ]
        if len(matches) != 1:
            return ["PENDIENTE: firma no resuelta", "PENDIENTE: firma no resuelta"]
        scope = matches[0]
    dependencies = {
        value.args[0].id
        for value in [*scope.args.defaults, *scope.args.kw_defaults]
        if isinstance(value, ast.Call)
        and isinstance(value.func, ast.Name)
        and value.func.id == "Depends"
        and value.args
        and isinstance(value.args[0], ast.Name)
    }
    return [
        "Declarado en firma" if dependency in dependencies else "No declarado en firma"
        for dependency in ("expected", "_idempotency_key")
    ]


def validation_key(name, row):
    if name == "18_API":
        return f"{row[0]} {row[1]}"
    if name in {
        "11_O3C_TURNOVER_TRACEABILITY",
        "12_ENGINEERING_TRACEABILITY",
        "13_PROCUREMENT_TRACEABILITY",
    }:
        return f"{row[0]}:{row[1]}:{row[2]}"
    return str(row[0])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--context", required=True)
    args = parser.parse_args()
    path = Path(args.context).resolve()
    assert path.is_relative_to(QA.resolve())
    context, inventory, specification = (
        load(path),
        load(QA / "source-inventory.json"),
        load(QA / "specification.json"),
    )
    selected = {}
    native_trace = {}
    if context.get("lifecycle_evidence"):
        evidence_path = (QA / context["lifecycle_evidence"]).resolve()
        assert evidence_path.is_relative_to(QA.resolve())
        selected = {
            key: value if isinstance(value, dict) else {}
            for key, value in load(evidence_path).get("selected", {}).items()
        }
        native_trace = load(evidence_path).get("native_trace", {})
    data = {}

    def add(name, headers, records):
        assert (
            len(headers) == 7 and records and all(len(row) == 7 for row in records)
        ), name
        keys = []
        if 2 <= int(name[:2]) <= 18:
            # A successful suite is not evidence that every domain/model/route
            # was individually exercised. Preserve that distinction per row.
            proofs = context.get("row_validation", {}).get(name, {})
            for row in records:
                key = validation_key(name, row)
                keys.append(key)
                proof = proofs.get(key, {})
                status = str(proof.get("status", "PENDIENTE")).upper()
                evidence = proof.get("evidence")
                if status == "PASS" and not evidence:
                    status = "PENDIENTE"
                row[5] = status
                row[6] = (
                    str(row[6])
                    + " | Evidencia: "
                    + (
                        str(evidence)
                        if evidence
                        else "Sin validación específica seleccionada para esta fila"
                    )
                )
                if proof.get("detail"):
                    row[6] += " | Alcance: " + str(proof["detail"])
            assert len(keys) == len(set(keys)), f"Duplicate validation keys: {name}"
        data[name] = {
            "title": name[3:].replace("_", " "),
            "headers": headers,
            "rows": records,
            "validation_keys": keys,
        }

    gate = lambda key: context.get("qa", {}).get(key, {}).get("status", "PENDIENTE")
    add(
        "00_README",
        ["Campo", "Valor", "Alcance", "Fuente", "Versión", "Estado", "Observación"],
        [
            [
                "Aplicación",
                "P&Pmis Construction AI",
                "O4A",
                specification["source"],
                1,
                context.get("release", {}).get("status", "EN VALIDACIÓN"),
                "La matriz conserva el corte de evidencia y sus pendientes",
            ],
            [
                "Fecha",
                context["date"],
                "America/Bogota",
                "Corte de validación",
                "",
                "Informativo",
                "No es una conexión activa a las bases",
            ],
            [
                "Requisitos",
                len(specification["requirements"]),
                "Cláusulas 1 a 100",
                "PDF O4A",
                specification["sha256"],
                "Inventariado",
                "Las filas distinguen implementación y validación",
            ],
            [
                "Base de pruebas",
                "o4a@127.0.0.1:5571/o4a",
                "PostgreSQL aislado",
                "Migración 0083",
                "20261124_0083",
                gate("migration"),
                "Sin migración de producción ni escrituras en Project 14",
            ],
        ],
    )
    coverage = context.get("requirement_validation", {})
    add(
        "01_REQUIREMENTS",
        [
            "ID",
            "Requisito",
            "Implementación",
            "Evidencia",
            "Página",
            "Validación",
            "Detalle",
        ],
        [
            [
                f"O4A-{row['id']:03}",
                row["title"],
                coverage.get(str(row["id"]), {}).get(
                    "implementation", "Referencia O4A"
                ),
                coverage.get(str(row["id"]), {}).get(
                    "evidence", "Revisar código y casos asociados"
                ),
                row["page"],
                coverage.get(str(row["id"]), {}).get("status", "PENDIENTE"),
                coverage.get(str(row["id"]), {}).get(
                    "detail",
                    "Cláusula preservada íntegramente en la especificación del corte",
                ),
            ]
            for row in specification["requirements"]
        ],
    )
    add(
        "02_AUTHORITY",
        [
            "Dominio",
            "Autoridad canónica",
            "Integración",
            "Límite",
            "Propietario",
            "Validación",
            "Fuente",
        ],
        [
            [
                domain,
                authority,
                integration,
                boundary,
                domain,
                gate("postgres"),
                "Contrato de autoridad O4A",
            ]
            for domain, authority, integration, boundary in AUTHORITY
        ],
    )
    add(
        "03_DOMAIN_MODEL",
        ["Entidad", "Tabla", "Ámbito", "Versión", "Hash", "Validación", "Fuente"],
        [
            [
                row["entity"],
                row["table"],
                "Workspace"
                if any(f["name"] == "project_workspace_id" for f in row["fields"])
                else "Tenant",
                "version y procedencia",
                "source_hash y configuración",
                gate("migration"),
                row["source"],
            ]
            for row in inventory["tables"]
        ],
    )
    add(
        "04_FUNCTIONAL_LOCATIONS",
        [
            "Entidad",
            "Identidad",
            "Relación",
            "Vigencia",
            "Regla",
            "Validación",
            "Ejemplo",
        ],
        [
            [
                "FunctionalLocation",
                "location_code",
                "parent_location_id",
                "Puntero aprobado",
                "Jerarquía sin ciclos",
                gate("postgres"),
                selected.get("asset_location", {}).get("id", "Pendiente"),
            ],
            [
                "FunctionalLocationVersion",
                "ID y revision",
                "functional_location_id",
                "effective_at y approved_at",
                "Autor no aprueba su propuesta",
                gate("postgres"),
                "Revisiones anteriores inmutables",
            ],
            [
                "Facility y geografía",
                "EnterpriseWorkspace ID",
                "LOCATED_AT explícito",
                "Vínculo activo",
                "Mismo tenant y proyecto autorizado",
                gate("policy"),
                "No matching por nombres",
            ],
        ],
    )
    add(
        "05_ASSET_MODEL",
        [
            "Entidad",
            "Identidad",
            "Procedencia",
            "Control",
            "Conservación",
            "Validación",
            "Ejemplo",
        ],
        [
            [
                "AssetCandidate",
                "candidate_code",
                "Scope System Turnover",
                "VALIDATED antes de activar",
                "Historial append-only",
                gate("postgres"),
                selected.get("asset_candidate", {}).get("id", "Pendiente"),
            ],
            [
                "AssetEquipment",
                "asset_code y serie",
                "activated_candidate_id",
                "Decisión explícita",
                "Identidad estable",
                gate("postgres"),
                selected.get("active_asset", {}).get("id", "Pendiente"),
            ],
            [
                "AssetVersion",
                "ID y revision",
                "Clase datos fuentes y assessment",
                "Snapshot congelado",
                "Sin reescritura",
                gate("postgres"),
                selected.get("active_asset", {}).get("current_version_id", "Pendiente"),
            ],
        ],
    )
    add(
        "06_WORKFLOWS",
        [
            "Flujo",
            "Transiciones",
            "Regla",
            "Entidad",
            "Comando",
            "Validación",
            "Límite",
        ],
        [
            [
                name,
                states,
                rule,
                entity,
                "HTTP explícito con versión y clave idempotente",
                gate("postgres"),
                "No transición automática",
            ]
            for name, states, rule, entity in WORKFLOWS
        ],
    )
    add(
        "07_STATUSES",
        [
            "Entidad",
            "Estados",
            "Ámbito",
            "Inmutabilidad",
            "Versionado",
            "Validación",
            "Fuente",
        ],
        [
            [
                row["entity"],
                "; ".join(
                    value
                    for value in row["constraints"]
                    if re.search(r"\b(status|state)\b", value, re.IGNORECASE)
                )
                or "Sin restricción de ciclo de estado declarada",
                "Tabla canónica",
                "Guards ORM y PostgreSQL",
                "Incremental o append-only",
                gate("migration"),
                row["table"],
            ]
            for row in inventory["tables"]
        ],
    )
    add(
        "08_PERMISSIONS",
        [
            "Rol",
            "Permisos O4A",
            "Ámbito",
            "Provisionamiento",
            "SoD",
            "Validación",
            "Fuente",
        ],
        [
            [
                role,
                ", ".join(actions),
                "Organización"
                if role
                in {
                    "organization_admin",
                    "operational_administrator",
                    "asset_configurator",
                    "asset_publisher",
                }
                else "Workspace asignado",
                "Catálogo explícito sin autoasignación en GET",
                "Decisión independiente según flujo",
                gate("policy"),
                "asset_information/permissions.py",
            ]
            for role, actions in inventory["roles"].items()
        ],
    )
    add(
        "09_SOD",
        [
            "Regla",
            "Exigencia",
            "Preparación",
            "Decisión",
            "Configuración",
            "Validación",
            "Fuente",
        ],
        [
            [
                key,
                "No dispensable",
                "Autor registrado en servidor",
                "Actor independiente",
                value,
                gate("policy"),
                "Perfil O4A publicado",
            ]
            for key, value in inventory["default_profile"][
                "separation_of_duties"
            ].items()
        ],
    )
    add(
        "10_INTEGRATIONS",
        [
            "Origen",
            "Referencia",
            "Control",
            "Escritura automática",
            "Autoridad",
            "Validación",
            "Límite",
        ],
        [
            [domain, authority, integration, False, domain, gate("postgres"), boundary]
            for domain, authority, integration, boundary in AUTHORITY
        ],
    )
    candidate = selected.get("asset_candidate", {})
    pins = candidate.get("source_references", [])
    turn = candidate.get("turnover_acceptance_reference", {})

    def pinrow(domain, pin):
        return [
            domain,
            pin.get("source_type", "Pendiente"),
            pin.get("source_id", "Pendiente"),
            pin.get("source_version", "Pendiente"),
            pin.get("source_hash", "Pendiente"),
            gate("postgres"),
            "Mismo sujeto Scope sistema y subsistema; versión vigente",
        ]

    headers = [
        "Dominio",
        "Tipo de fuente",
        "ID",
        "Versión",
        "Hash",
        "Validación",
        "Control",
    ]
    add("11_O3C_TURNOVER_TRACEABILITY", headers, [pinrow("O3C", turn)])
    add(
        "12_ENGINEERING_TRACEABILITY",
        headers,
        [
            pinrow("Engineering", pin)
            for pin in pins
            if pin["source_type"]
            in {
                "IFC_RELEASE",
                "ENGINEERING_REVISION",
                "ENGINEERING_MAPPING",
                "SCOPE_BIM_OBJECT",
            }
        ]
        or [pinrow("Engineering", {})],
    )
    add(
        "13_PROCUREMENT_TRACEABILITY",
        headers,
        [
            pinrow("Procurement", pin)
            for pin in pins
            if pin["source_type"]
            in {"MATERIAL_ITEM", "MATERIAL_REQUIREMENT", "PROCUREMENT_PO"}
        ]
        or [pinrow("Procurement", {})],
    )
    add(
        "14_QUALITY_TRACEABILITY",
        [
            "Autoridad",
            "Referencia",
            "Sujeto",
            "Control",
            "Escritura",
            "Validación",
            "Fuente",
        ],
        [
            [
                "Quality",
                "QUALITY_ACCEPTANCE y NCR",
                "Scope canónico nativo",
                "Source version hash y observación",
                False,
                gate("postgres"),
                "Turnover y dossier O3C; pin Quality: "
                + json.dumps(
                    native_trace.get("quality_acceptance", {}), ensure_ascii=False
                ),
            ],
            [
                "Field",
                "FIELD_PRODUCTION y REWORK",
                "scope_item_id explícito",
                "No inferir Scope de documento o ITP",
                False,
                gate("policy"),
                "native_subjects.py; pin Field: "
                + json.dumps(
                    native_trace.get("field_production", {}), ensure_ascii=False
                ),
            ],
        ],
    )
    foundations = [
        "AssetWarranty",
        "SparePartRequirement",
        "AssetSpareMapping",
        "AssetBOM",
        "MaintenanceStrategy",
        "TaskTemplate",
        "MaintenancePlanTemplate",
        "MeterDefinition",
        "TrainingRequirement",
        "TrainingEvidence",
        "OperatingProcedureRequirement",
        "StaffingGap",
    ]
    foundation_examples = {
        "AssetWarranty": selected.get("asset_warranty", {}).get("id"),
        "SparePartRequirement": selected.get("asset_spare", {}).get("requirement_id"),
        "AssetSpareMapping": selected.get("asset_spare", {}).get("id"),
        "AssetBOM": selected.get("asset_bom", {}).get("id"),
        "MaintenancePlanTemplate": selected.get("asset_maintenance", {}).get("id"),
        "TrainingEvidence": selected.get("asset_training", {}).get("id"),
        "OperatingProcedureRequirement": selected.get("asset_procedure", {}).get("id"),
    }
    add(
        "15_MAINTENANCE_FOUNDATION",
        [
            "Entidad",
            "Sujeto",
            "Preparación",
            "Aprobación",
            "Límite",
            "Validación",
            "Fuente",
        ],
        [
            [
                name,
                "Candidato o activo canónico",
                "Perfil y fuentes vigentes",
                "Independiente cuando corresponde",
                "No ejecuta mantenimiento ni inventario",
                gate("postgres"),
                "asset_information/foundation_service.py; ejemplo ID: "
                + str(foundation_examples.get(name) or "Ver registro tipado"),
            ]
            for name in foundations
        ],
    )
    checks = selected.get("operations_assessment", {}).get("checks", [])
    add(
        "16_OPERATIONS_READINESS",
        [
            "Control",
            "Resultado",
            "Detalle",
            "Sujeto",
            "Evidencia",
            "Validación",
            "Autoridad",
        ],
        [
            [
                row["code"],
                row["state"],
                row["detail"],
                selected.get("active_asset", {}).get("id", "Pendiente"),
                selected.get("operations_assessment", {}).get("id", "Pendiente"),
                gate("postgres"),
                "Operations Readiness",
            ]
            for row in checks
        ]
        or [
            [
                "Evaluación",
                "PENDIENTE",
                "No se cargó una evaluación del corte",
                "",
                "",
                "PENDIENTE",
                "Operations Readiness",
            ]
        ],
    )
    add(
        "17_CMMS_HANDOVER",
        ["Entidad", "ID", "Versión", "Estado", "Hash de registro", "Validación", "Límite"],
        [
            [
                name,
                selected.get(key, {}).get("id", "Pendiente"),
                selected.get(key, {}).get("version", "Pendiente"),
                selected.get(key, {}).get(
                    "status", selected.get(key, {}).get(
                        "state", "No aplica: sin estado propio"
                        if key == "cmms_export" and selected.get(key, {}).get("id")
                        else "Pendiente"
                    )
                ),
                selected.get(key, {}).get("source_hash", "Pendiente"),
                gate("postgres"),
                "Registro gobernado sin conexión automática al CMMS",
            ]
            for key, name in (
                ("cmms_profile", "Perfil destino"),
                ("cmms_validation", "Validación"),
                ("cmms_export", "Artefacto JSON"),
                ("cmms_adoption", "Decisión externa"),
                ("cmms_package", "Paquete"),
            )
        ],
    )
    add(
        "18_API",
        [
            "Método",
            "Ruta",
            "Contrato",
            "If Match",
            "Idempotencia",
            "Validación",
            "Fuente",
        ],
        [
            [
                row["method"],
                row["path"],
                row["name"],
                *api_headers(row),
                context.get(
                    "api_validation", "Implementado con validación por grupos de casos"
                ),
                row["source"],
            ]
            for row in inventory["routes"]
        ],
    )
    add(
        "19_TESTS",
        ["Grupo", "Estado", "Casos", "Fallos", "Errores", "Omitidos", "Evidencia"],
        [
            [
                name,
                proof.get("status", "PENDIENTE"),
                proof.get("counts", {}).get("tests", "No aplica"),
                proof.get("counts", {}).get("failures", 0),
                proof.get("counts", {}).get("errors", 0),
                proof.get("counts", {}).get("skipped", 0),
                proof.get("evidence", "Pendiente"),
            ]
            for name, proof in context.get("qa", {}).items()
        ],
    )
    add(
        "20_DEFECTS",
        [
            "ID",
            "Severidad",
            "Hallazgo",
            "Corrección",
            "Evidencia",
            "Estado",
            "Criterio",
        ],
        [
            [
                row.get(key, "")
                for key in (
                    "id",
                    "severity",
                    "description",
                    "fix",
                    "evidence",
                    "state",
                    "criterion",
                )
            ]
            for row in context.get("defect_records", [])
        ]
        or [
            [
                "REGISTRO",
                "Sin cuantificar",
                "Registro de defectos pendiente de cierre",
                "",
                "",
                "PENDIENTE",
                "No liberar con S1 o S2 abiertos",
            ]
        ],
    )
    add(
        "21_TECHNICAL_DEBT",
        [
            "ID",
            "Origen",
            "Severidad",
            "Descripción",
            "Disposición",
            "Estado",
            "Criterio",
        ],
        [
            [
                row.get("id", ""),
                row.get("origin", "Heredada"),
                row.get("severity", "S3"),
                row.get("description", "Deuda conservada"),
                "Requiere regresión específica para su cierre",
                row.get("state", "ABIERTA"),
                "No se cierra por mejoras colaterales",
            ]
            for row in context.get("technical_debt", [])
        ]
        or [
            [
                "DEUDA",
                "O2C O3A O3C",
                "S3",
                "Conservar registro heredado",
                "Sin cierre inferido",
                "ABIERTA",
                "Evidencia específica",
            ]
        ],
    )
    add(
        "22_RELEASE_CRITERIA",
        [
            "Gate",
            "Exigencia",
            "Estado",
            "Evidencia",
            "S1 abiertos",
            "S2 abiertos",
            "Decisión",
        ],
        [
            [
                name,
                "Debe aprobar y conservar fuentes del corte",
                proof.get("status", "PENDIENTE"),
                proof.get("evidence", "Pendiente"),
                context.get("defects", {}).get("s1_open", "Sin cuantificar"),
                context.get("defects", {}).get("s2_open", "Sin cuantificar"),
                context.get("release", {}).get("status", "EN VALIDACIÓN"),
            ]
            for name, proof in context.get("qa", {}).items()
        ],
    )
    assert list(data) == SHEETS
    (QA / "matrix-data.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {"sheets": len(data), "requirements": len(data["01_REQUIREMENTS"]["rows"])}
        )
    )


if __name__ == "__main__":
    main()

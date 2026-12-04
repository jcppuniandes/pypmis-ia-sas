"""O3C implementation inventory and evidence-driven publication content."""

import ast
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o3c-20261122"
OUT = ROOT / "outputs/wave-o3c-systems-completion-20261124"
DATE = "24 de noviembre de 2026"
BASELINE = "cc71b3da5b0cba25ba146d4ea8eac8efb6f9612a"
MARKER = (
    "WAVE_O3C_SYSTEMS_COMPLETION_COMMISSIONING_TURNOVER_FOUNDATION_RELEASE_VALIDATED"
)
PROMPT = Path(
    r"C:\Users\Ricardo\Documents\P&P\P&Pmis Construction AI\Diseño\Operation Processes\P&Pmis_Wave_O3C_Systems_Completion_Commissioning_Turnover_Foundation_Prompt_Codex.pdf"
)
DOMAIN = "backend/app/modules/systems_completion/"
UI = "frontend/src/features/systems-completion/"


def read(name):
    path = QA / name
    return json.loads(path.read_text("utf-8-sig")) if path.exists() else {}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def selected():
    return read("selected-evidence.json")


def proof(key):
    name = selected().get(key)
    return read(name) if name else {}


def tests():
    result = []
    for name in selected().get("junit", []):
        cases = list(ET.parse(QA / name).iter("testcase"))
        values = [len(cases)] + [
            sum(case.find(tag) is not None for case in cases)
            for tag in ("failure", "error", "skipped")
        ]
        result.append(
            [name, *values, "PASS" if values[0] and not any(values[1:]) else "NO PASS"]
        )
    return result


AUTHORITY = [
    (
        "Scope / Plan",
        "Alcance, cantidad física y plan de ejecución",
        "Mappings canónicos versionados. Sin segundo Scope ni WBS.",
    ),
    (
        "Engineering",
        "Diseño, revisión, decisión aprobada y liberación IFC",
        "Lecturas actuales y As-Built de la revisión documental nativa.",
    ),
    (
        "Procurement",
        "Material, PO, recepción, asignación y documentación proveedor",
        "Referencias de origen y requisitos documentales. Sin recepciones nuevas.",
    ),
    (
        "Field Operations",
        "Hecho observado y verificado de ejecución y reproceso",
        "Production, DCR, eventos, instrucciones y equipo existente.",
    ),
    (
        "Quality",
        "Conformidad, inspección, ensayo, NCR y aceptación técnica",
        "Sujeto, cantidad, unidad, vigencia y hash. No emite MC.",
    ),
    (
        "Systems Completion",
        "Definición del sistema, requisitos, check sheets, punch y MC",
        "Decisiones explícitas, independientes y auditadas.",
    ),
    (
        "Commissioning",
        "Procedimientos, ejecuciones, pruebas, RFC y RFSU",
        "PASS no crea otro certificado ni cambia Quality.",
    ),
    (
        "Turnover",
        "Dossier proyectado y aceptación formal de entrega",
        "No activa activos, equipos CMMS ni planes de mantenimiento.",
    ),
    (
        "AWP",
        "Restricciones, readiness y liberación CWP/IWP",
        "El mapping no libera paquetes ni limpia restricciones.",
    ),
    (
        "Progress",
        "Medición, revisión, certificación y aprobación del avance",
        "Adopción explícita sobre medición pendiente. Sin cantidad nueva.",
    ),
    (
        "Contracts / Cost",
        "Hechos contractuales y financieros",
        "Consulta de hitos. Sin Payment Certificate, Change Order ni Actual Cost.",
    ),
    (
        "Schedule / P6",
        "Cronograma, versión aceptada e identidad externa",
        "Referencias exactas. Ninguna escritura a P6 ni remapeo por nombre.",
    ),
    (
        "Forecast",
        "Supuestos, cálculo y pronóstico aprobado",
        "Adopción gobernada de señales en versión pendiente. Sin reescribir aprobados.",
    ),
    (
        "CDE",
        "Binario, attachment, revisión, binding y acceso documental",
        "Dossier guarda referencias, no otro repositorio de documentos.",
    ),
]

WORKFLOWS = [
    (
        "Definiciones",
        "DRAFT → SUBMITTED → APPROVED",
        "Autor y aprobador independientes. Corrección terminal por sucesor.",
    ),
    (
        "Check Sheet",
        "DRAFT → READY → IN_PROGRESS → SUBMITTED → VERIFIED → ACCEPTED / REJECTED",
        "Plantilla congelada, preparación, verificación y aceptación separadas.",
    ),
    (
        "Completion Punch",
        "OPEN → IN_PROGRESS → READY_FOR_VERIFICATION → CLOSED",
        "Cierre independiente con evidencia PASS actual del mismo sujeto.",
    ),
    (
        "Pre-Commissioning / Commissioning",
        "PLANNED → READY → IN_PROGRESS → SUBMITTED → PASSED / FAILED / CONDITIONAL",
        "Criterios y pasos obligatorios. Un FAIL permanece y la nueva ejecución lo referencia.",
    ),
    (
        "MC / RFC / RFSU",
        "Evaluar readiness → comando autorizado → ISSUED",
        "READY es una consulta, no un certificado ni una activación.",
    ),
    (
        "Turnover Dossier",
        "DRAFT → SUBMITTED → VERIFIED / REJECTED",
        "Documentación nativa completa. La verificación es independiente.",
    ),
    (
        "Turnover",
        "Readiness READY → aceptación explícita e inmutable",
        "From/to party, condiciones, open punch autorizado y snapshot.",
    ),
    (
        "Energización / Start-Up",
        "Autorización → evento físico observado",
        "Modo, vigencia, permiso y actor distintos del autorizador.",
    ),
]


def domain_rows():
    rows = []
    for name in (
        "models.py",
        "commissioning_models.py",
        "turnover_models.py",
        "consumer_models.py",
    ):
        tree = ast.parse((ROOT / DOMAIN / name).read_text("utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            table = next(
                (
                    child.value.value
                    for child in node.body
                    if isinstance(child, ast.Assign)
                    and any(
                        isinstance(target, ast.Name) and target.id == "__tablename__"
                        for target in child.targets
                    )
                ),
                None,
            )
            if table:
                fields = [
                    child.target.id
                    for child in node.body
                    if isinstance(child, ast.AnnAssign)
                    and isinstance(child.target, ast.Name)
                ]
                rows.append([node.name, table, ", ".join(fields), DOMAIN + name])
    assert len(rows) == 34
    return rows


def requirements():
    from pypdf import PdfReader

    pages = PdfReader(PROMPT).pages
    lines = [
        line
        for page in pages
        for line in page.extract_text().splitlines()
        if not line.startswith("P&Pmis Construction AI  |")
    ]
    text = "\n".join(lines)
    matches = list(re.finditer(r"(?m)^(\d{1,3})\. ([^\n]+)\n", text))
    rows = []
    for index, match in enumerate(matches):
        number = int(match[1])
        body = text[
            match.end() : matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        ]
        rows.append((number, match[2], re.sub(r"\s+", " ", body).strip()))
    assert [row[0] for row in rows] == list(range(1, 105))
    return rows


def coverage(number):
    """Names identify actual evidence categories, not invented per-clause tests."""
    groups = [
        (
            {1, 2, 90, 102, 103},
            "scripts/wave-o3c/baseline.py; preservation.py",
            "baseline",
            "Conservar baseline y exclusiones",
            "Sin producción ni siguiente Wave",
        ),
        (
            {3, 4, 5, 20, 26, 27, 38, 43, 51, 60, 98, 99, 104},
            DOMAIN + "consumers.py; permissions.py",
            "postgres",
            "Cadenas y firmas nativas antes/después",
            "MC emitido sin nueva medición",
        ),
        (
            set(range(6, 17)),
            DOMAIN + "models.py; service.py; sources.py",
            "postgres",
            "Systemización, mappings y parent scope",
            "System → Subsystem → Scope/IWP",
        ),
        (
            {17, 18, 21, 22, 23, 24, 25},
            DOMAIN + "service.py; readiness.py",
            "postgres",
            "Check sheet, punch bloqueante y MC explícito",
            "Plantilla congelada y cierre independiente",
        ),
        (
            {19, 54, 55, 88},
            DOMAIN + "sources.py; readiness.py",
            "postgres",
            "Stale Quality, NCR y temporalidad",
            "Fuente future/hash alterado rechazada",
        ),
        (
            set(range(28, 47)),
            DOMAIN + "commissioning_service.py; commissioning_schemas.py",
            "postgres",
            "Precomisionado, tests FAIL/PASS, RFC/RFSU",
            "RFC y RFSU emitidos por actor independiente",
        ),
        (
            set(range(47, 54)) | {57},
            DOMAIN + "turnover_service.py; readiness.py",
            "postgres",
            "Dossier, As-Built exacto y aceptación explícita",
            "AS_BUILT unido a su revisión Engineering/CDE",
        ),
        (
            {56, 58, 59, 61, 62, 63, 64, 65},
            DOMAIN + "sources.py; consumers.py",
            "postgres",
            "Integraciones nativas y adopción sin side effects",
            "Objetivo RFC conserva su planned_finish",
        ),
        (
            set(range(66, 72)),
            DOMAIN + "readiness.py; queries.py",
            "postgres",
            "Readiness, lookahead, trace y 11 GET puros",
            "DOSSIER independiente de COMPLETION",
        ),
        (
            {72, 73, 74, 75, 93},
            UI + "; AdminConfigurationView.tsx",
            "browser",
            "ADMIN/USER en Chromium con API real",
            "Perfil publicado y entrega desde formularios",
        ),
        (
            {76, 77, 78, 82, 87},
            DOMAIN + "permissions.py; profiles.py; service.py",
            "postgres",
            "SoD, seguridad, ETag e idempotencia",
            "Autoaprobación rechazada; ETag viejo 412",
        ),
        (
            {79, 80, 81},
            DOMAIN + "router.py; migration_schema.py",
            "postgres",
            "34 modelos y rutas tipadas",
            "GET consulta; POST/PUT con If-Match",
        ),
        (
            {83, 84, 85, 86, 92},
            "backend/tests/test_systems_completion_release.py",
            "postgres",
            "Cuatro cadenas reales PostgreSQL",
            "MC → RFC → RFSU → Turnover",
        ),
        (
            {89},
            "scripts/wave-o3c/backend_validation.py",
            "legacy",
            "Regresión relevante de autoridades existentes",
            "O3A y O3B conservan sus assertions nativas",
        ),
        (
            {91},
            "backend/alembic/versions/20261122_0082_systems_completion.py",
            "migration",
            "Round trip vacío y bloqueo poblado",
            "0081 → 0082 → 0081 → 0082",
        ),
        (
            {94},
            "scripts/wave-o3c/preservation.py",
            "preservation",
            "Project 14 antes/después read-only",
            "Identidades, counts y hashes iguales",
        ),
        (
            {95},
            "backend/tests/test_systems_completion_release.py",
            "performance",
            "Once lecturas, tres muestras y observador SQL",
            "Sin escrituras de negocio ni declaración SLA",
        ),
        (
            {96, 97, 100, 101},
            "scripts/wave-o3c/",
            "release",
            "Artefactos, defectos y gates finales",
            "Release sólo con cero S1/S2 y todos los gates",
        ),
    ]
    for numbers, implementation, evidence, test, example in groups:
        if number in numbers:
            return implementation, evidence, test, example
    raise AssertionError(number)


def sections():
    pg, front, migration = proof("postgres"), proof("frontend"), proof("migration")
    counts = pg.get("counts", {})
    release = read("release-decision.json")
    final_state = release.get("status", "VALIDACIÓN FINAL PENDIENTE")
    executive_state = (
        "VALIDADO EN ENTORNO AISLADO" if final_state == MARKER else final_state
    )
    decision_state = (
        "fundación O3C validada en entorno aislado"
        if final_state == MARKER
        else final_state
    )
    decision_check = (
        "El control final confirmó las verificaciones obligatorias, los artefactos y la preservación en PASS, con cero S1/S2 abiertos."
        if final_state == MARKER
        else "El marcador de release sólo corresponde cuando todas las verificaciones obligatorias, artefactos y preservación son PASS y no existen S1/S2 abiertos."
    )
    totals = sum(row[1] for row in tests())
    frontend_junit = str(
        Path(selected().get("frontend", "frontend-pending/result.json")).parent
        / "unit-junit.xml"
    ).replace("\\", "/")
    frontend_tests = next(
        (row[1] for row in tests() if row[0].replace("\\", "/") == frontend_junit), 0
    )
    data = [
        (
            "Resumen ejecutivo",
            f"O3C incorpora Systems Completion Manager y Commissioning Manager en el shell existente. Configura systemización, completitud, precomisionado, pruebas funcionales y entrega formal. La solución conserva Scope, Engineering, Field, Quality y las autoridades comerciales y financieras. Estado observado del cierre: {executive_state}. Los resultados de este informe se limitan al entorno local de validación, sin despliegue ni migración de producción.",
        ),
        (
            "Línea base",
            f"Se partió del commit {BASELINE} con O3B liberado. Se conservaron el informe, la matriz y los manifiestos previos mediante hashes. No se creó O3B.CLOSE. Las evidencias nuevas se separan de las anteriores. La base habitual no se utiliza para ejecutar las cadenas de validación O3C ni para aplicar Alembic 0082.",
        ),
        (
            "Hallazgos del repositorio",
            "Se reutilizaron ScopeRecord, el ledger de comandos operativos, Enterprise RBAC, CDE y los lectores nativos de Engineering, Field y Quality. El inventario no encontró un maestro canónico autónomo de Asset/Tag en el backend. Se reutilizan FieldEquipmentReference y material identity. No se creó un registro paralelo de activos. Las evaluaciones comparten una tabla con discriminador de etapa para evitar redundancia sin confundir sus autoridades.",
        ),
        (
            "Modelo de autoridad",
            "Cada referencia conserva identidad, versión, hash, momento de observación y alcance. Una aceptación Quality no es Mechanical Completion. Un PASS de commissioning no es RFC, RFSU, aprobación Engineering ni resultado Quality. Los hitos se publican como hechos consultables. Los consumidores conservan su propia decisión y no reciben cambios automáticos de cantidad, estado financiero, cronograma ni liberación de paquetes.",
        ),
        (
            "Systemización",
            "SystemizationPlan describe la estrategia gobernada de división física. Su ciclo DRAFT, SUBMITTED y APPROVED exige aprobador independiente. Las correcciones de una definición aprobada generan un sucesor. Los mappings M:N enlazan sistemas/subsistemas con Scope, Plan y AWP sin replicar sus objetos ni inferir identidades por nombre.",
        ),
        (
            "Sistemas",
            "CompletionSystem conserva código, tipo, disciplina, responsable, ubicación, jerarquía opcional, objetivo de completion y objetivo de start-up. La definición apunta a un plan de systemización aprobado. Los cambios de borrador usan versión optimista y conservan identidad. Las fechas planificadas son objetivos operativos, no fechas reales en P6 ni un forecast aprobado.",
        ),
        (
            "Subsistemas",
            "CompletionSubsystem permite segmentar la aceptación física dentro de un sistema. Se valida el padre, workspace y tenant. La readiness verifica que sistema y subsistema continúen aprobados y actuales. Un subsistema no sustituye un IWP/CWP ni hereda autorización por coincidencia de código o nombre.",
        ),
        (
            "Límites e interfaces",
            "SystemBoundary registra límites físicos, battery limits, tie-ins, aislamiento e interfaces configurables. Cada versión es inmutable y conserva evidencia CDE y referencias canónicas. Las interfaces admiten WBS, Activity y Milestone mediante versión aceptada y external_id. No se implementó una geometría GIS nueva ni una integración de escritura P6.",
        ),
        (
            "Paquetes de completion",
            "CompletionPackage agrupa ítems y requisitos obligatorios con sistema, subsistema, disciplina, responsable, fecha objetivo y tipo de completion. La preparación tiene permiso propio. La aprobación congela sus hijos y exige independencia. La protección existe en servicio, ORM y PostgreSQL, impidiendo insertar o cambiar requisitos después de aprobar el paquete.",
        ),
        (
            "Requisitos de completion",
            "CompletionRequirement conserva tipo, criterio de aceptación, obligatoriedad, fuente, responsable y secuencia. Se exige correspondencia entre autoridad y evidencia: construcción usa Field Production, aceptación técnica usa Quality Acceptance y check sheet usa una ejecución aceptada. Un documento genérico no puede sustituir esos controles. La cobertura usa cantidades y unidades de Scope sin sumar mappings alias como cantidades físicas independientes.",
        ),
        (
            "Check sheets",
            "CompletionCheckSheet y su ejecución están separados. La ejecución congela plantilla, versión, hash y criterios. Requiere preparación, verificación y aceptación independientes, respuestas estructuradas y documentos vigentes. Una ejecución terminal no se sobrescribe. La reejecución conserva el registro anterior y una relación explícita de sucesión.",
        ),
        (
            "Punch de completion",
            "CompletionPunchItem conserva identidad distinta de QualityPunch y NCR. ADMIN define categorías y reglas de bloqueo, incluidas metodologías A/B/C. El cierre exige evidencia actual PASS del mismo sistema/subsistema y, cuando corresponde, paquete, Scope e IWP. Un Quality FAIL o un resultado de otro sujeto no constituye verificación de cierre.",
        ),
        (
            "Mechanical Completion",
            "MechanicalCompletionCertificate es un hecho explícito e inmutable con límite, requisitos, Quality, documentos, fecha efectiva, aprobador y snapshot/hash. La readiness comprueba construcción, aceptación técnica, inspecciones y tests requeridos, NCR y punch bloqueantes, documentación y límites. Emitir MC no crea mediciones de Progress, no coloca avance al 100 %, no libera AWP ni emite certificados contractuales.",
        ),
        (
            "Precomisionado",
            "PreCommissioningPackage referencia MC actual y actividades configuradas. Cada procedimiento tiene pasos, criterios, método, evidencia, Engineering, seguridad y referencias de instrumentos existentes. La ejecución conserva participantes, condiciones, mediciones y observación temporal. La cobertura exige las actividades obligatorias del paquete y su resultado independiente, sin reducir la comprobación a un estado de cabecera.",
        ),
        (
            "Ready for Commissioning",
            "RFC se emite mediante un comando autorizado después de evaluar el paquete tipado de precomisionado. Requiere MC válido, actividades obligatorias PASSED, referencias de sistemas temporales, aislamiento, operación, vendor y seguridad. El emisor no puede ser uno de los preparadores. Un cambio de evidencia, versión o hash invalida el consumo actual del certificado sin alterar su historia.",
        ),
        (
            "Comisionado",
            "CommissioningPackage puede identificar varios sistemas/subsistemas con sus RFC exactos. Se aprueban procedimientos y se congelan al planificar una ejecución. Las mediciones se validan por código, tipo, unidad y límites. Sólo un verificador independiente decide PASSED, FAILED o CONDITIONAL. Los requisitos no se omiten por declarar manualmente un PASS.",
        ),
        (
            "Pruebas funcionales",
            "FunctionalTest separa definición y ejecución. Las ejecuciones guardan versión del test y procedimiento, pasos completados, mediciones, excepciones y evidencia. Un FAIL permanece consultable. La repetición usa un sucesor explícito. Un sucesor terminal fallido invalida el consumo CURRENT de un PASS anterior, sin sobrescribirlo. RFSU evalúa el último resultado aplicable y verifica que sus fuentes y documentos sigan actuales.",
        ),
        (
            "Pruebas de desempeño",
            "La definición tipa FUNCTIONAL, PERFORMANCE y RELIABILITY_RUN sin mezclarlos. Se reutiliza el mismo contrato de ejecución con criterios independientes y límites numéricos o cualitativos. No se introduce un motor de simulación ni se interpreta un ensayo de desempeño como aprobación del diseño o ensayo Quality.",
        ),
        (
            "Eventos de comisionado",
            "CommissioningEvent registra observaciones funcionales como trips, alarmas, interlocks y desviaciones. El tipo es configurable. La evidencia debe existir y ser válida al observed_at, no únicamente al momento de captura. Los eventos no crean Field Events, NCR o acciones contractuales automáticamente.",
        ),
        (
            "Deficiencias",
            "CommissioningDeficiency conserva responsable, bloqueo, vínculo opcional a evento y trazabilidad de corrección/verificación. El verificador no puede ser creador, ejecutor de corrección ni responsable. El cierre requiere evidencia PASS actual del objetivo correcto. La readiness histórica no oculta una deficiencia cerrada después de la fecha de observación.",
        ),
        (
            "Ready for Start-Up",
            "RFSU es una decisión explícita, independiente e inmutable. Exige RFC actual, procedimientos y pruebas obligatorias PASSED, deficiencias bloqueantes cerradas, referencias de operación, capacitación, vendor, permisos, configuración congelada y dossier mínimo. READY sólo expresa un resultado de evaluación. No registra por sí mismo una puesta en marcha física.",
        ),
        (
            "Puesta en marcha y energización",
            "EnergizationAuthorization y EnergizationEvent son objetos distintos. Se valida fecha efectiva, expiración, modo, permiso y aislamiento. SystemStartUpEvent registra el instante real, modo, condiciones y evidencia de operación inicial, con actor diferente del autorizador. Las fechas futuras como hechos observados se rechazan. No se inicia un sistema Operations/CMMS.",
        ),
        (
            "Paquetes de entrega",
            "TurnoverPackage referencia RFSU actual, sistema/subsistema, fecha objetivo y las categorías documentales exigidas por el perfil publicado. El paquete se prepara y aprueba por actores distintos. Incluye referencias a certificados, calidad, ingeniería, documentación vendor, O&M, capacitación y formularios mediante el dossier gobernado, sin duplicar sus autoridades.",
        ),
        (
            "Dossiers",
            "TurnoverDossier es una proyección versionada de referencias CDE. La completitud verifica categorías obligatorias, vigencia, permisos y revisión. AS_BUILT requiere una Engineering Revision nativa aprobada con purpose_of_issue AS_BUILT y exactamente su document/attachment. Una revisión correcta asociada a otro PDF se rechaza. Los binarios continúan en CDE.",
        ),
        (
            "Aceptación de entrega",
            "TurnoverAcceptance exige paquete y dossier verificados actuales, readiness de entrega READY, partes emisora/receptora, condiciones, fecha efectiva y aceptación explícita del punch abierto permitido. El snapshot/hash queda inmutable. La entrega no crea Asset, CMMS Equipment ni mantenimiento. Una consulta de readiness no genera una aceptación.",
        ),
        (
            "Integración con Engineering",
            "Se consumen liberaciones IFC, revisiones actuales, paquetes de diseño emitidos y decisiones nativas aprobadas de EngineeringReview. Se comprueban integridad, temporalidad y revisión padre. AsBuiltReadiness reutiliza Engineering y CDE. El servicio no aprueba diseños, publica revisiones ni cambia liberaciones existentes.",
        ),
        (
            "Integración con Field Operations",
            "Las fuentes incluyen producción verificada, rework, DCR aprobado, eventos, instrucciones y equipo existente. La referencia conserva sujeto, cantidad, unidad, versión y momento de verificación. La evidencia posterior no justifica un hecho histórico. Las pruebas comparan firmas de tablas nativas para detectar efectos no autorizados.",
        ),
        (
            "Integración con Quality",
            "El lector reutiliza la validación completa de inspecciones, ensayos y aceptaciones de O3B, incluidos documento, plantilla e integridad. Completion limita cobertura al Scope/IWP y a las cantidades exactas asociadas. Se prueban aceptación obsoleta y NCR abierto que bloquean MC. Quality conserva toda la autoridad de conformidad.",
        ),
        (
            "Integración con AWP",
            "Los mappings apuntan a CWA, CWP e IWP canónicos. No se inventa un padre CWP→IWP si el modelo nativo no lo define. La comprobación usa IWP/CWA explícitos y no coincidencias de nombre. La selección de un paquete o emisión de un certificado no altera readiness, constraints ni release AWP.",
        ),
        (
            "Integración con Progress",
            "La API del consumidor nativo permite ADOPT, REJECT y RECONCILE sobre una medición pendiente ya existente. Se valida Scope, subsistema y mapping IWP actual. La evidencia adoptada debe seguir actual al validar el avance. El ledger no modifica numerador, denominador ni cantidad. La aprobación continúa en la API y permisos propios de Progress. Esta Wave no agrega un panel de adopción O3C dentro de las pantallas de los consumidores nativos.",
        ),
        (
            "Integración con Contracts",
            "Contracts consulta MC, RFC, RFSU y Turnover como evidencia de hitos. O3C no emite Taking Over, Final Acceptance, Payment Certificates, Claims ni Change Orders. El permiso Completion no concede permisos contractuales. Las firmas antes/después comprueban conservación de contratos, compromisos y certificados durante la cadena O3C.",
        ),
        (
            "Límite de Cost",
            "Cost dispone de consulta de evidencia de hitos, sin comando de adopción financiera O3C. No se crean Actual Cost ni clasificaciones automáticas. Un actor de completion no recibe autorización para registrar costos. Las consecuencias financieras permanecen en el flujo propio de Cost y Contracts.",
        ),
        (
            "Límite de Forecast",
            "Forecast puede adoptar hitos o señales de objetivos MC, RFC, RFSU y Turnover de paquetes aprobados. La adopción apunta a una versión nativa pendiente y conserva fuente, hash y predecesor. La revisión/aprobación nativa comprueba vigencia de las evidencias adoptadas. Ningún comando O3C reescribe un forecast aprobado ni convierte un objetivo planificado en fecha real.",
        ),
        (
            "Límite de Schedule y P6",
            "Se reutiliza el contrato canónico WBS/ACTIVITY/MILESTONE con schedule_version_id aceptado y external_id. Las fechas efectivas de certificados son consultables como evidencia. No hay cliente de escritura P6, actualización de fechas reales ni remapeo por nombre. La aceptación de un hito en Schedule requiere su propio gobierno.",
        ),
        (
            "Control documental CDE",
            "Las referencias verifican tenant, workspace binding, permiso, documento, attachment, hash y versiones. Los binarios no se copian al dominio O3C. Un dossier obsoleto o una referencia rota tiene un estado explícito. La validación temporal evita usar documentos creados o revisados después de la observación.",
        ),
        (
            "Modos ADMIN y USER",
            "ADMIN configura y publica systems_completion_profile mediante acciones separadas. USER presenta Systems Completion Manager y Commissioning Manager en el navegador operativo existente. Ambos comparten dominio, API y autoridad. Los catálogos, categorías punch, documentos obligatorios y reglas SoD provienen del perfil publicado. La API rechaza la emisión de tipos de certificado excluidos por ese perfil.",
        ),
        (
            "Seguridad",
            "Se mantienen aislamiento de tenant/workspace, membership, permisos específicos y object hiding. Se esperan 403 por falta de autorización, 404 por identidad fuera de alcance, 409 por estado o clave incompatible y 412 por ETag vencido. Los comandos exigen If-Match e Idempotency-Key. La captura crea receipts reutilizando el ledger operativo.",
        ),
        (
            "Segregación de funciones",
            "Los roles separan definición, preparación, verificación, aprobación MC, precomisionado, comisionado, autorización de start-up, preparación/aceptación de entrega y configuración/publicación. Las reglas críticas no pueden desactivarse desde ADMIN. El control consulta actor y participantes de las evidencias, no solamente el rol declarado en pantalla.",
        ),
        (
            "Auditoría",
            "CompletionHistory conserva actor, acción, motivo, entidad, versión anterior/nueva, estados, instante, workspace y snapshot. SecurityEvent registra el resultado del comando y hash. Los hechos terminales y el historial son append-only. Los sucesores preservan los originales y las referencias exactas para reconstruir la cadena de decisiones.",
        ),
        (
            "API",
            "Las rutas se agrupan en /api/v1/systems-completion/projects/{workspace_id}. Incluyen definiciones, paquetes, requisitos, check sheets, punch, MC, precomisionado, procedimientos, ejecuciones, tests, deficiencias, RFC/RFSU, energización, start-up, dossiers, readiness, lookahead, trace e history. Los consumidores se montan bajo el dominio nativo y usan su propia autorización.",
        ),
        (
            "Interfaz web",
            f"Las vistas cubren los 23 grupos mínimos del prompt mediante formularios estructurados, registros, acciones por permiso y consultas. No se modificó App.tsx. La validación registrada del frontend es {front.get('status', 'PENDIENTE')}; incluye lint, formato, TypeScript, nueve suites con {frontend_tests} pruebas y compilación. Se conserva diseño responsive. No se declara operación offline completa.",
        ),
        (
            "Migración",
            f"Alembic 0082 es incremental sobre 0081. Incorpora 34 tablas y 37 protecciones PostgreSQL. El SQL congelado se verifica por SHA-256. La última prueba de subida, bajada vacía y nueva subida registra {migration.get('status', 'PENDIENTE')}. El downgrade poblado debe rechazar antes de cualquier DDL. No se usa create_all para provisionar las tablas O3C en la base habitual.",
        ),
        (
            "Validación PostgreSQL",
            f"Se utiliza exclusivamente PostgreSQL 16 aislado, loopback 5569, base o3c y contenedor etiquetado de validación. La suite crítica registra {pg.get('status', 'PENDIENTE')}, con {counts.get('tests', 0)} casos, {counts.get('failures', 0)} fallos y {counts.get('errors', 0)} errores. Los conteos finales de suites seleccionadas se muestran a continuación. No se presenta SQLite como evidencia de release.",
        ),
        (
            "Validación Chromium",
            "La UAT utiliza navegador y APIs reales con un tenant sintético independiente. El fixture sólo prepara autoridades previas y credenciales. El perfil y todos los hechos O3C se crean desde formularios ADMIN/USER. Se conserva evidencia de peticiones, respuestas, capturas e identidades, y se comprueban Trace e History. No se usan mocks para sustituir transiciones. Es una validación técnica con actores sintéticos, no una firma de aceptación de representantes del negocio.",
        ),
        (
            "Preservación de Project 14",
            "Project 14 queda excluido de fixtures y escrituras. Se comparan workspace canónico, identidad legacy, referencias y hashes mediante transacciones read-only antes y después. El contenedor O3C separado no contiene datos de producción. Las observaciones de la base habitual se limitan al protocolo de preservación autorizado.",
        ),
        (
            "Rendimiento",
            "Se observan Systems Dashboard, Systems Register, Completion Packages, Check Sheets, Punch, Mechanical Completion, Commissioning Queue, Readiness, Look-Ahead, Trace y Turnover Register. Cada lectura tiene tres muestras y observación SQL para detectar DML. Se deduplican validaciones exitosas dentro de una petición, aisladas por actor, tenant, workspace, fuente e instante exacto. El memo se descarta entre transacciones y comandos. Los tiempos locales no constituyen un SLA ni una prueba de capacidad de producción.",
        ),
        (
            "Deuda técnica",
            "Permanecen en seguimiento O2C-S3-01, O2C-S3-02, O3A-S3-UI01 y O3A-S3-01. O3C no las declara cerradas sin corrección y regresión específica de sus componentes. O3C-S3-UI01 queda abierta por los paneles de adopción nativa pendientes. O3C-S3-PERFORMANCE tiene una mejora local validada sin SLA; sigue pendiente la prueba de carga y capacidad de producción. Las limitaciones de alcance, como ausencia de offline completo, GIS integral, integración P6 de escritura o activación CMMS, se distinguen de defectos críticos.",
        ),
        (
            "Defectos",
            "Los intentos fallidos se conservan con sus logs, JUnit y hashes del corte. Sólo los cortes seleccionados y consistentes aportan evidencia final. Los hallazgos de hardening incluyen bypass de requisitos por documentos, cantidades alias, verificación FAIL/otro sujeto, temporalidad, draft updates, flags de módulos y As-Built con documento ajeno. El estado final S1/S2 depende de los gates y de la auditoría, no de la mera existencia del código.",
        ),
        (
            "Decisión de liberación",
            f"Estado: {decision_state}. Se registran {totals} ejecuciones de pruebas en los archivos JUnit seleccionados, sin sumar intentos históricos como nuevos casos de aprobación. {decision_check} No se inicia otra Wave, producción ni CMMS automáticamente.",
        ),
    ]
    assert len(data) == 49
    return [(f"{i:02d} {title}", [text]) for i, (title, text) in enumerate(data, 1)]


def evidence_state(key):
    value = proof(key)
    if key == "performance":
        return (
            "PASS"
            if value.get("no_sql_writes") and len(value.get("reads", [])) >= 11
            else "PENDIENTE"
        )
    if key == "baseline":
        return (
            "PASS"
            if value.get("sha256") and value.get("o3b_close_created") is False
            else "PENDIENTE"
        )
    if key == "release":
        return (
            "PASS"
            if read("release-decision.json").get("status") == MARKER
            else "PENDIENTE"
        )
    return "PASS" if value.get("status") == "PASS" else "PENDIENTE"


def matrix():
    """Each requested sheet has an explicit record, evidence, state and example."""
    headers = [
        "Campo o control",
        "Descripción",
        "Implementación",
        "Prueba",
        "Evidencia",
        "Estado",
        "Ejemplo",
    ]
    result = {}

    def row(label, description, implementation, test, key, example, state=None):
        evidence = selected().get(
            key,
            "release-decision.json" if key == "release" else "Verificación pendiente",
        )
        return [
            label,
            description,
            implementation,
            test,
            evidence,
            state or evidence_state(key),
            str(example),
        ]

    def add(name, title, rows):
        result[name] = {"title": title, "headers": headers, "rows": rows}

    add(
        "00_README",
        "Alcance de la matriz O3C",
        [
            row(
                "Corte",
                DATE,
                "Baseline " + BASELINE,
                "Hashes de línea base",
                "baseline",
                "O3B conservado sin incremento CLOSE",
            ),
            row(
                "Fuente",
                PROMPT.name + ", 13 páginas, 104 cláusulas",
                "Documento aportado por el usuario",
                "Extracción y revisión del alcance",
                "baseline",
                "Cláusula 104: cadena de decisiones explícitas",
            ),
            row(
                "Entorno",
                "PostgreSQL 16 aislado en loopback 5569; sin base habitual",
                "scripts/wave-o3c/backend_validation.py",
                "Guardas de URL, flags y revisión Alembic",
                "postgres",
                "Tenant y workspace sintéticos, nunca Project 14",
            ),
            row(
                "Estados",
                "PASS refiere a evidencia seleccionada; PENDIENTE no significa completado",
                "selected-evidence.json",
                "No sumar intentos fallidos como pruebas aprobadas",
                "release",
                "El cierre requiere todos los gates y cero S1/S2",
            ),
            row(
                "Sin operaciones externas",
                "Sin producción, activación CMMS ni siguiente Wave",
                "Límites explícitos de implementación",
                "Preservación y firmas de autoridades",
                "postgres",
                "Una aceptación de entrega no crea activos",
            ),
            row(
                "Alcance de Chromium",
                "Validación técnica con actores sintéticos; no constituye firma de aceptación de representantes del negocio",
                "frontend/e2e/systems-completion.spec.ts",
                "Recorrido ADMIN y USER con API y PostgreSQL reales",
                "browser",
                "La aceptación de negocio exige representantes y evidencia formal independiente",
            ),
        ],
    )
    requirements_rows = []
    for number, title, body in requirements():
        implementation, key, test, example = coverage(number)
        requirements_rows.append(
            row(f"O3C-{number:03d} {title}", body, implementation, test, key, example)
        )
    add("01_REQUIREMENTS", "Requisitos O3C", requirements_rows)
    add(
        "02_AUTHORITY",
        "Autoridades y límites",
        [
            row(
                name,
                owner,
                DOMAIN + "sources.py; consumers.py",
                "Firmas y comandos no autorizados",
                "postgres",
                boundary,
            )
            for name, owner, boundary in AUTHORITY
        ],
    )
    add(
        "03_DOMAIN_MODEL",
        "Modelo de datos",
        [
            row(
                name,
                f"{table}. Campos propios: {fields}",
                source,
                "Parent scope, integridad y migración",
                "postgres",
                "tenant_id / project_workspace_id / version / source_hash",
            )
            for name, table, fields, source in domain_rows()
        ],
    )
    add(
        "04_SYSTEMIZATION",
        "Systemización y mappings",
        [
            row(
                "SystemizationPlan",
                "Estrategia aprobada de división física",
                DOMAIN + "service.py",
                "Definición y aprobación independiente",
                "postgres",
                "SYS-PLAN → SYSTEM → SUBSYSTEM",
            ),
            row(
                "Scope / Plan M:N",
                "Referencia ID/version/hash, cantidad y unidad",
                DOMAIN + "service.py; readiness.py",
                "No duplicación por mapping alias",
                "postgres",
                "1 unidad mapeada no permite consumir 2",
            ),
            row(
                "AWP",
                "CWA/CWP/IWP existentes",
                DOMAIN + "sources.py",
                "IWP correcto y acceso al padre",
                "postgres",
                "IWP concreto, no nombre de paquete",
            ),
            row(
                "Tag / equipo",
                "Identidades existentes, sin maestro de activos paralelo",
                DOMAIN + "service.py",
                "TAG sólo equipo Field o material canónico",
                "policy",
                "FIELD_EQUIPMENT_REFERENCE / MATERIAL_ITEM",
            ),
            row(
                "Boundary",
                "Límites, interfaces, aislamiento y energización",
                DOMAIN + "models.py; service.py",
                "Pin vigente al instante efectivo",
                "postgres",
                "Isolation boundary con documento CDE",
            ),
        ],
    )
    add(
        "05_WORKFLOWS",
        "Ciclos de vida",
        [
            row(
                name,
                states,
                DOMAIN,
                "Transiciones válidas y terminales",
                "postgres",
                condition,
            )
            for name, states, condition in WORKFLOWS
        ],
    )
    add(
        "06_STATUSES",
        "Estados y significado",
        [
            row(
                stage,
                "Evaluación independiente; no crea certificado",
                DOMAIN + "readiness.py",
                "Query pura y comando explícito",
                "postgres",
                "READY / PARTIALLY_READY / NOT_READY / STALE / BROKEN_REFERENCE",
            )
            for stage in (
                "COMPLETION",
                "RFC",
                "RFSU",
                "TURNOVER",
                "DOSSIER",
                "AS_BUILT",
            )
        ],
    )
    inventory = read("implementation-inventory.json")
    add(
        "07_PERMISSIONS",
        "Permisos por rol",
        [
            row(
                name,
                ", ".join(actions),
                DOMAIN + "permissions.py",
                "Permiso específico y object hiding",
                "policy",
                "Rol limitado al dominio, sin progress.capture",
            )
            for name, actions in inventory.get("roles", {}).items()
        ],
    )
    add(
        "08_SOD",
        "Segregación de funciones",
        [
            row(
                name,
                "Control obligatorio e indelegable al mismo actor",
                DOMAIN + "policy.py; service.py",
                "Autoaprobación y participantes rechazados",
                "policy",
                "Preparador distinto del aprobador",
            )
            for name in inventory.get("sod", [])
        ],
    )
    add(
        "09_INTEGRATIONS",
        "Integraciones operativas",
        [
            row(
                name,
                source,
                DOMAIN + "sources.py; consumers.py",
                "Source pin actual y no efectos de negocio",
                "postgres",
                boundary,
            )
            for name, source, boundary in AUTHORITY
            if name not in {"Systems Completion", "Commissioning", "Turnover"}
        ],
    )
    details = {
        "10_FIELD_TRACEABILITY": (
            "Trazabilidad Field",
            [
                (
                    "FIELD_PRODUCTION",
                    "Producción verificada y cantidad física exacta",
                    "observed_at y verified_at anteriores al uso",
                ),
                (
                    "FIELD_DAILY_REPORT",
                    "DCR aprobado por autoridad Field",
                    "Documento de ejecución, no avance aprobado",
                ),
                (
                    "FIELD_REWORK",
                    "Reproceso con identidad original",
                    "No borrar un fallo anterior",
                ),
                (
                    "FIELD_EVENT / FIELD_INSTRUCTION",
                    "Hechos nativos y órdenes emitidas",
                    "Lectura sin crear eventos Field",
                ),
                (
                    "FIELD_EQUIPMENT_REFERENCE",
                    "Identidad de equipo externo disponible",
                    "No activo CMMS",
                ),
            ],
        ),
        "11_QUALITY_TRACEABILITY": (
            "Trazabilidad Quality",
            [
                (
                    "QUALITY_ACCEPTANCE",
                    "Aceptación vigente del sujeto exacto",
                    "Pin alterado o NCR abierto bloquean MC",
                ),
                (
                    "QUALITY_INSPECTION / QUALITY_TEST",
                    "Resultado cerrado con criterios nativos",
                    "FAIL no verifica cierre de punch",
                ),
                (
                    "QUALITY_NCR / QUALITY_PUNCH",
                    "Bloqueo y corrección de conformidad",
                    "No sustituir CommissioningDeficiency",
                ),
                (
                    "QUALITY_CORRECTIVE_ACTION",
                    "Acción nativa verificada documentalmente",
                    "Identidad separada, sin creación automática",
                ),
            ],
        ),
        "12_AWP_TRACEABILITY": (
            "Trazabilidad AWP",
            [
                (
                    "CWA",
                    "Área de construcción canónica",
                    "Sin cobertura inferida por nombre",
                ),
                (
                    "CWP / IWP",
                    "Identidad y contexto del paquete vigente",
                    "Sin liberar paquete ni resolver constraint",
                ),
                (
                    "Control de autoridad",
                    "Rol completion sin awp.release",
                    "403 ante comando nativo no autorizado",
                ),
            ],
        ),
        "13_PROGRESS_TRACEABILITY": (
            "Trazabilidad Progress",
            [
                (
                    "ADOPT",
                    "Vínculo explícito a medición pendiente existente",
                    "Numerador nativo permanece igual",
                ),
                (
                    "REJECT / RECONCILE",
                    "Decisión append-only con predecesor",
                    "No readoptar automáticamente una fuente rechazada",
                ),
                (
                    "Current evidence",
                    "Revalidar hash, Scope, subsistema e IWP",
                    "Stale exige reconciliación antes de decisión nativa",
                ),
            ],
        ),
        "14_CONTRACTS_TRACEABILITY": (
            "Trazabilidad Contracts",
            [
                (
                    "MC / RFC / RFSU / Turnover",
                    "Hitos disponibles sólo como evidencia",
                    "No emitir Payment Certificate",
                ),
                (
                    "Contratos operativos",
                    "Fuente ejecutada o efectiva, hechos mínimos",
                    "No exponer importes ni transferir permisos",
                ),
                (
                    "Autoridad contractual",
                    "Comando nativo requiere permiso Contracts",
                    "Completion no crea Claims o Change Orders",
                ),
            ],
        ),
        "15_SCHEDULE_TRACEABILITY": (
            "Trazabilidad Schedule",
            [
                (
                    "WBS / Activity / Milestone",
                    "schedule_version_id aceptado y external_id",
                    "No remapeo por nombre",
                ),
                (
                    "Fechas de certificados",
                    "Fechas efectivas consultables como evidencia",
                    "MC effective_at no es P6 actual date",
                ),
                (
                    "Forecast targets",
                    "Objetivos MC/RFC/RFSU/Turnover de paquetes aprobados",
                    "No modificar Forecast aprobado",
                ),
            ],
        ),
    }
    for name, (title, entries) in details.items():
        add(
            name,
            title,
            [
                row(
                    label,
                    description,
                    DOMAIN + "sources.py; consumers.py",
                    "Cadenas, negativos y firmas nativas",
                    "postgres",
                    example,
                )
                for label, description, example in entries
            ],
        )
    add(
        "16_API",
        "Rutas API O3C",
        [
            row(
                route["method"] + " " + route["path"],
                "Consulta pura"
                if route["method"] == "GET"
                else "Comando con permiso, If-Match y clave idempotente",
                DOMAIN + "router.py; consumers.py",
                "ASGI real PostgreSQL y Chromium",
                "postgres",
                "Workspace canónico con identidad exacta",
            )
            for route in inventory.get("routes", [])
        ],
    )
    add(
        "17_TESTS",
        "Pruebas seleccionadas",
        [
            [
                name,
                f"{count} casos, {failed} fallos, {errors} errores, {skipped} omitidos",
                "scripts/wave-o3c/*_validation.py",
                "JUnit y hash de corte",
                name,
                state,
                "No incluye intentos descartados",
            ]
            for name, count, failed, errors, skipped, state in tests()
        ],
    )
    defects = read("defects.json").get("defects", [])
    add(
        "18_DEFECTS",
        "Defectos y remediación",
        [
            row(
                item["id"],
                item["description"],
                item["implementation"],
                item["test"],
                "browser"
                if item.get("gate") == "supplemental"
                else item.get("gate", "postgres"),
                item.get("example", "Regresión reproducible"),
                item["state"],
            )
            for item in defects
        ]
        or [
            row(
                "Cierre pendiente",
                "La ausencia de registro no acredita cero defectos",
                DOMAIN,
                "Auditoría final",
                "release",
                "No declarar release sin resolver S1/S2",
            )
        ],
    )
    add(
        "19_TECHNICAL_DEBT",
        "Deuda heredada y límites",
        [
            row(
                code,
                "Deuda heredada conservada; no se declara cierre por O3C",
                "Baseline O2C/O3A",
                "Revisión de artefactos previos sin sobrescribir",
                "baseline",
                "Requiere corrección y regresión específica del componente",
                "OPEN HEREDADA",
            )
            for code in ("O2C-S3-01", "O2C-S3-02", "O3A-S3-UI01", "O3A-S3-01")
        ]
        + [
            row(
                "O3C-S3-UI01",
                "Las APIs de adopción O3C existen; no se añade panel dentro de Progress, Forecast, Contracts, Cost o Schedule",
                DOMAIN + "consumers.py",
                "Adopción nativa validada por API; UAT cubre las vistas O3C",
                "postgres",
                "Extender en otro incremento los paneles existentes, sin duplicar consumidores",
                "OPEN S3",
            ),
            row(
                "O3C-S3-PERFORMANCE",
                "MEJORADO_VALIDADO_LOCAL_SIN_SLA describe la mejora local; OPEN S3 conserva pendiente la validación de carga y capacidad de producción",
                DOMAIN + "sources.py",
                "Once lecturas reales, tres muestras y cero DML; sin SLA",
                "performance",
                "Memo acotado por actor, tenant, workspace, fuente y as_of exacto",
                "OPEN S3",
            ),
        ],
    )
    add(
        "20_RELEASE_CRITERIA",
        "Criterios de liberación",
        [
            row(
                key,
                description,
                "scripts/wave-o3c/release_validation.py",
                "Gate final con evidencia y hashes",
                key,
                "No se reemplaza un gate por una afirmación",
            )
            for key, description in (
                ("baseline", "O3B conservado y exclusiones mantenidas"),
                ("migration", "Round trip real vacío y guardas"),
                ("policy", "Políticas y hardening sin fallos ni skips"),
                ("postgres", "Cuatro cadenas reales, negativos y downgrade poblado"),
                ("legacy", "Regresión de autoridades previas"),
                ("frontend", "Lint, formato, TypeScript, unidades y build"),
                ("browser", "ADMIN y USER Chromium real sin mocks"),
                ("preservation", "Project 14 antes/después iguales"),
                ("performance", "Once lecturas, tres muestras, sin DML"),
                ("release", "Artefactos revisados y cero S1/S2 abiertos"),
            )
        ],
    )
    assert len(result) == 21 and all(value["rows"] for value in result.values())
    return result


read_json = read


def detailed_sections():
    return []


def status():
    return read("release-decision.json").get("status", "VALIDACIÓN FINAL PENDIENTE")

"""Assemble a conservative, evidence-linked closure snapshot; never modifies source reports."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from docx import Document
from docx.shared import Pt
from common import QA, OUT, ROOT, sha, protected, assert_freeze

def load(p):
    return json.loads(p.read_text(encoding="utf-8"))

def main():
    src = next((ROOT / "outputs/wave-o4b-maintenance-management-20261129").glob("*.docx"))
    assert sha(src) == "4d146ca3e69c1411f06b26c95df3cec0d58e0a94c5e4e571e1e74c3680429700"
    freeze = assert_freeze(QA / "release/pagination-1206/freeze.json")
    prior=load(QA/"release/candidate-1206/freeze.json")
    assert {k for k,v in freeze["source_sha256"].items() if prior["source_sha256"].get(k)!=v}=={
        "frontend/e2e/maintenance-close.spec.ts","frontend/src/features/maintenance-management/MaintenanceManagementWorkspace.tsx",
        "backend/app/modules/maintenance_management/router.py","backend/app/modules/maintenance_management/service.py"}
    inventory = next(p for p in [QA / "release/inventory-pagination-1206/inventory.json", QA / "release/inventory-1206/inventory.json", QA / "release/inventory-exploratory-001/inventory.json"] if p.exists())
    inv = load(inventory)
    rel = lambda p: p.relative_to(QA).as_posix()
    orig = load(ROOT / "outputs/.qa/wave-o4b-20261129/release-context.json")
    sheets = {}
    def tab(name, headers, rows):
        sheets[name] = {"headers":headers, "rows":list(rows)}
    tab("README", ["Concepto","Interpretación"], [
        ["Corte","6 de diciembre de 2026 · mantenimiento de proyectos · candidato local"],
        ["Decisión","WAVE_O4B_RELEASE_BLOCKED"],
        ["IMPLEMENTED","Existe implementación; no acredita por sí sola aceptación."],
        ["PASS","Control ejecutado y satisfactorio en la evidencia identificada."],
        ["PARTIAL","Evidencia incompleta para la afirmación solicitada."],
        ["BLOCKED","El criterio de cierre no se satisface."],
        ["OUT_OF_SCOPE","Alcance no autorizado; no equivale a un defecto."],
        ["Rutas","Las rutas relativas de evidencia parten de outputs/.qa/wave-o4b-close-20261204."],
        ["Requisitos implementados",""]])
    req=[[f"O4B-P{i:02}",n,d,"Recomendación original","IMPLEMENTED","Informe original §02; inventario de dominio y API"] for i,(n,d) in enumerate(orig["scope_rows"],1)]
    reg=[]; tests=[]
    for p in sorted(QA.glob("**/result.json")):
        if p.parent.parent.name not in {"regression","postgres","performance","migration"}: continue
        d=load(p); c=d.get("counts",{}); status=d.get("status","sin resultado")
        reg.append([rel(p.parent),status, str(c.get("tests","—")), str(c.get("failures",0)+c.get("errors",0)) if c else "—"])
        junit=p.parent/"junit.xml"
        if junit.exists():
            for case in ET.parse(junit).iter("testcase"):
                outcome="FAIL" if any(case.find(k) is not None for k in ("failure","error")) else "SKIP" if case.find("skipped") is not None else "PASS"
                if p.parent.parent.name=="postgres" or outcome!="PASS":
                    tests.append([p.parent.name,case.get("name"),outcome,rel(junit)])
        tests.append([p.parent.parent.name,p.parent.name,status,rel(p)])
    browser=QA/"chromium/pagination-1206/browser-evidence.json"
    if browser.exists(): tests.append(["Chromium","Ciclo completo",load(browser)["status"],rel(browser)])
    supplemental=[QA/"migration/candidate-1206/o4a-0083-guard.json",QA/"postgres/pagination-1206/asset-actor-0084.json"]
    for p in supplemental+[browser.parent/"persistence.json"]:
        if p.exists(): tests.append(["Control complementario",p.stem,load(p)["status"],rel(p)])
    after=QA/"preservation/project14-after.json"
    migration=QA/"migration/candidate-1206/result.json"
    mpass=migration.exists() and load(migration)["status"]=="PASS" and after.exists() and load(after)["status"]=="PASS"
    perf=QA/"performance/pagination-1206/result.json"
    pg=QA/"postgres/pagination-1206/result.json"
    if pg.exists() and load(pg)["status"]=="PASS":
        for row,ref in zip(req,["notification","critical_order","schedule / due","meter/lifecycle.json","condition",
                               "failure","tasks","usage","technical_completion","history","backlog","pm_compliance"]):
            row[-1]=("performance/pagination-1206/result.json → "+ref if ref in ("backlog","pm_compliance") and perf.exists()
                     else "postgres/pagination-1206/"+(ref if ref.endswith(".json") else "lifecycle.json → selected."+ref))
    crit=[
        ["TRACEABILITY","PASS","Doce procesos identificados con sus fuentes; el estado de implementación se distingue del de las pruebas.","REQUIREMENTS / TESTS"],
        ["POSTGRES / UI","PASS" if browser.exists() and load(browser)["status"]=="PASS" and (browser.parent/"persistence.json").exists() and pg.exists() and load(pg)["status"]=="PASS" else "BLOCKED","Se requieren cadena completa en navegador, corroboración SQL y negativos PostgreSQL.","chromium / postgres"],
        ["MIGRATION / PRESERVATION","PASS" if mpass else "PARTIAL","Reversibilidad en clon, rechazo con datos y comparación de Project 14 de solo lectura.","migration / preservation"],
        ["REGRESSION / PERFORMANCE","BLOCKED","La suite histórica O4A exige 0083 y ausencia de rutas de órdenes. Conciliar con 0084 sin eliminar el control de autorización.","regression/o4a-api-exploratory-001/junit.xml"],
        ["DEFECTS","BLOCKED","O4BC-REG-01 sigue abierto como S2 de validación: la suite de aceptación no permite emitir un dictamen reproducible. No es un S2 demostrado en datos de producción.","DEFECTS; defects/independent-review-001/independent-review.json"],
        ["EVIDENCE","PARTIAL","Se conservan los cortes congelados; no se usan resultados exploratorios como aprobación final.","release/pagination-1206/freeze.json"]]
    for i,(name,status,why,evidence) in enumerate(crit,1): req.append([f"CLOSE-{i:02}",name,why,"Criterio nuevo de cierre",status,evidence])
    if pg.exists():
        for i,t in enumerate(ET.parse(pg.parent/"junit.xml").iter("testcase"),1):
            req.append([f"PG-{i:02}",t.get("name"),"Control de semántica o frontera en PostgreSQL aislado","Control transversal de cierre",
                        "PASS" if all(t.find(tag) is None for tag in ("failure","error","skipped")) else "BLOCKED",
                        rel(pg.parent/"junit.xml")])
    req.append(["O4B.1","Recurrencia y recuperación","Ampliación sujeta a aprobación independiente","Incremento futuro","OUT_OF_SCOPE","Prompt §12"])
    tab("REQUIREMENTS",["ID","Proceso / control","Alcance","Origen","Estado","Fuente"],req)
    tab("AUTHORITY",["Dominio","Autoridad / frontera"],[["O4A","Activo, ubicación, plan y medidor canónicos"],["O4B","Solicitud, orden, ejecución y hechos de mantenimiento"],["Seguridad","Permisos de proyecto, tenant, historial de comandos"],["CDE","Proveedor de documentos; O4B valida referencias"]])
    tab("DOMAIN_MODEL",["Tabla","Modelo","Colección","Columnas","Mutabilidad","FK: autoridades referenciadas"],[
        [t["table"],t["class"],t["collection"],len(t["columns"]),"Transiciones gobernadas" if t["mutable"] else "Sólo inserción",
         ", ".join(sorted({ref for col in t["columns"] for ref in col["references"]}))] for t in inv["tables"]])
    tab("WORKFLOWS",["Comando","Desde","Hasta"],[[k,*v] for k,v in inv["workflow_transitions"].items()]+[["Cancelación","DRAFT / APPROVED","CANCELLED"],["Aprobar PM","DRAFT","APPROVED"]])
    tab("STATUSES",["Entidad","Estados / semántica"],[[k,", ".join(v) if isinstance(v,list) else v] for k,v in inv["statuses"].items()])
    tab("PERMISSIONS",["Rol","Operaciones"],[[k,", ".join(v)] for k,v in inv["role_actions"].items()])
    tab("SOD",["Decisión","Regla"],[["Aprobación","Independiente del creador"],["Retorno","Independiente del iniciador y de quien completó"],["Lector","No ejecuta comandos"],["Acceso","Módulo habilitado y alcance de tenant y proyecto"]])
    tab("INTEGRATIONS",["Autoridad","Contrato"],[[k,v] for k,v in {"Cost":"Consumo no registra costo real","Contracts":"Cierre técnico no es aceptación contractual","P6":"Backlog no modifica cronograma","Forecast":"Sin escritura de pronóstico","Procurement":"Sin transacción de inventario","CDE":"Lectura y revalidación de referencias","CMMS":"Sin escritura externa","O4A":"Reutiliza activo, ubicación, plantillas y medidor"}.items()])
    tab("API",["Método","Ruta","Operación","Permiso","HTTP"],[[",".join(r["methods"]),r["path"],r["operation"],r["permission"],r["success_status"]] for r in inv["routes"]])
    tab("TESTS",["Nivel / corte","Prueba","Resultado","Evidencia"],tests)
    ui_ok=browser.exists() and load(browser)["status"]=="PASS" and (browser.parent/"persistence.json").exists()
    defects=[["O4BC-UI-01","S3","Historial limitado a 50 eventos","Paginación implementada","Componente e historial de la orden en Chromium","Corregido" if ui_ok else "Seguimiento","chromium/pagination-1206"],
        ["O4BC-UI-02","S2","Responsable no disponible después de los primeros 100 usuarios","Cursor para usuarios activos del mismo tenant, sin elevar permisos","Orden y consumo con usuario posterior a la primera página","Corregido" if ui_ok else "Abierto hasta revalidación","chromium/browser-final-1206/playwright.log"],
        ["O4BC-QA-02","S3 · evidencia","El capturador intentaba leer respuestas sin cuerpo de recursos Vite","Limitar captura a la API de mantenimiento; aguardar todas las capturas","Repetición Chromium","Corregido" if ui_ok else "En verificación","chromium/browser-1206/playwright.log"],
        ["O4BC-AUD-001","S3","ID 14 sin distinguir namespaces","Aclaración en anexo","Observación de solo lectura","Corregido","preservation/project14-before.json"],
        ["O4B-CLOSE-AUDIT-01","S4","Vite añadió una línea HMR a un log histórico","Restauración byte a byte; logs nuevos separados","Comparación SHA-256","Corregido","preservation/runtime-log-incident/incident.json"],
        ["O4BC-REG-01","S2 · validación","Contrato de prueba O4A anterior a O4B","No se debilitó la suite histórica","Versionar el contrato de prueba y ejecutar la regresión completa","Abierto","regression/o4a-api-exploratory-001/junit.xml"]]
    tab("DEFECTS",["ID","Impacto","Causa","Corrección / acción","Verificación","Estado","Evidencia"],defects)
    tab("TECHNICAL_DEBT",["Referencia","Estado","Tratamiento"],[[k,"Abierta","Heredada; no se reclasifica ni se cierra en O4B"] for k in ["O2C-S3-01","O2C-S3-02","O3A-S3-UI01","O3A-S3-01","O3C-S3-UI01","O3C-S3-PERFORMANCE","O4A-S3-PERFORMANCE"]])
    tab("RELEASE_CRITERIA",["Gate","Estado","Criterio / motivo","Evidencia"],crit)
    manifest=[]
    for p in sorted(QA.rglob("*")):
        if p.is_file() and p.name in {"result.json","junit.xml","freeze.json","inventory.json","project14-after.json","project14-before.json","specification.json","independent-review.json","browser-evidence.json","incident.json","asset-actor-0084.json","o4a-0083-guard.json","persistence.json","lifecycle.json"}:
            manifest.append([rel(p),p.stat().st_size,sha(p)])
    for p in [src,Path(load(QA/"specification.json")["source"])]:
        manifest.append([str(p),p.stat().st_size,sha(p)])
    tab("EVIDENCE_MANIFEST",["Ruta (relativa a QA salvo ruta absoluta)","Bytes","SHA-256"],manifest)
    OUT.mkdir(exist_ok=True,parents=True)
    (QA/"release/matrix-close.json").write_text(json.dumps(sheets,ensure_ascii=False),encoding="utf-8")
    doc=Document(src); doc.add_page_break()
    def heading(s): doc.add_heading(s,level=1)
    def par(s): doc.add_paragraph(s)
    def grid(headers,rows):
        t=doc.add_table(rows=0,cols=len(headers)); t.style="Table Grid"
        for ix,row in enumerate([headers,*rows]):
            for cell,value in zip(t.add_row().cells,row):
                para=cell.paragraphs[0]; para.paragraph_format.space_after=Pt(1); para.paragraph_format.space_before=Pt(1)
                r=para.add_run(str(value)); r.bold=ix==0; r.font.size=Pt(9)
    heading("18. Dictamen de cierre técnico O4B")
    par("6 de diciembre de 2026 | WAVE_O4B_RELEASE_BLOCKED")
    par("Las secciones 1–17 reproducen el informe original. Este anexo distingue la funcionalidad implementada de la evidencia necesaria para liberar. El bloqueo no equivale a una pérdida de datos ni a una aceptación de negocio.")
    grid(["Control","Estado"],[r[:2] for r in crit])
    par("Motivo decisivo: la regresión O4A no pasó íntegramente. El checkout integra O4B (0084), mientras dos controles históricos esperan 0083 y ninguna ruta de órdenes. El tercer fallo corresponde a la cobertura agregada de negativos, que requiere la evidencia de ese control. Hubo además un error al guardar evidencia en teardown: se corrigió la creación de su directorio, sin recalificar el intento original.")
    if all(p.exists() and load(p)["status"]=="PASS" for p in supplemental):
        par("Controles de contraste ejecutados: en una copia realmente migrada a 0083 la reversión poblada se rechazó sin DDL. En 0084 un actor O4A intentó crear una orden con datos válidos y recibió HTTP 403, sin alterar ninguna orden. Estos resultados no recalifican la suite histórica.")
    par("Para desbloquear: separar las expectativas de regresión por versión, repetir la suite y su cobertura de negativos y emitir un nuevo dictamen. No se excluyeron casos para obtener un resultado favorable.")
    doc.add_page_break(); heading("19. Pruebas y límites de evidencia")
    displayed=[r for r in reg if "pagination-1206" in r[0] or "o4a-api-exploratory" in r[0]
               or "original-o4b-api-retest" in r[0] or r[0] in {"migration/candidate-1206","regression/native-policy-1206","regression/o4a-policy-1206"}]
    grid(["Suite / corte","Estado","Casos","Fallos + errores"],displayed)
    par("Los cortes exploratorios y el candidato no son acumulables. El detalle por prueba y el origen del resultado están en TESTS. Una prueba de componente no reemplaza Chromium. La preparación de credenciales y permisos tampoco demuestra ejecución de una orden.")
    if pg.exists() and load(pg)["status"]=="PASS":
        chain=load(pg.parent/"lifecycle.json")["selected"]
        par(f"Cadena API: solicitud {chain['notification']['id']}, evento preventivo {chain['due']['id']}, orden {chain['critical_order']['id']}, cierre técnico {chain['technical_completion']['id']}. La orden figura en {chain['critical_order']['status']}. Los actores, ETag, datos de comando y hechos persistidos constan en {rel(pg.parent/'lifecycle.json')}.")
    if perf.exists():
        par("Observaciones locales: tres muestras por operación, sin SLA.")
        grid(["GET","Mediana ms","SQL","Bytes"],[[m["operation"],round(m["median_ms"],1),m["median_sql"],m["median_bytes"]] for m in load(perf)["measurements"]])
        par("Dieciocho GET sobre datos sintéticos, cero sentencias de escritura. Volúmenes por tabla y bytes por respuesta en performance/pagination-1206/result.json. Referencia O4A histórica, no comparable como SLA: readiness 4 650,9 ms; operations readiness 9 516,75 ms; trace 4 050,42 ms.")
    else: par("No se presenta una caracterización completa de rendimiento O4B sin un resultado archivado de las seis consultas.")
    heading("20. Autoridad, integridad y preservación")
    par("Inventario observado: 12 tablas propias, 22 rutas, 97 claves foráneas validadas y 12 triggers. Solicitud, lectura, falla y vencimiento no autorizan una orden. El uso de material no es una transacción de inventario ni un costo real.")
    par("Corrección al informe original: no existe projects.id=14 en el espacio de identificadores legado observado; sí existe enterprise_workspaces.id=14. La observación es de solo lectura y no se creó un proyecto de prueba 14.")
    par(f"Congelación UTC: {freeze['frozen_at_utc']}. Commit base: {freeze['base_commit']}. HEAD Alembic: {freeze['alembic_head']}. Archivos de código y configuración registrados: {len(freeze['source_sha256'])}. Diferencias en los archivos históricos protegidos: {len(protected())}.")
    par("El primer reintento corrigió la captura de recursos Vite. El segundo reveló que el responsable no figuraba entre los primeros 100 usuarios. El corte pagination-1206 incluye la paginación del selector en API e interfaz y su prueba en Chromium. Se preservan los dos intentos fallidos.")
    par("La prueba de migración conservó las firmas de 400 tablas nativas, rechazó la reversión con datos antes de DDL y comprobó ocho guardas SQL. La reversión vacía y la reinstalación de 0084 se hicieron en un clon. Ver hashes y resultados en EVIDENCE_MANIFEST.")
    if browser.exists():
        b=load(browser)
        par(f"Chromium: {b['status']}. Comandos capturados: {len(b['commands'])}; vistas visitadas: {len(b['visited_views'])}.")
        if ui_ok:
            w=b["selected"]["work_order"]
            par(f"Orden {w['id']}: preparó el actor {w['created_by']}, aprobó el {w['approved_by']}, inició y completó el {w['completed_by']} y autorizó el retorno el {w['returned_by']}. El navegador registró {len(b['screenshots'])} capturas y el cotejo SQL verificó hechos, versiones y hashes. No se recrearon activos O4A.")
        facts=[(k,v.get("id"),v.get("status")) for k,v in b["selected"].items() if isinstance(v,dict) and v.get("id") is not None]
        if facts: grid(["Hecho observado en UI","ID","Estado"],[[k,i,s or "Registro"] for k,i,s in facts])
        par("Los resultados de Chromium y su verificación SQL se evalúan por separado. Las credenciales sintéticas de la preparación no se incluyen en los entregables.")
    doc.add_page_break(); heading("21. Defectos, deuda y siguiente decisión")
    for r in defects: par(f"{r[0]} · {r[1]} — {r[2]}. {r[3]}. Estado: {r[5]}.")
    par("Permanecen siete deudas S3 heredadas. Un FAIL de tarea es irreversible en esta fundación: no borrar hechos ni reabrir una orden para completar la prueba. La recurrencia PM, recuperación por sucesión y reset de medidor corresponden a O4B.1, no ejecutado.")
    par("Acción de cierre: conciliar la regresión O4A, completar los controles sin evidencia válida y repetir los afectados en el mismo corte antes de reconsiderar la liberación. No desplegar por este dictamen.")
    par("Cómo revisar la evidencia: partir de RELEASE_CRITERIA en el Excel, ubicar el caso en TESTS y verificar su archivo con el SHA-256 de EVIDENCE_MANIFEST. Los comandos, sus ETag y los snapshots SQL quedan en la carpeta privada de QA; el informe no distribuye las credenciales del tenant sintético.")
    doc.save(OUT/"P&Pmis_Wave_O4B_CLOSE_Informe_Tecnico.docx")
if __name__=="__main__":
    main()

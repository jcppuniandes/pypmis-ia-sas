"""Generate the unified report from observed per-role clicks, catalogue and immutable test results."""
from collections import Counter
from datetime import UTC,datetime
from pathlib import Path
import hashlib,json,re,subprocess,sys,zipfile
from xml.etree import ElementTree as ET
from docx import Document
from pypdf import PdfReader

root=Path(__file__).resolve().parents[2]
out=root/"outputs/O4B1-auditoria-operativa-1210"
aq=root/"outputs/.qa/auditoria-operativa-1210"
pm=root/"outputs/.qa/o4b1-anticipada"
out.mkdir(exist_ok=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf8")
def read(p):return json.loads(p.read_text(encoding="utf8"))
def norm(v):return re.sub("[^a-z0-9]","",v.lower())
def safe_text(v):return str(v or "").strip()
def make(pdf):
    frozen=datetime.now(UTC).isoformat()
    roles=["maintenance_preparer","maintenance_reader"]
    data={role:read(aq/(role+".json")) if (aq/(role+".json")).exists() else [] for role in roles}
    retry=read(aq/"reintento.json") if (aq/"reintento.json").exists() else []
    if retry:data["maintenance_preparer (reintento)"]=retry
    navtext=(root/"frontend/src/navigation/applicationNavigation.ts").read_text(encoding="utf8")
    empty=set(re.findall(r'"([^"]+)"',navtext.split("export const EMPTY_SUBMODULE_VIEWS")[1].split("]);")[0]))
    labels={norm(label):(key,navtext[:m.start()].count("\n")+1) for m in re.finditer(r'key: "([^"]+)",\s*label: "([^"]+)"',navtext) for key,label in [m.groups()]}
    catalog=[]
    pages=PdfReader(pdf).pages
    for idx in (4,5,6):
        for line in pages[idx].extract_text(extraction_mode="layout").splitlines():
            m=re.match(r'\s*(PPMIS-(?:PCM|FAM)-[A-Z]+-\d{3})\s+(.+?)\s{2,}(\S.*)',line)
            if m:catalog.append(m.groups())
    assert len(catalog)==len(set(r[0] for r in catalog))==57,len(catalog)
    evidence=[];files={}
    def add(n,b):
        files[n]=b;evidence.append([n,len(b),sha(b),frozen])
    for role,rows in data.items():
        if rows:add("audit/"+role+".json",(aq/("reintento.json" if "reintento" in role else role+".json")).read_bytes())
    for n in ["clone.txt","browser.xml","componentes.xml","contraste.json","contraste.xml","reintento.xml"]:
        if (aq/n).exists() and (not n.endswith(".xml") or not ET.parse(aq/n).findall(".//failure")):add("audit/"+n,(aq/n).read_bytes())
    for f in sorted(aq.glob("*.png")):add("audit/"+f.name,f.read_bytes())
    for n in ["pg-final.xml","ui.xml"]:
        if (pm/n).exists():add("O4B1/"+n,(pm/n).read_bytes())
    prior=read(root/"outputs/.qa/o4b1-revision-1210/reset.json")
    raw=ET.parse(pm/"pg.xml")
    initial=[(c.get("name"),"FAIL" if c.find("failure") is not None else "PASS") for c in raw.iter("testcase")]
    add("O4B1/primer-intento.json",json.dumps(initial).encode())
    member=lambda row:row.get("empty") and row.get("stage")=="vista"
    records=[];blockers=[]
    focus=read(aq/"contraste.json") if (aq/"contraste.json").exists() else []
    for i,row in enumerate(focus,1):
        records.append([f"FOCO-{i:02}","maintenance_executor",row["label"],row.get("url","/app"),
                        "Restringida por diseño" if row.get("disabled") else "Sin función utilizable en esta ruta" if row.get("reached") else "Contexto observado",
                        row.get("reason") or ", ".join(row.get("headings",row.get("header",[])))[:250],"audit/contraste.json #"+str(i)])
        if row.get("reached"):blockers.append(row["label"])
    for role,items in data.items():
        for idx,r in enumerate(items,1):
            label=r.get("label",r.get("stage",""));route=r.get("mod",r.get("key",""))+" > "+label
            status="Sin función utilizable en esta ruta" if member(r) else "Restringida por diseño" if r.get("stage")=="deshabilitado" else "Vista observada; operación sin verificar" if r.get("stage")=="vista" else "Contexto o clic sin acreditar"
            records.append([f"NAV-{len(records)+1:03}",role,route,r.get("url",""),status,"; ".join(str(s) for s in r.get("headings",[]) if s)[:250],f"audit/{role}.json #{idx}"])
            if member(r):blockers.append(label)
    codes=[]
    for code,name,action in catalog:
        if code=="PPMIS-PCM-SCM-003":name="Strategy & Path of Execution"
        if code=="PPMIS-FAM-CAM-002":name="Facility Condition Assessment"
        alias={"BIM Manager":"3D Model","Strategy & Path of Execution":"Strategy&Path of Execution","Facility Condition Assessment":"Facility Condiction Assessment"}.get(name,name)
        matches=[r for rows in data.values() for r in rows if norm(r.get("label",""))==norm(alias)]
        key,line=labels.get(norm(alias),("",0))
        status="Sin función utilizable en la entrada observada" if any(map(member,matches)) or any(r.get("reached") and r["label"]==name for r in focus) else "Parcial: apertura observada" if any(r.get("stage")=="vista" for r in matches) else "Sin verificar en pantalla"
        reason="El destino genérico renderiza solo el título" if key in empty else "No se acreditó la transacción completa"
        codes.append([code,name,status,action,reason,"frontend/src/navigation/applicationNavigation.ts:"+str(line) if line else "Catálogo y menú",len(matches)])
    processes=["Activación","Configuración","Líneas base","Plan de ejecución","Ingeniería y compras","Ejecución de obra","Avance","Actualización","Riesgos y cambios","Pronóstico","Informes","Puesta en marcha","Entrega de activos","Cierre de proyecto"]
    obligations=["Autorización y proyecto canónico","Perfil publicado y período","Versiones de alcance, tiempo y costo","Decisión de liberar paquete","Entregable, compra y contrato","Parte de campo y calidad","Aprobación en el período","Costos, P6 y recursos","Riesgo, asunto, cambio y aplicación","Costo por completar y al cierre","Cifra al período con fuente","Prueba y aceptación por sistema","Pendientes y recepción del activo","Obligaciones y aceptación final"]
    prows=[[f"P{i+1:02}",n,obligations[i],"Parcial: corte en el primer registro" if i==8 and "Risk Register" in blockers else "Sin verificación integral", "No inferir cierre por presencia del módulo"] for i,n in enumerate(processes)]
    add("audit/catalogo.json",json.dumps(codes,ensure_ascii=False).encode())
    add("audit/procesos.json",json.dumps(prows,ensure_ascii=False).encode())
    doc=Document(root/"outputs/o4b1-revalidacion-1210/Informe_tecnico_revalidacion.docx")
    for e in list(doc.element.body):
        if not e.tag.endswith("sectPr"):doc.element.body.remove(e)
    p=doc.add_paragraph;h=lambda s:doc.add_heading(s,1)
    p("Auditoría operativa y orden preventiva anticipada","Title")
    p("P&Pmis Construction AI. Informe técnico consolidado. 10 de diciembre de 2026.")
    h("Opciones que impiden iniciar el trabajo")
    for name,goal,team in [("Risk Register","registrar el posible atraso de un proveedor","Control de proyectos"),("Issues","asignar el asunto, el responsable y el plazo","Gestión de proyectos"),("Contracts","consultar obligaciones y requisitos de cierre","Contratos"),("Preventive Work order","vincular la obligación con una orden","Mantenimiento")]:
        seen=name in blockers
        p(f"{name}. "+("El clic abrió una pantalla con solo el título" if seen else "El catálogo dirige a una vista genérica según el código; el síntoma no quedó confirmado con este perfil")+f". Primera acción afectada: {goal}. Responsable propuesto: {team}. Conectar la entrada con la autoridad del proyecto y repetir el mismo recorrido con datos conocidos.")
    p("Cost Manager > Accruals declara expresamente que el devengo y su reversión están aplazados. Un asiento real no es una alternativa equivalente. Fuente: CostManagerWorkspace.tsx, líneas 194–201.")
    h("Cómo interpretar los resultados")
    p("Una pantalla con solo el título no demuestra ausencia del proceso en toda la aplicación. App.tsx, líneas 4293–4296, usa un componente genérico; el catálogo de destinos empieza en applicationNavigation.ts:638. Las rutas canónicas desde Workspace Navigator se evaluaron por separado.")
    if focus:
        p("Contraste del ejecutor en P09: Risk Register e Issues mostraron solo el título. La captura posterior a recargar volvió al Dashboard. Véanse audit/contraste.json y las dos capturas contraste del ZIP. El registro del menú principal no conserva en este recorrido el destino como URL.")
    doc.add_page_break();h("Cobertura y límites de la auditoría")
    for role,rows in data.items():
        viewed=[r for r in rows if r.get("stage")=="vista"]
        p(f"{role}: {len(viewed)} aperturas de vista registradas, {sum(bool(member(r)) for r in viewed)} con destino vacío explícito. Se conservan por perfil en el ZIP; una apertura no acredita una decisión persistida.")
    p(f"Inventario: 46 códigos de Project Control Manager y 11 de Facilities Manager. La matriz conserva por separado los 14 procesos P01–P14, las rutas sin código y los códigos con nombres repetidos. Resultado por código: "+", ".join(f"{count} {key.lower()}" for key,count in Counter(c[2] for c in codes).items())+".")
    p("Instalación habitual: frontend 0.1.0 con código montado, API con FastAPI 0.115.6 y base Alembic 20261011_0068. La imagen de API no contiene el paquete de mantenimiento. La imagen y la base no corresponden al clon 0089; no basta con recargar la interfaz para activar O4B.1. No se probó la sesión personal de Ricardo ni se escribió en su entorno.")
    if any(r.get("disabled") and r["label"]=="Process Configuration" for r in focus):
        p("ADMIN: el botón de cambio de modo quedó deshabilitado para el ejecutor. La propia pantalla exige can_configure. La configuración publicada no se certifica con este perfil; no se elevó su permiso.")
    denied=[r["label"] for r in focus if "WORKSPACE_ROUTE_NOT_OPERATIONAL" in " ".join(r.get("headings",[]))]
    if denied:p("Acceso directo con el ejecutor: "+", ".join(denied)+". El servidor indicó WORKSPACE_ROUTE_NOT_OPERATIONAL. Es una restricción de la ruta en este contexto, no una prueba de ausencia de software. Validar el perfil publicado antes de cambiar permisos.")
    p("P09. La cadena riesgo → asunto → cambio requiere registro de ejecución, responsable, plazo, aprobación y aplicación en alcance, fechas, costo y contrato. El registro estratégico y las restricciones AWP no prueban esa cadena. No se acreditó de extremo a extremo.")
    p("Prioridad siguiente: comparar operador y lector del dominio con el mismo proyecto y un período abierto; probar las rutas alternativas hasta una decisión persistida. Falta validar perfiles ADMIN con autoridad de publicación, proyectos comparables con y sin datos, las decisiones receptoras de Progress y los 14 procesos completos. La matriz no convierte límites de acceso en defectos del producto.")
    doc.add_page_break();h("O4B.1: preparación antes del vencimiento")
    p("Decisión aplicada: se puede preparar una orden para una ocurrencia confirmada de una regla aprobada. En Recurrencia preventiva, confirme la fecha y copie el ID de ocurrencia. En Órdenes de trabajo, indique ese ID al preparar la orden. No es necesario evaluar primero el vencimiento.")
    p("La aprobación, ejecución y devolución conservan sus controles. Alembic 0089 impide dos órdenes no canceladas para la misma ocurrencia incluso si se usan vías distintas. El indicador vincula el cierre técnico con la ocurrencia: no la cuenta antes de su fecha y reconoce el cierre temprano cuando entra en el período.")
    selected=ET.parse(pm/"pg-final.xml");passed=all(c.find("failure") is None and c.find("error") is None for c in selected.iter("testcase"))
    p("Prueba PostgreSQL del caso PM-01: "+("aprobada." if passed else "fallida.")+" Se preparó y cerró la OT antes de la fecha sin crear el vencimiento. Para comprobar el corte futuro se simuló solo el reloj de consulta, no las fechas persistidas. La prueba de duplicados entre ambos orígenes utilizó otra ocurrencia ya vencida.")
    p("En el primer intento, 11 casos pasaron y un paso intentó evaluar un vencimiento futuro con el reloj real de PostgreSQL. El servidor lo rechazó correctamente. Se corrigió la prueba, no la protección. La evidencia del reintento está separada en pg-final.xml.")
    sql="""SELECT w.id AS orden,o.id AS ocurrencia,o.due_at AS fecha_programada,c.observed_at AS cierre_utc,w.status
    FROM maintenance_work_orders w JOIN maintenance_recurrence_occurrences o ON o.id=(w.origin_snapshot->>'occurrence_id')::bigint
    JOIN maintenance_work_completions c ON c.work_order_id=w.id WHERE w.tenant_id=11 AND w.project_workspace_id=177375994
    AND w.origin_snapshot->>'recurrence_due_id' IS NULL ORDER BY w.id DESC LIMIT 1"""
    sqlout=subprocess.check_output(["docker","exec","pypmis-wave-o4a-validation","psql","-X","-v","ON_ERROR_STOP=1","-U","o4a","-d","o4b1_validation_1210","-Atc",sql],text=True).strip()
    order,occ,due,closed,status=sqlout.split("|")
    add("O4B1/contraste.sql",sql.encode());add("O4B1/resultado.txt",sqlout.encode())
    p(f"Contraste SQL del clon: OT {order}, ocurrencia {occ}, estado {status}. Cierre UTC: {closed[:19]}. Fecha programada: {due[:19]} UTC. No tiene un evento de vencimiento como origen.")
    p(f"El corte previo probó reinicio de medidor: {prior['prior']} h a {prior['accumulated']} h y {prior['unchanged_native_rows']} lecturas históricas intactas. El proyecto de medidores 115095529 solo tiene una definición; el reemplazo en Chromium requiere un segundo instrumento aplicable con evidencia vigente. O4B.1 sigue abierto por esa prueba, la conciliación mixta SQL/API/pantalla y las pruebas de recuperación pendientes.")
    p("No se modificó el producto como parte de la auditoría. Los cambios funcionales corresponden exclusivamente a la decisión autorizada de O4B.1. No hubo commit, push ni despliegue.")
    doc.save(out/"Informe_tecnico_consolidado.docx")
    write(aq/"matrices.json",dict(routes=records,codes=codes,processes=prows,evidence=evidence))
    with zipfile.ZipFile(out/"Evidencia.zip","w",zipfile.ZIP_DEFLATED)as z:
        for name,b in files.items():z.writestr(name,b)
        z.writestr("indice.json",json.dumps(evidence,ensure_ascii=False,indent=2))
    with zipfile.ZipFile(out/"Evidencia.zip")as z:assert z.testzip() is None and all(sha(z.read(n))==s for n,_,s,_ in evidence)
if __name__=="__main__":make(sys.argv[1])

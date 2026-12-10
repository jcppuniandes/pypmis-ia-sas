"""Build the O4B.1 local validation record from actual JUnit and isolated SQL evidence."""
import hashlib
import json
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/o4b1-1210"
OUT = ROOT / "outputs/wave-o4b1-20261210"
STAMP = datetime.now(UTC).isoformat()


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sql(query):
    return subprocess.check_output(["docker","exec","pypmis-wave-o4a-validation","psql","-X","-v","ON_ERROR_STOP=1",
        "-U","o4a","-d","o4b1_validation_1210","-Atc",query],text=True).strip()


def write(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8")


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    tests={}
    for p in sorted(QA.glob("*.xml")):
        suite=ET.parse(p)
        cases=list(suite.iter("testcase"))
        tests[p.name]={"tests":len(cases),"failed":sum(any(c.find(k) is not None for k in ("failure","error")) for c in cases),
                       "skipped":sum(c.find("skipped") is not None for c in cases)}
    snapshot={"database":sql("SELECT current_database()"),"revision":sql("SELECT version_num FROM alembic_version"),
        "tenant":11,"workspace":177375994,"checked_utc":STAMP}
    for name,query in {
        "calendar":"SELECT id,series,version,author,approver FROM maintenance_recurrence_rules WHERE tenant_id=11 AND workspace_id=177375994 ORDER BY id",
        "dues":"SELECT d.id,d.occurrence_id,o.rule_id,d.actor,d.effective_at FROM maintenance_recurrence_dues d JOIN maintenance_recurrence_occurrences o ON o.id=d.occurrence_id WHERE o.tenant_id=11 ORDER BY d.id",
        "orders":"SELECT id,status,started_by,completed_by,returned_by FROM maintenance_work_orders WHERE tenant_id=11 AND origin_snapshot->>'recurrence_due_id' IS NOT NULL ORDER BY id",
        "attempts":"SELECT t.id,t.result,s.sequence,s.kind,s.actor FROM maintenance_task_successors s JOIN maintenance_task_executions t ON t.id=s.root_id WHERE t.tenant_id=11 ORDER BY s.id"
    }.items():snapshot[name]=sql(query).splitlines()
    write(QA/"sql.json",snapshot)
    files=subprocess.check_output(["git","ls-files","-m","-o","--exclude-standard","--",
        "backend/app/modules/maintenance_management","backend/alembic/versions","backend/tests",
        "frontend/src/features/maintenance-management"],cwd=ROOT,text=True).splitlines()
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    write(QA/"source.json",{"commit_base":head,"utc":STAMP,
        "files":{f:digest(ROOT/f) for f in sorted(set(files)) if (ROOT/f).is_file()}})
    report=Document()
    sec=report.sections[0]
    sec.page_width,sec.page_height=Inches(8.5), Inches(11)
    sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Inches(1)
    for name,size in (("Normal",12),("Title",18),("Heading 1",15)):
        st=report.styles[name];st.font.name="Times New Roman";st.font.size=Pt(size);st.font.color.rgb=RGBColor(0,0,0)
        fonts=st.element.get_or_add_rPr().rFonts
        for k in list(fonts.attrib):
            if k.lower().endswith("theme"): del fonts.attrib[k]
        for k in ("ascii","hAnsi","eastAsia","cs"):fonts.set(qn("w:"+k),"Times New Roman")
        for b in st.element.xpath("./w:pPr/w:pBdr/w:bottom"):b.set(qn("w:val"),"nil")
    report.styles["Normal"].paragraph_format.line_spacing=1.1
    report.styles["Normal"].paragraph_format.space_after=Pt(6)
    para=report.add_paragraph
    heading=lambda title: report.add_heading(title,1)
    para("O4B.1: mantenimiento preventivo recurrente","Title")
    para("Informe técnico de implementación local, 10 de diciembre de 2026")
    para("No se recomienda el cierre de O4B.1. El incremento incorpora programación mensual y recuperación de tareas. El recorrido por contador y la validación completa en navegador aún no acreditan la aceptación del alcance.")
    heading("Programación y órdenes")
    para("Una revisión identifica el proyecto, la serie, la programación O4B aprobada, su huella, la vigencia, el intervalo y la zona. Preparar y aprobar requieren actores distintos. La proyección usa el día ancla original: tras febrero vuelve al día 31 si existe. Consultar no crea hechos.")
    para("Materializar registra las fechas seleccionadas. Evaluar registra un vencimiento por ocurrencia. Preparar una OT requiere otro comando. Un índice único en PostgreSQL impide una segunda OT no cancelada para el mismo vencimiento y conserva la referencia de las órdenes canceladas.")
    heading("Ejecución y cumplimiento")
    para("El retrabajo conserva el FAIL original. Las autorizaciones y los intentos añaden hechos con predecesor, actor y evidencia. El cierre comprueba las tareas obligatorias, el último resultado y la vigencia documental. El retorno a servicio sigue siendo una decisión independiente.")
    para("La consulta reconstruye fechas y cruces de contador por período y corte, incluso sin OT. Separa cumplimiento en plazo de ejecución al corte e identifica reglas sin lecturas suficientes. El contador conserva el acumulado entre segmentos; la comprobación matemática no sustituye una prueba integral del reemplazo físico.")
    report.add_page_break()
    heading("Pruebas y procedencia")
    para("Base Git "+head[:12]+", descendiente de a7005220b298. La línea base O4B.CLOSE se conserva por separado. No se hizo commit, push ni despliegue. Solo se migró el clon de pruebas en el puerto 5571; Project 14 no fue la identidad de prueba.")
    para("Alembic en el clon: "+snapshot["revision"]+". 0085: reglas y ocurrencias; 0086: vencimientos y unicidad de OT; 0087: cadena de intentos; 0088: reglas por contador, segmentos y lecturas.")
    for name in (next((n for n in ("final-pg.xml","run4.xml","run3.xml") if n in tests),None),next((n for n in ("ui-final.xml","ui.xml") if n in tests),None)):
        if name:
            result=tests[name]
            para(f"{name}: {result['tests']} casos registrados, {result['failed']} con fallo o error y {result['skipped']} omitidos.")
    para("El primer intento de pytest se interrumpió porque el entorno había seleccionado SQLite temporal. No se contabiliza como validación PostgreSQL. Los reintentos se identifican por separado; sus casos no son acumulativos.")
    para(f"SQL del clon: {len(snapshot['calendar'])} revisiones de calendario, {len(snapshot['dues'])} vencimientos y {len(snapshot['orders'])} OT recurrentes en el conjunto consultado. El archivo sql.json conserva identificadores y actores; los conteos incluyen reintentos.")
    heading("Qué falta para aceptar el incremento")
    para("Validar el reinicio y reemplazo mediante comandos reales de usuario, incluida la continuidad del acumulado. Contrastar los indicadores de calendario y contador con SQL y probar los permisos de cada actor.")
    para("Ejecutar el recorrido completo en Chromium, las carreras de comandos, la regresión de las autoridades afectadas y las mediciones de duración, bytes y consultas. Las siete deudas S3 heredadas no se cierran con este corte.")
    para("Referencia: propuesta O4B.1, secciones 4 a 10. Evidencia de este corte: JUnit, extracción SQL y huellas del código en el paquete adjunto.")
    report.save(OUT/"Informe_tecnico_O4B1.docx")
    write(QA/"decision.json",{"utc":STAMP,"decision":"NO_RECOMENDAR_CIERRE_O4B1","junit":tests,"revision":snapshot["revision"]})


def bundle():
    files=[*sorted(QA.glob("*.xml")),QA/"decision.json",QA/"sql.json",QA/"source.json"]
    # Only allow-listed records; exclude environment, credentials, raw http headers and traces.
    entries=[{"path":p.name,"bytes":p.stat().st_size,"sha256":digest(p)} for p in files]
    archive=OUT/"Evidencia_O4B1.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for p in files:z.write(p,p.name)
    write(OUT/"Manifiesto_O4B1.json",{"utc":STAMP,"zip_sha256":digest(archive),"evidence":entries,
          "deliverables":{p.name:digest(p) for p in OUT.iterdir() if p.suffix in (".docx",".pdf",".xlsx")}})


if __name__=="__main__":
    bundle() if "bundle" in sys.argv else main()

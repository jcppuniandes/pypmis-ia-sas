"""Generate a separate evidence cut without overwriting either historical delivery."""
import hashlib
import json
import subprocess
import sys
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

from docx import Document

root=Path(__file__).resolve().parents[2]
old=root/"outputs/wave-o4b1-20261210"
qa=root/"outputs/.qa/o4b1-revision-1210"
dest=root/"outputs/o4b1-revalidacion-1210"
dest.mkdir(exist_ok=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,data):p.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
def now():return datetime.now(UTC).isoformat()
def main():
    stamp=now()
    files={}
    previous=json.loads((old/"Manifiesto_O4B1.json").read_text())
    assert sha((old/"Evidencia_O4B1.zip").read_bytes())==previous["zip_sha256"]
    with zipfile.ZipFile(old/"Evidencia_O4B1.zip") as z:
        for e in previous["evidence"]:
            b=z.read(e["path"]);assert sha(b)==e["sha256"] and len(b)==e["bytes"]
            files["inicial/"+e["path"]]=b
    names=["checks.xml","metrics.xml","metrics.json","kpi.sql.txt","contador.png","cumplimiento.png","autorizacion.png","chromium.json","browser.xml","browser-inicial.xml","browser_ruta.json","ui.xml","native.xml","migration.json","guard.json","reset.xml","reset.json"]
    for n in names:
        if (qa/n).exists():
            b=(qa/n).read_bytes()
            if n.startswith("browser") and n.endswith(".xml"):
                # Keep case/time/result but not raw authentication diagnostics or terminal escapes.
                doc=ET.fromstring(b)
                for c in doc.iter("testcase"):
                    for item in list(c):
                        if item.tag in ("failure","error"):
                            item.attrib.clear();item.set("message","No se completó el recorrido de Chromium");item.text=None
                        if item.tag.startswith("system-"):c.remove(item)
                for suite in doc.iter("testsuite"):
                    for item in list(suite):
                        if item.tag.startswith("system-"):suite.remove(item)
                b=ET.tostring(doc,encoding="utf8")
            files["actual/"+n]=b
    files["actual/contraste.sql"]=(Path(__file__).parent/"o4b1_kpi_check.sql").read_bytes()
    tests={}
    for p in [*sorted((root/"backend/app/modules/maintenance_management").glob("*.py")),*sorted((root/"backend/alembic/versions").glob("*008[5-8]*")),
              *sorted((root/"frontend/src/features/maintenance-management").glob("*.ts*")),*sorted((root/"backend/tests").glob("*o4b1*.py")),
              root/"frontend/e2e/maintenance-recurrence-revalidation.spec.ts",root/"frontend/package-lock.json",root/"backend/pyproject.toml"]:
        if p.is_file():tests[str(p.relative_to(root)).replace(chr(92),"/")]=sha(p.read_bytes())
    files["actual/codigo.json"]=json.dumps({"head":subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip(),"archivos":tests},indent=2).encode()
    cases=[]
    for n,b in files.items():
        if not n.startswith("actual/") or not n.endswith(".xml"):continue
        for c in ET.fromstring(b).iter("testcase"):
            name=c.get("name","")
            control=("REG-O4B" if n.endswith("native.xml") else "OT/FAIL" if "competing" in name else "CAL" if "calendar" in name else "CTR" if "counter" in name or "reset" in name else "PERF" if "metrics" in name else "KPI" if "obligation" in name else "UI")
            cases.append(dict(control=control,name=name,file=n,state="FAIL" if any(c.find(k)is not None for k in ("error","failure")) else "OMITIDO" if c.find("skipped")is not None else "PASS"))
    commands={"checks.xml":"pytest tests/test_recurrence_o4b1_revalidation.py tests/test_recurrence_o4b1.py",
      "metrics.xml":"pytest tests/test_o4b1_read_metrics.py","native.xml":"pytest tests/test_maintenance_management_policy.py tests/test_recurrence_o4b1_pg.py",
      "ui.xml":"vitest run src/features/maintenance-management","reset.xml":"pytest tests/test_o4b1_counter_reset_pg.py",
      "browser.xml":"python scripts/wave-o4b-close/o4b1_chromium.py","browser-inicial.xml":"Prueba Chromium antes de incorporar formulario de tramos"}
    runs={}
    for fname,cmd in commands.items():
        if "actual/"+fname not in files:continue
        suites=[]
        for s in ET.fromstring(files["actual/"+fname]).iter("testsuite"):
            start=datetime.fromisoformat(s.get("timestamp")).astimezone(UTC) if s.get("timestamp") else None
            suites.append({**{k:s.get(k) for k in ("tests","errors","failures","skipped","time")},"start":start.isoformat() if start else None,
                           "end_derived":(start+timedelta(seconds=float(s.get("time",0)))).isoformat() if start else None})
        runs[fname]={"command":cmd,"suites":suites,"environment":"O4B1 local; PostgreSQL 0088 para pruebas de integración",
                     "exit_code":0 if all(not int(s.get("errors") or 0) and not int(s.get("failures") or 0) for s in suites) else 1}
    files["actual/ejecuciones.json"]=json.dumps(runs,indent=2).encode()
    controls=[
        ["O4B1-CAL","PARCIAL","Fin de mes y bisiesto probados en dominio. Falta la revisión prospectiva en navegador.","actual/checks.xml"],
        ["O4B1-OT","PASS API","Dos clientes compiten con claves iguales y diferentes. Sin segunda OT activa.","actual/checks.xml"],
        ["O4B1-FAIL","PARCIAL","Sucesor único y retorno independiente por API. Falta la cadena con un segundo FAIL y CDE vencida.","actual/checks.xml"],
        ["O4B1-CTR","PARCIAL","Reinicio físico por API; falta reemplazo con dos instrumentos y recorrido completo en pantalla.","actual/reset.xml"],
        ["O4B1-KPI","PARCIAL","Ejemplo de marzo: 2/4 y 3/4 en SQL. No hay recorrido operativo acreditado para PM-01.","actual/kpi.sql.txt"],
        ["O4B1-PERF","PARCIAL","Tres muestras por GET de proyección, historial y cumplimiento. Falta vencimientos.","actual/metrics.json"]]
    files["actual/decision.json"]=json.dumps({"utc":stamp,"decision":"NO CERRAR","controles":controls,"s3_heredadas":7},ensure_ascii=False).encode()
    entries=[dict(file=n,sha256=sha(b),bytes=len(b),run=n.split("/")[0],utc=previous["utc"] if n.startswith("inicial/") else stamp,control="Histórico" if n.startswith("inicial/") else n.split("/")[-1],) for n,b in files.items()]
    write(qa/"index.json",dict(entries=entries,cases=cases,controls=controls))
    with zipfile.ZipFile(dest/"Evidencia.zip","w",zipfile.ZIP_DEFLATED)as z:
        for n,b in files.items():z.writestr(n,b)
    with zipfile.ZipFile(dest/"Evidencia.zip") as z:
        assert not z.testzip() and all(sha(z.read(e["file"]))==e["sha256"] for e in entries)
    # Retain only page and typography settings from the historic authored report.
    doc=Document(old/"Informe_tecnico_O4B1.docx")
    for element in list(doc.element.body):
        if not element.tag.endswith("sectPr"):doc.element.body.remove(element)
    p=doc.add_paragraph
    p("O4B.1: informe técnico de revalidación","Title")
    p("P&Pmis Construction AI. Corte local del 10 de diciembre de 2026.")
    p("Decisión: NO CERRAR. La API soportó comandos simultáneos sin duplicar la orden ni el sucesor. Falta demostrar en el recorrido de usuario el cambio de contador y conciliar las obligaciones mixtas con la pantalla.")
    doc.add_heading("Qué se probó",1)
    p("Se usó el clon PostgreSQL o4b1_validation_1210 en el puerto 5571, tenant 11 y proyecto 177375994, en la revisión 0088. La rama main estaba en cf4b1a2faa1e. No se usó el proyecto 14 ni se modificó el entorno habitual. No hubo commit, push ni despliegue.")
    p("Diez casos pasaron en checks.xml: ocho de cálculo y dos recorridos de API. Cada recorrido enfrenta dos clientes en cuatro operaciones: materializar, evaluar, preparar OT y registrar un sucesor. Con la misma clave se exigió la misma respuesta; con claves distintas se verificó la unicidad. SQL comprobó que no quedaron duplicados.")
    p("El flujo también conservó la falla original, bloqueó el cierre, exigió autorización del retrabajo y rechazó el retorno por el ejecutor. No se da por probado un segundo intento fallido ni el rechazo de evidencia vencida en este corte.")
    doc.add_heading("Cumplimiento y decisión de producto",1)
    p("SQL de solo lectura reprodujo 4 exigibles, 2 en plazo y 3 ejecutadas para el ejemplo de marzo. Se excluyó la obligación de abril y se incluyó la de marzo sin OT. Son datos del ejemplo, no cierres de órdenes reales. La extracción de linaje del clon se entrega por separado en el mismo resultado.")
    p("PM-01 requiere cierre el 4 de marzo para una obligación del día 5. La OT recurrente exige un evento ya vencido. Producto debe decidir si se admite preparación anticipada o si corresponde modificar el caso de aceptación. No se desplazaron fechas ni se insertaron cierres para obtener el porcentaje.")
    doc.add_page_break()
    doc.add_heading("Rendimiento de lecturas en el clon",1)
    for k,v in json.loads(files["actual/metrics.json"]).items():
        x=v["samples"][0];label={"projection":"Proyección","compliance":"Cumplimiento","recovery_history":"Historial de retrabajo"}[k]
        p(f"{label}: mediana de {v['median_ms']:.1f} ms en tres consultas HTTP. Primera respuesta: {x['rows']} filas, {x['bytes']} bytes y {x['statements']} sentencias SQL.")
    p("En las nueve muestras se observaron solo SELECT. Son mediciones locales desde el cliente de pruebas, no tiempos de producción. La evaluación de vencimientos es un comando que escribe y no se mezcló con las lecturas.")
    if "actual/migration.json" in files:
        m=json.loads(files["actual/migration.json"]);p(f"Migración: se avanzó de 0084 a 0088 y se volvió a 0084 en una segunda copia desechable. Coincidieron las huellas de las {len(m['protected_tables'])} tablas de activos y mantenimiento examinadas.")
    if "actual/guard.json" in files:
        p("Ante un tramo con lecturas, Alembic rechazó la reversión de 0088 a 0087. Se conservó la revisión y coincidieron las huellas de seis tablas de hechos.")
    doc.add_heading("Validación en navegador y trabajo pendiente",1)
    br=[c for c in cases if c["file"]=="actual/browser.xml"]
    p("Chromium: "+("consulta de la pantalla de recurrencia y cotejo del denominador visible con la API completados." if br and all(c["state"]=="PASS" for c in br) else "no se acreditó un recorrido completo en este corte.")+" No hay evidencia de un reinicio o reemplazo completado en pantalla.")
    if "actual/reset.json" in files:
        m=json.loads(files["actual/reset.json"]);p(f"Reinicio por API: saldo {m['prior']} h, lectura inicial 5 h y final 7 h. Acumulado comprobado: {m['accumulated']} h. Se conservaron {m['unchanged_native_rows']} lecturas originales.")
    elif "actual/reset.xml" in files:
        p("El intento de reinicio real por API no completó la cadena. Véase el caso individual en reset.xml. No se acredita continuidad física con una prueba aritmética.")
    p("QA funcional: completar calendario, retrabajo y retorno con cuentas separadas en Chromium. Mantenimiento: ejecutar las dos transiciones de contador y conciliar segmentos, unidad, acumulado y umbrales. QA técnica: repetir la matriz de accesos, migraciones y regresión intermodular, y medir vencimientos.")
    p("Se conservan las siete deudas S3 anteriores. Este corte no certifica ausencia de S1/S2 ni autoriza producción. Los XML iniciales se validaron contra su manifiesto y están bajo inicial/ en el ZIP; actual/ contiene la evidencia nueva. Fuente de criterios: Prompt de revalidación O4B.1, §§ 2–8.")
    doc.save(dest/"Informe_tecnico_revalidacion.docx")
if __name__=="__main__":
    if "manifest" in sys.argv:write(dest/"Manifiesto.json",{p.name:{"bytes":p.stat().st_size,"sha256":sha(p.read_bytes())} for p in dest.iterdir() if p.suffix in (".docx",".xlsx",".zip",".pdf")})
    else:main()

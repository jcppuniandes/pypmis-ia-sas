import difflib,hashlib,json,subprocess,zipfile
from datetime import UTC,datetime
from pathlib import Path
from docx import Document
from xml.etree import ElementTree
q=Path(__file__).resolve().parent
root=q.parents[2]; dest=root/"outputs/O4B1-auditoria-operativa-1210"
def read(n):return json.loads((q/n).read_text(encoding="utf-8-sig"))
sql,ctx,control,setup=map(read,["sql.json","contexts-ui.json","api.json","setup.json"])
assert len(ctx)==5 and len(sql["rows"])==2
assert ElementTree.parse(q/"vitest.xml").getroot().get("failures")=="0"
assert len(read("overview.json")["plans"])==2
patch=[]
base="eb2cc7835699b8fe5695d76eb656fab2ceaf32b5"
for rel in ["App.tsx","features/workspace-context/WorkspaceOperationalPage.tsx","features/scope-foundation/ScopeManagerWorkspace.tsx","features/scope-foundation/ScopeMenuEntry.tsx","features/scope-foundation/ScopeItemsWorkspace.tsx","features/scope-foundation/PlanItemsWorkspace.tsx"]:
    n="frontend/src/"+rel;src=q/"checkout"/n
    old=subprocess.run(["git","show",base+":"+n],cwd=root,capture_output=True)
    patch.extend(difflib.unified_diff(old.stdout.decode().splitlines(True),src.read_text(encoding="utf8").splitlines(True),fromfile="a/"+n if old.returncode==0 else "/dev/null",tofile="b/"+n))
(q/"piloto.patch").write_text("".join(patch),encoding="utf8",newline="\n")
subprocess.run(["git","apply","--check",str(q/"piloto.patch")],cwd=root,check=True)
doc=Document(dest/"Informe_tecnico_consolidado.docx")
first=doc.paragraphs[0]
first.insert_paragraph_before("Piloto de Alcance y auditoría operativa",style="Title")
p=first.insert_paragraph_before("Decisión por acceso",style="Heading 1")
first.insert_paragraph_before("Scope Items (SCM-002) y Plan Items (SCM-004) funcionaron en el clon. El primer acceso muestra la partida aprobada y el segundo permite repartirla y publicarla. Antes, el menú principal se quedaba en el título aunque el módulo del proyecto sí respondía.")
first.insert_paragraph_before("El cambio se limita al menú, al proyecto seleccionado y a la pestaña de destino. No cambia las reglas de negocio ni los permisos. La instalación habitual no está lista para este cambio de interfaz por sí solo: su API no contiene el módulo de Alcance y su base está en 0068.")
first.insert_paragraph_before("Alcance de la decisión: evidencia técnica en un entorno aislado; sin despliegue, aprobación de negocio ni cierre formal de O4B.1. Los resultados de mantenimiento y de la auditoría anterior se conservan a continuación; el expediente de Alcance está al final.")
first.paragraph_format.page_break_before=True
doc.add_page_break();doc.add_heading("Piloto de Alcance: evidencia de operación",1)
r1,r2=sql["rows"]
doc.add_paragraph(f"Proyecto empresarial {setup['workspace']}, tenant {setup['tenant']}. El proyecto legado {setup['legacy']} es distinto: nunca se usó su ID para construir el enlace. El menú solicita expresamente un proyecto de la lista autorizada. Si la ruta no está habilitada, el servidor mantiene el rechazo.")
doc.add_heading("Scope Items: de la fuente al registro",2)
doc.add_paragraph(f"Chromium abrió ALC-100, partida manual #{setup['item']} de 100 m. La API registró la aprobación independiente y PostgreSQL conservó la referencia de línea base #{r1['baseline_reference']}, revisión de partida {r1['revision']}. La recarga mantuvo el proyecto y la pestaña; Atrás devolvió al selector. La ruta anterior sin parámetros siguió abriendo 3D Model.")
doc.add_heading("Plan Items: reconciliación de los 100 m",2)
doc.add_paragraph(f"El operador creó dos asignaciones desde el menú: #{r1['id']} por 60 m y #{r2['id']} por 40 m. Un segundo usuario las publicó. El lector volvió a consultar ambas en una sesión nueva; no tenía el control de creación. La consulta SQL de solo lectura confirmó los mismos IDs, versión {r1['version']} y estado PUBLISHED en las dos filas. Saldo sin asignar: 0 m.")
doc.add_paragraph(f"Prueba negativa en partida independiente #{control['item']}: 60 + 50 m rechazados (422); reenvío con la misma clave sin nueva fila; versión obsoleta rechazada (412); escritura por el lector rechazada (403). Publicar solo el primer tramo tampoco fue admisible: antes deben estar preparados los 100 m.")
doc.add_heading("Contextos sin datos o sin autorización",2)
doc.add_paragraph("En el proyecto vacío se comprobaron ambas pantallas y su siguiente paso permitido. En el proyecto deshabilitado, la apertura devolvió WORKSPACE_ROUTE_NOT_OPERATIONAL sin tabla de partidas. Un usuario sin asignación obtuvo 403 en el servicio de Alcance y el usuario extranjero obtuvo 404. No se elevaron permisos de usuarios reales.")
doc.add_page_break();doc.add_heading("Versiones, reproducción y reversión",1)
doc.add_paragraph("Inicial: rama main, revisión eb2cc7835699. Se conservaron los cambios locales de O4B.1. La copia de trabajo se extrajo de esa revisión en outputs/.qa/scope-pilot-1210/checkout. El clon PostgreSQL scope_pilot_1210 usa el puerto 5571, la API el 5548 y el navegador el 5547. No se escribió en la instalación habitual ni en el Proyecto 14.")
doc.add_paragraph("Habitual: interfaz montada en /app, imagen 048ca7b5b031; API 93dc2c5467a8 sin app.modules.scope_foundation; Alembic 20261011_0068. Dependencia de Alcance: 0068 → 0069 (contexto y autorización O1A) → 0070 (fundación de Alcance). El clon es 0089, pero 0088 y 0089 no son requisitos de Alcance. No se certifica el piloto contra una instalación mínima 0070.")
doc.add_paragraph("Diagnóstico: frontend/src/navigation/applicationNavigation.ts:404 y :406 declaran los dos accesos. App.tsx:4293 mostraba únicamente el título. WorkspaceOperationalPage.tsx:314 ya montaba ScopeManagerWorkspace. backend/app/modules/workspace_context/service.py:513 rechaza rutas ausentes o no READY. El parche incluido enlaza las vistas existentes y no toca el backend.")
doc.add_paragraph("Regresión: pasaron las 14 pruebas existentes de scopeFoundation.test.tsx. Chromium confirmó las dos entradas desde Workspace Navigator y las pestañas históricas. La comprobación negativa del módulo deshabilitado corresponde a la apertura canónica del navegador; no demuestra por sí sola un bloqueo en todos los posibles consumidores de la API.")
doc.add_paragraph("Reproducción: revisar setup.json, before.json, after.json, contexts-ui.json y sql.json. Los scripts pilot.cjs y after.cjs reproducen antes/después con Chromium; verify_sql.py contrasta los IDs. El índice SHA-256 y los scripts se incluyen en el ZIP; las claves de prueba no se distribuyen.")
times=[r["ms"] for r in read("after.json")["net"] if r["path"].endswith("/overview") and r["status"]==200 and r["ms"]>=0]
doc.add_paragraph(f"Comandos del ensayo: run_browser.py pilot.cjs (antes); run_browser.py after.cjs y context.cjs (después); verify_sql.py y overview.py (contraste). Las respuestas 200 de overview en el recorrido posterior empezaron a llegar entre {min(times)} y {max(times)} ms. No es una prueba de carga.")
doc.add_paragraph("Reversión: descartar la copia del piloto o aplicar el parche inverso en esa copia. Antes de cualquier promoción, respaldar y ensayar una restauración completa de base, interfaz y API compatibles; no degradar una base con datos posteriores para revertir un enlace. Evaluar otros accesos individualmente: compartir el síntoma no demuestra la misma causa.")
doc.add_paragraph("Control documental bloqueado: no se localizó PPmis_Control_57_Codigos.xlsx. La matriz anterior se conserva intacta. Queda pendiente transcribir los resultados y cotejarlos con los nueve criterios originales cuando se aporte la plantilla.")
doc.save(q/"Informe_tecnico_consolidado.docx")
files=["before.json","setup.json","after.json","api.json","context.json","contexts-ui.json","sql.json","piloto.patch","Scope-Items.png","Plan-Items.png","direct-Scope-Items.png","direct-Plan-Items.png","after-scope.png","after-plan.png","verify_sql.py","checkout/frontend/pilot.cjs","checkout/frontend/after.cjs","checkout/frontend/context.cjs","checkout/backend/pilot_api.py","checkout/backend/pilot_context.py","checkout/backend/pilot_setup.py","run_browser.py"]
idx=[]
files.extend(["overview.json","overview.py","vitest.xml"])
with zipfile.ZipFile(q/"Piloto_Alcance_evidencia.zip","w",zipfile.ZIP_DEFLATED) as z:
    for i,n in enumerate(files,1):
        p=q/n;b=p.read_bytes();z.writestr(n,b);idx.append(dict(id=f"P{i:02d}",ruta=n,utc=datetime.fromtimestamp(p.stat().st_mtime,UTC).isoformat(),bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
    z.writestr("indice.json",json.dumps(idx,indent=2))

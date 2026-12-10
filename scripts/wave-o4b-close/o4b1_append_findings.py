"""Append verified follow-up findings to a staged copy of the consolidated report."""
import json
from pathlib import Path
from xml.etree import ElementTree

from docx import Document

root=Path(__file__).resolve().parents[2]
qa=root/"outputs/.qa/o4b1-pending"
target=root/"outputs/O4B1-auditoria-operativa-1210/Informe_tecnico_consolidado.docx"
def checked(name,count):
    suites=ElementTree.parse(qa/name).findall(".//testsuite")
    assert sum(int(s.get("tests")) for s in suites)==count
    assert all(int(s.get(k,"0"))==0 for s in suites for k in ("errors","failures","skipped"))
checked("browser.xml",1)
checked("rework.xml",2)
checked("setup.xml",1)
m=json.loads((qa/"mixed.json").read_text())
c=json.loads((qa/"conciliacion.json").read_text())
doc=Document(target)
assert not any("Validación conjunta de O4B.1" in p.text for p in doc.paragraphs)
doc.add_page_break()
doc.add_heading("Validación conjunta de O4B.1",1)
doc.add_paragraph("10 de diciembre de 2026. Las tres pruebas pendientes pasaron en el proyecto de ensayo 177375994. Los resultados complementan el corte anterior; no cambian las conclusiones de la auditoría operativa ni certifican un despliegue en producción.")
doc.add_heading("Sustitución física en Chromium",2)
doc.add_paragraph(f"El aprobador sustituyó el horómetro {m['meters'][0]} por el {m['meters'][1]} en el activo 9. El instrumento retirado marcaba 998 h y el nuevo comenzó en 0 h. El ejecutor registró 212 h en el tramo {m['segment']['id']}; el acumulado resultante fue 1.210 h. La consulta posterior a la recarga reconoció los cruces de 1.000, 1.100 y 1.200 h.")
doc.add_heading("Conciliación de calendario y contador",2)
doc.add_paragraph(f"Al corte {c['corte']}, el indicador presentó {c['total']} obligaciones. La consulta independiente reconstruyó cada clave desde las reglas, lecturas y cierres de PostgreSQL. Coincidieron todas las claves y sus estados, sin duplicados.")
for b,states in sorted(c["estados"].items()):
    doc.add_paragraph(f"{b.capitalize()}: {sum(states.values())} exigibles; {states.get('on_time',0)} en plazo, {states.get('late',0)} tardías y {states.get('pending',0)} pendientes.")
doc.add_heading("Retrabajo y devolución al servicio",2)
doc.add_paragraph("Se ensayaron dos órdenes: una vinculada al vencimiento y otra preparada con anticipación. En ambas, el primer reintento volvió a fallar y el servidor rechazó el cierre. Una segunda autorización permitió el intento satisfactorio. Se conservó el fallo original y quedaron enlazados los cuatro eventos: autorización, fallo, autorización y aceptación. El ejecutor no pudo devolver por sí mismo la orden al servicio.")
doc.add_paragraph("Evidencia reproducible: rework.xml, browser.xml, mixed.json y conciliacion.json en outputs/.qa/o4b1-pending. Las capturas reemplazo.png y mixto.png documentan la operación y su consulta.")
doc.save(qa/target.name)

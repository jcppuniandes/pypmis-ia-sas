"""Produce an evidence-bound addendum without editing the previously issued report."""
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reconciliation import CUT, DELIVERY, FREEZE, read


def main():
    p=read(FREEZE/"decision.json")
    d=Document()
    section=d.sections[0]
    section.page_width,section.page_height=Inches(8.5),Inches(11)
    section.left_margin=section.right_margin=section.top_margin=section.bottom_margin=Inches(1)
    for name,size in (("Normal",12),("Title",18),("Heading 1",15)):
        style=d.styles[name]
        style.font.name="Times New Roman"
        style.font.size=Pt(size)
        style.font.color.rgb=RGBColor(0,0,0)
        fonts=style.element.get_or_add_rPr().rFonts
        for key in list(fonts.attrib):
            if key.lower().endswith("theme"): del fonts.attrib[key]
        for attr in ("ascii","hAnsi","eastAsia","cs"):fonts.set(qn("w:"+attr),"Times New Roman")
        for border in style.element.xpath("./w:pPr/w:pBdr/w:bottom"):border.set(qn("w:val"),"nil")
    d.styles["Normal"].paragraph_format.line_spacing=1.1
    d.styles["Normal"].paragraph_format.space_after=Pt(6)
    d.add_paragraph("Revalidación técnica de mantenimiento O4B","Title")
    d.add_paragraph("P&Pmis Construction AI, 10 de diciembre de 2026")
    d.add_paragraph(("Se cierra O4BC-REG-01. La regresión integrada de O4A pasó completa y el registro revisado no contiene defectos S1 o S2 abiertos."
                     if p["resolved"] else "O4BC-REG-01 permanece abierto. La regresión integrada aún no permite liberar la fundación."))
    d.add_heading("Qué cambió",1)
    d.add_paragraph("La prueba distingue dos contratos. En 0083, O4A no expone rutas de órdenes. En 0084, la ruta existe bajo O4B y exige un permiso propio. Un 404 inesperado, una denegación por otro motivo o un cambio en las órdenes persistidas hacen fallar la prueba.")
    d.add_paragraph("La prueba de reversión también comprueba la versión instalada, ejecuta la guarda de 0083 en una transacción reversible y compara el estado antes y después. No retrocede la base de la aplicación.")
    d.add_heading("Evidencia y alcance",1)
    c=p["counts"]
    d.add_paragraph(f"Se ejecutaron {c['tests']} casos en PostgreSQL aislado: {c['failures']} fallos, {c['errors']} errores y {c['skipped']} omitidos. Familias de casos negativos con evidencia: {p['negative_families_verified']} de 26. Tenant de prueba: {p['tenant_id']}.")
    d.add_paragraph(f"Se compararon {p['source_files']} archivos y {p['profile_count']} perfiles publicados con el corte del 6 de diciembre. Sólo cambiaron tres archivos de pruebas. Se conserva la evidencia anterior de Chromium, migración y rendimiento; esas pruebas no se presentan como ejecuciones nuevas.")
    d.add_paragraph("El commit base del reintento es "+p["base_commit"][:12]+". El commit "+p["baseline_commit"][:12]+" corresponde a la línea base histórica, no al checkout actual.")
    d.add_heading("Dictamen",1)
    marker=d.add_paragraph().add_run(p["decision"])
    marker.font.size=Pt(10)
    marker.bold=True
    d.add_paragraph("Este dictamen se limita al cierre técnico local. No constituye aceptación de negocio, autorización para producción ni aprobación de O4B.1. Las siete deudas S3 heredadas permanecen abiertas.")
    d.add_paragraph(f"Fuentes: matriz adjunta, hojas TESTS y EVIDENCE_MANIFEST; JUnit y evidencia de ciclo en regression/{CUT}.")
    DELIVERY.mkdir(parents=True,exist_ok=True)
    d.save(DELIVERY/"Informe_tecnico_O4B_Revalidacion.docx")


if __name__=="__main__":
    main()

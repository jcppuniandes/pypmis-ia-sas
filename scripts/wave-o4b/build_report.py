"""Create the O4B technical handoff from explicitly selected real evidence."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-20261129"
OUT = ROOT / "outputs/wave-o4b-maintenance-management-20261129"
sys.path.insert(0, str(ROOT / "scripts/wave-o4a"))
from build_report import table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--context", required=True)
    args = parser.parse_args()
    source = Path(args.context).resolve(strict=True)
    assert source.is_relative_to(QA.resolve())
    context = json.loads(source.read_text("utf-8"))
    doc = Document()
    doc.core_properties.title = "Ejecución gobernada de mantenimiento O4B"
    doc.core_properties.author = "P&Pmis Construction AI"
    for name in ("Normal", "Title", "Subtitle", "Heading 1", "Heading 2"):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.color.rgb = RGBColor(0, 0, 0)
    doc.styles["Normal"].font.size = Pt(12)
    doc.styles["Normal"].paragraph_format.space_after = Pt(6)
    doc.styles["Normal"].paragraph_format.line_spacing = 1.1
    doc.styles["Title"].font.size = Pt(19)
    doc.styles["Heading 1"].font.size = Pt(15)
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = Inches(1)
    section.left_margin = section.right_margin = Inches(1)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("Página ")
    field = OxmlElement("w:fldSimple")
    from docx.oxml.ns import qn
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    doc.add_paragraph("P&Pmis Construction AI")
    doc.add_paragraph("Ejecución gobernada de mantenimiento O4B", "Title")
    doc.add_paragraph("Informe técnico de implementación y validación", "Subtitle")
    doc.add_paragraph("4 de diciembre de 2026")

    def chapter(title, *paragraphs):
        doc.add_heading(title, level=1)
        for value in paragraphs:
            doc.add_paragraph(value)

    chapter("01 Resultado del incremento",
        context["conclusion"],
        "La fundación incorpora solicitudes, órdenes, programación preventiva, lecturas, fallas, ejecución de tareas, consumos e historia de mantenimiento sobre las identidades O4A. El cierre técnico y el retorno a servicio son decisiones distintas. Ninguna consulta crea automáticamente una orden ni cambia el estado de un activo.")
    chapter("02 Alcance y continuidad de O4A",
        "El documento P&Pmis Wave O4A Validation Next Step O4B, páginas 2 a 4, propone O4B después del cierre técnico de O4A y enumera doce objetos o procesos, junto con sus fronteras de autoridad. Es una recomendación de alcance, no una especificación detallada de aceptación. El usuario autorizó su implementación. No se abrió un O4A CLOSE. Se reutilizan AssetEquipment, FunctionalLocation, estrategias, plantillas de planes y tareas, medidores y referencias CDE; no se crea un segundo maestro de activos.",
        "Los archivos O4A y O3C seleccionados se comparan con la línea base previa al incremento. La aceptación anterior y las deudas S3 permanecen independientes de los resultados nuevos. La integración se limita al contexto PROJECT; los módulos Facility planificados no se presentan como operativos por este cambio.")
    table(doc, ["Proceso", "Implementación y autoridad"], context["scope_rows"], [2.15, 4.95])
    chapter("03 Modelo de datos",
        f"El incremento declara {len(context['tables'])} tablas propias de mantenimiento y {context['routes']} rutas HTTP. Las filas se identifican por tenant y workspace de proyecto y conservan versión, procedencia y auditoría. Las referencias O4A se leen de su autoridad canónica.",
        "Las restricciones PostgreSQL complementan las validaciones del servicio. Los hechos operativos aceptados no se corrigen mediante borrado o reescritura. El ledger de comandos existente conserva la correlación idempotente; los metadatos del servidor no son campos editables del formulario.")
    table(doc, ["Tabla", "Dominio"], [[name, "Maintenance Work Management O4B"] for name in context["tables"]], [4.7, 2.4])
    chapter("04 Ciclo de la orden de trabajo",
        "La solicitud o notificación representa una necesidad y no una autorización para ejecutar. Crear una orden enlazada es una decisión explícita y conserva el origen. La orden identifica sujeto, alcance, prioridad, fechas planificadas y responsable.",
        "El ciclo separa DRAFT, APPROVED, IN_PROGRESS, COMPLETED y RETURNED_TO_SERVICE. Aprobar no inicia el trabajo. Completar requiere evidencia de ejecución y una decisión técnica; el retorno exige otra decisión, con independencia del preparador o ejecutor cuando corresponde. La cancelación sólo se permite en los estados habilitados, sin eliminar la historia.")
    chapter("05 Programación preventiva",
        "La programación instancia explícitamente una plantilla O4A aprobada para un activo y una fecha de vencimiento. El registro conserva las identidades, versiones y hashes de los fundamentos utilizados. Una modificación posterior de la plantilla no reescribe la instancia anterior.",
        "El evento de vencimiento y la notificación mantienen su propia identidad. No se genera una orden mediante un GET ni por la mera llegada de una fecha. El horizonte de mantenimiento no sustituye actividades, lógica o versiones del cronograma P6.")
    chapter("06 Lecturas y eventos de falla",
        "Las lecturas de medidor identifican definición O4A, activo, instante observado, valor y unidad. La definición no se convierte en una lectura. Las observaciones de condición conservan severidad, descripción, medición cuando aplica y referencias documentales.",
        "El evento de falla separa síntoma, modo y efecto de la orden utilizada para atenderlo. Registrar una falla, una lectura o una condición no crea una orden de trabajo ni certifica por sí solo que el activo pueda retornar a servicio.")
    chapter("07 Ejecución y consumos",
        "La ejecución registra tarea, secuencia, resultado, instante y evidencia documental dentro de una orden iniciada. El cierre técnico debe comprobar los registros aplicables y sus resultados, en lugar de deducir avance por la existencia de una plantilla.",
        "Antes de cerrar se vuelven a resolver las referencias CDE de tareas y consumos; el retorno revalida los documentos del cierre y su snapshot de ejecución. Una plantilla del candidato sólo es utilizable si pertenece al fundamento adoptado por la versión canónica del activo y conserva vigencia. Los valores decimales se transmiten como texto exacto; los ID se validan como enteros seguros.",
        "Los consumos distinguen LABOR, EQUIPMENT y MATERIAL. La referencia del recurso, la cantidad, la unidad y la fecha permanecen vinculadas a la orden. Las horas no se transforman automáticamente en Actual Cost y el uso de material no registra una salida de almacén. Cualquier contrato futuro con Cost o Inventory requerirá una adopción explícita del consumidor.")
    chapter("08 Permisos y controles de concurrencia",
        "O4B utiliza permisos y roles propios de preparación, aprobación, ejecución, retorno a servicio y consulta. El catálogo se prepara mediante un comando de configuración explícito; las consultas no aprovisionan privilegios. La autorización comprueba tenant, alcance del workspace y módulo habilitado.",
        "Los comandos exigen If-Match e Idempotency-Key. Una creación exige versión 0; las transiciones usan la versión actual y las tareas o consumos usan la versión de la orden. La respuesta entrega ETag cuando corresponde. Una versión obsoleta se rechaza con 412; una clave reutilizada con otro contenido, con 409. La separación de funciones se evalúa en el servidor y no depende de ocultar un botón en el frontend.")
    table(doc, ["Rol", "Responsabilidad principal"], [
        ["maintenance_preparer", "Preparar avisos, órdenes y programación preventiva; no aprobarlos."],
        ["maintenance_approver", "Aprobar orden y programación; cancelar órdenes habilitadas."],
        ["maintenance_executor", "Iniciar, ejecutar tareas, registrar lecturas, fallas y consumos, y completar técnicamente."],
        ["maintenance_return_acceptor", "Decidir el retorno a servicio sin ser el iniciador o completador."],
        ["maintenance_reader", "Consultar sin comandos operativos de escritura."],
    ], [2.4, 4.7])
    chapter("09 Integración y navegación",
        "Maintenance Work Management se integra en el navegador del workspace de proyecto. La pantalla reúne avisos, órdenes, programación, lecturas, fallas, ejecución, consumos e indicadores, con acciones visibles según los permisos devueltos por el backend. Se reutiliza el shell existente y App.tsx permanece intacto.",
        "El backend se publica bajo /api/v1/maintenance-management. Las rutas O4A siguen gobernando sus datos. La interfaz no mantiene un estado paralelo de aprobación ni interpreta una respuesta de lectura como una transición de negocio.")
    chapter("10 Migración y persistencia",
        context["migration_summary"],
        "Las tablas O4B están excluidas del create all del arranque local: requieren Alembic y sus restricciones. No se aplicó esta migración a la base de operación normal ni se autoriza su despliegue a producción con este informe.")
    chapter("11 Verificación ejecutada",
        "La tabla distingue pruebas auxiliares, integración PostgreSQL, interfaz y comprobaciones de preservación. Cada resultado corresponde al archivo de evidencia seleccionado; los intentos fallidos anteriores se conservan y no se presentan como aprobados.")
    table(doc, ["Comprobación", "Resultado", "Casos o evidencia"], context["validation_rows"], [2.3, 0.8, 4.0])
    chapter("12 Cadena de mantenimiento observada", context["lifecycle_summary"])
    table(doc, ["Objeto", "Identidad y observación"], context["example_rows"], [2.15, 4.95])
    chapter("13 Preservación de las autoridades existentes", context["preservation_summary"],
        "Project 14 se observó con transacciones de sólo lectura antes y después. No se utilizó como fixture de mantenimiento. La existencia de las tablas nuevas no se considera evidencia de que otros dominios o una conexión externa estén certificados.")
    chapter("14 Desempeño y deuda técnica",
        "Se mantiene la deuda O4A S3 PERFORMANCE: readiness registró una mediana local de 4650.9 ms y 1726 consultas SQL; operations readiness, 9516.75 ms y 3419 SQL; trace, 4050.42 ms y 1474 SQL. Son mediciones del corte O4A, no nuevos resultados de carga O4B ni un SLA.",
        "Las deudas heredadas O2C S3 01, O2C S3 02, O3A S3 UI01, O3A S3 01, O3C S3 UI01 y O3C S3 PERFORMANCE permanecen abiertas junto con O4A S3 PERFORMANCE. Este incremento no las cierra por inferencia. La optimización y las pruebas específicas de carga y volumen deben preceder a cualquier afirmación de capacidad de producción.")
    chapter("15 Límites de esta fundación", *context["limitations"])
    chapter("16 Entrega y operación controlada",
        "Los cambios se conservan en el checkout actual sin sustituir configuraciones anteriores. El incremento no hace commit ni push automáticamente y no despliega a producción. El siguiente paso de operación requiere revisar permisos, habilitación del módulo, perfiles O4A y migración en el ambiente de destino.",
        "El aprovisionamiento está disponible en scripts/wave-o4b/configure_access.py. Requiere DATABASE_URL explícita, nombre esperado de base, tenant, actor y motivo; verifica role.manage con alcance de organización. Sin la opción apply sólo previsualiza y revierte. Con apply configura el catálogo y los roles y registra un evento de seguridad. No asigna usuarios ni habilita el módulo. La ayuda del comando se comprobó; no se ejecutó contra la base normal.",
        "La secuencia de habilitación pendiente es: respaldar y autorizar el ambiente de destino; aplicar Alembic 20261129_0084; previsualizar y aplicar el catálogo de permisos; asignar roles mediante Organización y Seguridad; habilitar maintenance-management en el proyecto mediante la administración existente; verificar perfil operacional y perfil O4A publicados; repetir la validación de operación con usuarios del ambiente. Ninguno de estos pasos de destino se ejecuta automáticamente al abrir una pantalla.",
        "La integración bidireccional con un CMMS externo, la ejecución financiera o contractual, los movimientos de inventario y un módulo avanzado de Reliability requieren alcances posteriores independientes.")
    chapter("17 Referencias del corte",
        f"Documento de entrada: {context['source_name']}. SHA256: {context['source_sha256']}.",
        "Las evidencias y los resultados reproducibles se conservan en outputs/.qa/wave-o4b-20261129 dentro del repositorio.")
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "P&Pmis_Wave_O4B_Maintenance_Work_Management_Technical_Report.docx"
    # Fit the reused table helper to the current report's page and type system.
    from docx.oxml.ns import qn
    for style in doc.styles:
        if style.type == 1:
            style.font.name = "Times New Roman"
            for fonts in style.element.xpath(".//w:rFonts"):
                for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
                    fonts.attrib.pop(qn("w:" + attr), None)
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    for item in doc.tables:
        scale = 6.5 / sum(column.width.inches for column in item.columns)
        widths = [column.width.inches * scale for column in item.columns]
        for column, width in zip(item.columns, widths):
            column.width = Inches(width)
        for row in item.rows:
            for cell, width in zip(row.cells, widths):
                cell.width = Inches(width)
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.font.name, run.font.size = "Times New Roman", Pt(10)
    doc.save(target)
    print(json.dumps({"docx": str(target), "chapters": 17, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    main()

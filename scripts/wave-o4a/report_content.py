"""Contenido técnico O4A en español, sin generar artefactos ni consultar bases.

chapters(context) devuelve las 48 secciones de la página 19 del prompt O4A.
Cada elemento es (título, lista de párrafos), listo para el maquetador Word.

Contrato JSON recomendado:
    date, baseline_commit, repository: {table_count, route_count,
        o3c_preserved_files}, qa: {policy, migration, postgres, frontend,
        chromium, project14, performance, preservation, artifacts},
    defects: {s1_open, s2_open, summary}, release: {status,
        artifact_review_completed}, technical_debt: [str | dict].

Un gate acepta {status, counts: {tests, failures, errors, skipped}, evidence}.
Se admiten los mismos gates en el primer nivel para facilitar el ensamblado.
No se deduce PASS de un contador ni se transforma una prueba unitaria en UAT.
Las cifras de QA, el inventario y la decisión de release proceden del contexto.
La ausencia de evidencia conserva el estado PENDIENTE.
"""

from collections.abc import Mapping

MARKER = "WAVE_O4A_ASSET_INFORMATION_OPERATIONS_READINESS_CMMS_HANDOVER_FOUNDATION_RELEASE_VALIDATED"
GATES = (
    "policy",
    "regression",
    "migration",
    "postgres",
    "frontend",
    "chromium",
    "project14",
    "performance",
    "preservation",
    "artifacts",
)


def _mapping(value):
    return value if isinstance(value, Mapping) else {}


def _text(value, fallback="no informado"):
    if value is None or value == "":
        return fallback
    if isinstance(value, (list, tuple)):
        return "; ".join(_text(item) for item in value) or fallback
    return " ".join(str(value).split())


def _gate(context, key):
    qa = _mapping(context.get("qa"))
    value = qa.get(key, context.get(key))
    return {"status": value} if isinstance(value, str) else _mapping(value)


def _status(context, key):
    return _text(_gate(context, key).get("status"), "PENDIENTE").upper()


def _result(context, key, label):
    gate = _gate(context, key)
    sentence = f"{label} registra estado {_status(context, key)}."
    counts = _mapping(gate.get("counts"))
    if counts:
        labels = (
            ("tests", "pruebas"),
            ("failures", "fallos"),
            ("errors", "errores"),
            ("skipped", "omitidas"),
        )
        values = [
            f"{counts[name]} {description}"
            for name, description in labels
            if name in counts
        ]
        if values:
            sentence += " El corte contiene " + ", ".join(values) + "."
    evidence = gate.get("evidence", gate.get("path"))
    if evidence:
        sentence += " Evidencia seleccionada: " + _text(evidence) + "."
    detail = gate.get("summary")
    if detail:
        sentence += " " + _text(detail)
    return sentence


def _inventory(context):
    repository = _mapping(context.get("repository"))
    tables, routes = repository.get("table_count"), repository.get("route_count")
    parts = []
    if tables is not None:
        parts.append(f"{tables} tablas propias")
    if routes is not None:
        parts.append(f"{routes} rutas API")
    return (
        ", ".join(parts)
        if parts
        else "inventario cuantitativo pendiente de incorporar al corte"
    )


def _defect_count(context, severity):
    defects, release = (
        _mapping(context.get("defects")),
        _mapping(context.get("release")),
    )
    return defects.get(f"{severity.lower()}_open", release.get(f"open_{severity}"))


def _release(context):
    decision = _mapping(context.get("release"))
    status = _text(decision.get("status"), "PENDIENTE")
    critical_clear = all(
        type(_defect_count(context, severity)) is int
        and _defect_count(context, severity) == 0
        for severity in ("S1", "S2")
    )
    complete = all(_status(context, key) == "PASS" for key in GATES)
    # Additional mandatory checks cannot be hidden behind the fixed core list.
    complete = complete and all(
        _mapping(gate).get("status") == "PASS"
        for gate in _mapping(context.get("qa")).values()
        if _mapping(gate).get("mandatory", True)
    )
    if (
        status == MARKER
        and complete
        and critical_clear
        and decision.get("artifact_review_completed") is True
    ):
        return (
            "La decisión del corte autoriza la fundación O4A en el entorno aislado de validación. "
            f"El acta registra {MARKER}. Esta decisión no autoriza despliegue, migración de producción, "
            "escrituras en Project 14 ni activación automática de un CMMS externo."
        )
    if status == MARKER:
        return (
            "La liberación no se confirma en este informe porque el contexto no acredita simultáneamente "
            "todos los gates obligatorios en PASS, cero S1 y S2 abiertos y la revisión final de artefactos. "
            "El marcador solicitado debe permanecer retenido hasta completar esa comprobación."
        )
    return (
        f"La decisión de liberación registra estado {status}. El código implementado, la compilación y "
        "las pruebas auxiliares no sustituyen las cadenas críticas PostgreSQL ni la UAT con navegador "
        "y APIs reales. Sólo el acta final puede autorizar el marcador después de completar todos los gates."
    )


def chapters(context):
    """Devuelve contenido sin efectos laterales y conserva los pendientes del corte."""
    context = _mapping(context)
    repository = _mapping(context.get("repository"))
    migration = _gate(context, "migration")
    preserved = repository.get("o3c_preserved_files")
    preservation_count = (
        f"El inventario identifica {preserved} archivos O3C sujetos a preservación. "
        if preserved is not None
        else ""
    )
    debt = context.get("technical_debt", [])
    debt_labels = (
        [
            _text(item.get("id", item.get("code")))
            if isinstance(item, Mapping)
            else _text(item)
            for item in debt
        ]
        if isinstance(debt, list)
        else []
    )
    debt_detail = (
        "El registro del corte incluye " + ", ".join(debt_labels) + "."
        if debt_labels
        else "La deuda heredada O2C, O3A y O3C mantiene su identidad y requiere evidencia propia para cambiar de estado."
    )
    s1, s2 = (_text(_defect_count(context, severity)) for severity in ("S1", "S2"))
    defects_detail = _text(
        _mapping(context.get("defects")).get("summary"),
        "La disposición detallada debe cotejarse con el registro de defectos del corte.",
    )
    decision = _release(context)
    return [
        (
            "Resumen ejecutivo",
            [
                ("O4A incorpora el registro canónico de activos y ubicaciones funcionales, la preparación de información "
                "para operación y la entrega gobernada a un sistema de gestión de mantenimiento computarizado "
                "o CMMS. El objetivo es conservar la procedencia de la información del proyecto y permitir "
                "decisiones explícitas de adopción, sin iniciar la ejecución del mantenimiento."),
                (f"El inventario del corte comprende {_inventory(context)}. Fecha del informe: "
                f"{_text(context.get('date'), 'no consignada en el contexto')}. {decision}"),
            ],
        ),
        (
            "Línea base",
            [
                (f"La referencia de repositorio declarada para este corte es {_text(context.get('baseline_commit'))}. "
                "La migración incremental O4A se construye sobre Alembic 0082 y mantiene separadas sus "
                "evidencias de las correspondientes al cierre O3C. La línea base debe permitir identificar "
                "qué código, informes, matrices y decisiones estaban presentes antes del incremento."),
                preservation_count
                + _result(context, "preservation", "La preservación de la línea base")
                + " "
                "La comprobación se basa en hashes y en los artefactos seleccionados, no en la coincidencia "
                "del nombre de una carpeta. Una mejora O4A no cierra deuda anterior por inferencia.",
            ],
        ),
        (
            "Hallazgos del repositorio",
            [
                ("El diseño reutiliza EnterpriseWorkspace, el catálogo de permisos, AdminConfiguration y el ledger "
                "de comandos operativos. También conserva las identidades nativas de Scope, Plan, Engineering, "
                "Procurement, Field, Quality y Systems Completion. Los datos de documentos continúan bajo "
                "CDE; los binarios no se copian a un repositorio documental O4A."),
                ("El maestro de activos O4A distingue la propuesta del candidato, el activo adoptado y su versión "
                "inmutable. Las referencias existentes de equipos, materiales y objetos BIM se consumen como "
                "identidades de procedencia. Un material de Procurement o una etiqueta de Engineering no se "
                "convierten en un activo por aparecer en una consulta."),
            ],
        ),
        (
            "Modelo de autoridad",
            [
                ("Asset Information gobierna el maestro de activos y las ubicaciones funcionales. Operations "
                "Readiness evalúa la preparación operativa y registra la aceptación que le corresponde. CMMS "
                "Handover gobierna el paquete de transferencia y la evidencia de adopción del destino. Cada "
                "decisión conserva su sujeto y sus permisos; READY no ejecuta la decisión siguiente."),
                ("Engineering conserva el diseño; Procurement, los proveedores y materiales; Quality, la "
                "conformidad; y O3C, completion, commissioning y turnover. Contracts, Cost y Schedule/P6 "
                "mantienen sus autoridades comerciales, financieras y temporales. Las flechas entre módulos "
                "representan referencias gobernadas, sin escritura automática en esos dominios."),
            ],
        ),
        (
            "Ubicaciones funcionales",
            [
                ("FunctionalLocation identifica una posición funcional estable y FunctionalLocationVersion "
                "conserva cada propuesta y aprobación. El modelo puede referenciar instalaciones y geografía "
                "canónicas, además de sistema, subsistema y Scope. La vinculación física exige relaciones "
                "explícitas del proyecto; no se deduce por cercanía de nombres ni códigos."),
                ("Una revisión aprobada actualiza el puntero vigente de la identidad estable y conserva la "
                "anterior. Se comprueban parentesco, ciclos, pertenencia al tenant y workspace, fecha efectiva "
                "y aprobación independiente. Una ubicación funcional no es un sistema O3C ni el equipo "
                "que ocupa esa posición."),
            ],
        ),
        (
            "Candidatos de activos",
            [
                ("AssetCandidate reúne identidad propuesta, clase, ubicación funcional, fabricante, modelo, "
                "serie y referencias al Scope y al sistema o subsistema nativos. Su procedencia incluye "
                "la aceptación de turnover y una identidad física admisible. Crear un candidato no activa "
                "el registro de activos ni certifica la operación."),
                ("El flujo DRAFT, SUBMITTED, VALIDATED y ACTIVATED separa preparación, validación y adopción. "
                "La identidad validada no se reescribe y la evidencia se vuelve a comprobar antes de adoptar. Después de "
                "activar, la preparación de nuevos hechos operativos debe utilizar asset_id explícito, "
                "sin ampliar retrospectivamente la evidencia del candidato adoptado."),
            ],
        ),
        (
            "Registro de activos",
            [
                ("AssetEquipment mantiene la identidad estable y el puntero a AssetVersion. La activación "
                "requiere un candidato validado, una evaluación persistida READY y una nueva comprobación "
                "de que sujeto, configuración, referencias y evidencia siguen actuales. La aceptación "
                "de turnover constituye una fuente necesaria, no una orden de activación."),
                ("Cada versión congela identidad, clase, información técnica y fundamento de adopción. Una "
                "revisión posterior utiliza un candidato sucesor y una relación exacta con la versión previa. "
                "El código público del activo permanece estable y las decisiones anteriores continúan "
                "disponibles para consulta y auditoría."),
            ],
        ),
        (
            "Jerarquía de activos",
            [
                ("La relación parent_asset_id describe la dependencia entre activos y se diferencia de la "
                "jerarquía de ubicaciones funcionales. El servicio recorre la cadena propuesta para detectar "
                "ciclos y referencias inexistentes. Las protecciones de persistencia comprueban que los "
                "padres pertenezcan al mismo tenant y proyecto."),
                ("La exportación CMMS valida claves y relaciones del destino sobre una instantánea congelada. "
                "Una clave duplicada, una jerarquía incompleta o un padre no transferible deben producir "
                "un hallazgo de validación, no una reasignación automática. El orden del archivo no sustituye "
                "la identidad explícita de cada relación."),
            ],
        ),
        (
            "Clasificación",
            [
                ("AssetClass es una definición de alcance tenant con código, tipo, descripción y revisión. "
                "Sus atributos se definen mientras la clase está en DRAFT y la publicación requiere "
                "independencia frente a quienes prepararon la clase y sus definiciones. Una clase publicada "
                "no se modifica para alterar silenciosamente activos existentes."),
                ("El candidato referencia una clase publicada; la adopción conserva la definición y los "
                "atributos utilizados. Los cambios de clasificación se tramitan mediante una nueva revisión "
                "y las decisiones O4A correspondientes. La clase no crea un catálogo paralelo de materiales "
                "ni cambia la clasificación nativa de Procurement."),
            ],
        ),
        (
            "Atributos",
            [
                ("Las definiciones admiten texto, entero, decimal, fecha, booleano, enumeración, valor numérico "
                "con unidad y referencias tipadas a fuentes o documentos. Se validan obligatoriedad, opciones "
                "administradas, límites y precisión. Un booleano no se acepta como número y una unidad "
                "distinta no se corrige mediante una conversión implícita."),
                ("La definición administrativa se vincula al registro AdminConfiguration publicado, no sólo "
                "a su diccionario de contenido. Los valores propuestos se conservan separados de su adopción. "
                "Cuando un atributo referencia un documento, se guarda la proyección CDE resuelta con "
                "revisión, versiones, binding y hash para detectar cambios posteriores."),
            ],
        ),
        (
            "Criticidad",
            [
                ("AssetCriticalityAssessment conserva la rúbrica administrada, los puntajes por criterio, "
                "la ponderación calculada y la banda resultante. La evaluación exige el conjunto exacto "
                "de criterios, números finitos y una banda no ambigua. Preparación y aprobación corresponden "
                "a actores distintos."),
                ("La obligatoriedad procede del perfil publicado y la evaluación actual coteja la rúbrica "
                "utilizada. Una evaluación aprobada no se sobrescribe; su corrección requiere sucesor. "
                "La criticidad aporta información para la preparación operativa, sin crear prioridades "
                "de órdenes de trabajo ni ejecutar mantenimiento."),
            ],
        ),
        (
            "Información técnica",
            [
                ("AssetTechnicalData agrupa propuestas de valores con evidencia de origen y documentos. "
                "AssetAttributeValue conserva el tipo, definición, valor, unidad y fecha efectiva. La "
                "adopción es un comando independiente de la propuesta; una coincidencia con un dato de "
                "Engineering o de proveedor no concede por sí sola autoridad al valor propuesto."),
                ("La evaluación de readiness utiliza los valores adoptados, comprueba su observación temporal "
                "y resuelve de nuevo las referencias vigentes. La versión activada congela la información "
                "técnica adoptada. El consumo operativo coteja esa instantánea y no incorpora cambios "
                "posteriores por el simple hecho de consultar al candidato original."),
            ],
        ),
        (
            "Conflictos de datos",
            [
                ("AssetDataConflict registra diferencias entre valores propuestos y corrientes adoptadas para "
                "un mismo atributo. La comparación conserva unidad y procedencia. El servicio vuelve a "
                "comprobar los conflictos al adoptar para evitar que una propuesta preparada antes de "
                "otra adopción omita una diferencia recién introducida."),
                ("La resolución identifica KEEP_EXISTING o ADOPT_PROPOSED y exige un actor independiente de "
                "los preparadores involucrados. Un conflicto abierto bloquea la activación. Resolverlo "
                "no borra las propuestas rivales ni modifica documentos o hechos nativos; deja una "
                "decisión explícita con motivo y trazabilidad."),
            ],
        ),
        (
            "Proveedor y fabricante",
            [
                ("Las referencias de proveedor utilizan ProcurementVendor y verifican su pertenencia al "
                "tenant y su estado activo. Las referencias a materiales consumen el catálogo nativo "
                "ProcurementMaterialItem. El fabricante, modelo y serie del activo se conservan como "
                "información técnica de identidad, sin sustituir el maestro de proveedores."),
                ("La política publicada gobierna la obligatoriedad y unicidad de la serie. ALLOW permite "
                "repetición, WORKSPACE limita la comprobación al proyecto y TENANT la extiende al tenant. "
                "La política del código del activo se evalúa por separado. Una coincidencia de texto "
                "entre fabricante y proveedor no crea una vinculación canónica."),
            ],
        ),
        (
            "Garantías",
            [
                ("AssetWarranty conserva proveedor canónico, términos, documentos, base de inicio y vigencia. "
                "El inicio puede derivarse de un hecho nativo permitido, como turnover, RFSU o start up, "
                "o de una fecha explícita. Las dos modalidades se distinguen; una fecha manual no "
                "se presenta como un evento nativo."),
                ("El servicio valida duración, fecha final y ausencia de fechas futuras indebidas. "
                "CONTRACT_ACCEPTANCE devuelve 422 mientras no exista una autoridad nativa de aceptación "
                "contractual consumible. La garantía no crea reclamaciones, retenciones, certificados "
                "de pago ni decisiones contractuales."),
            ],
        ),
        (
            "Documentos",
            [
                ("Los requisitos documentales y sus mappings se mantienen separados. Un documento sólo "
                "cubre el requisito y sujeto para los que fue vinculado. El perfil publicado define "
                "categorías obligatorias, incluidas O and M y As Built cuando corresponda. Los permisos "
                "de consulta documental continúan sujetos a CDE."),
                ("As Built exige la identidad exacta del documento de una revisión Engineering con ese "
                "propósito de emisión. Se cotejan documento, attachment, hash, versiones y binding. "
                "Un PDF de la categoría correcta no sustituye esa correspondencia. Las evaluaciones "
                "de documentación son consultas y no generan documentos ni aceptaciones."),
            ],
        ),
        (
            "Repuestos y listas de materiales",
            [
                ("SparePartRequirement expresa la necesidad y AssetSpareMapping la relaciona con un material "
                "canónico. AssetBOM conserva componentes, número de parte, cantidad recomendada y unidad. "
                "Las identidades duplicadas y las cantidades inválidas se rechazan; las unidades deben "
                "coincidir con la fuente y el requisito."),
                ("La preparación de repuestos no representa disponibilidad de inventario. O4A no registra "
                "entradas, salidas, reservas, requisiciones ni órdenes de compra. La asociación con "
                "equipo o material debe conservar el sistema y Scope correctos, especialmente cuando "
                "un mismo sistema abarca más de un alcance físico."),
            ],
        ),
        (
            "Estrategias de mantenimiento",
            [
                ("MaintenanceStrategy describe una política de preparación aplicable al sujeto, clase o "
                "Scope declarado. Los códigos proceden del perfil publicado y sus referencias deben "
                "mantenerse actuales. La preparación y aprobación tienen permisos propios y requieren "
                "independencia entre autor y aprobador."),
                ("Las estrategias y planes son plantillas para transferencia. No programan intervenciones, "
                "no generan órdenes de trabajo y no activan motores de mantenimiento externo. Los hechos "
                "del candidato heredados por el activo se limitan a las identidades, versiones y hashes "
                "congelados en la adopción explícita."),
            ],
        ),
        (
            "Plantillas de tareas",
            [
                ("TaskTemplate conserva estrategia aprobada, base e intervalo de frecuencia, unidades de "
                "tiempo y duración, rol canónico y documentos de seguridad. MaintenancePlanTemplate "
                "agrupa referencias exactas a tareas aprobadas. Un cambio de versión o hash en la tarea "
                "invalida su pin y exige revisar la preparación dependiente."),
                ("La aprobación del plan y su estado READY_FOR_CMMS no equivalen a aceptación de un sistema "
                "externo. Las definiciones de medidores son metadatos de preparación y no admiten lecturas "
                "operativas. Tampoco se registra consumo de recursos, ejecución de tareas ni historial "
                "de mantenimiento dentro de O4A."),
            ],
        ),
        (
            "Preparación para operación",
            [
                ("Operations Readiness reúne activo vigente, ubicación, clase, atributos, criticidad y "
                "fundamentos documentales y operativos. Según el perfil, considera garantías, repuestos, "
                "mantenimiento, procedimientos, capacitación y capacidad de personal. Revalida además "
                "turnover, fuentes, punch y brechas del sujeto exacto."),
                ("Las evaluaciones distinguen READY, PARTIALLY_READY, NOT_READY, STALE y BROKEN_REFERENCE. "
                "El comando de aceptación requiere una evaluación persistida, vigente y coincidente con "
                "la evidencia actual. La aceptación operativa no es aceptación comercial final ni "
                "activación externa del CMMS."),
            ],
        ),
        (
            "Perfiles de destino CMMS",
            [
                ("CMMSIntegrationProfile define el destino y las reglas de preparación de una transferencia. "
                "El perfil se prepara y publica mediante permisos administrativos y aprobación independiente. "
                "Su versión y hash se congelan en el paquete; una modificación no se aplica de manera "
                "retroactiva a una exportación aprobada."),
                ("El perfil es genérico y no contiene una conexión que escriba en el destino. No se "
                "declara compatibilidad certificada con un producto comercial por la existencia del "
                "formato de salida. La importación y adopción dependen de una decisión externa y de "
                "su evidencia expresa."),
            ],
        ),
        (
            "Mappings CMMS",
            [
                ("CMMSFieldMapping relaciona una ruta de origen con sintaxis restringida con un campo del destino, entidad, "
                "obligatoriedad, formato, longitud, enumeración y unidad cuando corresponde. Las rutas "
                "se resuelven por claves de diccionario dentro de las proyecciones del paquete; no existe una lista "
                "semántica de rutas autorizadas. No se ejecuta código ni "
                "se consultan atributos arbitrarios del modelo de aplicación. Un campo ausente "
                "de una proyección produce un hallazgo cuando el mapping lo exige."),
                ("La publicación conserva un hash del conjunto de mappings. La validación del paquete "
                "verifica campos requeridos, formatos y valores del destino sobre registros concretos. "
                "Un mapping incompleto produce hallazgos identificables; no rellena datos ausentes "
                "con valores inferidos ni omite silenciosamente una entidad obligatoria."),
            ],
        ),
        (
            "Paquetes de entrega CMMS",
            [
                ("CMMSHandoverPackage identifica activos seleccionados, perfil de destino, estado y "
                "preparador. El paquete congela las versiones de activos, ubicación y fundamentos "
                "transferibles, junto con perfil y mappings. Las correcciones posteriores conservan "
                "la relación de sucesión y no reescriben el paquete ya adoptado."),
                ("DRAFT, VALIDATING, READY, APPROVED y EXPORTED describen preparación y transferencia "
                "documentada. ADOPTED o REJECTED registran la decisión externa evidenciada. La "
                "exportación mantiene import_success en falso y no cambia ese hecho por haberse "
                "descargado o generado correctamente el archivo."),
            ],
        ),
        (
            "Validación CMMS",
            [
                ("La validación compara la instantánea del paquete con las fuentes actuales y verifica "
                "identidad, jerarquía, claves, campos requeridos, enumeraciones, formatos y unidades. "
                "Cada hallazgo identifica su entidad y campo para permitir corrección trazable. "
                "El resultado se persiste separado del paquete."),
                ("Aprobar o adoptar requiere volver a comprobar la vigencia de la evidencia y el "
                "assessment seleccionado. Un paquete obsoleto no se adopta como válido. La evidencia "
                "de rechazo de una exportación fallida puede registrarse sin afirmar éxito de "
                "importación ni alterar el maestro del destino."),
            ],
        ),
        (
            "Activación y adopción",
            [
                ("La activación del activo y la adopción CMMS son decisiones distintas. La primera "
                "adopta un candidato validado dentro del maestro O4A; la segunda registra qué "
                "ocurrió en un destino externo. Ambas requieren sujeto exacto, versiones vigentes, "
                "permiso específico y separación de funciones."),
                ("La evidencia de adopción externa identifica paquete, perfil, resultado, referencia "
                "y observación de la decisión. Un actor no puede convertir su propia preparación "
                "en adopción cuando la regla exige independencia. Ninguna decisión crea órdenes "
                "de trabajo ni acredita que el mantenimiento haya comenzado."),
            ],
        ),
        (
            "Integración con O3C",
            [
                ("O4A consume la aceptación de turnover, el dossier y los sistemas o subsistemas nativos "
                "sin alterar sus ciclos. El adaptador exige coincidencia del objetivo y conserva "
                "identidad, versión, hash y observación temporal. La aceptación de otro subsistema "
                "no puede justificar el candidato por pertenecer al mismo proyecto."),
                "La lectura vuelve a revisar punch y NCR actuales del alcance pertinente. Un certificado "
                "inmutable no prueba que no se haya abierto una incidencia después. "
                + preservation_count
                + _result(context, "preservation", "La preservación O3C"),
            ],
        ),
        (
            "Integración con Engineering",
            [
                ("Engineering conserva la revisión de diseño y el propósito documental. El adaptador "
                "acepta la relación explícita con Scope o con un Plan publicado que cubra ese "
                "Scope mediante PlanItemScopeLink. La identidad de una revisión no se deduce a "
                "partir del nombre de una etiqueta ni de un archivo parecido."),
                ("Los mappings efectivos se vuelven a resolver en la autoridad nativa. Una retirada "
                "o un sucesor vigente invalida el consumo correspondiente. Para As Built se "
                "requiere la misma revisión documental que declara ese propósito, sin convertir "
                "la evidencia de diseño en identidad automática de activo."),
            ],
        ),
        (
            "Integración con Procurement",
            [
                ("O4A reutiliza ProcurementVendor, ProcurementMaterialItem y los requisitos o mappings "
                "nativos necesarios. La vinculación comprueba material o equipo, unidad y "
                "correspondencia con sistema y Scope. Cuando la relación admite varios alcances, "
                "se exige un vínculo explícito que elimine la ambigüedad."),
                ("El consumo no registra recepción, inspección comercial, asignación, compra o movimiento "
                "de inventario. Las cantidades de una lista de repuestos son requisitos de "
                "preparación y no disponibilidad real. El proveedor canónico no se duplica en "
                "un maestro O4A de nombres libres."),
            ],
        ),
        (
            "Integración con Quality",
            [
                ("Las fuentes Quality se resuelven por su referencia nativa al sujeto de Field o al "
                "alcance que efectivamente inspeccionan. El adaptador rechaza identidades "
                "contradictorias y no promueve ubicaciones, documentos o referencias de contexto "
                "a una supuesta identidad del sujeto inspeccionado."),
                ("Una aceptación técnica, inspección o ensayo conserva su autoridad y vigencia. O4A "
                "no cambia resultados, cierra NCR ni emite aceptaciones Quality. Las incidencias "
                "abiertas pertinentes se consideran al comprobar el fundamento operativo, sin "
                "equiparar aceptación técnica con aceptación comercial final."),
            ],
        ),
        (
            "Límite con Contracts",
            [
                ("Los contratos y sus decisiones permanecen bajo Contracts. Una garantía, documento "
                "de proveedor o aceptación operativa O4A no constituye un reclamo, cambio "
                "contractual, certificado de pago ni aceptación comercial definitiva. El modelo "
                "no incorpora otro maestro de contratos."),
                ("La base CONTRACT_ACCEPTANCE no se simula: el adaptador rechaza la operación con "
                "422 si no dispone de una autoridad nativa apta. Esta restricción debe "
                "permanecer visible como límite funcional y no presentarse como integración "
                "completa mediante datos manuales equivalentes."),
            ],
        ),
        (
            "Límite con Cost",
            [
                ("Cost conserva presupuestos, compromisos, costos reales y sus aprobaciones. La "
                "clasificación de un activo, su criticidad o la cantidad recomendada de un "
                "repuesto no genera un costo real ni una transacción financiera."),
                ("O4A no crea asientos, pagos, provisiones ni certificados financieros. Cualquier "
                "consumo posterior de información de activos por Cost requerirá un contrato "
                "de integración y la adopción gobernada del consumidor; la presente fundación "
                "no anticipa esa autorización."),
            ],
        ),
        (
            "Límite con Schedule",
            [
                ("Schedule y P6 conservan la identidad de la versión aceptada, sus actividades, "
                "hitos y fechas. Una referencia operativa debe apuntar a la identidad "
                "canónica correspondiente; el código visible de una actividad no sustituye "
                "su versión y clave externa."),
                ("La frecuencia de una plantilla de mantenimiento no es una actividad programada "
                "en P6. La activación del activo, el estado READY y la aceptación CMMS "
                "no reescriben duraciones, fechas reales, lógica de red ni porcentaje "
                "de avance del cronograma."),
            ],
        ),
        (
            "Límite con Forecast",
            [
                ("Forecast conserva sus supuestos, cálculos y decisiones de aprobación. La "
                "información de readiness puede expresar una situación operativa, pero "
                "no modifica por sí misma un pronóstico publicado ni una estimación "
                "financiera del proyecto."),
                ("Esta fundación no añade escrituras automáticas al dominio Forecast. Una "
                "integración posterior tendría que preservar la versión de origen y "
                "exigir una adopción explícita en el consumidor. La ausencia de ese "
                "flujo no se sustituye con una mutación lateral del pronóstico vigente."),
            ],
        ),
        (
            "CDE",
            [
                ("CDE continúa siendo la autoridad del documento, attachment, revisión, hash y acceso. "
                "O4A conserva referencias resueltas y no almacena otra copia del binario. "
                "Se comprueba que documento y attachment pertenezcan al binding de proyecto "
                "correcto y sean admisibles en la fecha de observación."),
                ("La obsolescencia de un documento debe afectar la readiness o impedir el "
                "comando que depende de él, sin borrar la referencia histórica. Los "
                "atributos documentales, requisitos y paquetes de entrega deben mantener "
                "sus pins exactos; resolver nuevamente una identidad sin versión no "
                "reemplaza esa comprobación."),
            ],
        ),
        (
            "ADMIN y USER",
            [
                ("ADMIN prepara y publica perfiles de activos y de destino CMMS. El perfil "
                "O4A reutiliza AdminConfiguration con alcance tenant o workspace, ventana "
                "efectiva, catálogos, reglas de preparación y separación de funciones. "
                "La auditoría del borrador administrativo no concede autoridad a hechos operativos."),
                ("USER prepara candidatos y evidencias y ejecuta únicamente los comandos "
                "otorgados a su rol. Las consultas de configuración y registros no "
                "aprovisionan permisos ni crean datos de ejemplo. Las acciones disponibles "
                "en la interfaz reflejan los permisos de backend, que conserva la "
                "decisión de autorización."),
            ],
        ),
        (
            "Seguridad",
            [
                ("Las rutas validan actor, tenant, permiso y alcance del proyecto. Las "
                "referencias cruzadas se comprueban también al persistir para impedir "
                "que un identificador de otro tenant o workspace eluda la validación "
                "del servicio. Un rol O4A no adquiere permisos de escritura nativos."),
                ("Los comandos requieren If Match e idempotency key. La versión optimista "
                "rechaza cambios sobre una lectura obsoleta; la reutilización de una "
                "clave con payload diferente se trata como conflicto. Las pruebas "
                "negativas deben ejercitar esas condiciones mediante la API real, "
                "además de las comprobaciones auxiliares."),
            ],
        ),
        (
            "Separación de funciones",
            [
                ("La configuración exige independencia en decisiones críticas de publicación, "
                "validación, activación, criticidad, adopción técnica, aceptación operativa "
                "y entrega CMMS. Las reglas críticas no pueden desactivarse para "
                "hacer pasar un caso de prueba o permitir una autoaprobación."),
                ("El servicio compara el actor con preparadores, autores y participantes "
                "relevantes según la decisión. Una cuenta distinta sin el permiso "
                "correspondiente tampoco está autorizada. La evidencia de release "
                "debe incluir rechazos de autoaprobación y la ejecución positiva "
                "por actores independientes."),
            ],
        ),
        (
            "Auditoría",
            [
                ("AssetHistory conserva entidad, identidad, versión, estados anterior y nuevo, "
                "evento, motivo e instantánea. El ledger de comandos permite "
                "correlacionar la solicitud idempotente con su resultado. Los eventos "
                "de seguridad registran el contexto de la decisión sin reemplazar "
                "la historia del objeto."),
                ("Los hechos aceptados y versiones terminales se corrigen por sucesión, "
                "no mediante borrado o reescritura. Trace muestra procedencia e "
                "historia sin convertir una consulta en aprobación. La auditoría "
                "administrativa de un perfil draft se limita a ese mismo perfil "
                "y no habilita preparación operativa con una configuración sin publicar."),
            ],
        ),
        (
            "API",
            [
                (f"El inventario declarado contiene {_inventory(context)}. El módulo separa rutas "
                "administrativas, identidades de activos, preparación de fundamentos, "
                "readiness y entrega CMMS. Los listados utilizan paginación acotada "
                "y las respuestas de mutación exponen la versión necesaria para "
                "el siguiente comando."),
                ("Los GET de configuración, dashboard, registros, detalle, fuentes, trace "
                "e historia se mantienen de lectura. La evaluación de readiness "
                "también es pura; persistir una evaluación o adoptar un activo "
                "requiere un comando explícito. No existen rutas O4A para emitir "
                "Work Orders ni escribir en un CMMS externo."),
            ],
        ),
        (
            "Interfaz web",
            [
                ("La interfaz se integra al shell existente y distingue administración "
                "de perfiles, registros de ubicaciones y activos, fundamentos "
                "técnicos, operaciones y entrega CMMS. Los formularios consumen "
                "identidades y opciones gobernadas. Los mensajes deben mostrar "
                "errores de referencia, estado y concurrencia del backend."),
                _result(
                    context,
                    "frontend",
                    "La verificación de TypeScript y suites de interfaz",
                )
                + " "
                "Este resultado se limita a su corte y alcance. Una suite de componentes "
                "o una compilación satisfactoria no acredita la cadena de "
                "negocio con navegador y APIs reales.",
            ],
        ),
        (
            "Migración",
            [
                ("Alembic 0083 incorpora las tablas y protecciones propias sobre HEAD "
                "0082. El control de migración debe ejecutar upgrade, downgrade "
                "vacío y upgrade nuevamente en PostgreSQL aislado, sin recurrir "
                "a create_all ni confundir la creación ORM con una migración aplicada."),
                _result(context, "migration", "El round trip de migración") + " "
                f"Bloqueo de downgrade con datos gobernados: {_text(migration.get('populated_downgrade_blocked'), 'pendiente de evidencia específica')}. "
                "Las tablas, triggers y conteos nativos se cotejan antes y después. "
                "La validación no autoriza migrar una base de producción.",
            ],
        ),
        (
            "PostgreSQL",
            [
                _result(
                    context, "postgres", "La validación crítica en PostgreSQL aislado"
                )
                + " "
                "La evidencia principal debe recorrer decisiones persistidas "
                "con actores, permisos, versiones y fuentes reales. Se deben "
                "conservar logs y resultados ligados a los hashes del código "
                "exactamente ejecutado.",
                _result(
                    context, "policy", "La suite auxiliar de políticas y contratos"
                )
                + " "
                "Estas pruebas facilitan la regresión de reglas puras y "
                "adaptadores, pero no sustituyen PostgreSQL. Una cadena crítica "
                "en ejecución o fallida permanece pendiente de aceptación hasta "
                "completar su propio corte reproducible.",
                _result(context, "regression", "La regresión auxiliar de dominios nativos")
                + " Este alcance no sustituye las tres cadenas críticas de integración O4A ni certifica conexiones externas.",
            ],
        ),
        (
            "Chromium",
            [
                _result(context, "chromium", "La UAT Chromium con APIs reales") + " "
                "El recorrido debe cubrir configuración, ubicación, candidato, "
                "activación, detalle y fundamentos, además de Operations "
                "Readiness y preparación, validación y trazabilidad CMMS.",
                ("Las transiciones no se reemplazan con mocks. Las capturas deben "
                "corresponder al mismo entorno y código seleccionados y permitir "
                "seguir la decisión y sus errores. Abrir la pantalla, probar "
                "un componente aislado o mostrar datos estáticos no completa "
                "la UAT requerida."),
            ],
        ),
        (
            "Project 14",
            [
                ("Project 14 queda excluido de fixtures y escrituras. Su observación "
                "utiliza transacciones read only para comparar identidad del "
                "workspace canónico, vínculo legacy cuando existe, referencias "
                "y hashes antes y después del incremento."),
                _result(context, "project14", "La preservación de Project 14") + " "
                "Un resultado pendiente no permite declarar la preservación "
                "comprobada. La base aislada de pruebas y el observador del "
                "proyecto tienen finalidades distintas; la existencia de datos "
                "de fixture no prueba que el proyecto protegido permanezca intacto.",
            ],
        ),
        (
            "Desempeño",
            [
                _result(context, "performance", "La observación de desempeño") + " "
                "La medición debe identificar escenario, volumen de datos, "
                "muestras, mediana, tamaño de respuesta y observación SQL. "
                "Se consideran dashboard, registros, detalle, datos técnicos, "
                "readiness, validación CMMS y trace según corresponda.",
                ("Los resultados describen el entorno medido y no constituyen "
                "un SLA. Una respuesta pequeña o una única solicitud rápida "
                "no acredita escalabilidad. Las pruebas de carga, concurrencia "
                "y volumen que no estén ejecutadas conservan su condición "
                "de validación pendiente o deuda explícita."),
            ],
        ),
        (
            "Deuda técnica",
            [
                debt_detail + " Las correcciones O4A no cierran hallazgos previos "
                "por una mejora colateral. Cada cambio de disposición requiere "
                "prueba específica del comportamiento y evidencia seleccionada "
                "que permita reproducir el cierre.",
                ("Los límites funcionales incluyen ejecución de mantenimiento, "
                "conectores de escritura CMMS y autoridad de aceptación "
                "contractual no disponible. Se distinguen de los defectos "
                "del alcance implementado. Una deuda S3 o S4 sólo puede "
                "permanecer si no compromete autoridad, seguridad, integridad, "
                "trazabilidad o la cadena crítica."),
            ],
        ),
        (
            "Defectos",
            [
                f"El registro del contexto informa S1 abiertos {s1} y S2 abiertos {s2}. "
                + defects_detail
                + " Una cantidad no informada no se interpreta "
                "como cero. El cierre debe vincular cada hallazgo con corrección, "
                "prueba de regresión y evidencia del mismo código evaluado.",
                ("La revisión incorporó controles de correspondencia semántica del "
                "sujeto, pins de fundamentos adoptados, independencia de actores, "
                "seriales según política, documentos técnicos enriquecidos y "
                "lineage Engineering por Plan y Scope. Su implementación no "
                "se presenta como cierre de release mientras falten los "
                "gates de integración correspondientes."),
            ],
        ),
        (
            "Decisión de liberación",
            [
                decision,
                ("El cierre exige evidencia seleccionada de políticas, migración, "
                "PostgreSQL crítico, interfaz, Chromium, preservación de Project "
                "14 y O3C, observación de desempeño y revisión de los artefactos "
                "Word y matriz. No se libera con S1 o S2 abiertos. El resultado "
                "se limita a la fundación validada y no inicia automáticamente "
                "la siguiente wave."),
            ],
        ),
    ]

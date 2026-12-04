import type { FieldSpec } from "../field-operations/formValues";
import type { FormSpec, GroupSpec } from "./CompletionForm";

export type Action = { name: string; duty: string; states: string[]; action: string; spec?: FormSpec };
export type Entity = {
  path: string;
  columns: [string, string][];
  create?: { name: string; duty: string; spec: FormSpec };
  actions?: Action[];
  stream?: boolean;
};
const field = (key: string, label: string, kind?: FieldSpec["kind"], required = false): FieldSpec => ({
  key,
  label,
  kind,
  required,
});
const id = (key: string, label: string, collection?: string, required = true): FieldSpec => ({
  key,
  label,
  kind: "id",
  required,
  collection,
});
const catalog = (key: string, label: string, source: string): FieldSpec => ({
  key,
  label,
  catalog: source,
  required: true,
});
const doc = (key = "document_references", label = "Evidencia CDE", multiple = true, required = true): FieldSpec => ({
  key,
  label,
  kind: "document",
  multiple,
  required,
});
const bool = (key: string, label: string, required = true, initial = "true"): FieldSpec => ({
  key,
  label,
  kind: "boolean",
  required,
  initial,
});
const code = (key = "code", label = "Código"): FieldSpec => field(key, label, undefined, true);
const title = field("title", "Título", undefined, true);
const description = field("description", "Descripción", "notes");
const date = (key = "effective_date", label = "Vigente desde"): FieldSpec => field(key, label, "date", true);
const when = (key = "effective_at", label = "Fecha efectiva"): FieldSpec => field(key, label, "datetime", true);
const target = (packagePath?: string, packageRequired = true): FieldSpec[] => [
  id("system_id", "Sistema", "/systems"),
  id("subsystem_id", "Subsistema", "/subsystems", false),
  ...(packagePath ? [id("package_id", "Paquete", packagePath, packageRequired)] : []),
];
const definition = (codeKey = "code"): FieldSpec[] => [code(codeKey), title, description, date(), doc()];
const commonColumns: [string, string][] = [
  ["title", "Título"],
  ["status", "Estado"],
  ["version", "Versión"],
];
const sources = [
  "FIELD_PRODUCTION",
  "FIELD_REWORK",
  "FIELD_WORKFRONT",
  "FIELD_DAILY_REPORT",
  "FIELD_EVENT",
  "FIELD_INSTRUCTION",
  "QUALITY_ACCEPTANCE",
  "QUALITY_INSPECTION",
  "QUALITY_TEST",
  "QUALITY_NCR",
  "QUALITY_PUNCH",
  "QUALITY_CORRECTIVE_ACTION",
  "IFC_RELEASE",
  "ENGINEERING_REVISION",
  "ENGINEERING_REVIEW",
  "SCOPE",
  "PLAN",
  "CWA",
  "CWP",
  "IWP",
  "MATERIAL_ITEM",
  "MATERIAL_RECEIPT_LINE",
  "MATERIAL_ACCEPTANCE",
  "MATERIAL_ALLOCATION",
  "ENGINEERING_DESIGN_PACKAGE",
  "PROCUREMENT_PO",
  "CONTRACT",
];
const localSources = [
  "MC",
  "RFC",
  "RFSU",
  "CHECK_SHEET_EXECUTION",
  "PRECOMMISSIONING_EXECUTION",
  "COMMISSIONING_EXECUTION",
  "FUNCTIONAL_TEST_EXECUTION",
  "TURNOVER_ACCEPTANCE",
  "TURNOVER_DOSSIER",
];
const sourceRefs = (
  key = "source_references",
  label = "Fuentes fijadas",
  required = false
): NonNullable<FormSpec["pins"]>[number] => ({
  key,
  label,
  types: [...sources, ...localSources],
  multiple: true,
  required,
});
const steps: GroupSpec = {
  key: "steps",
  label: "Paso",
  required: true,
  fields: [code(), field("instruction", "Instrucción", "notes", true), bool("mandatory", "Obligatorio")],
};
const criteria: GroupSpec = {
  key: "criteria",
  label: "Criterio",
  required: true,
  fields: [
    code(),
    field("label", "Criterio", undefined, true),
    { ...field("kind", "Tipo", undefined, true), choices: ["NUMERIC", "QUALITATIVE"] },
    bool("mandatory", "Obligatorio"),
    field("uom", "Unidad"),
    field("lower_limit", "Límite inferior", "decimal"),
    field("upper_limit", "Límite superior", "decimal"),
    field("expected", "Respuesta cualitativa esperada"),
  ],
};
const prerequisites: GroupSpec = {
  key: "prerequisites",
  label: "Prerrequisitos",
  single: true,
  required: true,
  fields: [
    bool("temporary_systems_identified", "Sistemas temporales identificados", true, "false"),
    doc("temporary_system_references", "Sistemas temporales", true, false),
    doc("isolation_reference", "Aislamiento", false, false),
    doc("operating_procedure_references", "Procedimientos de operación", true, false),
    doc("vendor_reference", "Participación del proveedor", false, false),
    doc("safety_reference", "Requisito de seguridad", false, false),
    doc("permit_reference", "Permiso", false, false),
    doc("training_references", "Capacitación", true, false),
    doc("vendor_document_references", "Documentos del proveedor", true, false),
    doc("configuration_reference", "Configuración", false, false),
    bool("configuration_frozen", "Configuración congelada", true, "false"),
    doc("dossier_minimum_reference", "Dossier mínimo", false, false),
  ],
};
const defActions = (duty = "system.edit"): Action[] => [
  { name: "Presentar definición", duty, states: ["DRAFT"], action: "submit" },
  { name: "Aprobar definición", duty: "system.approve", states: ["SUBMITTED"], action: "approve" },
  { name: "Crear revisión sucesora", duty, states: ["APPROVED"], action: "successor" },
];
const commissioningActions: Action[] = [
  { name: "Presentar definición", duty: "commissioning.prepare", states: ["DRAFT"], action: "submit" },
  { name: "Aprobar definición", duty: "commissioning.approve", states: ["SUBMITTED"], action: "approve" },
];
const executionActions = (collection: string, parentKey = "procedure_id"): Action[] => [
  { name: "Preparar ejecución", duty: "commissioning.execute", states: ["PLANNED"], action: "ready" },
  { name: "Iniciar ejecución", duty: "commissioning.execute", states: ["READY"], action: "start" },
  {
    name: "Presentar resultados",
    duty: "commissioning.execute",
    states: ["IN_PROGRESS"],
    action: "submit",
    spec: {
      fields: [
        when("executed_at", "Momento real de ejecución"),
        field("exceptions", "Excepciones observadas", "notes"),
        doc(),
      ],
      measurements: { collection, parentKey },
    },
  },
  ...(["pass", "fail", "conditional"] as const).map((action) => ({
    name: action === "pass" ? "Verificar PASS" : action === "fail" ? "Verificar FAIL" : "Verificar CONDITIONAL",
    duty: "commissioning.verify",
    states: ["SUBMITTED"],
    action,
  })),
];
const commissioningPackageFields = (): FieldSpec[] => [
  code(),
  title,
  description,
  ...target(),
  id("responsible_user_id", "Responsable usuario ID"),
  field("planned_start", "Inicio previsto", "date"),
  field("planned_finish", "Fin previsto", "date"),
  doc(),
  id("supersedes_id", "Revisión anterior ID", undefined, false),
];
const procedureFields = (path: string): FieldSpec[] => [
  code(),
  title,
  id("package_id", "Paquete", path),
  field("purpose", "Propósito", "notes", true),
  field("method", "Método", "notes", true),
  bool("mandatory", "Procedimiento obligatorio"),
  doc("vendor_document_references", "Documentación del proveedor", true, false),
  doc("safety_references", "Requisitos de seguridad", true),
  doc(),
  id("supersedes_id", "Procedimiento anterior ID", undefined, false),
];
const executionSpec = (path: string, test = false): FormSpec => ({
  fields: [
    code(),
    id("procedure_id", "Procedimiento aprobado", path),
    ...(test ? [id("test_id", "Definición de prueba", "/tests")] : []),
    when("planned_for", "Momento planificado"),
    field("conditions", "Condiciones de ejecución", "notes", true),
    doc(),
    id("supersedes_id", "Ejecución anterior ID", undefined, false),
  ],
  pins: [sourceRefs()],
  idLists: [{ key: "participants", label: "Participantes IDs separados por coma", required: true }],
});
const certificateSpec = (key: string, packagePath: string): FormSpec => ({
  fields: [
    code(key, "Código de certificado"),
    ...target(packagePath, key === "code"),
    when(),
    doc(),
    id("supersedes_id", "Certificado anterior ID", undefined, false),
  ],
});

export const entities: Record<string, Entity> = {
  Systemization: {
    path: "/systemization-plans",
    columns: [["code", "Código"], ...commonColumns],
    create: {
      name: "Crear plan de sistematización",
      duty: "system.edit",
      spec: { fields: [...definition(), field("mapping_strategy", "Estrategia de sistematización", "notes", true)] },
    },
    actions: defActions(),
  },
  "Systems Register": {
    path: "/systems",
    columns: [["system_code", "Sistema"], ["system_type", "Tipo"], ...commonColumns],
    create: {
      name: "Crear sistema",
      duty: "system.edit",
      spec: {
        fields: [
          ...definition("system_code"),
          id("systemization_plan_id", "Plan de sistematización", "/systemization-plans"),
          catalog("system_type", "Tipo de sistema", "system_types"),
          field("discipline", "Disciplina", undefined, true),
          id("responsible_user_id", "Responsable usuario ID"),
          id("parent_system_id", "Sistema padre", "/systems", false),
          field("planned_completion_date", "Terminación prevista", "date"),
          field("planned_startup_date", "Arranque previsto", "date"),
          {
            key: "location_reference",
            label: "Ubicación canónica",
            kind: "reference" as const,
            targetKinds: ["GEOGRAPHIC_WORKSPACE", "CWA"],
          },
        ],
      },
    },
    actions: defActions(),
  },
  Subsystems: {
    path: "/subsystems",
    columns: [["subsystem_code", "Subsistema"], ["system_id", "Sistema ID"], ...commonColumns],
    create: {
      name: "Crear subsistema",
      duty: "system.edit",
      spec: {
        fields: [
          ...definition("subsystem_code"),
          ...target(),
          field("discipline", "Disciplina", undefined, true),
          id("responsible_user_id", "Responsable usuario ID"),
          field("planned_completion_date", "Terminación prevista", "date"),
          {
            key: "location_reference",
            label: "Ubicación canónica",
            kind: "reference" as const,
            targetKinds: ["GEOGRAPHIC_WORKSPACE", "CWA"],
          },
        ].filter((row) => row.key !== "subsystem_id"),
      },
    },
    actions: defActions(),
  },
  Boundaries: {
    path: "/boundaries",
    stream: true,
    columns: [
      ["boundary_code", "Límite"],
      ["boundary_type", "Tipo"],
      ["system_id", "Sistema"],
      ["effective_at", "Fecha"],
      ["version", "Versión"],
    ],
    create: {
      name: "Registrar límite del sistema",
      duty: "system.edit",
      spec: {
        fields: [
          code("boundary_code"),
          ...target(),
          catalog("boundary_type", "Tipo de límite", "boundary_types"),
          { ...description, required: true },
          when(),
          doc(),
          id("supersedes_id", "Límite anterior ID", undefined, false),
        ],
        references: [
          {
            key: "interface_references",
            label: "Interfaces canónicas",
            kinds: ["SCOPE", "PLAN", "CWA", "CWP", "IWP"],
            sourceTypes: sources,
            multiple: true,
          },
        ],
      },
    },
  },
  "Scope and Package Mappings": {
    path: "/mappings",
    stream: true,
    columns: [
      ["mapping_code", "Mapping"],
      ["mapping_type", "Tipo"],
      ["system_id", "Sistema"],
      ["action", "Decisión"],
      ["version", "Versión"],
    ],
    create: {
      name: "Vincular alcance o paquete",
      duty: "system.edit",
      spec: {
        fields: [
          code("mapping_code"),
          ...target(),
          {
            key: "mapping_type",
            label: "Tipo de mapping",
            choices: ["SCOPE", "PLAN", "AWP", "TAG", "VENDOR_DOCUMENT"],
            required: true,
          },
          field("quantity", "Cantidad", "decimal"),
          field("uom", "Unidad"),
          when(),
          { key: "action", label: "Decisión del vínculo", choices: ["SET", "REMOVE"], required: true },
          doc(),
          id("supersedes_id", "Mapping anterior ID", undefined, false),
        ],
        references: [
          {
            key: "target_reference",
            label: "Identidad vinculada",
            kinds: ["SCOPE", "PLAN", "CWA", "CWP", "IWP"],
            sourceTypes: ["FIELD_EQUIPMENT_REFERENCE", "MATERIAL_ITEM", "PROCUREMENT_PO"],
            required: true,
          },
        ],
      },
    },
  },
  "Completion Packages": {
    path: "/packages",
    columns: [["package_code", "Paquete"], ["system_id", "Sistema"], ...commonColumns],
    create: {
      name: "Crear paquete de completitud",
      duty: "completion.prepare",
      spec: {
        fields: [
          ...definition("package_code"),
          ...target(),
          catalog("completion_type", "Tipo de completitud", "completion_types"),
          field("discipline", "Disciplina", undefined, true),
          id("responsible_user_id", "Responsable usuario ID"),
          field("planned_date", "Fecha prevista", "date"),
        ],
      },
    },
    actions: defActions("completion.prepare"),
  },
  "Completion Items": {
    path: "/items",
    columns: [
      ["item_code", "Ítem"],
      ["title", "Título"],
      ["item_type", "Tipo"],
      ["package_id", "Paquete"],
      ["version", "Versión"],
    ],
    create: {
      name: "Crear ítem de completitud",
      duty: "completion.prepare",
      spec: {
        fields: [
          code("item_code"),
          title,
          ...target("/packages"),
          catalog("item_type", "Tipo de ítem", "completion_item_types"),
          doc("document_references", "Evidencia CDE", true, false),
        ],
        references: [
          {
            key: "source_references",
            label: "Identidad del ítem",
            kinds: ["SCOPE", "PLAN", "CWA", "CWP", "IWP"],
            sourceTypes: sources,
            multiple: true,
            required: true,
          },
        ],
      },
    },
  },
  "Completion Requirements": {
    path: "/requirements",
    columns: [
      ["requirement_code", "Requisito"],
      ["title", "Título"],
      ["requirement_type", "Tipo"],
      ["mandatory", "Obligatorio"],
      ["package_id", "Paquete"],
    ],
    create: {
      name: "Crear requisito de completitud",
      duty: "completion.prepare",
      spec: {
        fields: [
          code("requirement_code"),
          title,
          ...target("/packages"),
          id("item_id", "Ítem de completitud", "/items", false),
          catalog("requirement_type", "Tipo de requisito", "completion_requirement_types"),
          field("acceptance_criterion", "Criterio de aceptación", "notes", true),
          {
            key: "evidence_kind",
            label: "Tipo de evidencia",
            choices: ["SOURCE", "CHECK_SHEET", "DOCUMENT", "ATTESTATION"],
            required: true,
          },
          doc("document_reference", "Documento del requisito", false, false),
          field("quantity", "Cantidad", "decimal"),
          field("uom", "Unidad"),
          bool("mandatory", "Requisito obligatorio"),
          field("responsible_role", "Rol responsable", undefined, true),
          field("sequence", "Secuencia", "integer", true),
        ],
        pins: [{ key: "source_reference", label: "Fuente del requisito", types: [...sources, ...localSources] }],
      },
    },
  },
  "Check Sheet Templates": {
    path: "/check-sheets",
    columns: [["code", "Plantilla"], ["revision", "Revisión"], ...commonColumns],
    create: {
      name: "Crear plantilla de check sheet",
      duty: "completion.prepare",
      spec: {
        fields: [...definition(), catalog("sheet_type", "Tipo de check sheet", "check_sheet_types")],
        groups: [
          {
            key: "items",
            label: "Punto de checklist",
            required: true,
            fields: [
              code(),
              field("label", "Descripción del punto", undefined, true),
              {
                key: "response_type",
                label: "Tipo de respuesta",
                choices: ["PASS_FAIL", "BOOLEAN", "NUMERIC", "TEXT"],
                required: true,
              },
              bool("required", "Obligatorio"),
              bool("evidence_required", "Requiere evidencia"),
              field("uom", "Unidad"),
              field("lower_limit", "Límite inferior", "decimal"),
              field("upper_limit", "Límite superior", "decimal"),
            ],
          },
        ],
      },
    },
    actions: defActions("completion.prepare"),
  },
  "Check Sheets": {
    path: "/check-sheet-executions",
    columns: [
      ["execution_code", "Ejecución"],
      ["template_id", "Plantilla"],
      ["package_id", "Paquete"],
      ["status", "Estado"],
      ["version", "Versión"],
    ],
    create: {
      name: "Registrar ejecución de check sheet",
      duty: "completion.prepare",
      spec: {
        fields: [
          code("execution_code"),
          ...target("/packages"),
          when("executed_at", "Momento real de ejecución"),
          doc(),
          id("supersedes_id", "Ejecución anterior ID", undefined, false),
        ],
        checkSheet: true,
        idLists: [{ key: "requirement_ids", label: "Requisitos cubiertos IDs separados por coma" }],
        pins: [sourceRefs()],
      },
    },
    actions: [
      { name: "Preparar check sheet", duty: "completion.prepare", states: ["DRAFT"], action: "ready" },
      { name: "Iniciar check sheet", duty: "completion.prepare", states: ["READY"], action: "start" },
      { name: "Presentar check sheet", duty: "completion.prepare", states: ["IN_PROGRESS"], action: "submit" },
      { name: "Verificar check sheet", duty: "completion.verify", states: ["SUBMITTED"], action: "verify" },
      { name: "Aceptar check sheet", duty: "completion.verify", states: ["VERIFIED"], action: "accept" },
      { name: "Rechazar check sheet", duty: "completion.verify", states: ["SUBMITTED", "VERIFIED"], action: "reject" },
    ],
  },
  Punch: {
    path: "/punch",
    columns: [
      ["punch_code", "Punch"],
      ["title", "Título"],
      ["category", "Categoría"],
      ["status", "Estado"],
      ["due_date", "Vencimiento"],
    ],
    create: {
      name: "Registrar punch de completitud",
      duty: "completion.prepare",
      spec: {
        fields: [
          code("punch_code"),
          title,
          { ...description, required: true },
          ...target("/packages", false),
          catalog("category", "Categoría de punch", "punch_categories"),
          id("responsible_user_id", "Responsable usuario ID"),
          field("due_date", "Vencimiento", "date"),
          doc(),
        ],
        pins: [
          { key: "quality_reference", label: "Vínculo Quality opcional", types: ["QUALITY_PUNCH", "QUALITY_NCR"] },
        ],
      },
    },
    actions: [
      { name: "Iniciar corrección de punch", duty: "completion.prepare", states: ["OPEN"], action: "start" },
      {
        name: "Completar punch",
        duty: "completion.prepare",
        states: ["IN_PROGRESS"],
        action: "complete",
        spec: { fields: [doc()] },
      },
      {
        name: "Cerrar punch",
        duty: "completion.verify",
        states: ["READY_FOR_VERIFICATION"],
        action: "close",
        spec: {
          fields: [doc()],
          pins: [
            {
              key: "verification_reference",
              label: "Evidencia de verificación",
              types: [...sources, ...localSources],
              required: true,
            },
          ],
        },
      },
    ],
  },
  "Mechanical Completion": {
    path: "/mechanical-completion",
    stream: true,
    columns: [
      ["certificate_code", "Certificado MC"],
      ["system_id", "Sistema"],
      ["effective_at", "Fecha efectiva"],
      ["version", "Versión"],
    ],
    create: {
      name: "Emitir Mechanical Completion",
      duty: "mc.approve",
      spec: certificateSpec("certificate_code", "/packages"),
    },
  },
  "Pre-Commissioning Packages": {
    path: "/precommissioning-packages",
    stream: true,
    columns: [["code", "Paquete"], ...commonColumns],
    create: {
      name: "Crear paquete de precommissioning",
      duty: "commissioning.prepare",
      spec: {
        fields: [
          ...commissioningPackageFields(),
          id("mechanical_completion_id", "Certificado Mechanical Completion", "/mechanical-completion"),
        ],
        pins: [sourceRefs()],
        groups: [prerequisites],
        catalogs: [
          {
            key: "activity_types",
            label: "Actividades obligatorias",
            catalog: "precommissioning_activity_types",
            required: true,
          },
        ],
      },
    },
    actions: commissioningActions,
  },
  "Pre-Commissioning Procedures": {
    path: "/precommissioning-procedures",
    stream: true,
    columns: [["code", "Procedimiento"], ["activity_type", "Actividad"], ...commonColumns],
    create: {
      name: "Crear procedimiento de precommissioning",
      duty: "commissioning.prepare",
      spec: {
        fields: [
          ...procedureFields("/precommissioning-packages"),
          catalog("activity_type", "Actividad", "precommissioning_activity_types"),
        ],
        groups: [steps, criteria],
        pins: [
          {
            ...sourceRefs("engineering_references", "Referencias Engineering", true),
            types: ["IFC_RELEASE", "ENGINEERING_REVISION", "ENGINEERING_DESIGN_PACKAGE", "ENGINEERING_REVIEW"],
          },
          { ...sourceRefs("instrument_references", "Instrumentos"), types: ["FIELD_EQUIPMENT_REFERENCE"] },
        ],
      },
    },
    actions: commissioningActions,
  },
  "Pre-Commissioning Executions": {
    path: "/precommissioning-executions",
    columns: [
      ["code", "Ejecución"],
      ["procedure_id", "Procedimiento"],
      ["status", "Estado"],
      ["planned_for", "Previsto"],
      ["version", "Versión"],
    ],
    create: {
      name: "Planificar ejecución de precommissioning",
      duty: "commissioning.execute",
      spec: executionSpec("/precommissioning-procedures"),
    },
    actions: executionActions("/precommissioning-procedures"),
  },
  RFC: {
    path: "/rfc",
    stream: true,
    columns: [
      ["code", "Certificado RFC"],
      ["system_id", "Sistema"],
      ["package_id", "Paquete"],
      ["effective_at", "Fecha efectiva"],
      ["version", "Versión"],
    ],
    create: {
      name: "Emitir Ready for Commissioning",
      duty: "rfc.approve",
      spec: certificateSpec("code", "/precommissioning-packages"),
    },
  },
  "Commissioning Packages": {
    path: "/commissioning-packages",
    stream: true,
    columns: [["code", "Paquete"], ...commonColumns],
    create: {
      name: "Crear paquete de commissioning",
      duty: "commissioning.prepare",
      spec: {
        fields: [
          ...commissioningPackageFields(),
          id("rfc_id", "Certificado RFC", "/rfc"),
          field("scope", "Alcance del commissioning", "notes", true),
        ],
        groups: [
          prerequisites,
          {
            key: "system_targets",
            label: "Sistema incluido",
            required: true,
            fields: [...target(), id("rfc_id", "RFC del sistema adicional", undefined, false)],
          },
        ],
        pins: [sourceRefs()],
      },
    },
    actions: commissioningActions,
  },
  "Commissioning Procedures": {
    path: "/commissioning-procedures",
    stream: true,
    columns: [["code", "Procedimiento"], ["procedure_type", "Tipo"], ...commonColumns],
    create: {
      name: "Crear procedimiento de commissioning",
      duty: "commissioning.prepare",
      spec: {
        fields: [
          ...procedureFields("/commissioning-packages"),
          catalog("procedure_type", "Tipo de procedimiento", "commissioning_procedure_types"),
        ],
        groups: [steps, criteria],
        pins: [
          {
            ...sourceRefs("engineering_references", "Referencias Engineering", true),
            types: ["IFC_RELEASE", "ENGINEERING_REVISION", "ENGINEERING_DESIGN_PACKAGE", "ENGINEERING_REVIEW"],
          },
          { ...sourceRefs("instrument_references", "Instrumentos"), types: ["FIELD_EQUIPMENT_REFERENCE"] },
        ],
      },
    },
    actions: commissioningActions,
  },
  "Commissioning Executions": {
    path: "/commissioning-executions",
    columns: [
      ["code", "Ejecución"],
      ["procedure_id", "Procedimiento"],
      ["status", "Estado"],
      ["planned_for", "Previsto"],
      ["version", "Versión"],
    ],
    create: {
      name: "Planificar ejecución de commissioning",
      duty: "commissioning.execute",
      spec: executionSpec("/commissioning-procedures"),
    },
    actions: executionActions("/commissioning-procedures"),
  },
  "Functional Tests": {
    path: "/tests",
    stream: true,
    columns: [["code", "Prueba"], ["test_kind", "Tipo"], ...commonColumns],
    create: {
      name: "Definir prueba de commissioning",
      duty: "commissioning.prepare",
      spec: {
        fields: [
          code(),
          title,
          id("package_id", "Paquete de commissioning", "/commissioning-packages"),
          id("procedure_id", "Procedimiento aprobado", "/commissioning-procedures"),
          catalog("test_kind", "Tipo de prueba", "test_types"),
          bool("mandatory", "Prueba obligatoria"),
          doc(),
          id("supersedes_id", "Prueba anterior ID", undefined, false),
        ],
        groups: [criteria],
      },
    },
    actions: commissioningActions,
  },
  "Functional Test Executions": {
    path: "/test-executions",
    columns: [
      ["code", "Ejecución"],
      ["test_id", "Prueba"],
      ["status", "Estado"],
      ["planned_for", "Previsto"],
      ["version", "Versión"],
    ],
    create: {
      name: "Planificar ejecución de prueba",
      duty: "commissioning.execute",
      spec: executionSpec("/commissioning-procedures", true),
    },
    actions: executionActions("/tests", "test_id"),
  },
  Events: {
    path: "/events",
    columns: [
      ["code", "Evento"],
      ["event_type", "Tipo"],
      ["title", "Título"],
      ["observed_at", "Observado"],
    ],
    create: {
      name: "Registrar evento de commissioning",
      duty: "commissioning.execute",
      spec: {
        fields: [
          code(),
          title,
          { ...description, required: true },
          ...target("/commissioning-packages", false),
          catalog("event_type", "Tipo de evento", "commissioning_event_types"),
          when("observed_at", "Momento observado"),
          doc(),
        ],
        pins: [sourceRefs()],
      },
    },
  },
  Deficiencies: {
    path: "/deficiencies",
    columns: [
      ["code", "Deficiencia"],
      ["title", "Título"],
      ["blocking", "Bloqueante"],
      ["status", "Estado"],
      ["due_date", "Vencimiento"],
    ],
    create: {
      name: "Registrar deficiencia de commissioning",
      duty: "commissioning.execute",
      spec: {
        fields: [
          code(),
          title,
          { ...description, required: true },
          ...target("/commissioning-packages", false),
          id("event_id", "Evento asociado", "/events", false),
          catalog("deficiency_type", "Tipo de deficiencia", "deficiency_types"),
          bool("blocking", "Bloqueante"),
          id("responsible_user_id", "Responsable usuario ID"),
          date("due_date", "Vencimiento"),
          doc(),
        ],
        pins: [sourceRefs()],
      },
    },
    actions: [
      { name: "Iniciar corrección", duty: "commissioning.execute", states: ["OPEN"], action: "start" },
      {
        name: "Completar deficiencia",
        duty: "commissioning.execute",
        states: ["IN_PROGRESS"],
        action: "complete",
        spec: { fields: [doc()] },
      },
      {
        name: "Verificar deficiencia",
        duty: "commissioning.verify",
        states: ["READY_FOR_VERIFICATION"],
        action: "verify",
        spec: {
          fields: [doc()],
          pins: [
            { key: "verification_reference", label: "Verificación funcional", types: localSources, required: true },
          ],
        },
      },
    ],
  },
  RFSU: {
    path: "/rfsu",
    stream: true,
    columns: [
      ["code", "Certificado RFSU"],
      ["system_id", "Sistema"],
      ["package_id", "Paquete"],
      ["effective_at", "Fecha efectiva"],
      ["version", "Versión"],
    ],
    create: {
      name: "Emitir Ready for Start-Up",
      duty: "rfsu.approve",
      spec: certificateSpec("code", "/commissioning-packages"),
    },
  },
  "Energization Authorizations": {
    path: "/energization-authorizations",
    stream: true,
    columns: [
      ["code", "Autorización"],
      ["rfc_id", "RFC"],
      ["effective_at", "Vigente desde"],
      ["expires_at", "Vence"],
      ["version", "Versión"],
    ],
    create: {
      name: "Autorizar energización",
      duty: "energization.authorize",
      spec: {
        fields: [
          code(),
          id("rfc_id", "Certificado RFC", "/rfc"),
          when(),
          when("expires_at", "Vencimiento de autorización"),
          field("operating_mode", "Modo de operación", undefined, true),
          doc("safety_reference", "Requisito de seguridad", false),
          doc("permit_reference", "Permiso", false),
          doc("isolation_reference", "Aislamiento", false),
          doc(),
          id("supersedes_id", "Autorización anterior ID", undefined, false),
        ],
      },
    },
  },
  "Energization Events": {
    path: "/energization-events",
    columns: [
      ["code", "Evento"],
      ["authorization_id", "Autorización"],
      ["actual_at", "Momento real"],
      ["operating_mode", "Modo"],
    ],
    create: {
      name: "Registrar energización física",
      duty: "energization.record",
      spec: {
        fields: [
          code(),
          id("authorization_id", "Autorización de energización", "/energization-authorizations"),
          when("actual_at", "Momento real"),
          field("operating_mode", "Modo de operación", undefined, true),
          field("initial_conditions", "Condiciones iniciales", "notes", true),
          doc(),
        ],
      },
    },
  },
  "Start-Up": {
    path: "/startup",
    columns: [
      ["code", "Evento"],
      ["rfsu_id", "RFSU"],
      ["actual_at", "Momento real"],
      ["operating_mode", "Modo"],
    ],
    create: {
      name: "Registrar arranque físico",
      duty: "startup.record",
      spec: {
        fields: [
          code(),
          id("rfsu_id", "Certificado RFSU", "/rfsu"),
          when("actual_at", "Momento real"),
          field("operating_mode", "Modo de operación", undefined, true),
          field("initial_conditions", "Condiciones iniciales", "notes", true),
          doc(),
        ],
      },
    },
  },
  "Turnover Packages": {
    path: "/turnover-packages",
    stream: true,
    columns: [["package_code", "Paquete"], ["rfsu_id", "RFSU"], ...commonColumns],
    create: {
      name: "Preparar paquete de turnover",
      duty: "turnover.prepare",
      spec: {
        fields: [
          ...definition("package_code"),
          ...target(),
          id("rfsu_id", "Certificado RFSU", "/rfsu"),
          bool("as_built_required", "Requiere As Built"),
          field("planned_date", "Entrega prevista", "date"),
          id("supersedes_id", "Paquete anterior ID", undefined, false),
        ],
        catalogs: [
          {
            key: "required_document_types",
            label: "Documentos obligatorios del dossier",
            catalog: "turnover_document_types",
            required: true,
          },
        ],
      },
    },
    actions: [
      { name: "Presentar paquete turnover", duty: "turnover.prepare", states: ["DRAFT"], action: "submit" },
      { name: "Aprobar paquete turnover", duty: "turnover.accept", states: ["SUBMITTED"], action: "approve" },
    ],
  },
  "Turnover Dossiers": {
    path: "/dossiers",
    columns: [
      ["dossier_code", "Dossier"],
      ["package_id", "Paquete"],
      ["status", "Estado"],
      ["version", "Versión"],
    ],
    create: {
      name: "Preparar dossier de turnover",
      duty: "turnover.prepare",
      spec: {
        fields: [
          code("dossier_code"),
          id("package_id", "Paquete de turnover", "/turnover-packages"),
          id("supersedes_id", "Dossier anterior ID", undefined, false),
        ],
        groups: [
          {
            key: "document_entries",
            label: "Entrada documental",
            required: true,
            fields: [
              catalog("document_type", "Tipo documental", "turnover_document_types"),
              doc("document_reference", "Documento CDE", false),
              field("description", "Descripción del documento", "notes", true),
              {
                key: "source_reference",
                label: "Fuente opcional del documento",
                kind: "pin",
                sourceTypes: [...sources, ...localSources],
              },
            ],
          },
        ],
        pins: [sourceRefs()],
      },
    },
    actions: [
      { name: "Presentar dossier", duty: "turnover.prepare", states: ["DRAFT"], action: "submit" },
      { name: "Verificar dossier", duty: "turnover.accept", states: ["SUBMITTED"], action: "verify" },
      { name: "Rechazar dossier", duty: "turnover.accept", states: ["SUBMITTED"], action: "reject" },
    ],
  },
  Handover: {
    path: "/turnover-acceptances",
    stream: true,
    columns: [
      ["acceptance_code", "Entrega"],
      ["package_id", "Paquete"],
      ["from_party", "Parte que entrega"],
      ["to_party", "Recibe"],
      ["effective_at", "Fecha"],
    ],
    create: {
      name: "Aceptar entrega formal",
      duty: "turnover.accept",
      spec: {
        fields: [
          code("acceptance_code"),
          id("package_id", "Paquete de turnover", "/turnover-packages"),
          id("dossier_id", "Dossier verificado", "/dossiers"),
          when(),
          field("from_party", "Parte que entrega", undefined, true),
          field("to_party", "Parte que recibe", undefined, true),
          field("conditions", "Condiciones de entrega", "notes", true),
          doc(),
          id("supersedes_id", "Aceptación anterior ID", undefined, false),
        ],
        idLists: [{ key: "open_punch_ids", label: "Punch abiertos aceptados IDs separados por coma" }],
      },
    },
  },
  "Vendor Documents": {
    path: "/vendor-document-requirements",
    columns: [
      ["requirement_code", "Requisito"],
      ["document_type", "Tipo"],
      ["package_id", "Paquete"],
      ["mandatory", "Obligatorio"],
    ],
    create: {
      name: "Vincular documento del proveedor",
      duty: "turnover.prepare",
      spec: {
        fields: [
          code("requirement_code"),
          id("package_id", "Paquete de turnover", "/turnover-packages"),
          { ...description, required: true },
          catalog("document_type", "Tipo documental", "turnover_document_types"),
          doc("document_reference", "Documento del proveedor CDE", false),
          bool("mandatory", "Documento obligatorio"),
        ],
        pins: [
          {
            key: "procurement_reference",
            label: "Referencia Procurement",
            types: ["PROCUREMENT_PO", "MATERIAL_ITEM", "MATERIAL_RECEIPT_LINE", "MATERIAL_ALLOCATION"],
            required: true,
          },
        ],
      },
    },
  },
};

export const completionTabs = [
  "Systems Dashboard",
  "Systemization",
  "Systems Register",
  "Subsystems",
  "Boundaries",
  "Scope and Package Mappings",
  "Completion Packages",
  "Completion Items",
  "Completion Requirements",
  "Check Sheet Templates",
  "Check Sheets",
  "Punch",
  "Mechanical Completion",
  "Turnover Packages",
  "Turnover Dossiers",
  "Vendor Documents",
  "Handover",
  "Readiness",
  "Look-Ahead",
  "Trace",
  "History",
];
export const commissioningTabs = [
  "Commissioning Dashboard",
  "Pre-Commissioning Packages",
  "Pre-Commissioning Procedures",
  "Pre-Commissioning Executions",
  "RFC",
  "Commissioning Packages",
  "Commissioning Procedures",
  "Commissioning Executions",
  "Functional Tests",
  "Functional Test Executions",
  "Events",
  "Deficiencies",
  "RFSU",
  "Energization Authorizations",
  "Energization Events",
  "Start-Up",
  "Turnover Packages",
  "Turnover Dossiers",
  "Handover",
  "Readiness",
  "Look-Ahead",
  "Trace",
  "History",
];

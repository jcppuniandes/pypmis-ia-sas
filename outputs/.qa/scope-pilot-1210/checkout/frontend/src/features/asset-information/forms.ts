import type { FieldSpec } from "../field-operations/formValues";
import type { FormSpec } from "../systems-completion/CompletionForm";
import { isRow, rows, text, type Row } from "./api";

export type Action = {
  name: string;
  path: string;
  duty: string;
  states: string[];
  spec: FormSpec;
  method?: "PUT" | "POST";
};
export type Entity = {
  path: string;
  columns: [string, string][];
  create?: { name: string; duty: string; spec: FormSpec };
  actions?: Action[];
  foundation?: boolean;
  detail?: boolean;
};
const f = (key: string, label: string, extra: Partial<FieldSpec> = {}): FieldSpec => ({ key, label, ...extra });
const id = (key: string, label: string, collection?: string, required = false) =>
  f(key, label, { kind: "id", collection, required });
const notes = (key: string, label: string, required = false) => f(key, label, { kind: "notes", required });
const date = (key: string, label: string, required = false) => f(key, label, { kind: "date", required });
const datetime = (key: string, label: string, required = true) => f(key, label, { kind: "datetime", required });
const decimal = (key: string, label: string, required = true) => f(key, label, { kind: "decimal", required });
const bool = (key: string, label: string, initial = "true") => f(key, label, { kind: "boolean", initial });
const doc = (key = "document_references", label = "Documentos CDE", required = false, multiple = true) =>
  f(key, label, { kind: "document", required, multiple });
const basic = [f("code", "Código", { required: true }), notes("description", "Descripción", true)];
const subject = [
  f("_subject_kind", "Sujeto de preparación", {
    choices: ["CANDIDATE", "ASSET"],
    initial: "CANDIDATE",
    required: true,
  }),
  { ...id("candidate_id", "Candidato", "/candidates", true), when: { key: "_subject_kind", values: ["CANDIDATE"] } },
  { ...id("asset_id", "Activo", "/assets", true), when: { key: "_subject_kind", values: ["ASSET"] } },
];
const applicability = {
  key: "applicability",
  label: "Aplicabilidad canónica",
  single: true,
  fields: [id("scope_item_id", "Scope ID"), id("system_id", "Sistema ID"), id("subsystem_id", "Subsistema ID")],
};
const foundation = (fields: FieldSpec[], extra: FormSpec = {}): FormSpec => ({
  fields: [
    ...subject,
    ...basic,
    datetime("effective_from", "Vigente desde"),
    datetime("effective_to", "Vigente hasta", false),
    id("supersedes_id", "Sucesor de registro ID"),
    ...fields,
  ],
  groups: [applicability, ...(extra.groups ?? [])],
  ...extra,
  ...(extra.groups ? { groups: [applicability, ...extra.groups] } : {}),
});
const columns: [string, string][] = [
  ["code", "Código"],
  ["description", "Descripción"],
  ["status", "Estado"],
  ["version", "Versión"],
];
const prepare = (path: string, name: string, duty: string, spec: FormSpec, extra: Partial<Entity> = {}): Entity => ({
  path,
  columns,
  create: { name, duty, spec },
  ...extra,
});
const approve = (name: string, duty: string, path = "/{id}/approve"): Action => ({
  name,
  duty,
  path,
  states: ["DRAFT"],
  spec: {},
});
const maintenanceActions: Action[] = [
  approve("Aprobar definición independiente", "maintenance.approve", "/{id}/actions"),
];
export const mappingSourceKinds: Record<string, string[]> = {
  ENGINEERING: ["ENGINEERING_MAPPING", "ENGINEERING_REVISION", "IFC_RELEASE", "SCOPE_BIM_OBJECT"],
  PROCUREMENT: ["MATERIAL_ITEM", "MATERIAL_REQUIREMENT", "PROCUREMENT_PO"],
  SYSTEM: ["SYSTEM_TARGET", "SUBSYSTEM"],
  TURNOVER: ["TURNOVER_ACCEPTANCE"],
  TAG: ["SCOPE_BIM_OBJECT", "FIELD_EQUIPMENT_REFERENCE", "MATERIAL_ITEM"],
  SCOPE: ["SCOPE"],
};
export const sourceKinds = [
  "ENGINEERING_REVISION",
  "ENGINEERING_MAPPING",
  "IFC_RELEASE",
  "MATERIAL_ITEM",
  "MATERIAL_REQUIREMENT",
  "FIELD_EQUIPMENT_REFERENCE",
  "SCOPE_BIM_OBJECT",
  "SCOPE",
  "PLAN",
  "TURNOVER_ACCEPTANCE",
  "STARTUP_RECORD",
  "PROCUREMENT_VENDOR",
  "PROCUREMENT_PO",
  "SYSTEM_TARGET",
  "SUBSYSTEM",
];
export const entities: Record<string, Entity> = {
  "Functional Locations": prepare(
    "/functional-locations",
    "Preparar ubicación funcional",
    "location.prepare",
    {
      fields: [
        f("location_code", "Código de ubicación", { required: true }),
        f("title", "Título de ubicación", { required: true }),
        f("location_type", "Tipo de ubicación", { catalog: "functional_location_types" }),
        notes("description", "Descripción"),
        id("parent_location_id", "Ubicación padre", "/functional-locations"),
        id("facility_workspace_id", "Facility canónica ID", "/reference-targets?target_kind=FACILITY"),
        id("geographic_workspace_id", "Workspace geográfico ID", "/reference-targets?target_kind=GEOGRAPHIC_WORKSPACE"),
        f("discipline", "Disciplina", { initial: "GENERAL" }),
        f("area", "Área"),
        id("system_id", "Sistema ID"),
        id("subsystem_id", "Subsistema ID"),
        id("scope_id", "Scope ID"),
        datetime("effective_at", "Fecha efectiva"),
        doc(),
      ],
    },
    {
      columns: [
        ["location_code", "Código"],
        ["title", "Título"],
        ["status", "Estado"],
        ["version", "Versión"],
      ],
      actions: [
        {
          name: "Preparar revisión de ubicación",
          duty: "location.prepare",
          path: "/{id}/revisions",
          states: ["APPROVED"],
          spec: {
            fields: [
              f("location_code", "Código de ubicación", { required: true }),
              f("title", "Título de ubicación", { required: true }),
              f("location_type", "Tipo de ubicación", { catalog: "functional_location_types" }),
              notes("description", "Descripción"),
              id("parent_location_id", "Ubicación padre", "/functional-locations"),
              id("facility_workspace_id", "Facility canónica ID", "/reference-targets?target_kind=FACILITY"),
              id(
                "geographic_workspace_id",
                "Workspace geográfico ID",
                "/reference-targets?target_kind=GEOGRAPHIC_WORKSPACE"
              ),
              f("discipline", "Disciplina", { initial: "GENERAL" }),
              f("area", "Área"),
              id("system_id", "Sistema ID"),
              id("subsystem_id", "Subsistema ID"),
              id("scope_id", "Scope ID"),
              datetime("effective_at", "Fecha efectiva"),
              doc(),
            ],
          },
        },
      ],
    }
  ),
  "Location Versions": {
    path: "/functional-location-versions",
    columns: [
      ["functional_location_id", "Ubicación ID"],
      ["revision", "Revisión"],
      ["status", "Estado"],
      ["version", "Versión"],
    ],
    actions: [approve("Aprobar ubicación independiente", "location.approve")],
  },
  "Asset Candidates": prepare(
    "/candidates",
    "Preparar candidato",
    "candidate.prepare",
    {
      fields: [
        f("candidate_code", "Código del candidato", { required: true }),
        f("asset_code", "Código futuro del activo", { required: true }),
        f("title", "Título del candidato", { required: true }),
        id("asset_class_id", "Clase publicada", "/reference-targets?target_kind=ASSET_CLASS", true),
        id("functional_location_id", "Ubicación funcional aprobada", "/functional-locations", true),
        id("parent_asset_id", "Activo padre", "/assets"),
        f("manufacturer", "Fabricante de referencia"),
        f("model", "Modelo"),
        f("serial_number", "Número de serie"),
        id("scope_id", "Scope aprobado ID", "/reference-targets?target_kind=SCOPE", true),
        id("system_id", "Sistema aprobado ID", undefined, true),
        id("subsystem_id", "Subsistema ID"),
        id("successor_of_asset_id", "Activo antecesor", "/assets"),
        id("supersedes_candidate_id", "Candidato antecesor", "/candidates"),
        doc(),
      ],
      pins: [
        {
          key: "turnover_acceptance_reference",
          label: "Turnover aceptado",
          types: ["TURNOVER_ACCEPTANCE"],
          required: true,
        },
        {
          key: "source_references",
          label: "Fuentes canónicas del candidato",
          types: sourceKinds,
          multiple: true,
          required: true,
        },
      ],
    },
    {
      columns: [
        ["candidate_code", "Candidato"],
        ["asset_code", "Activo propuesto"],
        ["title", "Título"],
        ["status", "Estado"],
        ["version", "Versión"],
      ],
      actions: [
        {
          name: "Someter candidato",
          duty: "candidate.prepare",
          path: "/{id}/actions",
          states: ["DRAFT"],
          spec: { body: { action: "submit" } },
        },
        {
          name: "Validar candidato",
          duty: "candidate.prepare",
          path: "/{id}/actions",
          states: ["SUBMITTED"],
          spec: { body: { action: "validate" } },
        },
        {
          name: "Activar activo por decisión explícita",
          duty: "asset.activate",
          path: "/{id}/activate",
          states: ["VALIDATED"],
          spec: {
            fields: [
              id("assessment_id", "Evaluación de activo READY", "/asset-readiness-assessments", true),
              datetime("effective_at", "Fecha efectiva de activación"),
            ],
          },
        },
      ],
    }
  ),
  "Asset Register": {
    path: "/assets",
    columns: [
      ["asset_code", "Activo"],
      ["title", "Título"],
      ["functional_location_id", "Ubicación ID"],
      ["status", "Estado"],
      ["version", "Versión"],
    ],
  },
  "Source Mappings": prepare(
    "/source-mappings",
    "Vincular fuente exacta",
    "candidate.prepare",
    {
      fields: [
        id("candidate_id", "Candidato", "/candidates", true),
        f("mapping_code", "Código del vínculo", { required: true }),
        f("relationship", "Relación de autoridad", {
          choices: Object.keys(mappingSourceKinds),
          required: true,
        }),
        doc(),
      ],
      pins: [{ key: "source_reference", label: "Fuente del vínculo", types: sourceKinds, required: true }],
    },
    {
      columns: [
        ["candidate_id", "Candidato"],
        ["mapping_code", "Código"],
        ["relationship", "Relación"],
        ["version", "Versión"],
      ],
    }
  ),
  "Technical Data": prepare(
    "/technical-data",
    "Proponer datos técnicos",
    "technical.prepare",
    {
      fields: [
        id("candidate_id", "Candidato", "/candidates", true),
        f("data_code", "Código de datos", { required: true }),
        id("supersedes_id", "Datos técnicos antecesores ID"),
        doc(),
      ],
      pins: [
        {
          key: "source_reference",
          label: "Fuente técnica",
          types: ["ENGINEERING_REVISION", "MATERIAL_ITEM", "IFC_RELEASE"],
        },
      ],
      groups: [
        {
          key: "attributes",
          label: "Atributo propuesto",
          required: true,
          fields: [
            f("attribute_code", "Código de atributo", { required: true }),
            f("_value_type", "Tipo de valor", {
              choices: [
                "TEXT",
                "INTEGER",
                "DECIMAL",
                "DATE",
                "BOOLEAN",
                "ENUM",
                "UNIT_NUMERIC",
                "REFERENCE",
                "DOCUMENT_REFERENCE",
              ],
              initial: "TEXT",
              required: true,
            }),
            f("value", "Valor"),
            f("unit_code", "Unidad canónica"),
            date("effective_date", "Fecha de valor"),
            { key: "_reference", label: "Valor referencia", kind: "pin", sourceTypes: sourceKinds },
            doc("_document", "Valor documento CDE", false, false),
          ],
        },
      ],
    },
    {
      columns: [
        ["candidate_id", "Candidato"],
        ["data_code", "Código"],
        ["status", "Estado"],
        ["version", "Versión"],
      ],
      actions: [
        {
          name: "Adoptar datos técnicos",
          duty: "technical.adopt",
          path: "/{id}/adopt",
          states: ["PROPOSED"],
          spec: {},
        },
      ],
    }
  ),
  "Data Conflicts": {
    path: "/data-conflicts",
    columns: [
      ["candidate_id", "Candidato"],
      ["attribute_code", "Atributo"],
      ["status", "Estado"],
      ["version", "Versión"],
    ],
    actions: [
      {
        name: "Resolver conflicto explícitamente",
        duty: "conflict.resolve",
        path: "/{id}/resolve",
        states: ["OPEN"],
        spec: {
          fields: [
            f("resolution", "Decisión sobre el conflicto", {
              choices: ["KEEP_EXISTING", "ADOPT_PROPOSED"],
              required: true,
            }),
          ],
        },
      },
    ],
  },
  "Attribute Values": {
    path: "/attribute-values",
    columns: [
      ["technical_data_id", "Datos técnicos ID"],
      ["attribute_code", "Atributo"],
      ["data_type", "Tipo"],
      ["value_json", "Valor técnico"],
      ["unit_code", "UOM"],
    ],
  },
  "Asset Versions": {
    path: "/asset-versions",
    columns: [
      ["asset_id", "Activo ID"],
      ["candidate_id", "Candidato adoptado ID"],
      ["effective_at", "Vigente desde"],
      ["version", "Versión"],
    ],
  },
  Criticality: prepare(
    "/criticality-assessments",
    "Evaluar criticidad",
    "criticality.prepare",
    {
      fields: [
        id("candidate_id", "Candidato", "/candidates", true),
        f("assessment_code", "Código de criticidad", { required: true }),
        id("supersedes_id", "Evaluación antecesora ID"),
        doc("document_references", "Evidencia de criticidad", true),
      ],
      groups: [
        {
          key: "scores",
          label: "Criterio de criticidad",
          required: true,
          fields: [f("criterion_code", "Código administrado", { required: true }), decimal("score", "Puntuación")],
        },
      ],
    },
    {
      columns: [
        ["candidate_id", "Candidato"],
        ["assessment_code", "Código"],
        ["status", "Estado"],
        ["version", "Versión"],
      ],
      actions: [approve("Aprobar criticidad independiente", "criticality.approve")],
    }
  ),
  "Document Requirements": prepare(
    "/document-requirements",
    "Definir requisito documental",
    "documents.prepare",
    foundation([
      f("category", "Categoría documental", { catalog: "document_categories", required: true }),
      bool("mandatory", "Obligatorio"),
    ]),
    { foundation: true }
  ),
  Documents: prepare(
    "/documents",
    "Vincular documento CDE",
    "documents.prepare",
    foundation(
      [
        id("requirement_id", "Requisito documental", "/document-requirements", true),
        doc("document_reference", "Documento CDE exacto", true, false),
      ],
      {
        pins: [
          {
            key: "engineering_reference",
            label: "Revisión Engineering para AS_BUILT",
            types: ["ENGINEERING_REVISION"],
          },
        ],
      }
    ),
    { foundation: true }
  ),
  Warranties: prepare(
    "/warranties",
    "Preparar garantía",
    "warranty.prepare",
    foundation(
      [
        id("vendor_id", "Proveedor canónico ID", "/reference-targets?target_kind=PROCUREMENT_VENDOR", true),
        f("start_basis", "Base del inicio", { catalog: "warranty_start_bases", required: true }),
        date("start_date", "Inicio explícito (sólo EXPLICIT_DATE)"),
        date("end_date", "Fin de garantía"),
        f("duration_days", "Duración días", { kind: "integer" }),
        notes("terms", "Términos", true),
        doc("document_references", "Garantía CDE", true),
      ],
      {
        pins: [
          {
            key: "start_reference",
            label: "Evento nativo de inicio",
            types: ["TURNOVER_ACCEPTANCE", "RFSU", "STARTUP_RECORD", "CONTRACT_ACCEPTANCE"],
          },
        ],
      }
    ),
    { foundation: true }
  ),
  "Spare Requirements": prepare(
    "/spare-requirements",
    "Definir repuesto recomendado",
    "spares.prepare",
    foundation([
      f("part_number", "Número de parte", { required: true }),
      f("spare_type", "Tipo de repuesto", { catalog: "spare_types", required: true }),
      bool("critical", "Repuesto crítico", "false"),
      decimal("recommended_quantity", "Cantidad recomendada"),
      f("uom", "UOM canónica", { required: true }),
      doc("technical_references", "Referencia técnica CDE", true),
    ]),
    { foundation: true }
  ),
  Spares: prepare(
    "/spares",
    "Vincular material de repuesto",
    "spares.prepare",
    foundation([
      id("requirement_id", "Requisito de repuesto", "/spare-requirements", true),
      id("material_item_id", "Material nativo ID", "/reference-targets?target_kind=MATERIAL_ITEM", true),
      f("uom", "UOM exacta del material", { required: true }),
    ]),
    { foundation: true }
  ),
  BOM: prepare(
    "/boms",
    "Preparar BOM versionada",
    "spares.prepare",
    foundation([], {
      groups: [
        {
          key: "components",
          label: "Componente BOM",
          required: true,
          fields: [
            id("material_item_id", "Material nativo ID", undefined, true),
            f("part_number", "Número de parte", { required: true }),
            decimal("quantity", "Cantidad técnica"),
            f("uom", "UOM nativa", { required: true }),
          ],
        },
      ],
    }),
    { foundation: true }
  ),
  "Maintenance Strategies": prepare(
    "/maintenance-strategies",
    "Preparar estrategia",
    "maintenance.prepare",
    foundation([f("strategy_code", "Estrategia administrada", { catalog: "maintenance_strategies", required: true })], {
      references: [{ key: "scope_reference", label: "Scope aplicable", kinds: ["SCOPE"] }],
      groups: [
        {
          key: "class_reference",
          label: "Clase publicada opcional",
          single: true,
          fields: [id("class_id", "Clase ID"), id("version", "Versión de clase"), f("source_hash", "Hash de clase")],
        },
      ],
    }),
    { foundation: true, actions: maintenanceActions }
  ),
  "Task Templates": prepare(
    "/maintenance-task-templates",
    "Preparar tarea plantilla",
    "maintenance.prepare",
    foundation([
      id("strategy_id", "Estrategia aprobada", "/maintenance-strategies", true),
      f("frequency_basis", "Base de frecuencia", { catalog: "maintenance_frequency_bases", required: true }),
      decimal("frequency_interval", "Intervalo"),
      f("time_uom", "Unidad de frecuencia", { catalog: "time_units", required: true }),
      f("skill_role_reference", "Rol o competencia", { kind: "id", catalog: "skill_role_references", required: true }),
      decimal("duration", "Duración estimada"),
      f("duration_uom", "Unidad de duración", { catalog: "time_units", required: true }),
      doc("safety_procedure_references", "Procedimiento seguro CDE", true),
    ]),
    { foundation: true, actions: maintenanceActions }
  ),
  "Plan Templates": prepare(
    "/maintenance-plan-templates",
    "Preparar plan plantilla",
    "maintenance.prepare",
    foundation([], {
      groups: [
        {
          key: "task_references",
          label: "Tarea aprobada fijada",
          required: true,
          fields: [
            id("id", "Tarea ID", undefined, true),
            id("version", "Versión de tarea", undefined, true),
            f("source_hash", "Hash de tarea", { required: true }),
          ],
        },
      ],
    }),
    {
      foundation: true,
      actions: [
        ...maintenanceActions,
        {
          name: "Marcar plantilla lista para CMMS",
          duty: "maintenance.approve",
          path: "/{id}/actions",
          states: ["APPROVED"],
          spec: { body: { action: "ready_for_cmms" } },
        },
      ],
    }
  ),
  Meters: prepare(
    "/meters",
    "Preparar metadatos del medidor",
    "maintenance.prepare",
    foundation([
      f("meter_type", "Tipo de medidor", { required: true }),
      f("uom", "UOM canónica", { required: true }),
      f("measurement_basis", "Base de medición (sin lecturas)", { required: true }),
    ]),
    { foundation: true }
  ),
  "Training Requirements": prepare(
    "/training-requirements",
    "Definir capacitación",
    "operations.prepare",
    foundation([
      f("target_role_reference", "Rol objetivo", { kind: "id", catalog: "skill_role_references", required: true }),
      id("vendor_id", "Proveedor ID"),
      date("required_date", "Fecha requerida", true),
      bool("mandatory", "Capacitación obligatoria"),
    ]),
    { foundation: true }
  ),
  Training: prepare(
    "/training",
    "Registrar evidencia de capacitación",
    "operations.prepare",
    foundation([
      id("requirement_id", "Capacitación requerida", "/training-requirements", true),
      f("target_role_reference", "Rol objetivo", { kind: "id", catalog: "skill_role_references", required: true }),
      id("vendor_id", "Proveedor ID"),
      date("completed_date", "Fecha completada", true),
      f("evidence_status", "Estado de evidencia", { catalog: "training_statuses", required: true }),
      doc("document_references", "Evidencia CDE de capacitación", true),
    ]),
    { foundation: true }
  ),
  Procedures: prepare(
    "/procedures",
    "Preparar procedimiento operativo",
    "operations.prepare",
    foundation([
      f("target_role_reference", "Rol objetivo", { kind: "id", catalog: "skill_role_references", required: true }),
      id("vendor_id", "Proveedor ID"),
      date("required_date", "Fecha requerida", true),
      bool("mandatory", "Procedimiento obligatorio"),
      doc("document_references", "Procedimiento CDE", true),
    ]),
    { foundation: true }
  ),
  Staffing: prepare(
    "/staffing-gaps",
    "Preparar capacidad de roles",
    "operations.prepare",
    foundation([
      f("role_reference", "Rol requerido", { kind: "id", catalog: "skill_role_references", required: true }),
      decimal("required_capacity", "Capacidad requerida"),
      decimal("available_capacity", "Capacidad disponible"),
      f("capacity_uom", "Unidad de capacidad", { catalog: "capacity_units", required: true }),
    ]),
    { foundation: true }
  ),
  "Operations Preparation": prepare(
    "/operations-acceptance-preparations",
    "Preparar aceptación operacional",
    "operations.prepare",
    {
      fields: [
        id("asset_id", "Activo ACTIVE", "/assets", true),
        id("assessment_id", "Evaluación operacional READY", "/operations-readiness-assessments", true),
        f("from_party", "Parte que entrega", { required: true }),
        f("to_party", "Parte que recibe", { required: true }),
        datetime("accepted_at", "Fecha de entrega"),
        doc("document_references", "Acta CDE", true),
      ],
      groups: [
        {
          key: "conditions",
          label: "Condición explícita",
          fields: [
            notes("description", "Descripción de condición", true),
            id("responsible_user_id", "Responsable ID", undefined, true),
            datetime("due_at", "Vencimiento"),
            doc("evidence", "Evidencia CDE", true),
          ],
        },
      ],
    },
    {
      columns: [
        ["asset_id", "Activo ID"],
        ["assessment_id", "Evaluación ID"],
        ["version", "Versión"],
      ],
    }
  ),
  "Operations Acceptance": prepare(
    "/operations-acceptances",
    "Aceptar entrega operacional independiente",
    "operations.accept",
    { fields: [id("preparation_id", "Preparación operacional", "/operations-acceptance-preparations", true)] },
    {
      columns: [
        ["asset_id", "Activo ID"],
        ["preparation_id", "Preparación ID"],
        ["accepted_at", "Aceptado"],
        ["version", "Versión"],
      ],
    }
  ),
  "CMMS Packages": prepare(
    "/cmms-packages",
    "Preparar paquete CMMS",
    "cmms.prepare",
    {
      fields: [
        f("code", "Código del paquete", { required: true }),
        f("title", "Título del paquete", { required: true }),
        id("profile_id", "Perfil CMMS publicado", "/reference-targets?target_kind=CMMS_PROFILE", true),
        id("supersedes_id", "Paquete antecesor ID"),
      ],
      idLists: [{ key: "asset_ids", label: "Activos ACTIVE IDs (separados por coma)", required: true }],
    },
    {
      columns: [
        ["code", "Código"],
        ["title", "Título"],
        ["status", "Estado"],
        ["version", "Versión"],
      ],
      actions: [
        {
          name: "Validar campos del paquete",
          duty: "cmms.validate",
          path: "/{id}/validate",
          states: ["DRAFT"],
          spec: {},
        },
        {
          name: "Evaluar campos y registrar validación CMMS",
          duty: "cmms.validate",
          path: "/{id}/evaluate",
          states: ["VALIDATING"],
          spec: {},
        },
        {
          name: "Marcar paquete listo",
          duty: "cmms.validate",
          path: "/{id}/ready",
          states: ["VALIDATING"],
          spec: { fields: [id("validation_id", "Validación vigente READY", "/cmms-validations", true)] },
        },
        {
          name: "Aprobar paquete independiente",
          duty: "cmms.approve",
          path: "/{id}/approve",
          states: ["READY"],
          spec: { fields: [id("assessment_id", "Readiness CMMS vigente READY", "/cmms-readiness-assessments", true)] },
        },
        {
          name: "Generar exportación (no importación)",
          duty: "cmms.export",
          path: "/{id}/export",
          states: ["APPROVED"],
          spec: {},
        },
        {
          name: "Registrar adopción externa explícita",
          duty: "cmms.adopt",
          path: "/{id}/adoption-decisions",
          states: ["EXPORTED"],
          spec: {
            fields: [
              f("status", "Resultado externo", { choices: ["ADOPTED", "REJECTED"], required: true }),
              f("external_system_reference", "Referencia del sistema externo", { required: true }),
              datetime("decided_at", "Fecha de decisión externa"),
              doc("document_references", "Evidencia externa CDE", true),
            ],
          },
        },
        {
          name: "Sustituir paquete",
          duty: "cmms.prepare",
          path: "/{id}/supersede",
          states: ["APPROVED", "EXPORTED", "ADOPTED", "REJECTED"],
          spec: {},
        },
      ],
    }
  ),
  "CMMS Validation": {
    path: "/cmms-validations",
    columns: [
      ["package_id", "Paquete ID"],
      ["state", "Resultado"],
      ["version", "Versión"],
    ],
  },
  "CMMS Exports": {
    path: "/cmms-export-artifacts",
    columns: [
      ["package_id", "Paquete ID"],
      ["filename", "Archivo"],
      ["sha256", "SHA-256"],
    ],
  },
  "External Adoption": {
    path: "/cmms-activation-decisions",
    columns: [
      ["package_id", "Paquete ID"],
      ["status", "Decisión externa"],
      ["external_system_reference", "Referencia externa"],
    ],
  },
};

export const assetTabs = [
  "Asset Dashboard",
  "Functional Locations",
  "Location Versions",
  "Asset Candidates",
  "Asset Readiness",
  "Asset Register",
  "Source Mappings",
  "Technical Data",
  "Attribute Values",
  "Asset Versions",
  "Data Conflicts",
  "Criticality",
  "Document Requirements",
  "Documents",
  "Documentation Readiness",
  "Warranties",
  "Spare Requirements",
  "Spares",
  "BOM",
  "Maintenance Strategies",
  "Task Templates",
  "Plan Templates",
  "Meters",
  "Training Requirements",
  "Training",
  "Procedures",
  "Staffing",
  "Operations Readiness",
  "Operations Preparation",
  "Operations Acceptance",
  "CMMS Packages",
  "CMMS Validation",
  "CMMS Mappings",
  "CMMS Readiness",
  "CMMS Exports",
  "External Adoption",
  "Trace",
  "History",
];
export const operationsTabs = [
  "Operations Readiness",
  "Operations Preparation",
  "Operations Acceptance",
  "Asset Dashboard",
  "Asset Register",
  "Document Requirements",
  "Documents",
  "Documentation Readiness",
  "Warranties",
  "Spare Requirements",
  "Spares",
  "BOM",
  "Maintenance Strategies",
  "Task Templates",
  "Plan Templates",
  "Meters",
  "Training Requirements",
  "Training",
  "Procedures",
  "Staffing",
  "CMMS Packages",
  "CMMS Validation",
  "CMMS Mappings",
  "CMMS Readiness",
  "CMMS Exports",
  "External Adoption",
  "Trace",
  "History",
];

export function normalizeBody(body: Row, foundationRecord = false): Row {
  const clean = { ...body };
  delete clean._subject_kind;
  if (typeof clean.relationship === "string" && isRow(clean.source_reference)) {
    const kinds = mappingSourceKinds[clean.relationship];
    if (!kinds?.includes(text(clean.source_reference.source_type)))
      throw new Error("El tipo de fuente no corresponde a la relación de autoridad seleccionada.");
  }
  for (const key of ["enum_values", "reference_types"]) {
    const input = clean[`_${key}`];
    if (typeof input === "string")
      clean[key] = input
        .split(/[\n,;]+/)
        .map((entry) => entry.trim())
        .filter(Boolean);
    delete clean[`_${key}`];
  }
  if (isRow(clean.rules)) {
    const ruleValues: Row = { ...clean.rules };
    for (const key of ["allowed_uoms", "required_document_types"]) {
      const input = ruleValues[`_${key}`];
      if (typeof input === "string")
        ruleValues[key] = input
          .split(/[\n,;]+/)
          .map((entry) => entry.trim())
          .filter(Boolean);
      delete ruleValues[`_${key}`];
    }
    clean.rules = ruleValues;
  }
  if (foundationRecord && Boolean(clean.candidate_id) === Boolean(clean.asset_id))
    throw new Error("Seleccione exactamente un candidato o un activo.");
  if (isRow(clean.class_reference) && !clean.class_reference.class_id) delete clean.class_reference;
  if (Array.isArray(clean.attributes))
    clean.attributes = rows(clean.attributes).map((attribute) => {
      const value = { ...attribute };
      if (value._value_type === "BOOLEAN") {
        if (!["true", "false"].includes(text(value.value)))
          throw new Error("El atributo booleano requiere true o false.");
        value.value = value.value === "true";
      }
      if (value._value_type === "REFERENCE") value.value = value._reference;
      if (value._value_type === "DOCUMENT_REFERENCE") value.value = value._document;
      delete value._value_type;
      delete value._reference;
      delete value._document;
      return value;
    });
  return clean;
}

export function actionSpec(action: Action): FormSpec {
  return action.path === "/{id}/actions" && action.duty === "maintenance.approve" && !action.spec.body
    ? { ...action.spec, body: { action: "approve" } }
    : action.spec;
}

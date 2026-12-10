import type { MaintenanceField, Row } from "./api";

export type MaintenanceAction = {
  key: string;
  label: string;
  duty: string;
  states: string[];
  fields?: MaintenanceField[];
  evidence?: boolean;
};
export type MaintenanceEntity = {
  label: string;
  path: string;
  duty?: string;
  fields?: MaintenanceField[];
  columns: [string, string][];
  actions?: MaintenanceAction[];
  evidence?: boolean;
};

const subject: MaintenanceField[] = [
  { key: "asset_id", label: "Activo canónico", target: "assets" },
  { key: "functional_location_id", label: "Ubicación funcional", target: "locations" },
];
const identity: MaintenanceField[] = [
  { key: "code", label: "Código", required: true },
  { key: "description", label: "Descripción", kind: "textarea", required: true },
];
const priority: MaintenanceField = {
  key: "priority",
  label: "Prioridad",
  kind: "select",
  choices: ["LOW", "NORMAL", "HIGH", "CRITICAL"],
  required: true,
};
const workOrder: MaintenanceField = {
  key: "work_order_id",
  label: "Orden de trabajo",
  target: "work_orders",
  required: true,
};

export const entities: Record<string, MaintenanceEntity> = {
  Solicitudes: {
    label: "Solicitudes de mantenimiento",
    path: "/requests",
    duty: "request.prepare",
    fields: [...identity, ...subject, priority],
    columns: [
      ["code", "Código"],
      ["description", "Descripción"],
      ["priority", "Prioridad"],
      ["status", "Estado"],
    ],
  },
  "Órdenes de trabajo": {
    label: "Órdenes de trabajo",
    path: "/work-orders",
    duty: "work.prepare",
    fields: [
      ...identity,
      ...subject,
      priority,
      { key: "request_id", label: "Solicitud de origen", target: "requests" },
      { key: "due_event_id", label: "Evento preventivo de origen", target: "due_events" },
      { key: "recurrence_occurrence_id", label: "ID de ocurrencia confirmada (sin esperar al vencimiento)", kind: "number", integer: true, positive: true },
      { key: "recurrence_due_id", label: "ID de vencimiento recurrente (O4B.1)", kind: "number", integer: true, positive: true },
      { key: "failure_event_id", label: "Falla de origen", target: "failure_events" },
      { key: "responsible_user_id", label: "Responsable", target: "users", required: true },
      { key: "planned_start", label: "Inicio planificado", kind: "datetime", required: true },
      { key: "planned_finish", label: "Fin planificado", kind: "datetime", required: true },
    ],
    columns: [
      ["code", "Código"],
      ["priority", "Prioridad"],
      ["status", "Estado"],
      ["planned_start", "Inicio planificado"],
    ],
    actions: [
      { key: "approve", label: "Aprobar orden", duty: "work.approve", states: ["DRAFT"] },
      { key: "start", label: "Iniciar trabajo", duty: "work.execute", states: ["APPROVED"] },
      {
        key: "complete",
        label: "Completar técnicamente",
        duty: "work.complete",
        states: ["IN_PROGRESS"],
        fields: [{ key: "completion_summary", label: "Resumen de terminación", kind: "textarea", required: true }],
        evidence: true,
      },
      {
        key: "return-service",
        label: "Retornar a servicio",
        duty: "return_service",
        states: ["COMPLETED"],
        fields: [
          { key: "service_observation", label: "Verificación de retorno a servicio", kind: "textarea", required: true },
        ],
        evidence: true,
      },
      { key: "cancel", label: "Cancelar orden", duty: "work.approve", states: ["DRAFT", "APPROVED"] },
    ],
  },
  "Programación PM": {
    label: "Programación preventiva",
    path: "/schedules",
    duty: "pm.prepare",
    fields: [
      ...identity,
      { key: "asset_id", label: "Activo canónico", target: "assets", required: true },
      { key: "template_id", label: "Plantilla O4A", target: "plan_templates", required: true },
      { key: "due_at", label: "Fecha de vencimiento", kind: "datetime", required: true },
    ],
    columns: [
      ["code", "Código"],
      ["asset_id", "Activo"],
      ["due_at", "Vencimiento"],
      ["status", "Estado"],
    ],
    actions: [
      { key: "approve", label: "Aprobar programación", duty: "pm.approve", states: ["DRAFT"] },
      { key: "generate-due-event", label: "Generar evento de vencimiento", duty: "pm.prepare", states: ["APPROVED"] },
    ],
  },
  "Lecturas de medidor": {
    label: "Lecturas de medidor",
    path: "/meter-readings",
    duty: "reading.record",
    fields: [
      { key: "asset_id", label: "Activo canónico", target: "assets", required: true },
      { key: "meter_definition_id", label: "Definición de medidor O4A", target: "meters", required: true },
      { key: "reading_value", label: "Lectura", kind: "decimal", min: 0, required: true },
      { key: "uom", label: "Unidad", required: true },
      { key: "observed_at", label: "Fecha de observación", kind: "datetime", required: true },
    ],
    columns: [
      ["asset_id", "Activo"],
      ["meter_definition_id", "Medidor"],
      ["reading_value", "Lectura"],
      ["uom", "Unidad"],
      ["observed_at", "Observación"],
    ],
  },
  Condición: {
    label: "Observaciones de condición",
    path: "/condition-readings",
    duty: "reading.record",
    fields: [
      { key: "asset_id", label: "Activo canónico", target: "assets", required: true },
      { key: "condition_code", label: "Condición", required: true },
      { key: "severity", label: "Severidad", choices: ["NORMAL", "WARNING", "CRITICAL"], required: true },
      { key: "observation", label: "Observación", kind: "textarea", required: true },
      { key: "measured_value", label: "Valor de condición", kind: "decimal" },
      { key: "uom", label: "Unidad de condición" },
      { key: "observed_at", label: "Fecha de observación", kind: "datetime", required: true },
    ],
    columns: [
      ["condition_code", "Condición"],
      ["severity", "Severidad"],
      ["observation", "Observación"],
      ["observed_at", "Fecha"],
    ],
  },
  Fallas: {
    label: "Eventos de falla",
    path: "/failure-events",
    duty: "failure.record",
    fields: [
      { key: "code", label: "Código", required: true },
      { key: "asset_id", label: "Activo canónico", target: "assets", required: true },
      { key: "occurred_at", label: "Fecha de falla", kind: "datetime", required: true },
      { key: "symptom", label: "Síntoma", required: true },
      { key: "failure_mode", label: "Modo de falla", required: true },
      { key: "effect", label: "Efecto", required: true },
    ],
    columns: [
      ["code", "Código"],
      ["symptom", "Síntoma"],
      ["failure_mode", "Modo"],
      ["occurred_at", "Fecha"],
    ],
  },
  "Ejecución de tareas": {
    label: "Ejecución de tareas",
    path: "/task-executions",
    duty: "work.execute",
    fields: [
      workOrder,
      { key: "task_code", label: "Código de tarea", required: true },
      { key: "sequence", label: "Secuencia", kind: "number", integer: true, positive: true, required: true },
      { key: "result", label: "Resultado de ejecución", choices: ["PASS", "FAIL", "NOT_APPLICABLE"], required: true },
      { key: "observation", label: "Observación de ejecución", kind: "textarea", required: true },
      { key: "observed_at", label: "Fecha de ejecución", kind: "datetime", required: true },
    ],
    evidence: true,
    columns: [
      ["work_order_id", "Orden"],
      ["sequence", "Secuencia"],
      ["task_code", "Tarea"],
      ["result", "Resultado"],
    ],
  },
  Consumos: {
    label: "Consumos operativos",
    path: "/resource-usages",
    duty: "usage.record",
    fields: [
      workOrder,
      {
        key: "usage_kind",
        label: "Tipo de recurso",
        kind: "select",
        choices: ["LABOR", "EQUIPMENT", "MATERIAL"],
        required: true,
      },
      {
        key: "resource_user_id",
        label: "Persona que registra horas",
        target: "users",
        required: true,
        when: { key: "usage_kind", value: "LABOR" },
      },
      {
        key: "equipment_asset_id",
        label: "Equipo utilizado",
        target: "assets",
        required: true,
        when: { key: "usage_kind", value: "EQUIPMENT" },
      },
      {
        key: "material_item_id",
        label: "Material canónico utilizado",
        target: "materials",
        required: true,
        when: { key: "usage_kind", value: "MATERIAL" },
      },
      { key: "quantity", label: "Cantidad utilizada", kind: "decimal", positive: true, required: true },
      { key: "uom", label: "Unidad", required: true },
      { key: "observed_at", label: "Fecha de consumo", kind: "datetime", required: true },
    ],
    columns: [
      ["work_order_id", "Orden"],
      ["usage_kind", "Recurso"],
      ["quantity", "Cantidad"],
      ["uom", "Unidad"],
    ],
  },
};

export const maintenanceTabs = [
  "Resumen",
  ...Object.keys(entities),
  "Backlog y look ahead",
  "Cumplimiento PM",
  "Historial",
];
export const queryPaths: Record<string, string> = {
  Resumen: "/dashboard",
  "Backlog y look ahead": "/backlog",
  "Cumplimiento PM": "/signals",
  Historial: "/history",
};

export function targetOptions(target: string, targets: Row | null): Row[] {
  const value = targets?.[target];
  return Array.isArray(value)
    ? value.filter((row): row is Row => Boolean(row && typeof row === "object" && !Array.isArray(row)))
    : [];
}

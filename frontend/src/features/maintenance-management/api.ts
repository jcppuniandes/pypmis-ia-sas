import { apiFetch } from "../../api/client";
import { positiveId, versionOf, type Row } from "../contracts-foundation/api";

export { isRow, positiveId, query, rows, text, useCommands, useRead, versionOf } from "../contracts-foundation/api";
export type { Command, Row, Scope } from "../contracts-foundation/api";

export const root = "/api/v1/maintenance-management";
export const projectRoot = (workspaceId: number) => `${root}/projects/${workspaceId}`;
export const permits = (actions: unknown, duty: string) =>
  Array.isArray(actions) && actions.some((value) => value === duty || value === `maintenance_management.${duty}`);

export async function creationVersion(token: string, base: string, path: string, body: Row) {
  if (!["/task-executions", "/resource-usages"].includes(path)) return 0;
  if (!positiveId(body.work_order_id)) throw new Error("Seleccione una orden de trabajo válida.");
  const work = await apiFetch<Row>(`${base}/work-orders/${body.work_order_id}`, { token });
  const version = versionOf(work.version);
  if (version === undefined) throw new Error("La orden no devuelve una versión vigente válida.");
  if (work.status !== "IN_PROGRESS")
    throw new Error("La orden debe estar en ejecución para registrar tareas o consumos.");
  return version;
}

export type MaintenanceField = {
  key: string;
  label: string;
  kind?: "text" | "number" | "decimal" | "datetime" | "textarea" | "select";
  required?: boolean;
  positive?: boolean;
  choices?: string[];
  target?: string;
  min?: number;
  integer?: boolean;
  when?: { key: string; value: string };
};

/** Encode only declared inputs. Server identities and lifecycle state are never editable. */
export function encodeMaintenanceFields(fields: MaintenanceField[], values: Record<string, string>): Row {
  const body: Row = {};
  for (const field of fields) {
    if (field.when && values[field.when.key] !== field.when.value) continue;
    const raw = (values[field.key] ?? "").trim();
    if (!raw) {
      if (field.required) throw new Error(`${field.label}: complete el campo.`);
      continue;
    }
    if (field.kind === "decimal") {
      if (!/^-?(?:0|[1-9]\d*)(?:\.\d{1,8})?$/.test(raw))
        throw new Error(`${field.label}: indique un decimal sin exponentes y con máximo ocho decimales.`);
      const [integerPart, fractionPart = ""] = raw.replace(/^-/, "").split(".");
      if (integerPart.length > 16 || integerPart.length + fractionPart.length > 24)
        throw new Error(`${field.label}: excede la precisión permitida.`);
      if (
        (field.positive && (raw.startsWith("-") || /^0(?:\.0+)?$/.test(raw))) ||
        (field.min === 0 && raw.startsWith("-"))
      )
        throw new Error(`${field.label}: valor fuera del rango permitido.`);
      // Decimal values remain exact text across JSON. Never round through IEEE 754.
      body[field.key] = raw;
    } else if (field.target || field.kind === "number") {
      const value = Number(raw);
      if (
        !Number.isFinite(value) ||
        ((field.target || field.integer) && !Number.isSafeInteger(value)) ||
        (field.target && value <= 0)
      )
        throw new Error(`${field.label}: indique una identidad o cantidad válida.`);
      if ((field.positive && value <= 0) || (field.min !== undefined && value < field.min))
        throw new Error(`${field.label}: valor fuera del rango permitido.`);
      body[field.key] = value;
    } else if (field.kind === "datetime") {
      const date = new Date(raw);
      if (Number.isNaN(date.valueOf())) throw new Error(`${field.label}: indique una fecha válida.`);
      body[field.key] = date.toISOString();
    } else {
      if (field.choices && !field.choices.includes(raw)) throw new Error(`${field.label}: opción no permitida.`);
      body[field.key] = raw;
    }
  }
  if (body.planned_start && body.planned_finish && String(body.planned_finish) <= String(body.planned_start))
    throw new Error("El fin planificado debe ser posterior al inicio.");
  if (
    fields.some((field) => field.key === "condition_code") &&
    (body.measured_value === undefined) !== (body.uom === undefined)
  )
    throw new Error("Indique el valor de condición y su unidad juntos.");
  return body;
}

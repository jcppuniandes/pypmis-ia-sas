import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import MaintenanceManagementWorkspace from "./MaintenanceManagementWorkspace";
import { creationVersion, encodeMaintenanceFields, permits, projectRoot, type Row } from "./api";
import { entities, maintenanceTabs, queryPaths } from "./forms";

const base = projectRoot(27);
const send = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
const duties = [
  "read",
  "request.prepare",
  "work.prepare",
  "work.approve",
  "work.execute",
  "work.complete",
  "return_service",
  "pm.prepare",
  "pm.approve",
  "reading.record",
  "failure.record",
  "usage.record",
];
const targets = {
  assets: [{ id: 9, code: "PUMP-9", status: "ACTIVE" }],
  locations: [{ id: 13, code: "LOC-13", status: "APPROVED" }],
  users: [{ id: 24, code: "TECHNICIAN", name: "Técnico" }],
  plan_templates: [{ id: 6, code: "PM-6" }],
  meters: [{ id: 2, code: "HOURS" }],
  materials: [{ id: 7, code: "SPARE-7" }],
};
function mockApi(actions = duties, order: Row = { id: 11, code: "WO-11", status: "DRAFT", version: 3 }) {
  const fetcher = vi.fn(async (input: unknown, options?: RequestInit) => {
    const url = String(input);
    if (options?.method === "POST") return send({ ...order, id: 19, version: 4, status: "APPROVED" }, 201);
    if (url.endsWith("/configuration")) return send({ allowed_actions: actions, profile: { code: "O4A-PUBLISHED" } });
    if (url.endsWith("/targets")) return send(targets);
    if (/\/work-orders\?/.test(url)) return send({ items: [order] });
    if (url.endsWith("/work-orders/11")) return send(order);
    if (/\/requests\?/.test(url))
      return send({ items: [{ id: 1, code: "REQ-1", priority: "NORMAL", status: "OPEN" }] });
    if (url.endsWith("/signals")) return send({ due: 2, completed_on_time: 1, pm_compliance: 50 });
    return send({ items: [] });
  });
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}
function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}
const posts = (fetcher: ReturnType<typeof mockApi>) =>
  fetcher.mock.calls.filter(([, options]) => options?.method === "POST");

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("O4B governed maintenance workspace", () => {
  it("lets the operator reach immutable history beyond the first bounded page", async () => {
    const fetcher = mockApi();
    fetcher.mockImplementation(async (input: unknown) => {
      const url = String(input);
      if (url.endsWith("/configuration")) return send({ allowed_actions: ["read"], profile: { code: "O4A" } });
      if (url.endsWith("/targets")) return send(targets);
      if (url.includes("/history?") && url.includes("after_id=50"))
        return send({
          items: [{ id: 51, entity_type: "WorkOrder", entity_id: 7, event_type: "work.return-service" }],
          next_after_id: null,
        });
      if (url.includes("/history?"))
        return send({
          items: [{ id: 1, entity_type: "WorkOrder", entity_id: 7, event_type: "work.prepared" }],
          next_after_id: 50,
        });
      return send({ items: [] });
    });
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} initialTab="Historial" />);
    await screen.findByText("work.prepared");
    fireEvent.click(screen.getByRole("button", { name: "Página siguiente del historial" }));
    await screen.findByText("work.return-service");
    expect(fetcher.mock.calls.some(([url]) => String(url).includes("after_id=50"))).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Primera página del historial" }));
    await screen.findByText("work.prepared");
  });

  it("exposes requests work orders preventive readings failures execution history and bounded signals", () => {
    expect(maintenanceTabs).toEqual([
      "Resumen",
      "Solicitudes",
      "Órdenes de trabajo",
      "Programación PM",
      "Lecturas de medidor",
      "Condición",
      "Fallas",
      "Ejecución de tareas",
      "Consumos",
      "Backlog y look ahead",
      "Cumplimiento PM",
      "Historial",
    ]);
    for (const entity of Object.values(entities)) {
      expect(entity.path).not.toMatch(/actual-cost|stock|cmms|p6/);
      expect(new Set(entity.columns.map(([key]) => key)).size).toBe(entity.columns.length);
      expect(entity.fields?.some((field) => /cost|price|inventory_transaction|import_success/.test(field.key))).toBe(
        false
      );
    }
  });

  it("does not infer maintenance permissions from O4A or native domains", () => {
    expect(permits(["maintenance_management.work.execute"], "work.execute")).toBe(true);
    expect(permits(["asset_information.asset.activate"], "work.execute")).toBe(false);
    expect(permits(["organization_admin"], "work.approve")).toBe(false);
    expect(permits(undefined, "read")).toBe(false);
  });

  it("encodes only declared fields and preserves paired canonical subject identities", () => {
    expect(
      encodeMaintenanceFields(entities.Solicitudes.fields!, {
        code: "R-1",
        description: "Pump service",
        asset_id: "9",
        functional_location_id: "13",
        priority: "HIGH",
        status: "APPROVED",
        actor_id: "123",
      })
    ).toEqual({ code: "R-1", description: "Pump service", asset_id: 9, functional_location_id: 13, priority: "HIGH" });
  });

  it("rejects invalid numeric identities and quantities without inventing defaults", () => {
    for (const asset_id of ["0", "-1", "Infinity", "1.5"])
      expect(() =>
        encodeMaintenanceFields([{ key: "asset_id", label: "Asset", target: "assets", required: true }], { asset_id })
      ).toThrow();
    expect(() =>
      encodeMaintenanceFields([{ key: "quantity", label: "Quantity", kind: "number", positive: true }], {
        quantity: "0",
      })
    ).toThrow();
    expect(() => encodeMaintenanceFields(entities.Solicitudes.fields!, {})).toThrow("Código");
  });

  it("uses aware timestamps and refuses reversed or equal planning dates", () => {
    const fields = entities["Órdenes de trabajo"].fields!.filter((field) => field.kind === "datetime");
    const body = encodeMaintenanceFields(fields, {
      planned_start: "2026-11-28T12:00:00-05:00",
      planned_finish: "2026-11-28T13:00:00-05:00",
    });
    expect(body).toEqual({ planned_start: "2026-11-28T17:00:00.000Z", planned_finish: "2026-11-28T18:00:00.000Z" });
    expect(() =>
      encodeMaintenanceFields(fields, { planned_start: "2026-11-28T12:00", planned_finish: "2026-11-28T12:00" })
    ).toThrow("posterior");
    expect(() =>
      encodeMaintenanceFields(fields, { planned_start: "invalid", planned_finish: "2026-11-28T13:00" })
    ).toThrow("válida");
  });

  it("keeps each work transition separate and evidence mandatory at technical completion and return", () => {
    const actions = entities["Órdenes de trabajo"].actions!;
    expect(actions.find((action) => action.key === "approve")?.states).toEqual(["DRAFT"]);
    expect(actions.find((action) => action.key === "start")?.states).toEqual(["APPROVED"]);
    expect(actions.find((action) => action.key === "complete")?.states).toEqual(["IN_PROGRESS"]);
    expect(actions.find((action) => action.key === "complete")?.evidence).toBe(true);
    expect(actions.find((action) => action.key === "return-service")?.states).toEqual(["COMPLETED"]);
    expect(actions.find((action) => action.key === "return-service")?.evidence).toBe(true);
    expect(entities["Ejecución de tareas"].evidence).toBe(true);
  });

  it("records exactly the typed resource selected and drops stale hidden fields", () => {
    const body = encodeMaintenanceFields(entities.Consumos.fields!, {
      work_order_id: "11",
      usage_kind: "MATERIAL",
      material_item_id: "7",
      resource_user_id: "24",
      equipment_asset_id: "9",
      quantity: "2.5",
      uom: "EA",
      observed_at: "2026-11-28T12:00:00Z",
    });
    expect(body.material_item_id).toBe(7);
    expect(body).not.toHaveProperty("resource_user_id");
    expect(body).not.toHaveProperty("equipment_asset_id");
    expect(body.quantity).toBe("2.5");
  });

  it("keeps 24 digit decimals exact and permits signed condition measurements", () => {
    const fields = entities["Lecturas de medidor"].fields!.filter((field) => field.key === "reading_value");
    expect(encodeMaintenanceFields(fields, { reading_value: "1234567890123456.12345678" })).toEqual({
      reading_value: "1234567890123456.12345678",
    });
    expect(() => encodeMaintenanceFields(fields, { reading_value: "0.123456789" })).toThrow("ocho decimales");
    expect(() => encodeMaintenanceFields(fields, { reading_value: "1e3" })).toThrow("sin exponentes");
    expect(
      encodeMaintenanceFields(
        entities.Condición.fields!.filter((field) => field.key === "measured_value"),
        { measured_value: "-12.34567891" }
      )
    ).toEqual({ measured_value: "-12.34567891" });
    expect(() => encodeMaintenanceFields(fields, { reading_value: "-1" })).toThrow("rango permitido");
  });

  it("reads the current executing work version for tasks and usage rather than sending version zero", async () => {
    const fetcher = mockApi(duties, { id: 11, code: "WO-11", status: "IN_PROGRESS", version: 8 });
    await expect(creationVersion("token", base, "/task-executions", { work_order_id: 11 })).resolves.toBe(8);
    await expect(creationVersion("token", base, "/resource-usages", { work_order_id: 11 })).resolves.toBe(8);
    await expect(creationVersion("token", base, "/requests", {})).resolves.toBe(0);
    expect(fetcher).toHaveBeenCalledTimes(2);
    await expect(creationVersion("token", base, "/task-executions", { work_order_id: 0 })).rejects.toThrow("válida");
  });

  it("does not record execution against draft work or invent a missing optimistic version", async () => {
    mockApi();
    await expect(creationVersion("token", base, "/resource-usages", { work_order_id: 11 })).rejects.toThrow(
      "ejecución"
    );
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => send({ status: "IN_PROGRESS" }))
    );
    await expect(creationVersion("token", base, "/task-executions", { work_order_id: 11 })).rejects.toThrow(
      "versión vigente"
    );
  });

  it("does not send an unpaired measured condition value or unit", () => {
    const fields = entities.Condición.fields!.filter((field) =>
      ["condition_code", "measured_value", "uom"].includes(field.key)
    );
    expect(() => encodeMaintenanceFields(fields, { condition_code: "TEMP", measured_value: "-2" })).toThrow("juntos");
    expect(() => encodeMaintenanceFields(fields, { condition_code: "TEMP", uom: "C" })).toThrow("juntos");
    expect(encodeMaintenanceFields(fields, { condition_code: "TEMP", measured_value: "-2", uom: "C" })).toEqual({
      condition_code: "TEMP",
      measured_value: "-2",
      uom: "C",
    });
  });

  it("opening the workspace only reads and never provisions or mutates lifecycle", async () => {
    const fetcher = mockApi();
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} />);
    await screen.findByText("O4A-PUBLISHED");
    await waitFor(() => expect(fetcher).toHaveBeenCalledWith(base + "/dashboard", expect.anything()));
    expect(posts(fetcher)).toHaveLength(0);
    expect(screen.getByText(/Consumos no generan costos reales/)).toBeTruthy();
  });

  it("read only mode keeps register accessible and hides creation", async () => {
    const fetcher = mockApi();
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} readOnly initialTab="Solicitudes" />);
    await screen.findByText("REQ-1");
    expect(screen.getByText(/Workspace archivado/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Crear solicitudes de mantenimiento" })).toBeNull();
    expect(posts(fetcher)).toHaveLength(0);
  });

  it("missing read authorization never exposes register or mutation controls", async () => {
    const fetcher = mockApi([]);
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} />);
    await screen.findByText(/No tiene permiso de lectura/);
    expect(screen.queryByRole("navigation", { name: "Submódulos de mantenimiento" })).toBeNull();
    expect(fetcher.mock.calls.some(([url]) => String(url).endsWith("/targets"))).toBe(false);
  });

  it("creates a request with explicit version zero idempotency and selected canonical asset", async () => {
    const fetcher = mockApi();
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} initialTab="Solicitudes" />);
    await screen.findByRole("button", { name: "Crear solicitudes de mantenimiento" });
    fireEvent.click(screen.getByRole("button", { name: "Crear solicitudes de mantenimiento" }));
    fill("Código", "REQ-NEW");
    fill("Descripción", "Inspect the governed pump");
    fill("Activo canónico", "9");
    fill("Motivo operacional", "Create explicit maintenance request");
    fireEvent.click(screen.getByRole("button", { name: "Confirmar crear solicitudes de mantenimiento" }));
    await waitFor(() => expect(posts(fetcher)).toHaveLength(1));
    const [url, options] = posts(fetcher)[0];
    expect(url).toBe(base + "/requests");
    expect(JSON.parse(String(options?.body))).toEqual({
      code: "REQ-NEW",
      description: "Inspect the governed pump",
      asset_id: 9,
      priority: "NORMAL",
      reason: "Create explicit maintenance request",
    });
    const headers = options?.headers as Record<string, string>;
    expect(headers["If-Match"]).toBe('"0"');
    expect(headers["Idempotency-Key"]).toBeTruthy();
  });

  it("shows only draft decisions and approval never starts work automatically", async () => {
    const fetcher = mockApi();
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} initialTab="Órdenes de trabajo" />);
    fireEvent.click(await screen.findByRole("button", { name: /Ver Órdenes de trabajo WO-11/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Aprobar orden" }));
    expect(screen.queryByRole("button", { name: "Iniciar trabajo" })).toBeNull();
    fill("Motivo operacional", "Independent authorization for maintenance");
    fireEvent.click(screen.getByRole("button", { name: "Confirmar aprobar orden" }));
    await waitFor(() => expect(posts(fetcher)).toHaveLength(1));
    expect(posts(fetcher)[0][0]).toBe(base + "/work-orders/11/approve");
    expect((posts(fetcher)[0][1]?.headers as Record<string, string>)["If-Match"]).toBe('"3"');
  });

  it("completion carries technical evidence without offering return before completion", async () => {
    const fetcher = mockApi(duties, { id: 11, code: "WO-11", status: "IN_PROGRESS", version: 5 });
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} initialTab="Órdenes de trabajo" />);
    fireEvent.click(await screen.findByRole("button", { name: /Ver Órdenes de trabajo WO-11/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Completar técnicamente" }));
    expect(screen.queryByRole("button", { name: "Retornar a servicio" })).toBeNull();
    fill("Resumen de terminación", "Completed task checks with evidence");
    fill("Documento CDE ID", "4");
    fill("Attachment CDE ID", "6");
    fill("Motivo operacional", "Explicit technical completion decision");
    fireEvent.click(screen.getByRole("button", { name: "Confirmar completar técnicamente" }));
    await waitFor(() => expect(posts(fetcher)).toHaveLength(1));
    expect(posts(fetcher)[0][0]).toBe(base + "/work-orders/11/complete");
    expect(JSON.parse(String(posts(fetcher)[0][1]?.body)).evidence_documents).toEqual([
      { document_id: 4, attachment_id: 6 },
    ]);
  });

  it("shows scoped error without pretending unavailable data is empty or successful", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => send({ detail: "MAINTENANCE_DUTY_REQUIRED" }, 403))
    );
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} />);
    await screen.findByText(/MAINTENANCE_DUTY_REQUIRED/);
    expect(screen.getByRole("button", { name: "Reintentar consulta" })).toBeTruthy();
    expect(screen.queryByText("Sin registros en este Project.")).toBeNull();
  });

  it("queries PM signals read only and labels their limited reliability scope", async () => {
    const fetcher = mockApi();
    render(<MaintenanceManagementWorkspace token="token" workspaceId={27} initialTab="Cumplimiento PM" />);
    await screen.findByText(/No certifican un módulo avanzado/);
    expect(fetcher.mock.calls.some(([url]) => String(url) === base + queryPaths["Cumplimiento PM"])).toBe(true);
    expect(posts(fetcher)).toHaveLength(0);
  });
});

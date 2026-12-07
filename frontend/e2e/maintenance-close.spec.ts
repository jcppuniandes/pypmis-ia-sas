import { expect, test, type BrowserContext, type Locator, type Page, type Request } from "@playwright/test";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

type Row = Record<string, any>;
type WorkspaceFixture = {
  tenant_id: number;
  project_workspace_id: number;
  legacy_project_id: number;
  asset_id: number;
  location_id: number;
  template_id?: number;
  meter_definition_id?: number;
  material_item_id?: number;
  completion_document?: { document_id: number; attachment_id: number };
  password: string;
  users: Record<string, string>;
  user_ids: Record<string, number>;
};
type Fixture = { database: string; ordinary_database_used: boolean; main: WorkspaceFixture; meter: WorkspaceFixture };
const fixturePath = process.env.O4B_CLOSE_BROWSER_FIXTURE;
const fixture: Fixture | null = fixturePath ? JSON.parse(readFileSync(fixturePath, "utf8")) : null;
const output = path.resolve(
  process.env.O4B_CLOSE_BROWSER_OUTPUT ?? "../outputs/.qa/wave-o4b-close-20261204/chromium/unconfigured"
);
const button = (scope: Page | Locator, name: string) => scope.getByRole("button", { name, exact: true });
const field = (scope: Page | Locator, name: string) => scope.getByLabel(name, { exact: true });
const instant = (seconds = 0) => new Date(Date.now() + seconds * 1000).toISOString().slice(0, 19);
const tabs = [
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
];

test.use({ trace: "off" });
test.describe("O4B.CLOSE full business lifecycle through the real UI", () => {
  test.skip(!fixture, "Requires the explicit isolated O4B.CLOSE browser fixture");
  test.use({ actionTimeout: 45_000, navigationTimeout: 120_000 });

  test("independent authorization, execution, consumption, completion, return, PM and physical readings", async ({
    browser,
  }) => {
    test.setTimeout(1_200_000);
    if (!fixture) throw new Error("Missing isolated fixture");
    expect(fixture.database).toBe("postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a");
    expect(fixture.ordinary_database_used).toBe(false);
    expect(fixture.main.project_workspace_id).not.toBe(14);
    expect(fixture.meter.project_workspace_id).not.toBe(14);
    const baseURL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:5529";
    expect(new URL(baseURL).hostname).toBe("127.0.0.1");
    expect(new URL(baseURL).port).toBe("5529");
    mkdirSync(output, { recursive: true });
    expect(existsSync(path.join(output, "browser-evidence.json"))).toBe(false);
    const context: BrowserContext = await browser.newContext({
      baseURL,
      viewport: { width: 1440, height: 1000 },
      timezoneId: "UTC",
    });
    const page = await context.newPage();
    const main = page.getByRole("region", { name: "Maintenance Work Management", exact: true });
    const selected: Row = {};
    const commands: Row[] = [];
    const reads: Row[] = [];
    const errors: string[] = [];
    const captures: string[] = [];
    const seen: string[] = [];
    const pendingEvidence: Promise<unknown>[] = [];
    const authority = new Map<Request, { role: string; actor: number; tenant: number; workspace: number }>();
    let current = fixture.main;
    let role = "maintenance_preparer";
    let result = "FAIL";
    const run = "CLOSE-UI-" + Date.now();
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("request", (request) => {
      if (new URL(request.url()).pathname.startsWith("/api/v1/maintenance-management/"))
        authority.set(request, {
          role,
          actor: current.user_ids[role],
          tenant: current.tenant_id,
          workspace: current.project_workspace_id,
        });
    });
    page.on("response", (response) => {
      const request = response.request();
      const pathname = new URL(response.url()).pathname;
      // Vite module and cache responses are not HTTP evidence of business operations.
      if (!pathname.startsWith("/api/v1/maintenance-management/")) return;
      const actor = authority.get(request);
      const task = (async () => {
        const raw = await response.text();
        let body: unknown;
        try {
          body = JSON.parse(raw);
        } catch {
          body = raw;
        }
        const evidence = {
          method: request.method(),
          path: pathname,
          query: new URL(response.url()).search,
          status: response.status(),
          ...actor,
          etag: response.headers().etag ?? null,
          bytes: Buffer.byteLength(raw),
          at_utc: new Date().toISOString(),
        };
        if (request.method() === "POST")
          commands.push({
            ...evidence,
            payload: request.postDataJSON(),
            response: body,
            if_match: request.headers()["if-match"],
            idempotency_key: request.headers()["idempotency-key"],
          });
        else reads.push({ ...evidence, response: body });
      })().catch((error) => errors.push("Evidence capture: " + String(error)));
      pendingEvidence.push(task);
    });

    async function settled() {
      await expect(main).toBeVisible({ timeout: 120_000 });
      await expect(main.locator("[role=status]").filter({ hasText: /^Consultando/ })).toHaveCount(0, {
        timeout: 120_000,
      });
      await expect(main.locator("[role=alert]")).toHaveCount(0);
    }
    async function login(next: string, workspace = fixture!.main) {
      current = workspace;
      role = next;
      await page.goto("/login");
      await field(page, "User").fill(current.users[role]);
      await field(page, "Password").fill(current.password);
      const tenant = field(page, "Tenant ID (opcional)");
      if (await tenant.count()) await tenant.fill(String(current.tenant_id));
      const pending = page.waitForResponse(
        (r) => new URL(r.url()).pathname === "/api/v1/auth/login" && r.request().method() === "POST"
      );
      await button(page, "Sign in").click();
      expect((await pending).status()).toBe(200);
      await expect(page).toHaveURL(/\/app(?:\/|$)/);
      await page.goto(`/workspaces/${current.project_workspace_id}/maintenance-management`);
      await settled();
    }
    async function tab(name: string) {
      await button(main.getByRole("navigation", { name: "Submódulos de mantenimiento" }), name).click();
      await settled();
      if (!seen.includes(name)) seen.push(name);
    }
    async function screenshot(name: string) {
      await page.screenshot({ path: path.join(output, name + ".png"), fullPage: true });
      captures.push(name + ".png");
    }
    async function enter(form: Locator, values: Record<string, string>) {
      for (const [label, value] of Object.entries(values)) {
        const input = field(form, label);
        if (await input.evaluate((node) => node.tagName === "SELECT")) {
          if (label === "Responsable" || label === "Persona que registra horas") {
            const more = button(form, "Más usuarios: " + label);
            while (
              !(await input
                .locator("option")
                .evaluateAll(
                  (options, id) => options.some((option) => (option as HTMLOptionElement).value === id),
                  value
                )) &&
              (await more.count())
            ) {
              const loaded = page.waitForResponse(
                (r) => r.url().includes("/targets?after_user_id=") && r.status() === 200
              );
              await more.click();
              await loaded;
              await expect(input).toBeEnabled();
            }
          }
          await input.selectOption(value);
        } else await input.fill(value);
      }
    }
    async function submit(
      label: string,
      values: Record<string, string>,
      suffix: string,
      expected = 201,
      document = false
    ): Promise<Row> {
      const form = main.getByRole("form", { name: label, exact: true });
      await expect(form).toBeVisible();
      await enter(form, values);
      if (document) {
        const pin = current.completion_document!;
        await field(form, "Documento CDE ID").fill(String(pin.document_id));
        await field(form, "Attachment CDE ID").fill(String(pin.attachment_id));
      }
      await field(form, "Motivo operacional").fill("Explicit isolated O4B CLOSE business action through the browser");
      const prefix = `/api/v1/maintenance-management/projects/${current.project_workspace_id}`;
      const pending = page.waitForResponse(
        (r) => new URL(r.url()).pathname === prefix + suffix && r.request().method() === "POST"
      );
      await button(form, "Confirmar " + label.toLowerCase()).click();
      const response = await pending;
      expect(response.status(), await response.text()).toBe(expected);
      const data = await response.json();
      expect(data.tenant_id).toBe(current.tenant_id);
      expect(data.project_workspace_id).toBe(current.project_workspace_id);
      expect(data.version).toBeGreaterThan(0);
      expect(data.source_hash).toMatch(/^[a-f0-9]{64}$/);
      await expect(form).toHaveCount(0);
      await settled();
      return data;
    }
    async function create(
      tabName: string,
      entity: string,
      values: Record<string, string>,
      suffix: string,
      document = false
    ) {
      await tab(tabName);
      const label = "Crear " + entity;
      await button(main, label).click();
      return submit(label, values, suffix, 201, document);
    }
    async function choose(tabName: string, entity: string, code: string) {
      await tab(tabName);
      const panel = main.getByRole("region", { name: entity, exact: true });
      for (let pageNumber = 0; pageNumber < 100; pageNumber++) {
        const select = button(panel, `Ver ${entity} ${code}`);
        if (await select.count()) {
          await select.click();
          await settled();
          await expect(panel.getByRole("region", { name: "Detalle de mantenimiento" })).toBeVisible();
          return;
        }
        await button(panel, "Página siguiente").click();
        await settled();
      }
      throw new Error("Record was not reachable through visible pagination: " + code);
    }
    async function action(
      entityTab: string,
      entity: string,
      code: string,
      label: string,
      suffix: string,
      values: Record<string, string> = {},
      document = false,
      expected = 200
    ) {
      await choose(entityTab, entity, code);
      await button(main.getByRole("region", { name: "Detalle de mantenimiento" }), label).click();
      return submit(label, values, suffix, expected, document);
    }
    async function listOrders(): Promise<number[]> {
      const prefix = `/api/v1/maintenance-management/projects/${current.project_workspace_id}/work-orders`;
      const pending = page.waitForResponse(
        (r) => new URL(r.url()).pathname === prefix && r.request().method() === "GET"
      );
      await tab("Órdenes de trabajo");
      const data = await (await pending).json();
      return data.items.map((row: Row) => row.id);
    }
    try {
      await login("maintenance_preparer");
      const before = await listOrders();
      selected.request = await create(
        "Solicitudes",
        "solicitudes de mantenimiento",
        {
          Código: run + "-MR",
          Descripción: "Browser authored corrective maintenance notification",
          "Activo canónico": String(current.asset_id),
          Prioridad: "HIGH",
        },
        "/requests"
      );
      expect(await listOrders()).toEqual(before);
      selected.schedule = await create(
        "Programación PM",
        "programación preventiva",
        {
          Código: run + "-PM",
          Descripción: "One explicit browser scheduled preventive maintenance occurrence",
          "Activo canónico": String(current.asset_id),
          "Plantilla O4A": String(current.template_id),
          "Fecha de vencimiento": instant(-60),
        },
        "/schedules"
      );
      expect(selected.schedule.status).toBe("DRAFT");
      await screenshot("01-request-pm-draft");
      await login("maintenance_approver");
      selected.schedule = await action(
        "Programación PM",
        "Programación preventiva",
        selected.schedule.code,
        "Aprobar programación",
        `/schedules/${selected.schedule.id}/approve`
      );
      expect(selected.schedule.status).toBe("APPROVED");
      expect(selected.schedule.approved_by).not.toBe(selected.schedule.created_by);
      await login("maintenance_preparer");
      selected.due_event = await action(
        "Programación PM",
        "Programación preventiva",
        selected.schedule.code,
        "Generar evento de vencimiento",
        `/schedules/${selected.schedule.id}/generate-due-event`,
        {},
        false,
        201
      );
      expect(await listOrders()).toEqual(before);
      selected.failure_event = await create(
        "Fallas",
        "eventos de falla",
        {
          Código: run + "-FAIL",
          "Activo canónico": String(current.asset_id),
          "Fecha de falla": instant(-1),
          Síntoma: "Seal oil leak",
          "Modo de falla": "SEAL_LEAK",
          Efecto: "Reduced operating pressure",
        },
        "/failure-events"
      );
      expect(await listOrders()).toEqual(before);
      selected.work_order = await create(
        "Órdenes de trabajo",
        "órdenes de trabajo",
        {
          Código: run + "-WO",
          Descripción: "Inspect and restore seal against browser notification and frozen PM plan",
          "Activo canónico": String(current.asset_id),
          Prioridad: "HIGH",
          "Solicitud de origen": String(selected.request.id),
          "Evento preventivo de origen": String(selected.due_event.id),
          "Falla de origen": String(selected.failure_event.id),
          Responsable: String(current.user_ids.maintenance_executor),
          "Inicio planificado": instant(-3600),
          "Fin planificado": instant(86400),
        },
        "/work-orders"
      );
      expect(selected.work_order.status).toBe("DRAFT");
      expect(selected.work_order.request_id).toBe(selected.request.id);
      expect(selected.work_order.due_event_id).toBe(selected.due_event.id);
      expect(selected.work_order.failure_event_id).toBe(selected.failure_event.id);
      await choose("Órdenes de trabajo", "Órdenes de trabajo", selected.work_order.code);
      await expect(button(main, "Aprobar orden")).toHaveCount(0);
      await screenshot("02-linked-work-order-draft");
      await login("maintenance_approver");
      selected.work_order = await action(
        "Órdenes de trabajo",
        "Órdenes de trabajo",
        selected.work_order.code,
        "Aprobar orden",
        `/work-orders/${selected.work_order.id}/approve`
      );
      expect(selected.work_order.status).toBe("APPROVED");
      expect(selected.work_order.started_at).toBeNull();
      expect(selected.work_order.approved_by).not.toBe(selected.work_order.created_by);
      await screenshot("03-approved-not-started");
      await login("maintenance_executor");
      selected.work_order = await action(
        "Órdenes de trabajo",
        "Órdenes de trabajo",
        selected.work_order.code,
        "Iniciar trabajo",
        `/work-orders/${selected.work_order.id}/start`
      );
      expect(selected.work_order.status).toBe("IN_PROGRESS");
      expect(selected.work_order.completed_at).toBeNull();
      selected.tasks = [];
      for (const [index, task] of selected.work_order.origin_snapshot.job_plan.tasks.entries()) {
        selected.tasks.push(
          await create(
            "Ejecución de tareas",
            "ejecución de tareas",
            {
              "Orden de trabajo": String(selected.work_order.id),
              "Código de tarea": task.code,
              Secuencia: String(index + 1),
              "Resultado de ejecución": "PASS",
              "Observación de ejecución": "Seal task completed and independently inspectable",
              "Fecha de ejecución": instant(),
            },
            "/task-executions",
            true
          )
        );
      }
      expect(selected.tasks.length).toBeGreaterThan(0);
      selected.usages = [];
      for (const [kind, resourceField, resource, unit] of [
        ["LABOR", "Persona que registra horas", current.user_ids.maintenance_executor, "h"],
        ["EQUIPMENT", "Equipo utilizado", current.asset_id, "h"],
        ["MATERIAL", "Material canónico utilizado", current.material_item_id, "EA"],
      ]) {
        selected.usages.push(
          await create(
            "Consumos",
            "consumos operativos",
            {
              "Orden de trabajo": String(selected.work_order.id),
              "Tipo de recurso": String(kind),
              [resourceField]: String(resource),
              "Cantidad utilizada": "1.12345678",
              Unidad: String(unit),
              "Fecha de consumo": instant(),
            },
            "/resource-usages"
          )
        );
      }
      expect(selected.usages.map((row: Row) => row.usage_kind)).toEqual(["LABOR", "EQUIPMENT", "MATERIAL"]);
      expect(selected.usages.every((row: Row) => row.quantity === "1.12345678")).toBe(true);
      selected.condition = await create(
        "Condición",
        "observaciones de condición",
        {
          "Activo canónico": String(current.asset_id),
          Condición: "SEAL_TEMP",
          Severidad: "NORMAL",
          Observación: "Post maintenance operating temperature and vibration stable",
          "Valor de condición": "-2.12345678",
          "Unidad de condición": "C",
          "Fecha de observación": instant(),
        },
        "/condition-readings"
      );
      expect(selected.condition.measured_value).toBe("-2.12345678");
      await screenshot("04-execution-condition-consumption");
      selected.work_order = await action(
        "Órdenes de trabajo",
        "Órdenes de trabajo",
        selected.work_order.code,
        "Completar técnicamente",
        `/work-orders/${selected.work_order.id}/complete`,
        { "Resumen de terminación": "Frozen job tasks passed; labor equipment and material captured through the UI" },
        true
      );
      expect(selected.work_order.status).toBe("COMPLETED");
      expect(selected.work_order.returned_at).toBeNull();
      await expect(button(main, "Retornar a servicio")).toHaveCount(0);
      await screenshot("05-completed-not-returned");
      await login("maintenance_return_acceptor");
      selected.work_order = await action(
        "Órdenes de trabajo",
        "Órdenes de trabajo",
        selected.work_order.code,
        "Retornar a servicio",
        `/work-orders/${selected.work_order.id}/return-service`,
        {
          "Verificación de retorno a servicio": "Independent browser verification accepts technical return to service",
        },
        true
      );
      expect(selected.work_order.status).toBe("RETURNED_TO_SERVICE");
      expect([selected.work_order.started_by, selected.work_order.completed_by]).not.toContain(
        selected.work_order.returned_by
      );
      await screenshot("06-independent-return-terminal");
      // The retained O4B chain has 27 historic facts. These eight additional
      // notifications are explicitly authored through UI, solely to exercise
      // history beyond page 50; they are not the critical work chain or fixtures.
      await login("maintenance_preparer");
      selected.pagination_requests = [];
      for (let index = 0; index < 8; index++)
        selected.pagination_requests.push(
          await create(
            "Solicitudes",
            "solicitudes de mantenimiento",
            {
              Código: `${run}-PAGE-${index + 1}`,
              Descripción: "Browser-only history pagination validation notification",
              "Activo canónico": String(current.asset_id),
              Prioridad: "LOW",
            },
            "/requests"
          )
        );
      await tab("Historial");
      const historyPages: Row[] = [];
      for (let pageNumber = 0; pageNumber < 100; pageNumber++) {
        const latest = [...reads]
          .reverse()
          .find((entry) => entry.path.endsWith("/history") && entry.workspace === current.project_workspace_id);
        if (latest) historyPages.push(latest.response);
        const next = button(main, "Página siguiente del historial");
        if (!(await next.count())) break;
        const pending = page.waitForResponse(
          (r) => new URL(r.url()).pathname.endsWith("/history") && r.request().method() === "GET"
        );
        await next.click();
        historyPages.push(await (await pending).json());
        await settled();
      }
      const history = historyPages.flatMap((data) => data.items ?? []);
      expect(historyPages.length).toBeGreaterThan(1);
      expect(
        history.some((row) => row.work_order_id === selected.work_order.id && row.event_type === "work.return-service")
      ).toBe(true);
      selected.history = history.filter((row) => row.work_order_id === selected.work_order.id);
      await screenshot("07-reachable-immutable-history");
      await login("maintenance_reader");
      await choose("Órdenes de trabajo", "Órdenes de trabajo", selected.work_order.code);
      await expect(main.getByRole("form")).toHaveCount(0);
      for (const name of [
        "Crear órdenes de trabajo",
        "Aprobar orden",
        "Iniciar trabajo",
        "Completar técnicamente",
        "Retornar a servicio",
        "Cancelar orden",
      ])
        await expect(button(main, name)).toHaveCount(0);
      await screenshot("08-reader-terminal-record");
      await page.setViewportSize({ width: 390, height: 844 });
      await field(main, "Submódulo de mantenimiento").selectOption("Cumplimiento PM");
      await settled();
      await screenshot("09-mobile-compliance");
      await page.setViewportSize({ width: 1440, height: 1000 });
      await login("maintenance_executor", fixture.meter);
      const beforeMeter = await listOrders();
      await tab("Lecturas de medidor");
      const meterReads =
        [...reads]
          .reverse()
          .find((entry) => entry.path.endsWith("/meter-readings") && entry.workspace === current.project_workspace_id)
          ?.response?.items ?? [];
      const scaled = (value: string) => {
        const [integer, fraction = ""] = value.split(".");
        return BigInt(integer) * 100000000n + BigInt(fraction.padEnd(8, "0"));
      };
      const maximum = meterReads
        .filter(
          (row: Row) => row.asset_id === current.asset_id && row.meter_definition_id === current.meter_definition_id
        )
        .reduce((value: bigint, row: Row) => {
          const reading = scaled(row.reading_value);
          return reading > value ? reading : value;
        }, 0n);
      const next = maximum + 100012345678n;
      const exact = String(next / 100000000n) + "." + String(next % 100000000n).padStart(8, "0");
      selected.meter_reading = await create(
        "Lecturas de medidor",
        "lecturas de medidor",
        {
          "Activo canónico": String(current.asset_id),
          "Definición de medidor O4A": String(current.meter_definition_id),
          Lectura: exact,
          Unidad: "h",
          "Fecha de observación": instant(),
        },
        "/meter-readings"
      );
      expect(selected.meter_reading.reading_value).toBe(exact);
      expect(await listOrders()).toEqual(beforeMeter);
      await screenshot("10-real-meter-does-not-authorize-work");
      await Promise.all(pendingEvidence);
      expect(errors).toEqual([]);
      expect(
        commands.every((entry) => entry.status < 400 && entry.if_match !== undefined && entry.idempotency_key)
      ).toBe(true);
      expect(commands.filter((entry) => entry.path.endsWith("/work-orders"))).toHaveLength(1);
      expect(commands.filter((entry) => entry.path.endsWith("/return-service"))).toHaveLength(1);
      expect(commands.every((entry) => entry.path.includes("/maintenance-management/"))).toBe(true);
      result = "PASS";
    } finally {
      await Promise.all(pendingEvidence);
      if (result !== "PASS") await screenshot("failure-current-view").catch(() => undefined);
      writeFileSync(
        path.join(output, "browser-evidence.json"),
        JSON.stringify(
          {
            status: result,
            run,
            source_fixture: fixturePath,
            at_utc: new Date().toISOString(),
            ordinary_database_used: false,
            project_14_used: false,
            contexts: { main: fixture.main.project_workspace_id, meter: fixture.meter.project_workspace_id },
            selected,
            commands,
            reads,
            page_errors: errors,
            screenshots: captures,
            visited_views: seen,
            prepared_by_fixture:
              "Existing canonical O4A identities, native evidence references, explicit isolated credentials and maintenance duties/module enablement only. No new O4B business facts were authored by the browser fixture.",
            authored_by_browser:
              "All selected request, PM schedule, due event, failure, linked work order, approval, start, tasks, three usages, condition, completion, service return and meter reading were created by visible UI controls without request mocks, API business writes, injected tokens or storage authentication.",
          },
          null,
          2
        )
      );
      await context.close();
    }
  });
});

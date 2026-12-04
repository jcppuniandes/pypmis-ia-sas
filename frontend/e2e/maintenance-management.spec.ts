import { expect, test, type Locator, type Page } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

type Manifest = {
  database: string;
  ordinary_database_used: boolean;
  tenant_id: number;
  project_workspace_id: number;
  legacy_project_id: number;
  asset_id: number;
  location_id: number;
  password: string;
  users: Record<string, string>;
};
const manifestPath = process.env.O4B_BROWSER_FIXTURE;
const fixture: Manifest | null = manifestPath ? JSON.parse(readFileSync(manifestPath, "utf8")) : null;
const output = path.resolve(process.env.E2E_O4B_OUTPUT ?? "../outputs/.qa/wave-o4b-20261129/chromium");
const button = (scope: Page | Locator, name: string) => scope.getByRole("button", { name, exact: true });
const field = (scope: Page | Locator, name: string) => scope.getByLabel(name, { exact: true });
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

test.describe("O4B maintenance UI on the literal isolated PostgreSQL chain", () => {
  test.skip(!fixture, "Explicit isolated O4B browser fixture required");
  test.use({ actionTimeout: 45_000, navigationTimeout: 120_000 });

  test("UI login, twelve views, explicit request, reader separation and mobile navigation", async ({ browser }) => {
    test.setTimeout(600_000);
    if (!fixture) throw new Error("Missing O4B fixture");
    expect(fixture.database).toBe("postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a");
    expect(fixture.ordinary_database_used).toBe(false);
    expect(fixture.project_workspace_id).not.toBe(14);
    expect(fixture.legacy_project_id).not.toBe(14);
    const baseURL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:5529";
    expect(new URL(baseURL).hostname).toBe("127.0.0.1");
    expect(new URL(baseURL).port).toBe("5529");
    mkdirSync(output, { recursive: true });
    const context = await browser.newContext({ baseURL, viewport: { width: 1440, height: 1000 } });
    const page = await context.newPage();
    const traffic: { method: string; path: string; status: number }[] = [];
    const pageErrors: string[] = [];
    page.on("pageerror", (error) => pageErrors.push(error.message));
    page.on("response", (response) => {
      const pathname = new URL(response.url()).pathname;
      if (pathname.startsWith("/api/"))
        traffic.push({ method: response.request().method(), path: pathname, status: response.status() });
    });
    const prefix = `/api/v1/maintenance-management/projects/${fixture.project_workspace_id}`;
    const route = `/workspaces/${fixture.project_workspace_id}/maintenance-management`;
    const main = page.getByRole("region", { name: "Maintenance Work Management", exact: true });
    const selected: Record<string, unknown> = {};
    const visited: string[] = [];
    let status = "FAIL";
    async function settled() {
      await expect(main).toBeVisible({ timeout: 120_000 });
      await expect(main.locator("[role=status]").filter({ hasText: /^Consultando/ })).toHaveCount(0, {
        timeout: 120_000,
      });
      await expect(main.locator("[role=alert]")).toHaveCount(0);
    }
    async function login(role: string) {
      await page.goto("/login");
      await field(page, "User").fill(fixture!.users[role]);
      await field(page, "Password").fill(fixture!.password);
      const tenant = field(page, "Tenant ID (opcional)");
      if (await tenant.count()) await tenant.fill(String(fixture!.tenant_id));
      const pending = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === "/api/v1/auth/login" && response.request().method() === "POST"
      );
      await button(page, "Sign in").click();
      expect((await pending).status(), `Real login ${role}`).toBe(200);
      await expect(page).toHaveURL(/\/app(?:\/|$)/);
      await page.goto(route);
      await settled();
    }
    try {
      await login("maintenance_preparer");
      for (const tab of tabs) {
        await button(main.getByRole("navigation", { name: "Submódulos de mantenimiento" }), tab).click();
        await settled();
        visited.push(tab);
      }
      await button(main.getByRole("navigation", { name: "Submódulos de mantenimiento" }), "Solicitudes").click();
      await settled();
      await button(main, "Crear solicitudes de mantenimiento").click();
      const editor = main.getByRole("form", { name: "Crear solicitudes de mantenimiento", exact: true });
      const code = `BROWSER-${Date.now()}`;
      await field(editor, "Código").fill(code);
      await field(editor, "Descripción").fill("Observed leak captured explicitly through the real O4B user interface");
      await field(editor, "Activo canónico").selectOption(String(fixture.asset_id));
      await field(editor, "Prioridad").selectOption("HIGH");
      await field(editor, "Motivo operacional").fill(
        "Explicit isolated browser maintenance notification, not a work authorization"
      );
      const pending = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === prefix + "/requests" && response.request().method() === "POST"
      );
      await button(editor, "Confirmar crear solicitudes de mantenimiento").click();
      const response = await pending;
      expect(response.status()).toBe(201);
      const notification = await response.json();
      expect(notification.code).toBe(code);
      expect(notification.status).toBe("OPEN");
      expect(notification.asset_id).toBe(fixture.asset_id);
      expect(notification.project_workspace_id).toBe(fixture.project_workspace_id);
      expect(notification.source_hash).toMatch(/^[a-f0-9]{64}$/);
      selected.request = notification;
      await settled();
      await expect(editor).toHaveCount(0);
      await page.screenshot({ path: path.join(output, "desktop-requests.png"), fullPage: true });
      await page.setViewportSize({ width: 390, height: 844 });
      const mobile = field(main, "Submódulo de mantenimiento");
      await expect(mobile).toBeVisible();
      await mobile.selectOption("Cumplimiento PM");
      await settled();
      await expect(main.getByRole("region", { name: "Cumplimiento PM", exact: true })).toBeVisible();
      await mobile.selectOption("Historial");
      await settled();
      await page.screenshot({ path: path.join(output, "mobile-history.png"), fullPage: true });
      await page.setViewportSize({ width: 1440, height: 1000 });
      await login("maintenance_reader");
      await button(main.getByRole("navigation", { name: "Submódulos de mantenimiento" }), "Solicitudes").click();
      await settled();
      await expect(button(main, "Crear solicitudes de mantenimiento")).toHaveCount(0);
      await expect(main.getByRole("form")).toHaveCount(0);
      await page.screenshot({ path: path.join(output, "reader-requests.png"), fullPage: true });
      expect(pageErrors).toEqual([]);
      expect(traffic.filter((entry) => entry.path.startsWith(prefix) && entry.status >= 400)).toEqual([]);
      const mutations = traffic.filter((entry) => entry.path.startsWith(prefix) && entry.method === "POST");
      expect(mutations).toEqual([{ method: "POST", path: prefix + "/requests", status: 201 }]);
      status = "PASS";
    } finally {
      writeFileSync(
        path.join(output, "browser-evidence.json"),
        JSON.stringify(
          {
            status,
            ordinary_database_used: false,
            project_14_used: false,
            tenant_id: fixture.tenant_id,
            workspace_id: fixture.project_workspace_id,
            visited_tabs: visited,
            selected,
            page_errors: pageErrors,
            traffic,
            evidence_scope:
              "Real UI login and canonical workspace route; one explicit maintenance notification. No route mocks, API auth shortcut, storage injection, costs, inventory or external CMMS writes. Separate backend proof covers full work lifecycle and native-table preservation.",
          },
          null,
          2
        )
      );
      await context.close();
    }
  });
});

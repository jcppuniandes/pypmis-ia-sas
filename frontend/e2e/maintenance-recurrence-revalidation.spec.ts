import { expect, test } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

test.use({ trace: "off", timezoneId: "America/Bogota" });
test("O4B1: abrir recurrencia, consultar obligaciones y verificar las acciones de contador", async ({ page }) => {
  test.skip(!process.env.O4B1_BROWSER_DIR, "Solo clon O4B.1");
  const out = process.env.O4B1_BROWSER_DIR!;
  const f = JSON.parse(
    readFileSync("../outputs/.qa/wave-o4b-close-20261204/chromium/pagination-1206/fixture.json", "utf8")
  ).main;
  expect(f.project_workspace_id).toBe(177375994);
  const base = "http://127.0.0.1:5537";
  await page.route("**/*", async (r) => {
    const u = new URL(r.request().url());
    if (["http:", "https:"].includes(u.protocol) && u.origin !== base) return r.abort();
    return r.continue();
  });
  await page.goto(base + "/login");
  await page.getByLabel("User", { exact: true }).fill(f.users.maintenance_preparer);
  await page.getByLabel("Password", { exact: true }).fill(f.password);
  const tenant = page.getByLabel("Tenant ID (opcional)", { exact: true });
  if (await tenant.count()) await tenant.fill(String(f.tenant_id));
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app/);
  await page.goto(base + "/workspaces/" + f.project_workspace_id + "/maintenance-management");
  const tab = (name: string) =>
    page.getByRole("navigation", { name: "Submódulos de mantenimiento" }).getByRole("button", { name, exact: true });
  await tab("Recurrencia preventiva").click();
  await page.getByText("Preparar revisión", { exact: true }).click();
  await page.getByLabel("Base de programación").selectOption("meter");
  await expect(page.getByLabel("ID de medidor")).toBeVisible();
  const actions = await page
    .getByRole("region", { name: "Recurrencia preventiva" })
    .getByRole("button")
    .allTextContents();
  await page.screenshot({ path: path.join(out, "contador.png") });
  await tab("Cumplimiento por obligaciones").click();
  for (const [label, value] of [
    ["Inicio del período", "2026-12-01T00:00"],
    ["Fin del período", "2026-12-10T00:00"],
    ["Fecha de corte", "2026-12-10T00:00"],
  ]) {
    await page.getByLabel(label).fill(value);
  }
  const pending = page.waitForResponse(
    (r) => r.url().includes("/recurrence/calendar-compliance") && r.status() === 200
  );
  await page.getByRole("button", { name: "Consultar al corte" }).click();
  const summary = await (await pending).json();
  await page.getByRole("button", { name: /En plazo:/ }).click();
  await expect(page.getByText(new RegExp(summary.denominator + " exigibles"))).toBeVisible();
  await page.screenshot({ path: path.join(out, "cumplimiento.png") });
  await page.goto(base + "/login");
  await page.getByLabel("User", { exact: true }).fill(f.users.maintenance_approver);
  await page.getByLabel("Password", { exact: true }).fill(f.password);
  if (await tenant.count()) await tenant.fill(String(f.tenant_id));
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app/);
  await page.goto(base + "/workspaces/" + f.project_workspace_id + "/maintenance-management");
  await tab("Recurrencia preventiva").click();
  await page.getByText("Autorizar reinicio o reemplazo", { exact: true }).click();
  await expect(page.getByRole("form", { name: "Registrar tramo de contador" })).toBeVisible();
  await page.screenshot({ path: path.join(out, "autorizacion.png") });
  writeFileSync(
    path.join(out, "chromium.json"),
    JSON.stringify(
      {
        workspace: f.project_workspace_id,
        actions,
        denominator: summary.denominator,
        on_time: summary.on_time,
        late: summary.late,
        pending: summary.pending,
        at: new Date().toISOString(),
      },
      null,
      2
    )
  );
});

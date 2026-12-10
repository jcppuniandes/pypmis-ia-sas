import { expect, test } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

test.use({ timezoneId: "America/Bogota", trace: "off" });
test("O4B.1: sustituir instrumento físico, conservar acumulado y conciliar exigibles", async ({ page }) => {
  const dir = process.env.O4B1_BROWSER_DIR;
  test.skip(!dir?.endsWith("o4b1-pending"), "Requiere la base de ensayo aislada");
  test.setTimeout(240000);
  const f = JSON.parse(
    readFileSync("../outputs/.qa/wave-o4b-close-20261204/chromium/pagination-1206/fixture.json", "utf8")
  ).main;
  const s = JSON.parse(readFileSync(path.join(dir!, "scenario.json"), "utf8"));
  const base = "http://127.0.0.1:5537";
  expect(f.project_workspace_id).toBe(177375994);
  expect(s.meters[0]).not.toBe(s.meters[1]);
  await page.route("**/*", (r) => (new URL(r.request().url()).origin === base ? r.continue() : r.abort()));
  const login = async (role: string) => {
    await page.goto(base + "/login");
    await page.getByLabel("User", { exact: true }).fill(f.users[role]);
    await page.getByLabel("Password", { exact: true }).fill(f.password);
    const tenant = page.getByLabel("Tenant ID (opcional)", { exact: true });
    if (await tenant.count()) await tenant.fill(String(f.tenant_id));
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL(/\/app/);
    await page.goto(base + "/workspaces/177375994/maintenance-management");
    await page.getByRole("button", { name: "Recurrencia preventiva", exact: true }).click();
  };
  const localMinute = (offset: number) => new Date(Date.now() + (offset - 300) * 60000).toISOString().slice(0, 16);
  const submit = async (form: ReturnType<typeof page.getByRole>, suffix: string) => {
    await form.getByLabel("Documento CDE ID").fill("10");
    await form.getByLabel("Attachment CDE ID").fill("10");
    await form.getByLabel("Motivo operacional").fill("Sustitución física de horómetro en ensayo controlado");
    const response = page.waitForResponse((r) => r.url().endsWith(suffix) && r.request().method() === "POST");
    await form.getByRole("button", { name: /Confirmar/ }).click();
    const r = await response;
    expect(r.status(), await r.text()).toBe(201);
    return r.json();
  };
  await login("maintenance_approver");
  await page.getByText("Autorizar reinicio o reemplazo", { exact: true }).click();
  const form = page.getByRole("form", { name: "Registrar tramo de contador" });
  for (const [label, id] of [
    ["Activo del contador", 9],
    ["Instrumento original de la serie", s.meters[0]],
    ["Instrumento anterior", s.meters[0]],
    ["Instrumento nuevo", s.meters[1]],
  ] as const)
    await form.getByLabel(label, { exact: true }).selectOption(String(id));
  for (const [label, value] of [
    ["Lectura final anterior", "998"],
    ["Lectura inicial del tramo", "0"],
    ["Unidad del instrumento", "h"],
    ["Fecha efectiva del cambio", localMinute(-3)],
  ])
    await form.getByLabel(label).fill(value);
  const segment = await submit(form, "/counter/segments");
  expect(Number(segment.balance)).toBe(998);
  await expect(page.getByText(/Tramo autorizado:/)).toBeVisible();
  await page.screenshot({ path: path.join(dir!, "reemplazo.png") });
  await login("maintenance_executor");
  await page.getByText("Registrar lectura de un tramo", { exact: true }).click();
  await page.getByLabel("ID del tramo autorizado").fill(String(segment.id));
  const reading = page.getByRole("form", { name: "Lectura posterior al cambio" });
  for (const [label, value] of [
    ["Lectura del instrumento", "212"],
    ["Unidad de la lectura", "h"],
    ["Fecha de observación", localMinute(-1)],
  ])
    await reading.getByLabel(label).fill(value);
  const result = await submit(reading, "/segments/" + segment.id + "/readings");
  expect(Number(result.accumulated)).toBe(1210);
  await page.reload();
  await page.getByRole("button", { name: "Cumplimiento por obligaciones", exact: true }).click();
  // Reporting accepts seconds; choose an elapsed instant after the reading was committed.
  const cut = new Date(Date.now() - 300 * 60000).toISOString().slice(0, 23);
  for (const [label, value] of [
    ["Inicio del período", "2026-12-01T00:00"],
    ["Fin del período", cut],
    ["Fecha de corte", cut],
  ])
    await page.getByLabel(label).fill(value);
  const pending = page.waitForResponse((r) => r.url().includes("/recurrence/calendar-compliance"));
  await page.getByRole("button", { name: "Consultar al corte" }).click();
  const response = await pending;
  expect(response.status(), await response.text()).toBe(200);
  const report = await response.json();
  expect(
    report.items
      .filter((i: { key: string[] }) => i.key[0] === s.series)
      .map((i: { key: string[] }) => Number(i.key[3]))
      .sort((a: number, b: number) => a - b)
  ).toEqual([1000, 1100, 1200]);
  await page.getByRole("button", { name: /En plazo:/ }).click();
  await expect(page.getByText(new RegExp(report.denominator + " exigibles"))).toBeVisible();
  writeFileSync(
    path.join(dir!, "mixed.json"),
    JSON.stringify({ segment, reading: result, report, series: s.series, meters: s.meters }, null, 2)
  );
  await page.screenshot({ path: path.join(dir!, "mixto.png") });
});

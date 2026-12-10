import { expect, test } from "@playwright/test";

test("navigation and dashboard scroll independently on wide and narrow screens", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("User").fill("admin");
  await page.getByLabel("Password").fill("1234");
  await page.getByRole("button", { name: /sign in/i }).click();
  const rail = page.getByRole("complementary", { name: "Navegación de módulos" });
  const panel = page.getByRole("region", { name: "Control dashboard", exact: true });
  await expect(panel).toBeVisible();
  const toggle = page.locator(".projectWorkspaceRailToggle");
  if (!(await rail.isVisible())) await toggle.click();
  // Exercise overflow even when the demo project has few modules or no data.
  for (const region of [rail, panel]) {
    await region.evaluate((el) => {
      const spacer = el.ownerDocument.createElement("div");
      spacer.style.height = "1500px";
      el.appendChild(spacer);
    });
  }
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 850 });
    for (const region of [rail, panel]) await region.evaluate((el) => (el.scrollTop = 0));
    for (const [target, other] of [
      [rail, panel],
      [panel, rail],
    ]) {
      const original = await other.evaluate((el) => el.scrollTop);
      await target.hover({ position: { x: 8, y: 8 } });
      await page.mouse.wheel(0, 120);
      await expect.poll(() => target.evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
      expect(await other.evaluate((el) => el.scrollTop)).toBe(original);
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
    }
    await toggle.click();
    await expect(rail).toBeHidden();
    await toggle.click();
    await expect(rail).toBeVisible();
  }
});

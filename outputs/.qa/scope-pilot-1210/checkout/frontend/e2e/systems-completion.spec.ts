import { expect, test, type Locator, type Page } from "@playwright/test";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

type Row = Record<string, unknown>;
const fixturePath = process.env.E2E_O3C_FIXTURE;
const fixture: Row | null = fixturePath ? JSON.parse(readFileSync(fixturePath, "utf8")) : null;
const api = process.env.E2E_API_URL ?? "http://127.0.0.1:8866";
const app = process.env.E2E_BASE_URL ?? "http://127.0.0.1:5526";
const output = path.resolve(process.env.E2E_O3C_OUTPUT ?? "../outputs/.qa/wave-o3c-20261122/chromium");
const button = (scope: Page | Locator, name: string) => scope.getByRole("button", { name, exact: true });
const field = (scope: Page | Locator, name: string) => scope.getByLabel(name, { exact: true });
const form = (scope: Page | Locator, name: string) => scope.getByRole("form", { name, exact: true });
const identity = (row: Row) => Number(row.id);
const reason = "O3C Chromium validation of independent completion commissioning and turnover decisions";

test.use({ trace: "off" });

test.describe("O3C real Chromium release chain", () => {
  test.skip(!fixture, "Requires explicit disposable upstream fixture with no precreated O3C facts");
  test.use({ actionTimeout: 45_000, navigationTimeout: 120_000 });
  test("ADMIN profile through explicit MC RFC RFSU dossier and handover", async ({ browser, request }) => {
    test.setTimeout(2_400_000);
    if (!fixture) throw new Error("Missing isolated O3C fixture");
    expect(new URL(api).hostname).toBe("127.0.0.1");
    expect(new URL(api).port).toBe("8866");
    expect(new URL(app).port).toBe("5526");
    expect(fixture.database).toBe("o3c@127.0.0.1:5569/o3c");
    expect(fixture.project_workspace_id).not.toBe(14);
    expect(fixture.ordinary_database_used).toBe(false);
    expect(fixture.o3c_facts_precreated).toBe(false);
    expect(fixture.completion_profile_precreated).toBe(false);
    const users = fixture.users as Record<string, string>;
    const userIds = fixture.user_ids as Record<string, number>;
    const initialCounts = fixture.completion_counts_before_browser as Record<string, number>;
    expect(Object.values(initialCounts).every((value) => value === 0)).toBe(true);
    const workspace = Number(fixture.project_workspace_id);
    const prefix = `/api/v1/systems-completion/projects/${workspace}`;
    const routes = {
      completion: `/workspaces/${workspace}/systems-completion`,
      commissioning: `/workspaces/${workspace}/commissioning`,
    };
    const doc = `${fixture.document_id}:${fixture.attachment_id}`;
    const asBuiltReference = fixture.as_built_document_reference as Row;
    const asBuiltDoc = `${asBuiltReference.document_id}:${asBuiltReference.attachment_id}`;
    const date = String(fixture.effective_date ?? fixture.effective_at).slice(0, 10);
    const run = Date.now().toString(36).toUpperCase();
    const observed: Row = {};
    let requiredDocumentTypes: string[] = [];
    const steps: Row[] = [];
    const errors: string[] = [];
    const consoleErrors: string[] = [];
    const apiResponses: Row[] = [];
    const visitedViews: Row[] = [];
    const context = await browser.newContext({
      baseURL: app,
      viewport: { width: 1440, height: 1000 },
      timezoneId: "America/Bogota",
    });
    const page = await context.newPage();
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("response", (response) => {
      const url = new URL(response.url());
      if (url.pathname.startsWith("/api/v1/"))
        apiResponses.push({
          method: response.request().method(),
          path: url.pathname,
          status: response.status(),
        });
    });
    await context.tracing.start({ screenshots: true, snapshots: true, sources: true });
    let stage = "ADMIN";
    let currentRole = "";
    let currentMode = "";
    let currentToken = "";
    let passed = false;
    if (existsSync(path.join(output, "summary.json")))
      throw new Error("Preserve previous browser evidence; choose a fresh E2E_O3C_OUTPUT directory");
    mkdirSync(output, { recursive: true });
    await page.goto(app);
    async function session(role: string, mode: "completion" | "commissioning" = "completion", admin = false) {
      if (role === currentRole && mode === currentMode && !admin) return;
      expect(users[role], `Fixture role ${role}`).toBeTruthy();
      const response = await request.post(`${api}/api/v1/auth/login`, {
        data: { tenant_id: fixture!.tenant_id, email: users[role], password: fixture!.password },
        timeout: 120_000,
      });
      expect(response.status(), `Login ${role}`).toBe(200);
      const auth = await response.json();
      currentToken = auth.access_token;
      await page.evaluate(
        (value) =>
          localStorage.setItem(
            "pypmis_auth",
            JSON.stringify({ state: { token: value.access_token, user: value.user }, version: 0 })
          ),
        auth
      );
      currentRole = role;
      currentMode = admin ? "admin" : mode;
      await page.goto(admin ? "/app" : routes[mode]);
      if (admin) {
        await button(page, "Cambiar a ADMIN MODE").click({ timeout: 180_000 });
        for (const name of ["Platform Administration", "Process Configuration"]) {
          const group = button(page, name);
          if ((await group.getAttribute("aria-expanded")) !== "true") await group.click();
        }
        await button(page, "Process & Operational Configuration").click();
        await button(page, "Systems Completion Profiles").click();
        await expect(page.getByRole("region", { name: "Systems Completion Profiles", exact: true })).toBeVisible();
        visitedViews.push({ mode: "ADMIN", view: "Systems Completion Profiles", role });
      } else
        await expect(
          page.getByRole("navigation", {
            name: `${mode === "completion" ? "Systems Completion" : "Commissioning"} Manager submodules`,
            exact: true,
          })
        ).toBeVisible({ timeout: 180_000 });
    }
    async function fill(scope: Page | Locator, values: Row) {
      for (const [name, value] of Object.entries(values)) {
        const control = field(scope, name);
        if ((await control.evaluate((element) => element.tagName)) === "SELECT") {
          await expect(control.locator(`option[value="${String(value)}"]`)).toBeAttached();
          await control.selectOption(String(value));
        } else await control.fill(String(value));
      }
    }
    async function moment() {
      await page.waitForTimeout(1100);
      return page.evaluate(() => {
        const now = new Date();
        return new Date(now.valueOf() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 19);
      });
    }
    async function submit(name: string, endpoint: string, status = 201, configuration = false) {
      const control = form(page, name);
      await expect(control).toBeVisible();
      await field(control, configuration ? "Motivo de configuración" : "Motivo operacional").fill(reason);
      const pending = page.waitForResponse(
        (response) => new URL(response.url()).pathname === endpoint && response.request().method() !== "GET",
        { timeout: 120_000 }
      );
      await button(control, name).click();
      const response = await pending;
      const row = (await response.json()) as Row;
      expect(response.status(), `${stage}/${name}: ${JSON.stringify(row)}`).toBe(status);
      steps.push({ stage, role: currentRole, action: name, path: endpoint, status: response.status(), id: row.id });
      writeFileSync(path.join(output, "running.json"), JSON.stringify({ stage, steps, observed }, null, 2));
      return row;
    }
    async function tab(name: string) {
      await button(page.getByRole("navigation", { name: /Manager submodules$/ }), name).click();
      await button(page, "Actualizar Systems Completion").click();
      visitedViews.push({ mode: currentMode, view: name, role: currentRole });
    }
    async function selectRecord(view: string, id: number, label = view) {
      const row = page
        .getByRole("table", { name: label, exact: true })
        .locator("tbody tr")
        .filter({ has: page.locator(`td:first-child:text-is("${id}")`) });
      await row.getByRole("button").click();
    }
    async function settled() {
      await expect(page.getByText("Consultando Systems Completion…", { exact: true })).toHaveCount(0, {
        timeout: 120_000,
      });
    }
    async function captureRecord(view: string, row: Row, filename: string) {
      const panel = page.getByRole("region", { name: view, exact: true });
      await expect(
        panel
          .getByRole("table", { name: view, exact: true })
          .locator("tbody tr")
          .filter({ has: page.locator(`td:first-child:text-is("${identity(row)}")`) })
      ).toBeVisible();
      await settled();
      await panel.evaluate((element) => element.scrollIntoView({ block: "start" }));
      await page.screenshot({ path: path.join(output, filename) });
    }
    async function create(
      role: string,
      mode: "completion" | "commissioning",
      view: string,
      name: string,
      endpoint: string,
      values: Row,
      configure?: (scope: Locator) => Promise<void>
    ) {
      await session(role, mode);
      await tab(view);
      const panel = page.getByRole("region", { name: view, exact: true });
      await button(panel, `${name}…`).click();
      const scope = panel.locator(".completionForm").first();
      await fill(form(page, name), values);
      if (configure) await configure(scope);
      return submit(name, prefix + endpoint);
    }
    async function act(
      role: string,
      mode: "completion" | "commissioning",
      view: string,
      row: Row,
      name: string,
      endpoint: string,
      configure?: (scope: Locator) => Promise<void>
    ) {
      await session(role, mode);
      await tab(view);
      await selectRecord(view, identity(row));
      await button(page, `${name}…`).click();
      const scope = page
        .getByRole("region", { name: "Registro de completitud seleccionado", exact: true })
        .locator(".completionForm");
      if (configure) await configure(scope);
      return submit(name, `${prefix}${endpoint}/${identity(row)}/actions`, 200);
    }
    async function approve(
      role: string,
      reviewer: string,
      mode: "completion" | "commissioning",
      view: string,
      row: Row,
      endpoint: string
    ) {
      row = await act(role, mode, view, row, "Presentar definición", endpoint);
      return act(reviewer, mode, view, row, "Aprobar definición", endpoint);
    }
    async function source(scope: Locator, label: string, kind: string, id: number) {
      await field(scope, `Tipo ${label}`).selectOption(kind);
      await field(scope, `ID ${label}`).fill(String(id));
      await button(scope, `Consultar ${label}`).click();
      await button(scope, `Fijar ${label}`).click();
    }
    async function docs(scope: Locator, label = "Evidencia CDE", value = doc) {
      await fill(scope, { [label]: value });
    }
    async function prerequisites(scope: Locator) {
      await fill(scope, {
        "Prerrequisitos Sistemas temporales identificados": "true",
        "Prerrequisitos Configuración congelada": "true",
      });
      for (const name of [
        "Sistemas temporales",
        "Aislamiento",
        "Procedimientos de operación",
        "Participación del proveedor",
        "Requisito de seguridad",
        "Permiso",
        "Capacitación",
        "Documentos del proveedor",
        "Configuración",
        "Dossier mínimo",
      ])
        await docs(scope, `Prerrequisitos ${name}`);
    }
    async function criterion(scope: Locator) {
      await button(scope, "Añadir Criterio").click();
      await fill(scope, {
        "Criterio 1 Código": "VALUE-1",
        "Criterio 1 Criterio": "Calibrated synthetic response",
        "Criterio 1 Tipo": "NUMERIC",
        "Criterio 1 Unidad": "bar",
        "Criterio 1 Límite inferior": "1",
        "Criterio 1 Límite superior": "10",
      });
    }
    async function procedure(
      role: string,
      view: string,
      endpoint: string,
      packageId: number,
      typeLabel: string,
      type: string
    ) {
      let row = await create(
        role,
        "commissioning",
        view,
        `Crear procedimiento de ${endpoint.startsWith("/pre") ? "precommissioning" : "commissioning"}`,
        endpoint,
        {
          Código: `${type}-${run}`,
          Título: "Controlled synthetic procedure",
          Paquete: packageId,
          Propósito: "Verify the defined synthetic subsystem",
          Método: "Structured observations against governed limits",
          [typeLabel]: type,
          "Evidencia CDE": doc,
          "Requisitos de seguridad": doc,
          "Documentación del proveedor": doc,
        },
        async (scope) => {
          await button(scope, "Añadir Paso").click();
          await fill(scope, {
            "Paso 1 Código": "STEP-1",
            "Paso 1 Instrucción": "Perform synthetic verification without operating real equipment",
          });
          await criterion(scope);
          await button(scope, "Añadir Referencias Engineering").click();
          await source(scope, "Referencias Engineering 1", "IFC_RELEASE", Number(fixture!.ifc_id));
        }
      );
      row = await approve(role, "commissioning_verifier", "commissioning", view, row, endpoint);
      return row;
    }
    async function execution(
      role: string,
      view: string,
      endpoint: string,
      procedureId: number,
      testId?: number,
      fail = false,
      predecessor?: number
    ) {
      const name = endpoint.startsWith("/pre")
        ? "Planificar ejecución de precommissioning"
        : endpoint === "/test-executions"
          ? "Planificar ejecución de prueba"
          : "Planificar ejecución de commissioning";
      let row = await create(
        role,
        "commissioning",
        view,
        name,
        endpoint,
        {
          Código: `EXEC-${steps.length}-${run}`,
          "Procedimiento aprobado": procedureId,
          ...(testId ? { "Definición de prueba": testId } : {}),
          "Momento planificado": await moment(),
          "Condiciones de ejecución": "Safe synthetic demonstration, no industrial equipment operated",
          "Evidencia CDE": doc,
          ...(predecessor ? { "Ejecución anterior ID": predecessor } : {}),
        },
        async (scope) => {
          await field(scope, "Participantes IDs separados por coma").fill(String(userIds[role]));
        }
      );
      row = await act(role, "commissioning", view, row, "Preparar ejecución", endpoint);
      row = await act(role, "commissioning", view, row, "Iniciar ejecución", endpoint);
      row = await act(role, "commissioning", view, row, "Presentar resultados", endpoint, async (scope) => {
        await fill(scope, { "Momento real de ejecución": await moment(), "Evidencia CDE": doc });
        await field(scope, "VALUE-1 Valor").fill(fail ? "20" : "5");
        await scope.getByRole("checkbox", { name: /STEP-1/ }).check();
      });
      return act(
        "commissioning_verifier",
        "commissioning",
        view,
        row,
        fail ? "Verificar FAIL" : "Verificar PASS",
        endpoint
      );
    }
    let system: Row = {},
      subsystem: Row = {},
      completionPackage: Row = {};
    const target = (packageId?: number) => ({
      Sistema: identity(system),
      Subsistema: identity(subsystem),
      ...(packageId ? { Paquete: packageId } : {}),
    });
    async function readiness(stageName: string, packageId: number, persist = false) {
      await session("completion_preparer", "completion");
      await tab("Readiness");
      const panel = page.getByRole("region", { name: "Readiness", exact: true });
      await fill(panel, {
        "Etapa de readiness": stageName,
        "Sistema ID de consulta": identity(system),
        "Subsistema ID de consulta": identity(subsystem),
        [`Paquete ${stageName === "COMPLETION" ? "Completion" : stageName === "RFC" ? "Pre-Commissioning" : stageName === "RFSU" ? "Commissioning" : "Turnover"} ID de consulta`]:
          packageId,
      });
      const pending = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === prefix + "/readiness" && response.request().method() === "GET"
      );
      await button(panel, "Consultar Readiness").click();
      const response = await pending;
      const result = (await response.json()) as Row;
      expect(response.status()).toBe(200);
      expect(result.state, JSON.stringify(result)).toBe("READY");
      observed[`${stageName}_readiness`] = result.state;
      if (persist) {
        await button(panel, "Registrar evaluación de readiness…").click();
        await submit("Registrar evaluación de readiness", prefix + "/readiness/assess");
      }
      return result;
    }
    try {
      await session("completion_preparer");
      const baseline = await request.get(`${api}${prefix}/dashboard`, {
        headers: { Authorization: `Bearer ${currentToken}`, "X-Tenant-ID": String(fixture.tenant_id) },
      });
      expect(baseline.status()).toBe(200);
      const baselineCounts = (await baseline.json()).counts as Record<string, number>;
      expect(Object.values(baselineCounts).every((value) => value === 0)).toBe(true);
      observed.initial_counts = baselineCounts;
      await session("completion_configurator", "completion", true);
      await button(page, "Nuevo perfil de completitud").click();
      await fill(form(page, "Crear perfil de completitud"), {
        "Código del perfil de completitud": `BROWSER-${run}`,
        "Nombre del perfil de completitud": "O3C real Chromium profile",
      });
      const profile = await submit(
        "Crear perfil de completitud",
        "/api/v1/systems-completion/admin/profiles",
        201,
        true
      );
      observed.profile = profile.id;
      requiredDocumentTypes = (profile.content_json as Row).required_turnover_document_types as string[];
      expect(requiredDocumentTypes.length).toBeGreaterThan(0);
      await session("completion_publisher", "completion", true);
      await selectRecord("Perfiles de completitud", identity(profile));
      await button(page, "Publicar perfil de completitud…").click();
      await submit(
        "Publicar perfil de completitud",
        `/api/v1/systems-completion/admin/profiles/${identity(profile)}/publish`,
        200
      );
      await expect(
        page.getByRole("heading", { name: "O3C real Chromium profile · PUBLISHED", exact: true })
      ).toBeVisible();
      await expect(form(page, "Guardar perfil de completitud")).toHaveCount(0);
      await settled();
      await page
        .getByRole("region", { name: "Systems Completion Profiles", exact: true })
        .evaluate((element) => element.scrollIntoView({ block: "start" }));
      await page.screenshot({ path: path.join(output, "01-admin-published.png") });
      stage = "SYSTEMIZATION";
      let plan = await create(
        "completion_definer",
        "completion",
        "Systemization",
        "Crear plan de sistematización",
        "/systemization-plans",
        {
          Código: `PLAN-${run}`,
          Título: "O3C physical systemization",
          "Vigente desde": date,
          "Estrategia de sistematización": "Partition canonical constructed Scope and IWP identities",
          "Evidencia CDE": doc,
        }
      );
      plan = await approve(
        "completion_definer",
        "completion_approver",
        "completion",
        "Systemization",
        plan,
        "/systemization-plans"
      );
      system = await create("completion_definer", "completion", "Systems Register", "Crear sistema", "/systems", {
        Código: `SYSTEM-${run}`,
        Título: "O3C synthetic process system",
        "Vigente desde": date,
        "Plan de sistematización": identity(plan),
        "Tipo de sistema": "PROCESS",
        Disciplina: "CIVIL",
        "Responsable usuario ID": userIds.completion_definer,
        "Evidencia CDE": doc,
      });
      system = await approve(
        "completion_definer",
        "completion_approver",
        "completion",
        "Systems Register",
        system,
        "/systems"
      );
      observed.system = system.id;
      subsystem = await create("completion_definer", "completion", "Subsystems", "Crear subsistema", "/subsystems", {
        Código: `SUBSYSTEM-${run}`,
        Título: "O3C controlled subsystem",
        "Vigente desde": date,
        Sistema: identity(system),
        Disciplina: "CIVIL",
        "Responsable usuario ID": userIds.completion_definer,
        "Evidencia CDE": doc,
      });
      subsystem = await approve(
        "completion_definer",
        "completion_approver",
        "completion",
        "Subsystems",
        subsystem,
        "/subsystems"
      );
      observed.subsystem = subsystem.id;
      await create("completion_definer", "completion", "Boundaries", "Registrar límite del sistema", "/boundaries", {
        Código: `BOUNDARY-${run}`,
        ...target(),
        "Tipo de límite": "PHYSICAL",
        Descripción: "Explicit synthetic physical construction boundary",
        "Fecha efectiva": await moment(),
        "Evidencia CDE": doc,
      });
      for (const [kind, sourceKind, sourceId] of [
        ["SCOPE", "SCOPE", fixture.scope_item_id],
        ["AWP", "IWP", fixture.iwp_id],
      ])
        await create(
          "completion_definer",
          "completion",
          "Scope and Package Mappings",
          "Vincular alcance o paquete",
          "/mappings",
          {
            Código: `${kind}-${run}`,
            ...target(),
            "Tipo de mapping": kind,
            ...(kind === "SCOPE" ? { Cantidad: "1", Unidad: fixture.scope_unit } : {}),
            "Fecha efectiva": await moment(),
            "Decisión del vínculo": "SET",
            "Evidencia CDE": doc,
          },
          async (scope) => {
            await field(scope, "Clase Identidad vinculada").selectOption(String(sourceKind));
            await field(scope, "Identidad vinculada").selectOption(String(sourceId));
          }
        );
      stage = "COMPLETION";
      completionPackage = await create(
        "completion_preparer",
        "completion",
        "Completion Packages",
        "Crear paquete de completitud",
        "/packages",
        {
          Código: `PACKAGE-${run}`,
          Título: "O3C mechanical completion boundary",
          "Vigente desde": date,
          ...target(),
          "Tipo de completitud": "MECHANICAL",
          Disciplina: "CIVIL",
          "Responsable usuario ID": userIds.completion_preparer,
          "Evidencia CDE": doc,
        }
      );
      const item = await create(
        "completion_preparer",
        "completion",
        "Completion Items",
        "Crear ítem de completitud",
        "/items",
        {
          Código: `ITEM-${run}`,
          Título: "Canonical constructed item",
          ...target(identity(completionPackage)),
          "Tipo de ítem": "STRUCTURE",
          "Evidencia CDE": doc,
        },
        async (scope) => {
          await button(scope, "Añadir Identidad del ítem").click();
          await field(scope, "Identidad de Identidad del ítem 1").selectOption("PINNED_SOURCE");
          await source(scope, "Identidad del ítem 1", "FIELD_PRODUCTION", Number(fixture!.production_id));
        }
      );
      const requirements: Row[] = [];
      for (const [index, kind] of ["CONSTRUCTION", "QUALITY_ACCEPTANCE", "CHECK_SHEET", "DOCUMENT"].entries())
        requirements.push(
          await create(
            "completion_preparer",
            "completion",
            "Completion Requirements",
            "Crear requisito de completitud",
            "/requirements",
            {
              Código: `REQ-${index}-${run}`,
              Título: `Mandatory ${kind}`,
              ...target(identity(completionPackage)),
              "Ítem de completitud": identity(item),
              "Tipo de requisito": kind,
              "Criterio de aceptación": "Current native evidence and independent completion acceptance",
              "Tipo de evidencia": kind === "DOCUMENT" ? "DOCUMENT" : kind === "CHECK_SHEET" ? "CHECK_SHEET" : "SOURCE",
              "Requisito obligatorio": "true",
              "Rol responsable": "completion_preparer",
              Secuencia: (index + 1) * 10,
              ...(kind === "CONSTRUCTION" || kind === "QUALITY_ACCEPTANCE"
                ? { Cantidad: "1", Unidad: fixture.scope_unit }
                : {}),
              ...(kind === "DOCUMENT" ? { "Documento del requisito": doc } : {}),
            },
            kind === "CONSTRUCTION" || kind === "QUALITY_ACCEPTANCE"
              ? (scope) =>
                  source(
                    scope,
                    "Fuente del requisito",
                    kind === "CONSTRUCTION" ? "FIELD_PRODUCTION" : "QUALITY_ACCEPTANCE",
                    Number(kind === "CONSTRUCTION" ? fixture.production_id : fixture.quality_acceptance_id)
                  )
              : undefined
          )
        );
      completionPackage = await approve(
        "completion_preparer",
        "completion_approver",
        "completion",
        "Completion Packages",
        completionPackage,
        "/packages"
      );
      observed.completion_package = completionPackage.id;
      let template = await create(
        "completion_preparer",
        "completion",
        "Check Sheet Templates",
        "Crear plantilla de check sheet",
        "/check-sheets",
        {
          Código: `SHEET-${run}`,
          Título: "Governed mechanical checks",
          "Vigente desde": date,
          "Tipo de check sheet": "MECHANICAL",
          "Evidencia CDE": doc,
        },
        async (scope) => {
          await button(scope, "Añadir Punto de checklist").click();
          await fill(scope, {
            "Punto de checklist 1 Código": "VISUAL",
            "Punto de checklist 1 Descripción del punto": "Installation matches approved boundary",
            "Punto de checklist 1 Tipo de respuesta": "PASS_FAIL",
          });
        }
      );
      template = await approve(
        "completion_preparer",
        "completion_approver",
        "completion",
        "Check Sheet Templates",
        template,
        "/check-sheets"
      );
      let check = await create(
        "completion_preparer",
        "completion",
        "Check Sheets",
        "Registrar ejecución de check sheet",
        "/check-sheet-executions",
        {
          Código: `CHECK-${run}`,
          ...target(identity(completionPackage)),
          "Momento real de ejecución": await moment(),
          "Evidencia CDE": doc,
        },
        async (scope) => {
          await field(scope, "Requisitos cubiertos IDs separados por coma").fill(String(requirements[2].id));
          await field(scope, "Plantilla de completitud").selectOption(String(template.id));
          await field(scope, "VISUAL Respuesta").selectOption("PASS");
          await docs(scope, "VISUAL Evidencia CDE");
        }
      );
      for (const name of ["Preparar check sheet", "Iniciar check sheet", "Presentar check sheet"])
        check = await act("completion_preparer", "completion", "Check Sheets", check, name, "/check-sheet-executions");
      check = await act(
        "completion_verifier",
        "completion",
        "Check Sheets",
        check,
        "Verificar check sheet",
        "/check-sheet-executions"
      );
      check = await act(
        "completion_acceptor",
        "completion",
        "Check Sheets",
        check,
        "Aceptar check sheet",
        "/check-sheet-executions"
      );
      observed.check = check.id;
      let punch = await create(
        "completion_preparer",
        "completion",
        "Punch",
        "Registrar punch de completitud",
        "/punch",
        {
          Código: `PUNCH-${run}`,
          Título: "Synthetic label verification",
          Descripción: "Controlled synthetic completion punch, not Quality NCR",
          ...target(identity(completionPackage)),
          "Categoría de punch": "BLOCKING",
          "Responsable usuario ID": userIds.completion_preparer,
          "Evidencia CDE": doc,
        }
      );
      punch = await act("completion_preparer", "completion", "Punch", punch, "Iniciar corrección de punch", "/punch");
      punch = await act("completion_preparer", "completion", "Punch", punch, "Completar punch", "/punch", (scope) =>
        docs(scope)
      );
      punch = await act(
        "completion_verifier",
        "completion",
        "Punch",
        punch,
        "Cerrar punch",
        "/punch",
        async (scope) => {
          await docs(scope);
          await source(
            scope,
            "Evidencia de verificación",
            "QUALITY_ACCEPTANCE",
            Number(fixture!.quality_acceptance_id)
          );
        }
      );
      observed.punch = punch.id;
      await readiness("COMPLETION", identity(completionPackage), true);
      const mc = await create(
        "completion_approver",
        "completion",
        "Mechanical Completion",
        "Emitir Mechanical Completion",
        "/mechanical-completion",
        {
          "Código de certificado": `MC-${run}`,
          ...target(identity(completionPackage)),
          "Fecha efectiva": await moment(),
          "Evidencia CDE": doc,
        }
      );
      observed.mc = mc.id;
      await captureRecord("Mechanical Completion", mc, "02-mechanical-completion.png");
      stage = "PRECOMMISSIONING";
      let prePackage = await create(
        "precommissioning_executor",
        "commissioning",
        "Pre-Commissioning Packages",
        "Crear paquete de precommissioning",
        "/precommissioning-packages",
        {
          Código: `PRE-${run}`,
          Título: "Controlled precommissioning",
          ...target(),
          "Responsable usuario ID": userIds.precommissioning_executor,
          "Certificado Mechanical Completion": identity(mc),
          "Evidencia CDE": doc,
        },
        async (scope) => {
          await prerequisites(scope);
          await field(scope, "Actividades obligatorias").selectOption("CLEANING");
        }
      );
      prePackage = await approve(
        "precommissioning_executor",
        "commissioning_verifier",
        "commissioning",
        "Pre-Commissioning Packages",
        prePackage,
        "/precommissioning-packages"
      );
      const preProcedure = await procedure(
        "precommissioning_executor",
        "Pre-Commissioning Procedures",
        "/precommissioning-procedures",
        identity(prePackage),
        "Actividad",
        "CLEANING"
      );
      observed.precommissioning_execution = (
        await execution(
          "precommissioning_executor",
          "Pre-Commissioning Executions",
          "/precommissioning-executions",
          identity(preProcedure)
        )
      ).id;
      await readiness("RFC", identity(prePackage));
      const rfc = await create("startup_approver", "commissioning", "RFC", "Emitir Ready for Commissioning", "/rfc", {
        "Código de certificado": `RFC-${run}`,
        ...target(identity(prePackage)),
        "Fecha efectiva": await moment(),
        "Evidencia CDE": doc,
      });
      observed.rfc = rfc.id;
      stage = "COMMISSIONING";
      let commPackage = await create(
        "commissioning_executor",
        "commissioning",
        "Commissioning Packages",
        "Crear paquete de commissioning",
        "/commissioning-packages",
        {
          Código: `COMM-${run}`,
          Título: "Controlled commissioning",
          ...target(),
          "Responsable usuario ID": userIds.commissioning_executor,
          "Certificado RFC": identity(rfc),
          "Alcance del commissioning": "Synthetic subsystem functional verification",
          "Evidencia CDE": doc,
        },
        async (scope) => {
          await prerequisites(scope);
          await button(scope, "Añadir Sistema incluido").click();
          await fill(scope, {
            "Sistema incluido 1 Sistema": identity(system),
            "Sistema incluido 1 Subsistema": identity(subsystem),
          });
        }
      );
      commPackage = await approve(
        "commissioning_executor",
        "commissioning_verifier",
        "commissioning",
        "Commissioning Packages",
        commPackage,
        "/commissioning-packages"
      );
      const commProcedure = await procedure(
        "commissioning_executor",
        "Commissioning Procedures",
        "/commissioning-procedures",
        identity(commPackage),
        "Tipo de procedimiento",
        "FUNCTIONAL"
      );
      observed.commissioning_execution = (
        await execution(
          "commissioning_executor",
          "Commissioning Executions",
          "/commissioning-executions",
          identity(commProcedure)
        )
      ).id;
      let testDefinition = await create(
        "commissioning_executor",
        "commissioning",
        "Functional Tests",
        "Definir prueba de commissioning",
        "/tests",
        {
          Código: `TEST-${run}`,
          Título: "Governed independent functional response",
          "Paquete de commissioning": identity(commPackage),
          "Procedimiento aprobado": identity(commProcedure),
          "Tipo de prueba": "FUNCTIONAL",
          "Prueba obligatoria": "true",
          "Evidencia CDE": doc,
        },
        criterion
      );
      testDefinition = await approve(
        "commissioning_executor",
        "commissioning_verifier",
        "commissioning",
        "Functional Tests",
        testDefinition,
        "/tests"
      );
      const failed = await execution(
        "commissioning_executor",
        "Functional Test Executions",
        "/test-executions",
        identity(commProcedure),
        identity(testDefinition),
        true
      );
      const passedTest = await execution(
        "commissioning_executor",
        "Functional Test Executions",
        "/test-executions",
        identity(commProcedure),
        identity(testDefinition),
        false,
        identity(failed)
      );
      expect(failed.status).toBe("FAILED");
      expect(passedTest.status).toBe("PASSED");
      observed.failed_test = failed.id;
      observed.passed_test = passedTest.id;
      let deficiency = await create(
        "commissioning_executor",
        "commissioning",
        "Deficiencies",
        "Registrar deficiencia de commissioning",
        "/deficiencies",
        {
          Código: `DEF-${run}`,
          Título: "Synthetic response verification",
          Descripción: "Independent functional verification without creating Quality NCR",
          ...target(identity(commPackage)),
          "Tipo de deficiencia": "FUNCTIONAL",
          Bloqueante: "true",
          "Responsable usuario ID": userIds.commissioning_executor,
          Vencimiento: date,
          "Evidencia CDE": doc,
        }
      );
      deficiency = await act(
        "commissioning_executor",
        "commissioning",
        "Deficiencies",
        deficiency,
        "Iniciar corrección",
        "/deficiencies"
      );
      deficiency = await act(
        "commissioning_executor",
        "commissioning",
        "Deficiencies",
        deficiency,
        "Completar deficiencia",
        "/deficiencies",
        (scope) => docs(scope)
      );
      deficiency = await act(
        "commissioning_verifier",
        "commissioning",
        "Deficiencies",
        deficiency,
        "Verificar deficiencia",
        "/deficiencies",
        async (scope) => {
          await docs(scope);
          await source(scope, "Verificación funcional", "FUNCTIONAL_TEST_EXECUTION", identity(passedTest));
        }
      );
      observed.deficiency = deficiency.id;
      await readiness("RFSU", identity(commPackage));
      const rfsu = await create("startup_approver", "commissioning", "RFSU", "Emitir Ready for Start-Up", "/rfsu", {
        "Código de certificado": `RFSU-${run}`,
        ...target(identity(commPackage)),
        "Fecha efectiva": await moment(),
        "Evidencia CDE": doc,
      });
      observed.rfsu = rfsu.id;
      await captureRecord("RFSU", rfsu, "03-rfsu-explicit.png");
      stage = "TURNOVER";
      let turnover = await create(
        "turnover_preparer",
        "completion",
        "Turnover Packages",
        "Preparar paquete de turnover",
        "/turnover-packages",
        {
          Código: `TURNOVER-${run}`,
          Título: "Controlled formal system handover",
          "Vigente desde": date,
          ...target(),
          "Certificado RFSU": identity(rfsu),
          "Requiere As Built": "true",
          "Evidencia CDE": doc,
        },
        async (scope) => {
          await field(scope, "Documentos obligatorios del dossier").selectOption(requiredDocumentTypes);
        }
      );
      turnover = await act(
        "turnover_preparer",
        "completion",
        "Turnover Packages",
        turnover,
        "Presentar paquete turnover",
        "/turnover-packages"
      );
      turnover = await act(
        "turnover_acceptor",
        "completion",
        "Turnover Packages",
        turnover,
        "Aprobar paquete turnover",
        "/turnover-packages"
      );
      observed.turnover_package = turnover.id;
      let dossier = await create(
        "turnover_preparer",
        "completion",
        "Turnover Dossiers",
        "Preparar dossier de turnover",
        "/dossiers",
        { Código: `DOSSIER-${run}`, "Paquete de turnover": identity(turnover) },
        async (scope) => {
          for (const [index, kind] of requiredDocumentTypes.entries()) {
            await button(scope, "Añadir Entrada documental").click();
            const label = `Entrada documental ${index + 1}`;
            await fill(scope, {
              [`${label} Tipo documental`]: kind,
              [`${label} Documento CDE`]: kind === "AS_BUILT" ? asBuiltDoc : doc,
              [`${label} Descripción del documento`]: `Governed native documentation for ${kind}`,
            });
            if (kind === "AS_BUILT")
              await source(
                scope,
                `${label} Fuente opcional del documento`,
                "ENGINEERING_REVISION",
                Number(fixture!.as_built_revision_id)
              );
          }
        }
      );
      dossier = await act(
        "turnover_preparer",
        "completion",
        "Turnover Dossiers",
        dossier,
        "Presentar dossier",
        "/dossiers"
      );
      dossier = await act(
        "turnover_acceptor",
        "completion",
        "Turnover Dossiers",
        dossier,
        "Verificar dossier",
        "/dossiers"
      );
      observed.dossier = dossier.id;
      await readiness("TURNOVER", identity(turnover));
      const acceptance = await create(
        "turnover_acceptor",
        "completion",
        "Handover",
        "Aceptar entrega formal",
        "/turnover-acceptances",
        {
          Código: `HANDOVER-${run}`,
          "Paquete de turnover": identity(turnover),
          "Dossier verificado": identity(dossier),
          "Fecha efectiva": await moment(),
          "Parte que entrega": "Synthetic constructor",
          "Parte que recibe": "Synthetic owner",
          "Condiciones de entrega": "Isolated governed validation only, no operational or CMMS activation",
          "Evidencia CDE": doc,
        }
      );
      observed.turnover_acceptance = acceptance.id;
      await captureRecord("Handover", acceptance, "04-turnover-accepted.png");
      stage = "TRACE_HISTORY_MOBILE";
      await tab("Trace");
      await fill(page.getByRole("region", { name: "Trace", exact: true }), {
        "Sistema ID de consulta": identity(system),
      });
      await button(page, "Consultar Trace").click();
      await expect(page.getByRole("table", { name: "Trace history", exact: true })).toBeVisible();
      await settled();
      await page
        .getByRole("region", { name: "Trace", exact: true })
        .evaluate((element) => element.scrollIntoView({ block: "start" }));
      await page.screenshot({ path: path.join(output, "05-trace.png") });
      await tab("History");
      await expect(page.getByRole("table", { name: "History items", exact: true })).toBeVisible();
      await expect(
        page.getByRole("table", { name: "History items", exact: true }).locator("tbody td:first-child").first()
      ).toHaveText(/^\d+$/);
      await settled();
      await page
        .getByRole("region", { name: "History", exact: true })
        .evaluate((element) => element.scrollIntoView({ block: "start" }));
      await page.screenshot({ path: path.join(output, "06-history.png") });
      stage = "ADVERTISED_VIEWS_READ_ONLY";
      for (const mode of ["completion", "commissioning"] as const) {
        // This actor has read/configuration duties, never operational O3C
        // creation or acceptance duties. The sweep performs navigation only.
        await session("completion_configurator", mode);
        const readOnlyStart = apiResponses.length;
        const navigation = page.getByRole("navigation", { name: /Manager submodules$/ });
        const advertised = (await navigation.getByRole("button").allTextContents()).map((name) => name.trim());
        expect(advertised.length).toBeGreaterThan(0);
        for (const name of advertised) {
          await tab(name);
          await expect(page.getByRole("region", { name, exact: true })).toBeVisible();
          await settled();
          await expect(page.getByRole("alert")).toHaveCount(0);
        }
        observed[`${mode}_advertised_views_reviewed`] = advertised;
        expect(apiResponses.slice(readOnlyStart).every((response) => response.method === "GET")).toBe(true);
      }
      stage = "TRACE_HISTORY_MOBILE";
      await readiness("TURNOVER", identity(turnover));
      await settled();
      await page.setViewportSize({ width: 390, height: 844 });
      await expect(field(page, "Vista del módulo")).toBeVisible();
      await page.screenshot({ path: path.join(output, "07-mobile-ready.png"), fullPage: true });
      observed.mobile = await page.evaluate(() => ({
        width: innerWidth,
        scroll: document.documentElement.scrollWidth,
      }));
      expect((observed.mobile as { scroll: number }).scroll).toBeLessThanOrEqual(390);
      expect(errors).toEqual([]);
      expect(consoleErrors).toEqual([]);
      expect(
        apiResponses.filter((response) => Number(response.status) < 200 || Number(response.status) >= 300)
      ).toEqual([]);
      passed = true;
    } finally {
      if (!passed)
        await page.screenshot({ path: path.join(output, "failure.png"), fullPage: true }).catch(() => undefined);
      writeFileSync(
        path.join(output, "summary.json"),
        JSON.stringify(
          {
            passed,
            stage,
            tenant_id: fixture.tenant_id,
            project_workspace_id: workspace,
            methods:
              "Real Chromium and APIs, all O3C mutations through operator UI, one browser context, no precreated completion facts",
            steps,
            api_responses: apiResponses,
            console_errors: consoleErrors,
            visited_views: visitedViews,
            observed,
            errors,
            finished_at: new Date().toISOString(),
          },
          null,
          2
        )
      );
      await context.tracing.stop({ path: path.join(output, "trace.zip") });
      await context.close();
    }
  });
});

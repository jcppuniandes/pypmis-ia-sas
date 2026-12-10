import { expect, test, type Locator, type Page } from "@playwright/test";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import path from "node:path";

type Row = Record<string, unknown>;
type Mode = "assets" | "operations" | "admin";
type DocumentReference = { document_id: number; attachment_id: number };
type Manifest = {
  database: string;
  ordinary_database_used: boolean;
  o4a_facts_precreated: boolean;
  asset_profile_precreated: boolean;
  asset_counts_before_browser: Record<string, number>;
  tenant_id: number;
  project_workspace_id: number;
  legacy_project_id: number;
  password: string;
  users: Record<string, string>;
  user_ids: Record<string, number>;
  asset_skill_role_id: number;
  system_id: number;
  subsystem_id: number;
  scope_id: number;
  ifc_id: number;
  material_item_id: number;
  vendor_id: number;
  turnover_acceptance_id: number;
  document_reference: DocumentReference;
  as_built_revision_id: number;
  as_built_document_reference: DocumentReference;
};

const fixturePath = process.env.O4A_BROWSER_FIXTURE ?? process.env.E2E_O4A_FIXTURE;
const fixture: Manifest | null = fixturePath ? JSON.parse(readFileSync(fixturePath, "utf8")) : null;
const api = process.env.E2E_API_URL ?? "http://127.0.0.1:8868";
const app = process.env.E2E_BASE_URL ?? "http://127.0.0.1:5528";
const output = path.resolve(process.env.E2E_O4A_OUTPUT ?? "../outputs/.qa/wave-o4a-20261124/chromium");
const button = (scope: Page | Locator, name: string) => scope.getByRole("button", { name, exact: true });
const field = (scope: Page | Locator, name: string) => scope.getByLabel(name, { exact: true });
const form = (scope: Page | Locator, name: string) => scope.getByRole("form", { name, exact: true });
const id = (row: Row) => Number(row.id);
const reason = "O4A real Chromium independent asset, operations and external adoption validation";
function codeSnapshot() {
  const repository = path.resolve(process.cwd(), "..");
  const files: Record<string, string> = {};
  const add = (filename: string) => {
    files[path.relative(repository, filename).replaceAll("\\", "/")] = createHash("sha256")
      .update(readFileSync(filename))
      .digest("hex");
  };
  const walk = (directory: string) => {
    for (const entry of readdirSync(directory, { withFileTypes: true })) {
      if (entry.name === "__pycache__" || entry.name === ".pytest_cache" || entry.name.endsWith(".pyc")) continue;
      const filename = path.join(directory, entry.name);
      if (entry.isDirectory()) walk(filename);
      else if (entry.isFile()) add(filename);
    }
  };
  walk(path.join(repository, "backend/app"));
  walk(path.join(repository, "frontend/src"));
  for (const entry of readdirSync(path.join(repository, "backend/tests"), { withFileTypes: true }))
    if (entry.isFile() && /^(test_)?asset_information.*\.py$/.test(entry.name))
      add(path.join(repository, "backend/tests", entry.name));
  for (const filename of [
    "backend/alembic/versions/20261124_0083_asset_information.py",
    "backend/alembic/versions/20261124_0083_asset_information.sql",
    "frontend/e2e/asset-information.spec.ts",
  ])
    add(path.join(repository, filename));
  const sorted = Object.fromEntries(Object.entries(files).sort(([left], [right]) => left.localeCompare(right)));
  return {
    file_count: Object.keys(sorted).length,
    sha256: createHash("sha256").update(JSON.stringify(sorted)).digest("hex"),
    files: sorted,
  };
}
const actionSuffixes: Record<string, string> = {
  "Someter candidato": "actions",
  "Validar candidato": "actions",
  "Aprobar definición independiente": "actions",
  "Marcar plantilla lista para CMMS": "actions",
  "Definir atributo de clase": "attributes",
  "Definir mapping de campo CMMS": "field-mappings",
  "Adoptar datos técnicos": "adopt",
  "Activar activo por decisión explícita": "activate",
  "Validar campos del paquete": "validate",
  "Evaluar campos y registrar validación CMMS": "evaluate",
  "Marcar paquete listo": "ready",
  "Generar exportación (no importación)": "export",
  "Registrar adopción externa explícita": "adoption-decisions",
  "Publicar clase independiente": "publish",
  "Publicar contrato CMMS independiente": "publish",
  "Aprobar ubicación independiente": "approve",
  "Aprobar criticidad independiente": "approve",
  "Aprobar paquete independiente": "approve",
};
const requiredActions = [
  "Crear AssetProfile",
  "Publicar AssetProfile independiente",
  "Crear clase de activo",
  "Definir atributo de clase",
  "Publicar clase independiente",
  "Preparar ubicación funcional",
  "Aprobar ubicación independiente",
  "Preparar candidato",
  "Vincular fuente exacta",
  "Proponer datos técnicos",
  "Adoptar datos técnicos",
  "Evaluar criticidad",
  "Aprobar criticidad independiente",
  "Definir requisito documental",
  "Vincular documento CDE",
  "Someter candidato",
  "Validar candidato",
  "Registrar evaluación explícita",
  "Activar activo por decisión explícita",
  "Preparar garantía",
  "Definir repuesto recomendado",
  "Vincular material de repuesto",
  "Preparar BOM versionada",
  "Preparar estrategia",
  "Preparar tarea plantilla",
  "Preparar plan plantilla",
  "Aprobar definición independiente",
  "Marcar plantilla lista para CMMS",
  "Definir capacitación",
  "Registrar evidencia de capacitación",
  "Preparar procedimiento operativo",
  "Preparar metadatos del medidor",
  "Preparar capacidad de roles",
  "Preparar aceptación operacional",
  "Aceptar entrega operacional independiente",
  "Crear perfil CMMS",
  "Definir mapping de campo CMMS",
  "Publicar contrato CMMS independiente",
  "Preparar paquete CMMS",
  "Validar campos del paquete",
  "Evaluar campos y registrar validación CMMS",
  "Marcar paquete listo",
  "Aprobar paquete independiente",
  "Generar exportación (no importación)",
  "Registrar adopción externa explícita",
];
const roles = [
  "asset_configurator",
  "asset_publisher",
  "asset_preparer",
  "asset_validator",
  "asset_approver",
  "asset_criticality_approver",
  "asset_maintenance_preparer",
  "asset_maintenance_approver",
  "operations_preparer",
  "operations_acceptor",
  "cmms_preparer",
  "cmms_approver",
  "cmms_adopter",
];

test.use({ trace: "off" });

test.describe("O4A real Chromium UI-only release chain", () => {
  test.skip(!fixture, "Requires an explicit disposable native fixture with no O4A profiles or facts");
  test.use({ actionTimeout: 45_000, navigationTimeout: 120_000 });

  test("ADMIN configuration through explicit asset activation, operations acceptance and CMMS adoption", async ({
    browser,
  }) => {
    test.skip(Boolean(process.env.O4A_UAT_READ_ONLY), "Only the explicit read-only continuation is authorized");
    test.setTimeout(2_700_000);
    if (!fixture) throw new Error("Missing isolated O4A browser manifest");
    expect(new URL(api).hostname).toBe("127.0.0.1");
    expect(new URL(api).port).toBe("8868");
    expect(new URL(app).hostname).toBe("127.0.0.1");
    expect(new URL(app).port).toBe("5528");
    expect(fixture.database).toBe("o4a@127.0.0.1:5571/o4a");
    expect(fixture.ordinary_database_used).toBe(false);
    expect(fixture.o4a_facts_precreated).toBe(false);
    expect(fixture.asset_profile_precreated).toBe(false);
    expect(Object.keys(fixture.asset_counts_before_browser).length).toBeGreaterThan(0);
    expect(Object.values(fixture.asset_counts_before_browser).every((count) => count === 0)).toBe(true);
    expect(fixture.project_workspace_id).not.toBe(14);
    expect(fixture.legacy_project_id).not.toBe(14);
    for (const role of roles) {
      expect(fixture.users[role], `Credential for ${role}`).toBeTruthy();
      expect(fixture.user_ids[role], `Identity for ${role}`).toBeGreaterThan(0);
    }
    expect(fixture.asset_skill_role_id).toBeGreaterThan(0);
    if (existsSync(path.join(output, "summary.json")))
      throw new Error("Preserve existing browser evidence: choose a fresh E2E_O4A_OUTPUT directory");
    mkdirSync(output, { recursive: true });

    const workspace = fixture.project_workspace_id;
    const prefix = `/api/v1/asset-information/projects/${workspace}`;
    const adminPrefix = "/api/v1/asset-information/admin";
    const routes = {
      assets: `/workspaces/${workspace}/asset-information`,
      operations: `/workspaces/${workspace}/operations-readiness-cmms`,
    };
    const doc = `${fixture.document_reference.document_id}:${fixture.document_reference.attachment_id}`;
    const asBuiltDoc = `${fixture.as_built_document_reference.document_id}:${fixture.as_built_document_reference.attachment_id}`;
    const run = Date.now().toString(36).toUpperCase();
    const observed: Row = {};
    const steps: Row[] = [];
    const resumePath = process.env.O4A_UAT_RESUME;
    const origin: Row | null = resumePath ? JSON.parse(readFileSync(resumePath, "utf8")) : null;
    const fileHash = (filename: string) => createHash("sha256").update(readFileSync(filename)).digest("hex");
    const originLog = resumePath ? path.join(path.dirname(resumePath), "playwright.log") : "";
    const resumeGuard: Row | null = origin
      ? {
          source_summary: path.resolve(resumePath!),
          fixture_sha256: fileHash(fixturePath!),
          source_summary_sha256: fileHash(resumePath!),
          source_log_sha256: fileHash(originLog),
          baseline_origin:
            "The source attempt observed zero O4A facts before authoring them through UI; this continuation does not claim current zero facts",
          runtime_change:
            process.env.O4A_RUNTIME_CHANGE_NOTE ??
            "Backend FACILITY/GEOGRAPHIC_WORKSPACE DISTINCT JSON query repaired with correlated EXISTS between source attempt and continuation",
        }
      : null;
    const provenanceSteps: Row[] = origin ? [...(origin.steps as Row[])] : [];
    const apiResponses: Row[] = [];
    const visitedViews: Row[] = [];
    const errors: string[] = [];
    const consoleErrors: string[] = [];
    const failedRequests: Row[] = [];
    const externalDataRequests: string[] = [];
    const context = await browser.newContext({
      baseURL: app,
      viewport: { width: 1440, height: 1000 },
      timezoneId: "America/Bogota",
      acceptDownloads: true,
    });
    const page = await context.newPage();
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("requestfailed", (request) =>
      failedRequests.push({ path: new URL(request.url()).pathname, failure: request.failure()?.errorText })
    );
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (
        ["fetch", "xhr"].includes(request.resourceType()) &&
        ![new URL(app).origin, new URL(api).origin].includes(url.origin)
      )
        externalDataRequests.push(url.origin + url.pathname);
    });
    page.on("response", (response) => {
      const url = new URL(response.url());
      if (url.pathname.startsWith("/api/v1/"))
        apiResponses.push({
          method: response.request().method(),
          path: url.pathname,
          query: url.search,
          status: response.status(),
        });
    });
    await context.tracing.start({ screenshots: true, snapshots: true, sources: true });
    let stage = "EMPTY_BASELINE";
    let currentRole = "";
    let currentMode: Mode | "" = "";
    let passed = false;

    const title = (mode: Mode) =>
      mode === "operations" ? "Operations Readiness & CMMS Handover" : "Asset Information Manager";
    const endpoint = (value: string) => (value.startsWith("/api/") ? value : prefix + value);
    const panel = (name: string) => page.getByRole("region", { name, exact: true });
    async function settled() {
      await expect(page.locator(".assetInformation [role=status]").filter({ hasText: /^Consultando/ })).toHaveCount(0, {
        timeout: 120_000,
      });
      await expect(page.locator(".assetInformation [role=alert]")).toHaveCount(0);
    }
    async function session(role: string, mode: Mode = "assets") {
      if (role === currentRole && mode === currentMode) return;
      if (role !== currentRole) {
        await page.goto("/login");
        await field(page, "User").fill(fixture!.users[role]);
        await field(page, "Password").fill(fixture!.password);
        // A real UI tenant field is needed in the two-tenant disposable fixture.
        const tenant = field(page, "Tenant ID (opcional)");
        if (await tenant.count()) await tenant.fill(String(fixture!.tenant_id));
        const pending = page.waitForResponse(
          (response) =>
            new URL(response.url()).pathname === "/api/v1/auth/login" && response.request().method() === "POST",
          { timeout: 120_000 }
        );
        await button(page, "Sign in").click();
        const response = await pending;
        expect(response.status(), `UI login ${role}`).toBe(200);
        await expect(page).toHaveURL(/\/app(?:\/|$)/);
        currentRole = role;
      }
      currentMode = mode;
      await page.goto(mode === "admin" ? "/app" : routes[mode]);
      if (mode === "admin") {
        const toggle = button(page, "Cambiar a ADMIN MODE");
        await expect(toggle.or(button(page, "Cambiar a USER MODE"))).toBeVisible({ timeout: 180_000 });
        if (await toggle.isVisible()) await toggle.click();
        await expect(page.getByRole("navigation", { name: "Admin mode navigation", exact: true })).toBeVisible();
        for (const name of ["Platform Administration", "Process Configuration"]) {
          const group = button(page, name);
          if ((await group.getAttribute("aria-expanded")) !== "true") await group.click();
        }
        await button(page, "Process & Operational Configuration").click();
        await button(page, "Asset Information & CMMS Profiles").click();
        await expect(panel("Asset Profiles ADMIN")).toBeVisible({ timeout: 180_000 });
      } else {
        await expect
          .poll(
            async () =>
              (await page.getByRole("navigation", { name: `${title(mode)} submódulos`, exact: true }).isVisible()) ||
              (await field(page, "Submódulo de Asset Information").isVisible()),
            { timeout: 180_000 }
          )
          .toBe(true);
      }
      await settled();
    }
    async function tab(name: string) {
      if (currentMode === "admin") {
        const navName = name === "CMMS Profiles" ? "CMMS Profiles & Mappings" : name;
        await button(
          page.getByRole("navigation", { name: "Configuración de Asset Information", exact: true }),
          navName
        ).click();
      } else {
        const picker = field(page, "Submódulo de Asset Information");
        if (await picker.isVisible()) await picker.selectOption(name);
        else
          await button(
            page.getByRole("navigation", { name: `${title(currentMode as Mode)} submódulos`, exact: true }),
            name
          ).click();
      }
      visitedViews.push({ mode: currentMode, view: name, role: currentRole });
      await settled();
    }
    async function fill(scope: Page | Locator, values: Row) {
      for (const [name, value] of Object.entries(values)) {
        const control = field(scope, name);
        await expect(control).toBeVisible();
        await expect(control).toBeEnabled();
        if ((await control.evaluate((element) => element.tagName)) === "SELECT") {
          const choices = Array.isArray(value) ? value.map(String) : [String(value)];
          for (const choice of choices)
            await expect(control.locator(`option[value=${JSON.stringify(choice)}]`)).toBeAttached();
          await control.selectOption(Array.isArray(value) ? choices : choices[0]);
        } else await control.fill(String(value));
      }
    }
    async function moment() {
      // Truncate only fractional seconds, after the preceding persisted decision.
      // datetime-local must natively support seconds; no DOM validation bypass.
      await page.waitForTimeout(1100);
      return page.evaluate(() => {
        const instant = new Date();
        return new Date(instant.valueOf() - instant.getTimezoneOffset() * 60_000).toISOString().slice(0, 19);
      });
    }
    async function submit(name: string, target: string, status = 201, configuration = false) {
      const control = form(page, name);
      await field(control, configuration ? "Motivo de configuración" : "Motivo operacional").fill(reason);
      const pending = page.waitForResponse(
        (response) => new URL(response.url()).pathname === endpoint(target) && response.request().method() !== "GET",
        { timeout: 120_000 }
      );
      await button(control, name).click();
      const response = await pending;
      const row = (await response.json()) as Row;
      expect(response.status(), `${stage}/${name}: ${JSON.stringify(row)}`).toBe(status);
      const headers = response.request().headers();
      expect(headers["if-match"], `${name} concurrency token`).toMatch(/^"\d+"$/);
      expect(headers["idempotency-key"], `${name} retry identity`).toBeTruthy();
      steps.push({
        stage,
        role: currentRole,
        action: name,
        path: endpoint(target),
        status: response.status(),
        id: row.id,
        if_match: headers["if-match"],
      });
      writeFileSync(path.join(output, "running.json"), JSON.stringify({ stage, steps, observed }, null, 2));
      await settled();
      return row;
    }
    async function selectRecord(view: string, row: Row, tableName = view) {
      const scope = tableName === view ? panel(view) : page;
      const record = scope
        .getByRole("table", { name: tableName, exact: true })
        .locator("tbody tr")
        .filter({ has: page.locator(`td:first-child:text-is("${id(row)}")`) });
      await expect(record).toBeVisible();
      await record.getByRole("button").click();
      await settled();
    }
    async function create(
      role: string,
      mode: Mode,
      view: string,
      name: string,
      target: string,
      values: Row,
      configure?: (scope: Locator) => Promise<void>
    ) {
      await session(role, mode);
      await tab(view);
      await button(panel(view), `${name}…`).click();
      const scope = panel(view).locator(".completionForm").first();
      await fill(scope, values);
      if (configure) await configure(scope);
      return submit(name, target);
    }
    async function act(
      role: string,
      mode: Mode,
      view: string,
      row: Row,
      name: string,
      target: string,
      values: Row = {},
      configure?: (scope: Locator) => Promise<void>,
      status = name === "Activar activo por decisión explícita" ? 201 : 200
    ) {
      await session(role, mode);
      await tab(view);
      await selectRecord(view, row);
      await button(panel(view), `${name}…`).click();
      const scope = panel(view).locator(".assetDetail .completionForm").last();
      await fill(scope, values);
      if (configure) await configure(scope);
      const suffix = actionSuffixes[name];
      if (!suffix) throw new Error(`No explicit endpoint contract for UI action ${name}`);
      return submit(name, `${target}/${id(row)}/${suffix}`, status);
    }
    async function source(scope: Locator, label: string, kind: string, identity: number) {
      await fill(scope, { [`Tipo ${label}`]: kind, [`ID ${label}`]: identity });
      await button(scope, `Consultar ${label}`).click();
      await button(scope, `Fijar ${label}`).click();
    }
    async function foundation(subject: "CANDIDATE" | "ASSET", row: Row, code: string): Promise<Row> {
      return {
        "Sujeto de preparación": subject,
        [subject === "ASSET" ? "Activo" : "Candidato"]: id(row),
        Código: `${code}-${run}`,
        Descripción: `UI-authored governed ${code}`,
        "Vigente desde": await moment(),
      };
    }
    async function readiness(
      role: string,
      mode: "assets" | "operations",
      stageName: "ASSET" | "OPERATIONS" | "CMMS",
      row: Row
    ) {
      await session(role, mode);
      const view =
        stageName === "ASSET" ? "Asset Readiness" : stageName === "CMMS" ? "CMMS Readiness" : "Operations Readiness";
      await tab(view);
      await fill(panel(view), {
        [stageName === "ASSET"
          ? "Candidato a evaluar"
          : stageName === "CMMS"
            ? "Paquete CMMS a evaluar"
            : "Activo a evaluar"]: id(row),
      });
      const pending = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === `${prefix}/readiness/${stageName}/${id(row)}` &&
          response.request().method() === "GET"
      );
      await button(panel(view), "Consultar readiness").click();
      const response = await pending;
      const projection = (await response.json()) as Row;
      expect(response.status()).toBe(200);
      expect(projection.state, JSON.stringify(projection)).toBe("READY");
      observed[`${stageName}_readiness`] = projection.state;
      await button(panel(view), "Registrar evaluación explícita…").click();
      return submit("Registrar evaluación explícita", `/readiness/${stageName}/${id(row)}`);
    }
    async function capture(view: string, filename: string) {
      await settled();
      await panel(view).scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(output, filename) });
    }

    async function evidence(scope: Locator, name: string): Promise<Row> {
      const details = scope
        .locator("details")
        .filter({ has: page.locator(`summary:text-is(${JSON.stringify(name)})`) });
      if (!(await details.getAttribute("open"))) {
        // Boolean open attributes may be the empty string, so inspect DOM state.
        if (!(await details.evaluate((element) => (element as HTMLDetailsElement).open)))
          await details.locator("summary").click();
      }
      const value = await details.locator("pre").textContent();
      expect(value, `UI evidence ${name}`).toBeTruthy();
      return JSON.parse(value!);
    }

    let content: Row = {},
      assetClass: Row = {},
      candidate: Row = {},
      asset: Row = {};
    async function resumeFromUi() {
      if (!origin || !resumeGuard) throw new Error("Continuation requires explicit immutable source evidence");
      expect(origin.passed).toBe(false);
      expect(origin.stage).toBe("LOCATION_CANDIDATE");
      expect(origin.tenant_id).toBe(fixture!.tenant_id);
      expect(origin.project_workspace_id).toBe(workspace);
      const previous = origin.observed as Row;
      const initialCounts = previous.initial_counts as Record<string, number>;
      expect(Object.values(initialCounts).every((value) => value === 0)).toBe(true);
      const activationMatch = readFileSync(originLog, "utf8").match(
        /Error: LOCATION_CANDIDATE\/Activar activo por decisión explícita: (\{[^\r\n]+\})/
      );
      expect(
        activationMatch,
        "Source log must contain the actual UI activation response, not fabricated resume IDs"
      ).toBeTruthy();
      const activated = JSON.parse(activationMatch![1]) as Row;
      expect(activated.status).toBe("ACTIVE");
      expect(activated.tenant_id).toBe(fixture!.tenant_id);
      expect(activated.project_workspace_id).toBe(workspace);
      const sourceResponses = origin.api_responses as Row[];
      expect(
        sourceResponses.some(
          (response) =>
            response.method === "POST" &&
            response.path === `${prefix}/candidates/${activated.activated_candidate_id}/activate` &&
            response.status === 201
        )
      ).toBe(true);
      const validated = provenanceSteps.find((step) => step.action === "Validar candidato");
      expect(validated?.id).toBe(activated.activated_candidate_id);
      provenanceSteps.push({
        stage: "LOCATION_CANDIDATE",
        role: "asset_approver",
        action: "Activar activo por decisión explícita",
        path: `${prefix}/candidates/${activated.activated_candidate_id}/activate`,
        status: 201,
        id: activated.id,
        source: "Actual UI response captured by the source attempt's incorrect 200-vs-201 assertion",
      });
      observed.origin_initial_counts = initialCounts;
      observed.resume_provenance = resumeGuard;
      observed.assessment_did_not_activate = previous.assessment_did_not_activate;

      await session("asset_configurator", "admin");
      await selectRecord("Asset Profiles", previous.asset_profile as Row, "AssetProfiles gobernados");
      const profile = await evidence(panel("Asset Profiles ADMIN"), "AssetProfile versionado");
      for (const key of ["id", "version", "content_hash", "code", "status"])
        expect(profile[key], `Unchanged profile ${key}`).toEqual((previous.asset_profile as Row)[key]);
      expect(profile.status).toBe("published");
      content = profile.content_json as Row;
      observed.asset_profile = profile;
      await tab("Asset Classes & Attributes");
      await selectRecord("Asset Classes & Attributes", previous.asset_class as Row);
      assetClass = await evidence(
        panel("Asset Classes & Attributes"),
        "Snapshot, referencias y trazabilidad del registro"
      );
      for (const key of ["id", "version", "source_hash", "status"])
        expect(assetClass[key], `Unchanged class ${key}`).toEqual((previous.asset_class as Row)[key]);
      expect(assetClass.status).toBe("PUBLISHED");
      observed.asset_class = assetClass;

      await session("asset_preparer", "assets");
      await tab("Functional Locations");
      await selectRecord("Functional Locations", previous.functional_location as Row);
      const location = await evidence(
        panel("Functional Locations"),
        "Snapshot, referencias y trazabilidad del registro"
      );
      for (const key of ["id", "version", "source_hash", "current_version_id", "status"])
        expect(location[key], `Unchanged location ${key}`).toEqual((previous.functional_location as Row)[key]);
      expect(location.status).toBe("APPROVED");
      observed.functional_location = location;
      // Retest the repaired optional pickers using the real UI without submitting.
      const before = apiResponses.length;
      const facility = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === `${prefix}/reference-targets` &&
          new URL(response.url()).searchParams.get("target_kind") === "FACILITY"
      );
      const geography = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === `${prefix}/reference-targets` &&
          new URL(response.url()).searchParams.get("target_kind") === "GEOGRAPHIC_WORKSPACE"
      );
      await button(panel("Functional Locations"), "Preparar ubicación funcional…").click();
      expect((await facility).status()).toBe(200);
      expect((await geography).status()).toBe(200);
      await expect(field(panel("Functional Locations"), "Facility canónica ID")).toBeVisible();
      await expect(field(panel("Functional Locations"), "Workspace geográfico ID")).toBeVisible();
      await settled();
      await button(panel("Functional Locations"), "Preparar ubicación funcional…").click();
      expect(apiResponses.slice(before).every((response) => response.method === "GET")).toBe(true);
      observed.facility_geography_regression_retested_200_without_mutation = true;
      await tab("Asset Candidates");
      await selectRecord("Asset Candidates", { id: activated.activated_candidate_id });
      candidate = await evidence(panel("Asset Candidates"), "Snapshot, referencias y trazabilidad del registro");
      expect(candidate.id).toBe(activated.activated_candidate_id);
      expect(candidate.status).toBe("ACTIVATED");
      expect(candidate.activated_asset_id).toBe(activated.id);
      expect(candidate.asset_class_id).toBe(assetClass.id);
      expect(candidate.functional_location_id).toBe(location.id);
      expect(candidate.asset_code).toBe(activated.asset_code);
      await tab("Asset Register");
      await selectRecord("Asset Register", activated);
      asset = await evidence(panel("Asset Register"), "Snapshot, referencias y trazabilidad del registro");
      for (const key of [
        "id",
        "tenant_id",
        "project_workspace_id",
        "source_hash",
        "version",
        "asset_code",
        "current_version_id",
        "activated_candidate_id",
        "status",
      ])
        expect(asset[key], `Unchanged activated asset ${key}`).toEqual(activated[key]);
      observed.asset = asset;
      observed.candidate = candidate;
      observed.resume_identities_verified_from_ui = [profile.id, assetClass.id, location.id, candidate.id, asset.id];
      await capture("Asset Register", "02-continuation-ui-verified-active-asset.png");
    }

    try {
      if (origin) {
        stage = "CONTINUATION_FROM_UI_AUTHORED_ASSET";
        await resumeFromUi();
      } else {
        await session("asset_preparer");
        const baseline = page.waitForResponse(
          (response) =>
            new URL(response.url()).pathname === `${prefix}/dashboard` && response.request().method() === "GET"
        );
        await button(page, "Actualizar Asset Information").click();
        const baselineResponse = await baseline;
        expect(baselineResponse.status()).toBe(200);
        const counts = (await baselineResponse.json()).counts as Record<string, number>;
        expect(Object.values(counts).every((value) => value === 0)).toBe(true);
        observed.initial_counts = counts;

        stage = "ADMIN_PROFILE_CLASS";
        await session("asset_configurator", "admin");
        await button(page, "Nuevo AssetProfile").click();
        const profileForm = form(page, "Crear AssetProfile");
        await fill(profileForm, {
          "Código AssetProfile": `BROWSER-${run}`,
          "Nombre AssetProfile": "O4A independently governed Chromium policy",
        });
        await profileForm.locator("summary:text-is('Roles canónicos IDs')").click();
        await button(profileForm, "Añadir Roles canónicos IDs").click();
        await fill(profileForm, { "Roles canónicos IDs · Elemento 1": fixture.asset_skill_role_id });
        await expect(field(profileForm, "Separación de funciones · author cannot publish")).toBeDisabled();
        let profile = await submit("Crear AssetProfile", `${adminPrefix}/profiles`, 201, true);
        content = profile.content_json as Row;
        expect(content.skill_role_references).toEqual([fixture.asset_skill_role_id]);
        await session("asset_publisher", "admin");
        await selectRecord("Asset Profiles", profile, "AssetProfiles gobernados");
        await button(page, "Publicar AssetProfile independiente…").click();
        profile = await submit(
          "Publicar AssetProfile independiente",
          `${adminPrefix}/profiles/${id(profile)}/publish`,
          200
        );
        expect(profile.status).toBe("published");
        observed.asset_profile = profile;
        assetClass = await create(
          "asset_configurator",
          "admin",
          "Asset Classes & Attributes",
          "Crear clase de activo",
          `${adminPrefix}/asset-classes`,
          {
            "Código de clase": `PUMP-${run}`,
            "Título de clase": "UI-governed synthetic pump",
            "Tipo de activo de la clase": "ROTATING",
          }
        );
        await act(
          "asset_configurator",
          "admin",
          "Asset Classes & Attributes",
          assetClass,
          "Definir atributo de clase",
          `${adminPrefix}/asset-classes`,
          {
            "Código de atributo": "SERVICE",
            "Título de atributo": "Service",
            "Tipo de dato del atributo": "TEXT",
            "Atributo obligatorio": "true",
          },
          undefined,
          201
        );
        assetClass = await act(
          "asset_publisher",
          "admin",
          "Asset Classes & Attributes",
          assetClass,
          "Publicar clase independiente",
          `${adminPrefix}/asset-classes`
        );
        expect(assetClass.status).toBe("PUBLISHED");
        observed.asset_class = assetClass;
        await capture("Asset Classes & Attributes", "01-admin-class-published.png");

        stage = "LOCATION_CANDIDATE";
        const location = await create(
          "asset_preparer",
          "assets",
          "Functional Locations",
          "Preparar ubicación funcional",
          "/functional-locations",
          {
            "Código de ubicación": `POSITION-${run}`,
            "Título de ubicación": "UI-native subsystem pump position",
            "Tipo de ubicación": "EQUIPMENT_POSITION",
            "Sistema ID": fixture.system_id,
            "Subsistema ID": fixture.subsystem_id,
            "Scope ID": fixture.scope_id,
            "Fecha efectiva": await moment(),
            "Documentos CDE": doc,
          }
        );
        const approvedLocation = await act(
          "asset_approver",
          "assets",
          "Location Versions",
          { id: location.proposed_version_id },
          "Aprobar ubicación independiente",
          "/functional-location-versions"
        );
        expect(approvedLocation.status).toBe("APPROVED");
        observed.functional_location = approvedLocation;
        candidate = await create(
          "asset_preparer",
          "assets",
          "Asset Candidates",
          "Preparar candidato",
          "/candidates",
          {
            "Código del candidato": `CAND-${run}`,
            "Código futuro del activo": `ASSET-${run}`,
            "Título del candidato": "Pump authored and activated entirely through UI",
            "Clase publicada": id(assetClass),
            "Ubicación funcional aprobada": id(location),
            "Fabricante de referencia": "Synthetic manufacturer",
            Modelo: "UI-PUMP-A",
            "Número de serie": `SERIAL-${run}`,
            "Scope aprobado ID": fixture.scope_id,
            "Sistema aprobado ID": fixture.system_id,
            "Subsistema ID": fixture.subsystem_id,
            "Documentos CDE": doc,
          },
          async (scope) => {
            await source(scope, "Turnover aceptado", "TURNOVER_ACCEPTANCE", fixture.turnover_acceptance_id);
            for (const [index, kind, nativeId] of [
              [1, "IFC_RELEASE", fixture.ifc_id],
              [2, "MATERIAL_ITEM", fixture.material_item_id],
            ] as const) {
              await button(scope, "Añadir Fuentes canónicas del candidato").click();
              await source(scope, `Fuentes canónicas del candidato ${index}`, kind, nativeId);
            }
          }
        );
        for (const [relationship, kind, nativeId] of [
          ["ENGINEERING", "IFC_RELEASE", fixture.ifc_id],
          ["PROCUREMENT", "MATERIAL_ITEM", fixture.material_item_id],
        ] as const)
          await create(
            "asset_preparer",
            "assets",
            "Source Mappings",
            "Vincular fuente exacta",
            "/source-mappings",
            {
              Candidato: id(candidate),
              "Código del vínculo": `${relationship}-${run}`,
              "Relación de autoridad": relationship,
            },
            (scope) => source(scope, "Fuente del vínculo", kind, nativeId)
          );
        let technical = await create(
          "asset_preparer",
          "assets",
          "Technical Data",
          "Proponer datos técnicos",
          "/technical-data",
          { Candidato: id(candidate), "Código de datos": `TECH-${run}`, "Documentos CDE": doc },
          async (scope) => {
            await source(scope, "Fuente técnica", "IFC_RELEASE", fixture.ifc_id);
            await button(scope, "Añadir Atributo propuesto").click();
            await fill(scope, {
              "Atributo propuesto 1 Código de atributo": "SERVICE",
              "Atributo propuesto 1 Tipo de valor": "TEXT",
              "Atributo propuesto 1 Valor": "Cooling",
            });
          }
        );
        technical = await act(
          "asset_approver",
          "assets",
          "Technical Data",
          technical,
          "Adoptar datos técnicos",
          "/technical-data"
        );
        expect(technical.status).toBe("ADOPTED");
        let criticality = await create(
          "asset_preparer",
          "assets",
          "Criticality",
          "Evaluar criticidad",
          "/criticality-assessments",
          { Candidato: id(candidate), "Código de criticidad": `CRIT-${run}`, "Evidencia de criticidad": doc },
          async (scope) => {
            const criteria = (content.criticality as Row).criteria as Row[];
            for (let index = 0; index < criteria.length; index++)
              await fill(scope, { [`Criterio de criticidad ${index + 1} Puntuación`]: "2" });
          }
        );
        criticality = await act(
          "asset_criticality_approver",
          "assets",
          "Criticality",
          criticality,
          "Aprobar criticidad independiente",
          "/criticality-assessments"
        );
        expect(criticality.status).toBe("APPROVED");
        for (const category of content.required_document_categories as string[]) {
          const requirement = await create(
            "asset_preparer",
            "assets",
            "Document Requirements",
            "Definir requisito documental",
            "/document-requirements",
            { ...(await foundation("CANDIDATE", candidate, category)), "Categoría documental": category }
          );
          await create(
            "asset_preparer",
            "assets",
            "Documents",
            "Vincular documento CDE",
            "/documents",
            {
              ...(await foundation("CANDIDATE", candidate, `DOC-${category}`)),
              "Requisito documental": id(requirement),
              "Documento CDE exacto": category === "AS_BUILT" ? asBuiltDoc : doc,
            },
            category === "AS_BUILT"
              ? (scope) =>
                  source(
                    scope,
                    "Revisión Engineering para AS_BUILT",
                    "ENGINEERING_REVISION",
                    fixture.as_built_revision_id
                  )
              : undefined
          );
        }
        candidate = await act(
          "asset_preparer",
          "assets",
          "Asset Candidates",
          candidate,
          "Someter candidato",
          "/candidates"
        );
        candidate = await act(
          "asset_validator",
          "assets",
          "Asset Candidates",
          candidate,
          "Validar candidato",
          "/candidates"
        );
        expect(candidate.status).toBe("VALIDATED");
        const assetAssessment = await readiness("asset_preparer", "assets", "ASSET", candidate);
        await tab("Asset Register");
        await expect(page.getByRole("table", { name: "Asset Register", exact: true })).toContainText(
          "Sin registros en este Project."
        );
        observed.assessment_did_not_activate = true;
        asset = await act(
          "asset_approver",
          "assets",
          "Asset Candidates",
          candidate,
          "Activar activo por decisión explícita",
          "/candidates",
          { "Evaluación de activo READY": id(assetAssessment), "Fecha efectiva de activación": await moment() }
        );
        expect(asset.status).toBe("ACTIVE");
        expect(asset.current_version_id).toBeTruthy();
        observed.asset = asset;
        observed.candidate = candidate;
        await tab("Asset Register");
        await selectRecord("Asset Register", asset);
        await capture("Asset Register", "02-asset-explicitly-activated.png");
      }

      stage = "OPERATIONS_FOUNDATIONS";
      await create(
        "asset_preparer",
        "operations",
        "Warranties",
        "Preparar garantía",
        "/warranties",
        {
          ...(await foundation("ASSET", asset, "WARRANTY")),
          "Proveedor canónico ID": fixture.vendor_id,
          "Base del inicio": "TURNOVER",
          "Duración días": 365,
          Términos: "Scoped synthetic vendor warranty with exact native turnover basis",
          "Garantía CDE": doc,
        },
        (scope) => source(scope, "Evento nativo de inicio", "TURNOVER_ACCEPTANCE", fixture.turnover_acceptance_id)
      );
      const spare = await create(
        "asset_preparer",
        "operations",
        "Spare Requirements",
        "Definir repuesto recomendado",
        "/spare-requirements",
        {
          ...(await foundation("ASSET", asset, "SPARE")),
          "Número de parte": "SPARE-UI-01",
          "Tipo de repuesto": "OPERATING",
          "Repuesto crítico": "true",
          "Cantidad recomendada": "1",
          "UOM canónica": "EA",
          "Referencia técnica CDE": doc,
        }
      );
      await create("asset_preparer", "operations", "Spares", "Vincular material de repuesto", "/spares", {
        ...(await foundation("ASSET", asset, "SPARE-MAP")),
        "Requisito de repuesto": id(spare),
        "Material nativo ID": fixture.material_item_id,
        "UOM exacta del material": "EA",
      });
      await create(
        "asset_preparer",
        "operations",
        "BOM",
        "Preparar BOM versionada",
        "/boms",
        await foundation("ASSET", asset, "BOM"),
        async (scope) => {
          await button(scope, "Añadir Componente BOM").click();
          await fill(scope, {
            "Componente BOM 1 Material nativo ID": fixture.material_item_id,
            "Componente BOM 1 Número de parte": "SPARE-UI-01",
            "Componente BOM 1 Cantidad técnica": "1",
            "Componente BOM 1 UOM nativa": "EA",
          });
        }
      );
      let strategy = await create(
        "asset_maintenance_preparer",
        "operations",
        "Maintenance Strategies",
        "Preparar estrategia",
        "/maintenance-strategies",
        { ...(await foundation("ASSET", asset, "STRATEGY")), "Estrategia administrada": "PREVENTIVE" },
        (scope) =>
          fill(scope, {
            "Clase publicada opcional Clase ID": id(assetClass),
            "Clase publicada opcional Versión de clase": assetClass.version,
            "Clase publicada opcional Hash de clase": assetClass.source_hash,
          })
      );
      strategy = await act(
        "asset_maintenance_approver",
        "operations",
        "Maintenance Strategies",
        strategy,
        "Aprobar definición independiente",
        "/maintenance-strategies"
      );
      let task = await create(
        "asset_maintenance_preparer",
        "operations",
        "Task Templates",
        "Preparar tarea plantilla",
        "/maintenance-task-templates",
        {
          ...(await foundation("ASSET", asset, "TASK")),
          "Estrategia aprobada": id(strategy),
          "Base de frecuencia": "CALENDAR",
          Intervalo: "1",
          "Unidad de frecuencia": "month",
          "Rol o competencia": fixture.asset_skill_role_id,
          "Duración estimada": "2",
          "Unidad de duración": "h",
          "Procedimiento seguro CDE": doc,
        }
      );
      task = await act(
        "asset_maintenance_approver",
        "operations",
        "Task Templates",
        task,
        "Aprobar definición independiente",
        "/maintenance-task-templates"
      );
      let plan = await create(
        "asset_maintenance_preparer",
        "operations",
        "Plan Templates",
        "Preparar plan plantilla",
        "/maintenance-plan-templates",
        await foundation("ASSET", asset, "PLAN"),
        async (scope) => {
          await button(scope, "Añadir Tarea aprobada fijada").click();
          await fill(scope, {
            "Tarea aprobada fijada 1 Tarea ID": id(task),
            "Tarea aprobada fijada 1 Versión de tarea": task.version,
            "Tarea aprobada fijada 1 Hash de tarea": task.source_hash,
          });
        }
      );
      plan = await act(
        "asset_maintenance_approver",
        "operations",
        "Plan Templates",
        plan,
        "Aprobar definición independiente",
        "/maintenance-plan-templates"
      );
      plan = await act(
        "asset_maintenance_approver",
        "operations",
        "Plan Templates",
        plan,
        "Marcar plantilla lista para CMMS",
        "/maintenance-plan-templates"
      );
      expect(plan.status).toBe("READY_FOR_CMMS");
      const today = (await moment()).slice(0, 10);
      const trainingRequirement = await create(
        "operations_preparer",
        "operations",
        "Training Requirements",
        "Definir capacitación",
        "/training-requirements",
        {
          ...(await foundation("ASSET", asset, "TRAINING-REQ")),
          "Rol objetivo": fixture.asset_skill_role_id,
          "Fecha requerida": today,
        }
      );
      await create(
        "operations_preparer",
        "operations",
        "Training",
        "Registrar evidencia de capacitación",
        "/training",
        {
          ...(await foundation("ASSET", asset, "TRAINING")),
          "Capacitación requerida": id(trainingRequirement),
          "Rol objetivo": fixture.asset_skill_role_id,
          "Fecha completada": today,
          "Estado de evidencia": "VERIFIED",
          "Evidencia CDE de capacitación": doc,
        }
      );
      await create(
        "operations_preparer",
        "operations",
        "Procedures",
        "Preparar procedimiento operativo",
        "/procedures",
        {
          ...(await foundation("ASSET", asset, "PROCEDURE")),
          "Rol objetivo": fixture.asset_skill_role_id,
          "Fecha requerida": today,
          "Procedimiento CDE": doc,
        }
      );
      await create("asset_maintenance_preparer", "operations", "Meters", "Preparar metadatos del medidor", "/meters", {
        ...(await foundation("ASSET", asset, "METER")),
        "Tipo de medidor": "RUNNING_HOURS",
        "UOM canónica": "h",
        "Base de medición (sin lecturas)": "Reference counter definition; no live meter reading",
      });
      await create("operations_preparer", "operations", "Staffing", "Preparar capacidad de roles", "/staffing-gaps", {
        ...(await foundation("ASSET", asset, "STAFFING")),
        "Rol requerido": fixture.asset_skill_role_id,
        "Capacidad requerida": "1",
        "Capacidad disponible": "1",
        "Unidad de capacidad": "FTE",
      });
      const operationsAssessment = await readiness("operations_preparer", "operations", "OPERATIONS", asset);
      await tab("Operations Acceptance");
      await expect(page.getByRole("table", { name: "Operations Acceptance", exact: true })).toContainText(
        "Sin registros en este Project."
      );
      observed.readiness_did_not_accept_operations = true;
      const preparation = await create(
        "operations_preparer",
        "operations",
        "Operations Preparation",
        "Preparar aceptación operacional",
        "/operations-acceptance-preparations",
        {
          "Activo ACTIVE": id(asset),
          "Evaluación operacional READY": id(operationsAssessment),
          "Parte que entrega": "Synthetic construction owner",
          "Parte que recibe": "Synthetic operations owner",
          "Fecha de entrega": await moment(),
          "Acta CDE": doc,
        }
      );
      const acceptance = await create(
        "operations_acceptor",
        "operations",
        "Operations Acceptance",
        "Aceptar entrega operacional independiente",
        "/operations-acceptances",
        { "Preparación operacional": id(preparation) }
      );
      expect(acceptance.accepted_by).not.toBe(acceptance.prepared_by);
      observed.operations_acceptance = acceptance;
      await capture("Operations Acceptance", "03-operations-independently-accepted.png");

      stage = "CMMS_ADMIN_CONTRACT";
      let cmmsProfile = await create(
        "asset_configurator",
        "admin",
        "CMMS Profiles",
        "Crear perfil CMMS",
        `${adminPrefix}/cmms-profiles`,
        {
          "Código perfil CMMS": `CMMS-${run}`,
          "Título perfil CMMS": "Governed generic external contract",
          "Sistema externo de referencia": "SYNTHETIC_EXTERNAL_CMMS",
        },
        (scope) =>
          fill(scope, {
            "Reglas del contrato CMMS UOM permitidas separadas por coma": "EA,month,h",
            "Reglas del contrato CMMS Categorías documentales requeridas separadas por coma": (
              content.required_document_categories as string[]
            ).join(","),
            "Reglas del contrato CMMS Exigir aceptación operacional": "true",
          })
      );
      await act(
        "asset_configurator",
        "admin",
        "CMMS Profiles",
        cmmsProfile,
        "Definir mapping de campo CMMS",
        `${adminPrefix}/cmms-profiles`,
        {
          "Entidad del mapping": "ASSET",
          "Ruta de origen administrada": "asset_code",
          "Campo destino CMMS": "ASSET_CODE",
          "Campo requerido": "true",
          "Formato destino": "STRING",
          "Longitud máxima": 120,
        },
        undefined,
        201
      );
      cmmsProfile = await act(
        "asset_publisher",
        "admin",
        "CMMS Profiles",
        cmmsProfile,
        "Publicar contrato CMMS independiente",
        `${adminPrefix}/cmms-profiles`
      );
      expect(cmmsProfile.status).toBe("PUBLISHED");
      observed.cmms_profile = cmmsProfile;

      stage = "CMMS_VALIDATE_APPROVE_EXPORT_ADOPT";
      let cmmsPackage = await create(
        "cmms_preparer",
        "operations",
        "CMMS Packages",
        "Preparar paquete CMMS",
        "/cmms-packages",
        {
          "Código del paquete": `HANDOVER-${run}`,
          "Título del paquete": "UI-authored controlled CMMS handover",
          "Perfil CMMS publicado": id(cmmsProfile),
        },
        (scope) => fill(scope, { "Activos ACTIVE IDs (separados por coma)": id(asset) })
      );
      cmmsPackage = await act(
        "cmms_preparer",
        "operations",
        "CMMS Packages",
        cmmsPackage,
        "Validar campos del paquete",
        "/cmms-packages"
      );
      const validation = await act(
        "cmms_preparer",
        "operations",
        "CMMS Packages",
        cmmsPackage,
        "Evaluar campos y registrar validación CMMS",
        "/cmms-packages"
      );
      expect(validation.state, JSON.stringify(validation)).toBe("READY");
      cmmsPackage = await act(
        "cmms_preparer",
        "operations",
        "CMMS Packages",
        cmmsPackage,
        "Marcar paquete listo",
        "/cmms-packages",
        { "Validación vigente READY": id(validation) }
      );
      const cmmsAssessment = await readiness("cmms_preparer", "operations", "CMMS", cmmsPackage);
      cmmsPackage = await act(
        "cmms_approver",
        "operations",
        "CMMS Packages",
        cmmsPackage,
        "Aprobar paquete independiente",
        "/cmms-packages",
        { "Readiness CMMS vigente READY": id(cmmsAssessment) }
      );
      expect(cmmsPackage.status).toBe("APPROVED");
      expect(cmmsPackage.approved_by).not.toBe(cmmsPackage.prepared_by);
      const artifact = await act(
        "cmms_preparer",
        "operations",
        "CMMS Packages",
        cmmsPackage,
        "Generar exportación (no importación)",
        "/cmms-packages"
      );
      await expect(button(page, "Registrar adopción externa explícita…")).toHaveCount(0);
      await tab("CMMS Exports");
      await selectRecord("CMMS Exports", artifact);
      const downloadPending = page.waitForEvent("download");
      await button(page, "Descargar archivo preparado").click();
      const download = await downloadPending;
      const downloadedPath = path.join(output, "cmms-controlled-export.json");
      await download.saveAs(downloadedPath);
      const bytes = readFileSync(downloadedPath);
      expect(createHash("sha256").update(bytes).digest("hex")).toBe(artifact.sha256);
      expect(JSON.parse(bytes.toString("utf8")).import_success).toBe(false);
      observed.export_did_not_import = true;
      observed.cmms_export = artifact;
      await capture("CMMS Exports", "04-export-is-not-import.png");
      const adoption = await act(
        "cmms_adopter",
        "operations",
        "CMMS Packages",
        cmmsPackage,
        "Registrar adopción externa explícita",
        "/cmms-packages",
        {
          "Resultado externo": "ADOPTED",
          "Referencia del sistema externo": `urn:synthetic:ui-cmms:${run}`,
          "Fecha de decisión externa": await moment(),
          "Evidencia externa CDE": doc,
        }
      );
      expect(adoption.status).toBe("ADOPTED");
      observed.cmms_adoption = adoption;
      await tab("CMMS Packages");
      await selectRecord("CMMS Packages", cmmsPackage);
      await expect(panel("Detalle CMMS Packages")).toContainText("ADOPTED");
      await capture("CMMS Packages", "05-external-adoption-explicit.png");

      stage = "TRACE_HISTORY_CAPABILITIES";
      await tab("Trace");
      await fill(panel("Trace"), {
        "Entidad canónica de trazabilidad": "AssetEquipment",
        "Identidad de trazabilidad": id(asset),
      });
      const tracePending = page.waitForResponse((response) => new URL(response.url()).pathname === `${prefix}/trace`);
      await button(panel("Trace"), "Consultar Trace").click();
      const traceResponse = await tracePending;
      expect(traceResponse.status()).toBe(200);
      const trace = await traceResponse.json();
      expect(trace.subject.id).toBe(id(asset));
      expect(trace.current_version_id).toBe(asset.current_version_id);
      expect(trace.history.items.length).toBeGreaterThan(0);
      await capture("Trace", "06-native-pinned-trace.png");
      await tab("History");
      await fill(panel("History"), {
        "Entidad canónica de trazabilidad": "CMMSHandoverPackage",
        "Identidad de trazabilidad": id(cmmsPackage),
      });
      const historyPending = page.waitForResponse(
        (response) => new URL(response.url()).pathname === `${prefix}/history`
      );
      await button(panel("History"), "Consultar History").click();
      const historyResponse = await historyPending;
      expect(historyResponse.status()).toBe(200);
      const history = await historyResponse.json();
      expect(history.items.some((item: Row) => item.event_type === "cmms.package_adopted")).toBe(true);
      await expect(page.getByRole("table", { name: "Resultados History", exact: true })).toBeVisible();
      await capture("History", "07-audited-history.png");
      for (const mode of ["assets", "operations"] as const) {
        await session("asset_configurator", mode);
        const readOnlyStart = apiResponses.length;
        const advertised = (
          await page
            .getByRole("navigation", { name: `${title(mode)} submódulos`, exact: true })
            .getByRole("button")
            .allTextContents()
        ).map((name) => name.trim());
        expect(advertised.length).toBe(mode === "assets" ? 38 : 28);
        for (const view of advertised) {
          await tab(view);
          await expect(panel(view)).toBeVisible();
          await settled();
          await expect(page.locator(".assetInformation form")).toHaveCount(
            view.endsWith("Readiness") || ["Trace", "History"].includes(view) ? 1 : 0
          );
        }
        expect(apiResponses.slice(readOnlyStart).every((response) => response.method === "GET")).toBe(true);
        observed[`${mode}_advertised_views_reviewed`] = advertised;
      }
      stage = "MOBILE_LAYOUT";
      await page.setViewportSize({ width: 390, height: 844 });
      for (const mode of ["assets", "operations"] as const) {
        await session("asset_configurator", mode);
        await expect(field(page, "Submódulo de Asset Information")).toBeVisible();
        await tab(mode === "assets" ? "Asset Register" : "Operations Acceptance");
        await page.screenshot({ path: path.join(output, `08-mobile-${mode}.png`), fullPage: true });
        const layout = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth }));
        expect(layout.scroll).toBeLessThanOrEqual(layout.width);
        observed[`mobile_${mode}`] = layout;
      }
      const mutationsOutsideO4A = apiResponses.filter(
        (response) =>
          !["GET", "HEAD", "OPTIONS"].includes(String(response.method)) &&
          !String(response.path).startsWith("/api/v1/asset-information/") &&
          response.path !== "/api/v1/auth/login" &&
          !(response.method === "POST" && response.path === `/api/v1/workspaces/${workspace}/open`)
      );
      expect(mutationsOutsideO4A).toEqual([]);
      expect(externalDataRequests).toEqual([]);
      expect(errors).toEqual([]);
      expect(consoleErrors).toEqual([]);
      expect(
        apiResponses.filter((response) => Number(response.status) < 200 || Number(response.status) >= 300)
      ).toEqual([]);
      const allSteps = [...provenanceSteps, ...steps];
      for (const action of requiredActions)
        expect(
          allSteps.some((step) => step.action === action),
          `UI-only coverage ${action}`
        ).toBe(true);
      expect(allSteps.length).toBeGreaterThan(40);
      if (resumeGuard) {
        expect(fileHash(fixturePath!)).toBe(resumeGuard.fixture_sha256);
        expect(fileHash(resumePath!)).toBe(resumeGuard.source_summary_sha256);
        expect(fileHash(originLog)).toBe(resumeGuard.source_log_sha256);
      }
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
            continuation: Boolean(origin),
            resume_guard: resumeGuard,
            provenance_steps: provenanceSteps,
            method:
              "Real Chromium; UI login and every O4A command through visible forms; no route mocks, direct API mutation, storage injection or seeded O4A facts",
            steps,
            observed,
            visited_views: visitedViews,
            api_responses: apiResponses,
            external_data_requests: externalDataRequests,
            failed_requests: failedRequests,
            console_errors: consoleErrors,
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

  test("read-only desktop and mobile continuation verifies the UI-authored adopted chain", async ({ browser }) => {
    const sourcePath = process.env.O4A_UAT_READ_ONLY;
    test.skip(!sourcePath, "Requires explicit prior O4A UI-only chain evidence; never repeats its mutations");
    test.setTimeout(900_000);
    if (!fixture || !sourcePath || !fixturePath) throw new Error("Missing read-only continuation inputs");
    expect(new URL(app).hostname).toBe("127.0.0.1");
    expect(new URL(app).port).toBe("5528");
    expect(new URL(api).hostname).toBe("127.0.0.1");
    expect(new URL(api).port).toBe("8868");
    expect(fixture.database).toBe("o4a@127.0.0.1:5571/o4a");
    expect(fixture.ordinary_database_used).toBe(false);
    expect(fixture.project_workspace_id).not.toBe(14);
    const hash = (filename: string) => createHash("sha256").update(readFileSync(filename)).digest("hex");
    const sourceSummary = JSON.parse(readFileSync(sourcePath, "utf8")) as Row;
    const sourceGuard = sourceSummary.resume_guard as Row;
    const previous = sourceSummary.observed as Row;
    const allSteps = [...(sourceSummary.provenance_steps as Row[]), ...(sourceSummary.steps as Row[])];
    expect(sourceSummary.passed).toBe(false);
    expect(sourceSummary.stage).toBe("MOBILE_LAYOUT");
    expect(sourceSummary.continuation).toBe(true);
    expect(sourceSummary.tenant_id).toBe(fixture.tenant_id);
    expect(sourceSummary.project_workspace_id).toBe(fixture.project_workspace_id);
    expect(hash(fixturePath)).toBe(sourceGuard.fixture_sha256);
    expect(hash(String(sourceGuard.source_summary))).toBe(sourceGuard.source_summary_sha256);
    expect(hash(path.join(path.dirname(String(sourceGuard.source_summary)), "playwright.log"))).toBe(
      sourceGuard.source_log_sha256
    );
    expect(allSteps).toHaveLength(52);
    expect(allSteps.every((step) => Number(step.status) >= 200 && Number(step.status) < 300)).toBe(true);
    for (const action of requiredActions)
      expect(
        allSteps.some((step) => step.action === action),
        `Prior UI-only action ${action}`
      ).toBe(true);
    expect((previous.assets_advertised_views_reviewed as string[]).length).toBe(38);
    expect((previous.operations_advertised_views_reviewed as string[]).length).toBe(28);
    expect(previous.facility_geography_regression_retested_200_without_mutation).toBe(true);
    expect(sourceSummary.errors).toEqual([]);
    expect(sourceSummary.console_errors).toEqual([]);
    expect(
      (sourceSummary.api_responses as Row[]).filter(
        (response) => Number(response.status) >= 300 || Number(response.status) < 200
      )
    ).toEqual([]);
    expect((previous.cmms_adoption as Row).status).toBe("ADOPTED");
    const guard = {
      fixture_sha256: hash(fixturePath),
      source_summary: path.resolve(sourcePath),
      source_summary_sha256: hash(sourcePath),
      source_log_sha256: hash(path.join(path.dirname(sourcePath), "playwright.log")),
      source_original_summary_sha256: sourceGuard.source_summary_sha256,
      prior_ui_mutation_count: allSteps.length,
      prior_attempt_passed: false,
      prior_failure: "Harness required the desktop navigation while its responsive replacement was visible",
      runtime_change:
        process.env.O4A_RUNTIME_CHANGE_NOTE ??
        "Backend current CDE-document submission guard added after source attempt; existing current documents and accepted/adopted facts are only read",
    };
    if (existsSync(path.join(output, "summary.json"))) throw new Error("Read-only evidence output must be fresh");
    mkdirSync(output, { recursive: true });
    const sourceBefore = codeSnapshot();
    writeFileSync(path.join(output, "source-hashes-before.json"), JSON.stringify(sourceBefore, null, 2));
    const responses: Row[] = [],
      errors: string[] = [],
      consoleErrors: string[] = [],
      views: Row[] = [];
    const observed: Row = {};
    const workspace = fixture.project_workspace_id;
    const prefix = `/api/v1/asset-information/projects/${workspace}`;
    const context = await browser.newContext({
      baseURL: app,
      viewport: { width: 1440, height: 1000 },
      timezoneId: "America/Bogota",
      acceptDownloads: true,
    });
    const page = await context.newPage();
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("response", (response) => {
      const url = new URL(response.url());
      if (url.pathname.startsWith("/api/v1/"))
        responses.push({
          method: response.request().method(),
          path: url.pathname,
          query: url.search,
          status: response.status(),
          ...(url.pathname === `/api/v1/workspaces/${workspace}/open`
            ? { route: (response.request().postDataJSON() as Row).route }
            : {}),
        });
    });
    await context.tracing.start({ screenshots: true, snapshots: true, sources: true });
    let passed = false,
      stage = "READ_ONLY_UI_LOGIN",
      mode: "assets" | "operations" = "assets";
    const panel = (name: string) => page.getByRole("region", { name, exact: true });
    async function settled() {
      await expect(page.locator(".assetInformation [role=status]").filter({ hasText: /^Consultando/ })).toHaveCount(0, {
        timeout: 120_000,
      });
      await expect(page.locator(".assetInformation [role=alert]")).toHaveCount(0);
    }
    async function open(next: "assets" | "operations") {
      mode = next;
      await page.goto(
        `/workspaces/${workspace}/${mode === "assets" ? "asset-information" : "operations-readiness-cmms"}`
      );
      await expect
        .poll(
          async () =>
            (await page
              .getByRole("navigation", {
                name: `${mode === "assets" ? "Asset Information Manager" : "Operations Readiness & CMMS Handover"} submódulos`,
                exact: true,
              })
              .isVisible()) || (await field(page, "Submódulo de Asset Information").isVisible()),
          { timeout: 180_000 }
        )
        .toBe(true);
      await settled();
    }
    async function tab(name: string) {
      const picker = field(page, "Submódulo de Asset Information");
      if (await picker.isVisible()) await picker.selectOption(name);
      else
        await button(
          page.getByRole("navigation", {
            name: `${mode === "assets" ? "Asset Information Manager" : "Operations Readiness & CMMS Handover"} submódulos`,
            exact: true,
          }),
          name
        ).click();
      await expect(panel(name)).toBeVisible();
      await settled();
      views.push({ mode, view: name, viewport: page.viewportSize() });
    }
    async function record(view: string, expected: Row, keys: string[]) {
      await tab(view);
      const row = panel(view)
        .getByRole("table", { name: view, exact: true })
        .locator("tbody tr")
        .filter({ has: page.locator(`td:first-child:text-is("${id(expected)}")`) });
      await row.getByRole("button").click();
      await settled();
      const details = panel(view)
        .locator("details")
        .filter({ has: page.locator('summary:text-is("Snapshot, referencias y trazabilidad del registro")') });
      if (!(await details.evaluate((element) => (element as HTMLDetailsElement).open)))
        await details.locator("summary").click();
      const actual = JSON.parse((await details.locator("pre").textContent())!) as Row;
      for (const key of keys) expect(actual[key], `${view} unchanged ${key}`).toEqual(expected[key]);
      observed[view] = actual;
      await details.locator("summary").click();
      return actual;
    }
    async function screenshot(view: string, filename: string) {
      await panel(view).scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(output, filename), fullPage: true });
    }
    try {
      await page.goto("/login");
      await field(page, "Tenant ID (opcional)").fill(String(fixture.tenant_id));
      await field(page, "User").fill(fixture.users.asset_configurator);
      await field(page, "Password").fill(fixture.password);
      const login = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === "/api/v1/auth/login" && response.request().method() === "POST"
      );
      await button(page, "Sign in").click();
      expect((await login).status()).toBe(200);
      await expect(page).toHaveURL(/\/app(?:\/|$)/);
      stage = "READ_ONLY_PINNED_IDENTITIES";
      await open("assets");
      await record("Asset Register", previous.asset as Row, [
        "id",
        "tenant_id",
        "project_workspace_id",
        "version",
        "source_hash",
        "current_version_id",
        "status",
      ]);
      await screenshot("Asset Register", "01-desktop-existing-active-asset.png");
      await open("operations");
      await record("Operations Acceptance", previous.operations_acceptance as Row, [
        "id",
        "asset_id",
        "version",
        "source_hash",
        "evidence_hash",
        "prepared_by",
        "accepted_by",
      ]);
      await record("External Adoption", previous.cmms_adoption as Row, [
        "id",
        "package_id",
        "status",
        "version",
        "source_hash",
        "evidence_hash",
        "profile_hash",
      ]);
      const adopted = previous.cmms_adoption as Row;
      const currentPackage = await record(
        "CMMS Packages",
        {
          id: adopted.package_id,
          status: "ADOPTED",
          snapshot_hash: adopted.package_snapshot_hash,
          profile_id: adopted.profile_id,
        },
        ["id", "status", "snapshot_hash", "profile_id"]
      );
      expect(Number(currentPackage.version)).toBeGreaterThan(Number(adopted.package_version));
      await screenshot("CMMS Packages", "02-desktop-existing-adopted-package.png");
      await record("CMMS Exports", previous.cmms_export as Row, [
        "id",
        "package_id",
        "sha256",
        "byte_count",
        "snapshot_hash",
      ]);
      const downloaded = page.waitForEvent("download");
      await button(page, "Descargar archivo preparado").click();
      const download = await downloaded;
      const downloadedPath = path.join(output, "cmms-existing-controlled-export.json");
      await download.saveAs(downloadedPath);
      expect(hash(downloadedPath)).toBe((previous.cmms_export as Row).sha256);
      expect(JSON.parse(readFileSync(downloadedPath, "utf8")).import_success).toBe(false);
      observed.export_did_not_import = true;
      stage = "READ_ONLY_TRACE_HISTORY";
      await tab("Trace");
      await field(panel("Trace"), "Entidad canónica de trazabilidad").selectOption("AssetEquipment");
      await field(panel("Trace"), "Identidad de trazabilidad").fill(String((previous.asset as Row).id));
      const trace = page.waitForResponse((response) => new URL(response.url()).pathname === `${prefix}/trace`);
      await button(panel("Trace"), "Consultar Trace").click();
      const traced = await trace;
      expect(traced.status()).toBe(200);
      expect((await traced.json()).subject.id).toBe((previous.asset as Row).id);
      await settled();
      await screenshot("Trace", "03-read-only-trace.png");
      await tab("History");
      await field(panel("History"), "Entidad canónica de trazabilidad").selectOption("CMMSHandoverPackage");
      await field(panel("History"), "Identidad de trazabilidad").fill(String(adopted.package_id));
      const history = page.waitForResponse((response) => new URL(response.url()).pathname === `${prefix}/history`);
      await button(panel("History"), "Consultar History").click();
      const historic = await history;
      expect(historic.status()).toBe(200);
      expect((await historic.json()).items.some((item: Row) => item.event_type === "cmms.package_adopted")).toBe(true);
      await settled();
      await screenshot("History", "04-read-only-history.png");
      stage = "READ_ONLY_MOBILE_LAYOUT";
      await page.setViewportSize({ width: 390, height: 844 });
      for (const next of ["assets", "operations"] as const) {
        await open(next);
        const picker = field(page, "Submódulo de Asset Information");
        await expect(picker).toBeVisible();
        const options = await picker
          .locator("option")
          .evaluateAll((elements) => elements.map((element) => (element as HTMLOptionElement).value));
        expect(options).toHaveLength(next === "assets" ? 38 : 28);
        for (const view of next === "assets"
          ? ["Asset Register", "Documents"]
          : ["Operations Acceptance", "CMMS Packages", "External Adoption"]) {
          await tab(view);
          await screenshot(view, `05-mobile-${next}-${view.replace(/\s/g, "-").toLowerCase()}.png`);
          const layout = await page.evaluate(() => ({
            width: innerWidth,
            scroll: document.documentElement.scrollWidth,
          }));
          expect(layout.scroll, `${next}/${view} horizontal overflow`).toBeLessThanOrEqual(layout.width);
          observed[`mobile_${next}_${view}`] = layout;
        }
      }
      const bookkeeping = responses.filter(
        (response) => response.method === "POST" && response.path === `/api/v1/workspaces/${workspace}/open`
      );
      for (const response of bookkeeping) {
        expect(response.status).toBe(200);
        expect([
          `/workspaces/${workspace}/asset-information`,
          `/workspaces/${workspace}/operations-readiness-cmms`,
        ]).toContain(response.route);
      }
      expect(
        responses.filter(
          (response) =>
            !["GET", "HEAD", "OPTIONS"].includes(String(response.method)) &&
            !(response.method === "POST" && response.path === "/api/v1/auth/login") &&
            !(response.method === "POST" && response.path === `/api/v1/workspaces/${workspace}/open`)
        )
      ).toEqual([]);
      expect(responses.filter((response) => Number(response.status) < 200 || Number(response.status) >= 300)).toEqual(
        []
      );
      expect(errors).toEqual([]);
      expect(consoleErrors).toEqual([]);
      expect(hash(fixturePath)).toBe(guard.fixture_sha256);
      expect(hash(sourcePath)).toBe(guard.source_summary_sha256);
      expect(hash(path.join(path.dirname(sourcePath), "playwright.log"))).toBe(guard.source_log_sha256);
      observed.no_domain_mutations = true;
      observed.ui_navigation_bookkeeping = bookkeeping;
      const sourceAfter = codeSnapshot();
      expect(sourceAfter).toEqual(sourceBefore);
      observed.source_files_unchanged_during_read_only_run = true;
      passed = true;
    } finally {
      if (!passed)
        await page.screenshot({ path: path.join(output, "failure.png"), fullPage: true }).catch(() => undefined);
      const sourceAfter = codeSnapshot();
      writeFileSync(path.join(output, "source-hashes-after.json"), JSON.stringify(sourceAfter, null, 2));
      writeFileSync(
        path.join(output, "summary.json"),
        JSON.stringify(
          {
            passed,
            stage,
            read_only_continuation: true,
            tenant_id: fixture.tenant_id,
            project_workspace_id: workspace,
            guard,
            source_snapshot_before_sha256: sourceBefore.sha256,
            source_snapshot_after_sha256: sourceAfter.sha256,
            source_snapshot_file_count: sourceBefore.file_count,
            prior_ui_steps: allSteps,
            method:
              "O4A-domain-read-only real Chromium UI continuation; actual UI login and exact same-workspace open POSTs are recorded authentication/recency/security-audit bookkeeping, not all-GET traffic. Current pinned identities and adopted chain verified; no repeated domain mutations, mocks, storage injection or API-auth shortcuts. Prior attempts remain unmodified. Native business-table non-mutation requires the separate runner's before/after check.",
            observed,
            visited_views: views,
            api_responses: responses,
            console_errors: consoleErrors,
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

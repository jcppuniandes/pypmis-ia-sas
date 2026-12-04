import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CompletionCommandForm from "../systems-completion/CompletionForm";
import AssetInformationWorkspace from "./AssetInformationWorkspace";
import AssetProfilesAdminView from "./AssetProfilesAdminView";
import { creationVersion, permits, root } from "./api";
import {
  actionSpec,
  assetTabs,
  entities,
  mappingSourceKinds,
  normalizeBody,
  operationsTabs,
  sourceKinds,
} from "./forms";

const base = `${root}/projects/27`;
const send = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
const configuration = (actions = ["read"]) => ({
  profile: { code: "ASSET", content_json: {} },
  allowed_actions: actions,
});
const reason = () =>
  fireEvent.change(screen.getByLabelText("Motivo operacional"), {
    target: { value: "Explicit asset governance decision" },
  });
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("O4A integrated Asset Information and operations UI", () => {
  it("keeps all asset and operations workflows in one canonical module without maintenance execution", () => {
    for (const tab of [
      "Asset Dashboard",
      "Functional Locations",
      "Asset Candidates",
      "Asset Register",
      "Technical Data",
      "Criticality",
      "Documents",
      "Warranties",
      "Spares",
      "BOM",
      "Maintenance Strategies",
      "Task Templates",
      "Plan Templates",
      "Meters",
      "Training",
      "Procedures",
      "Operations Readiness",
      "Operations Acceptance",
      "CMMS Packages",
      "CMMS Validation",
      "CMMS Mappings",
      "Trace",
      "History",
    ])
      expect(assetTabs).toContain(tab);
    expect(operationsTabs).toContain("Operations Readiness");
    expect(entities["Meters"].create?.spec.fields?.some((field) => /reading|work_order|stock/.test(field.key))).toBe(
      false
    );
    for (const entity of Object.values(entities)) {
      expect(new Set(entity.columns.map(([key]) => key)).size).toBe(entity.columns.length);
      expect(entity.create?.spec.fields?.some((field) => field.kind === "json")).not.toBe(true);
    }
  });

  it("does not infer asset rights from Completion, admin or Quality permissions", () => {
    expect(permits(["asset_information.cmms.adopt"], "cmms.adopt")).toBe(true);
    expect(permits(["systems_completion.turnover.accept"], "asset.activate")).toBe(false);
    expect(permits(["admin.configure"], "asset.activate")).toBe(false);
  });

  it("normalizes only declared typed fields without weakening source pins or exact subject", () => {
    const pin = { source_type: "ENGINEERING_REVISION", source_id: 2, source_version: 3, source_hash: "a".repeat(64) };
    expect(normalizeBody({ _subject_kind: "CANDIDATE", candidate_id: 9, source_reference: pin }, true)).toEqual({
      candidate_id: 9,
      source_reference: pin,
    });
    expect(() => normalizeBody({ candidate_id: 1, asset_id: 2 }, true)).toThrow("exactamente");
    expect(normalizeBody({ attributes: [{ attribute_code: "SAFE", _value_type: "BOOLEAN", value: "false" }] })).toEqual(
      { attributes: [{ attribute_code: "SAFE", value: false }] }
    );
    expect(
      normalizeBody({ _enum_values: "A,B", rules: { _allowed_uoms: "EA;h", require_parent_in_package: true } })
    ).toEqual({ enum_values: ["A", "B"], rules: { allowed_uoms: ["EA", "h"], require_parent_in_package: true } });
    expect(actionSpec(entities["Task Templates"].actions![0]).body).toEqual({ action: "approve" });
  });

  it("exposes CMMS commands only in their backend-supported states", () => {
    const actions = entities["CMMS Packages"].actions!;
    expect(actions.find((action) => action.path.endsWith("/validate"))?.states).toEqual(["DRAFT"]);
    expect(actions.find((action) => action.path.endsWith("/evaluate"))?.states).toEqual(["VALIDATING"]);
    expect(actions.find((action) => action.path.endsWith("/export"))?.states).toEqual(["APPROVED"]);
    expect(actions.find((action) => action.path.endsWith("/supersede"))?.states).toEqual([
      "APPROVED",
      "EXPORTED",
      "ADOPTED",
      "REJECTED",
    ]);
  });

  it("uses backend source relationships and validates the selected relationship/source pair", () => {
    expect(
      entities["Source Mappings"].create?.spec.fields?.find((field) => field.key === "relationship")?.choices
    ).toEqual(["ENGINEERING", "PROCUREMENT", "SYSTEM", "TURNOVER", "TAG", "SCOPE"]);
    for (const kind of Object.values(mappingSourceKinds).flat()) expect(sourceKinds).toContain(kind);
    const source_reference = {
      source_type: "SYSTEM_TARGET",
      source_id: 4,
      source_version: 2,
      source_hash: "a".repeat(64),
    };
    expect(normalizeBody({ relationship: "SYSTEM", source_reference })).toEqual({
      relationship: "SYSTEM",
      source_reference,
    });
    expect(() => normalizeBody({ relationship: "ENGINEERING", source_reference })).toThrow("relación de autoridad");
  });

  it.each([
    ["/operations-acceptances", { preparation_id: 14 }, "/operations-acceptance-preparations/14"],
    ["/candidates", { successor_of_asset_id: 4, supersedes_candidate_id: 3 }, "/assets/4"],
    ["/candidates", { supersedes_candidate_id: 3 }, "/candidates/3"],
    ["/technical-data", { supersedes_id: 2 }, "/technical-data/2"],
    ["/warranties", { supersedes_id: 8 }, "/warranties/8"],
    ["/admin/asset-classes", { supersedes_id: 9 }, "/admin/asset-classes/9"],
  ])("uses the current antecedent version for %s", async (path, body, antecedent) => {
    const fetcher = vi.fn(async () => send({ id: 14, version: 6 }));
    vi.stubGlobal("fetch", fetcher);
    expect(await creationVersion("asset", base, path, body)).toBe(6);
    expect(fetcher).toHaveBeenCalledWith(
      base + antecedent,
      expect.objectContaining({
        headers: { Authorization: "Bearer asset" },
      })
    );
  });

  it("keeps new records and CMMS successors as version-zero creations", async () => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    expect(await creationVersion("asset", base, "/candidates", {})).toBe(0);
    expect(await creationVersion("asset", base, "/cmms-packages", { supersedes_id: 3 })).toBe(0);
    expect(await creationVersion("asset", root, "/admin/cmms-profiles", { supersedes_id: 5 })).toBe(0);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("fails closed when an antecedent does not return a valid version", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => send({ id: 14 }))
    );
    await expect(creationVersion("asset", base, "/operations-acceptances", { preparation_id: 14 })).rejects.toThrow(
      "versión vigente"
    );
  });

  it("renders unique detail facts without duplicate ID/Version keys", async () => {
    const record = { id: 8, version: 3, asset_code: "P-008", title: "Synthetic pump", status: "ACTIVE" };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/configuration")
          ? send(configuration())
          : url.endsWith("/8")
            ? send(record)
            : send({ items: [record] })
      )
    );
    const error = vi.spyOn(console, "error");
    try {
      render(<AssetInformationWorkspace token="asset" workspaceId={27} />);
      const nav = await screen.findByRole("navigation", { name: "Asset Information Manager submódulos" });
      fireEvent.click(within(nav).getByRole("button", { name: "Asset Register" }));
      fireEvent.click(await screen.findByRole("button", { name: "Ver Asset Register 8" }));
      const detail = await screen.findByRole("region", { name: "Detalle Asset Register" });
      const labels = Array.from(detail.querySelectorAll("dt"), (entry) => entry.textContent);
      expect(new Set(labels).size).toBe(labels.length);
      expect(within(detail).getAllByText("Versión vigente")).toHaveLength(1);
      expect(error).not.toHaveBeenCalled();
    } finally {
      error.mockRestore();
    }
  });

  it("surfaces a genuine collection 404 and never presents it as a successful empty list", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/configuration")
          ? send(configuration())
          : url.includes("/candidates?")
            ? send({ detail: "Asset candidate collection missing" }, 404)
            : send({ items: [] })
      )
    );
    render(<AssetInformationWorkspace token="asset" workspaceId={27} />);
    const nav = await screen.findByRole("navigation", { name: "Asset Information Manager submódulos" });
    fireEvent.click(within(nav).getByRole("button", { name: "Asset Candidates" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Asset candidate collection missing");
    expect(screen.getByRole("button", { name: "Reintentar consulta" })).toBeVisible();
    expect(screen.queryByRole("table", { name: "Asset Candidates" })).not.toBeInTheDocument();
  });

  it("does not offer mutation commands from a list fallback after the detail request fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/configuration")
          ? send(configuration(["read", "candidate.prepare"]))
          : url.endsWith("/8")
            ? send({ detail: "Current candidate detail unavailable" }, 404)
            : send({ items: [{ id: 8, candidate_code: "C-8", version: 3, status: "DRAFT" }] })
      )
    );
    render(<AssetInformationWorkspace token="asset" workspaceId={27} />);
    const nav = await screen.findByRole("navigation", { name: "Asset Information Manager submódulos" });
    fireEvent.click(within(nav).getByRole("button", { name: "Asset Candidates" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ver Asset Candidates 8" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Current candidate detail unavailable");
    expect(screen.queryByRole("button", { name: "Someter candidato…" })).not.toBeInTheDocument();
  });

  it("lets an asset reviser open the successor form without granting initial candidate preparation", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/configuration") ? send(configuration(["read", "asset.revise"])) : send({ items: [] })
      )
    );
    render(<AssetInformationWorkspace token="asset" workspaceId={27} />);
    const nav = await screen.findByRole("navigation", { name: "Asset Information Manager submódulos" });
    fireEvent.click(within(nav).getByRole("button", { name: "Asset Candidates" }));
    fireEvent.click(await screen.findByRole("button", { name: "Preparar candidato…" }));
    expect(screen.getByRole("form", { name: "Preparar candidato" })).toBeVisible();
  });

  it("accepts a current preparation and preserves its idempotency key across a network retry", async () => {
    let attempts = 0;
    const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/configuration")) return send(configuration(["read", "operations.accept"]));
      if (url.endsWith("/operations-acceptance-preparations/14")) return send({ id: 14, version: 6 });
      if (url.includes("/operations-acceptance-preparations"))
        return send({ items: [{ id: 14, code: "READY-14", version: 6 }] });
      if (url.endsWith("/operations-acceptances") && init?.method === "POST") {
        if (++attempts === 1) throw new TypeError("Network interruption");
        return send({ id: 31, version: 1 });
      }
      return send({ items: [] });
    });
    vi.stubGlobal("fetch", fetcher);
    render(<AssetInformationWorkspace token="asset" workspaceId={27} mode="operations" />);
    const nav = await screen.findByRole("navigation", { name: "Operations Readiness & CMMS Handover submódulos" });
    fireEvent.click(within(nav).getByRole("button", { name: "Operations Acceptance" }));
    fireEvent.click(await screen.findByRole("button", { name: "Aceptar entrega operacional independiente…" }));
    await waitFor(() => expect(screen.getByLabelText("Preparación operacional")).toHaveTextContent("READY-14"));
    fireEvent.change(screen.getByLabelText("Preparación operacional"), { target: { value: "14" } });
    reason();
    fireEvent.submit(screen.getByRole("form", { name: "Aceptar entrega operacional independiente" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Network interruption");
    fireEvent.submit(screen.getByRole("form", { name: "Aceptar entrega operacional independiente" }));
    await waitFor(() =>
      expect(
        fetcher.mock.calls.filter(([url, init]) => url.endsWith("/operations-acceptances") && init?.method === "POST")
      ).toHaveLength(2)
    );
    const [, request] = fetcher.mock.calls.find(
      ([url, init]) => url.endsWith("/operations-acceptances") && init?.method === "POST"
    )!;
    expect(JSON.parse(String(request?.body))).toMatchObject({ preparation_id: 14 });
    expect(request?.headers).toMatchObject({ "If-Match": '"6"', "Idempotency-Key": expect.any(String) });
    const [, retry] = fetcher.mock.calls.filter(
      ([url, init]) => url.endsWith("/operations-acceptances") && init?.method === "POST"
    )[1];
    expect(retry?.headers).toEqual(request?.headers);
    expect(retry?.body).toEqual(request?.body);
    expect(screen.queryByLabelText("Versión esperada de creación o antecedente")).not.toBeInTheDocument();
  });

  it("refreshes a stale action version after 412 and requires a renewed explicit submission", async () => {
    let version = 3;
    const record = () => ({ id: 8, candidate_code: "C-8", version, status: "DRAFT" });
    const fetcher = vi.fn(async (url: string, _init?: RequestInit) => {
      if (url.endsWith("/configuration")) return send(configuration(["read", "candidate.prepare"]));
      if (url.endsWith("/candidates/8/actions")) {
        if (version === 3) {
          version = 4;
          return send({ detail: "ASSET_VERSION_CONFLICT" }, 412);
        }
        return send({ ...record(), version: 5, status: "SUBMITTED" });
      }
      if (url.endsWith("/candidates/8")) return send(record());
      return send({ items: [record()] });
    });
    vi.stubGlobal("fetch", fetcher);
    render(<AssetInformationWorkspace token="asset" workspaceId={27} />);
    const nav = await screen.findByRole("navigation", { name: "Asset Information Manager submódulos" });
    fireEvent.click(within(nav).getByRole("button", { name: "Asset Candidates" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ver Asset Candidates 8" }));
    fireEvent.click(await screen.findByRole("button", { name: "Someter candidato…" }));
    reason();
    fireEvent.submit(screen.getByRole("form", { name: "Someter candidato" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La versión cambió");
    await screen.findByRole("form", { name: "Someter candidato" });
    expect(screen.getByLabelText("Motivo operacional")).toHaveValue("");
    expect(fetcher.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
    reason();
    fireEvent.submit(screen.getByRole("form", { name: "Someter candidato" }));
    await waitFor(() => expect(fetcher.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(2));
    const posts = fetcher.mock.calls.filter(([, init]) => init?.method === "POST");
    expect(posts[0][1]?.headers).toMatchObject({ "If-Match": '"3"' });
    expect(posts[1][1]?.headers).toMatchObject({ "If-Match": '"4"' });
    expect((posts[1][1]?.headers as Record<string, string>)["Idempotency-Key"]).not.toBe(
      (posts[0][1]?.headers as Record<string, string>)["Idempotency-Key"]
    );
  });

  it("does not mutate on navigation and archived workspaces cannot expose mutation forms", async () => {
    const fetcher = vi.fn(async (url: string, _init?: RequestInit) =>
      url.includes("/configuration")
        ? send(configuration(["read", "candidate.prepare", "asset.activate"]))
        : send({ items: [] })
    );
    vi.stubGlobal("fetch", fetcher);
    render(<AssetInformationWorkspace token="asset" workspaceId={27} readOnly />);
    const nav = await screen.findByRole("navigation", { name: "Asset Information Manager submódulos" });
    fireEvent.click(within(nav).getByRole("button", { name: "Asset Candidates" }));
    expect(screen.queryByRole("button", { name: "Preparar candidato…" })).not.toBeInTheDocument();
    expect(screen.getByText(/Workspace archivado/)).toBeVisible();
    expect(fetcher.mock.calls.every(([, init]) => !init?.method || init.method === "GET")).toBe(true);
  });

  it("uses subject version from GET when explicitly persisting operations readiness", async () => {
    const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/configuration")) return send(configuration(["read", "operations.assess"]));
      if (url.endsWith("/readiness/OPERATIONS/9") && init?.method === "POST") return send({ id: 72, version: 1 });
      if (url.includes("/readiness/OPERATIONS/9"))
        return send({ stage: "OPERATIONS", state: "READY", subject_version: 7, checks: [] });
      return send({ items: [{ id: 9, asset_code: "A-9", title: "Ready asset", version: 7, status: "ACTIVE" }] });
    });
    vi.stubGlobal("fetch", fetcher);
    render(<AssetInformationWorkspace token="asset" workspaceId={27} mode="operations" />);
    await waitFor(() => expect(screen.getByLabelText("Activo a evaluar")).toHaveTextContent("Ready asset"));
    fireEvent.change(await screen.findByLabelText("Activo a evaluar"), { target: { value: "9" } });
    fireEvent.submit(screen.getByRole("form", { name: "Consultar Operations Readiness" }));
    fireEvent.click(await screen.findByRole("button", { name: "Registrar evaluación explícita…" }));
    reason();
    fireEvent.submit(screen.getByRole("form", { name: "Registrar evaluación explícita" }));
    await waitFor(() => {
      const alerts = screen.queryAllByRole("alert");
      if (alerts.length) throw new Error(alerts.map((entry) => entry.textContent).join(" · "));
      expect(
        fetcher.mock.calls.some(([url, init]) => url.endsWith("/readiness/OPERATIONS/9") && init?.method === "POST")
      ).toBe(true);
    });
    const [, request] = fetcher.mock.calls.find(
      ([url, init]) => url.endsWith("/readiness/OPERATIONS/9") && init?.method === "POST"
    )!;
    expect((request?.headers as Record<string, string>)["If-Match"]).toBe('"7"');
    expect((request?.headers as Record<string, string>)["Idempotency-Key"]).toBeTruthy();
  });

  it("offers independent CMMS commands and never labels export as external adoption", async () => {
    const record = { id: 3, code: "CMMS-3", version: 5, status: "APPROVED" };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/configuration")
          ? send(configuration(["read", "cmms.export", "cmms.adopt"]))
          : url.endsWith("/3")
            ? send(record)
            : send({ items: [record] })
      )
    );
    render(<AssetInformationWorkspace token="asset" workspaceId={27} />);
    const nav = await screen.findByRole("navigation", { name: "Asset Information Manager submódulos" });
    fireEvent.click(within(nav).getByRole("button", { name: "CMMS Packages" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ver CMMS Packages CMMS-3" }));
    expect(await screen.findByRole("button", { name: "Generar exportación (no importación)…" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Registrar adopción externa explícita…" })).not.toBeInTheDocument();
  });

  it("reuses typed source/CDE forms rather than JSON textarea CRUD", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => send({ items: [] }))
    );
    render(
      <CompletionCommandForm
        label="Preparar candidato"
        spec={entities["Asset Candidates"].create!.spec}
        environment={{ token: "asset", base, revision: 0, profile: {} }}
        busy={false}
        submit={vi.fn(async () => null)}
      />
    );
    expect(screen.getByLabelText("Tipo Turnover aceptado")).toBeVisible();
    expect(screen.getByLabelText("ID Turnover aceptado")).toBeVisible();
    expect(screen.getByRole("button", { name: "Añadir Fuentes canónicas del candidato" })).toBeVisible();
    expect(screen.getByLabelText("Documentos CDE").tagName).toBe("SELECT");
    expect(screen.queryByLabelText(/JSON/)).not.toBeInTheDocument();
  });

  it("loads canonical Facility and geographic pickers and submits their numeric identities", async () => {
    const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/configuration")) return send(configuration(["read", "location.prepare"]));
      if (url.includes("target_kind=FACILITY"))
        return send({ items: [{ id: 44, code: "FAC-44", title: "Linked facility" }] });
      if (url.includes("target_kind=GEOGRAPHIC_WORKSPACE"))
        return send({ items: [{ id: 55, code: "GEO-55", title: "Linked site" }] });
      if (url.endsWith("/functional-locations") && init?.method === "POST") return send({ id: 16, version: 1 });
      return send({ items: [] });
    });
    vi.stubGlobal("fetch", fetcher);
    render(<AssetInformationWorkspace token="asset" workspaceId={27} />);
    const nav = await screen.findByRole("navigation", { name: "Asset Information Manager submódulos" });
    fireEvent.click(within(nav).getByRole("button", { name: "Functional Locations" }));
    fireEvent.click(await screen.findByRole("button", { name: "Preparar ubicación funcional…" }));
    await waitFor(() => expect(screen.getByLabelText("Facility canónica ID")).toHaveTextContent("Linked facility"));
    expect(screen.getByLabelText("Facility canónica ID").tagName).toBe("SELECT");
    expect(screen.getByLabelText("Workspace geográfico ID").tagName).toBe("SELECT");
    fireEvent.change(screen.getByLabelText("Facility canónica ID"), { target: { value: "44" } });
    fireEvent.change(screen.getByLabelText("Workspace geográfico ID"), { target: { value: "55" } });
    fireEvent.change(screen.getByLabelText("Código de ubicación"), { target: { value: "L-16" } });
    fireEvent.change(screen.getByLabelText("Título de ubicación"), {
      target: { value: "Facility equipment position" },
    });
    fireEvent.change(screen.getByLabelText("Fecha efectiva"), { target: { value: "2026-11-01T10:00" } });
    reason();
    fireEvent.submit(screen.getByRole("form", { name: "Preparar ubicación funcional" }));
    await waitFor(() => expect(fetcher.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true));
    const [, request] = fetcher.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(String(request?.body))).toMatchObject({ facility_workspace_id: 44, geographic_workspace_id: 55 });
    for (const spec of [
      entities["Functional Locations"].create!.spec,
      entities["Functional Locations"].actions![0].spec,
    ]) {
      expect(spec.fields?.find((field) => field.key === "facility_workspace_id")?.collection).toBe(
        "/reference-targets?target_kind=FACILITY"
      );
      expect(spec.fields?.find((field) => field.key === "geographic_workspace_id")?.collection).toBe(
        "/reference-targets?target_kind=GEOGRAPHIC_WORKSPACE"
      );
    }
  });

  it("uses published tenant asset types for class creation while keeping defaults only as a new-profile seed", async () => {
    const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/admin/profiles"))
        return send({
          items: [],
          default_content: { scope: { type: "tenant", workspace_id: null }, asset_types: ["DEFAULT_ONLY"] },
          effective_tenant_content: { asset_types: ["PUBLISHED_CUSTOM"] },
          effective_tenant_profile: { id: 9, code: "CURRENT-TENANT", status: "published" },
          allowed_actions: ["admin.configure"],
        });
      if (init?.method === "POST") return send({ id: 21, version: 1 });
      return send({ items: [] });
    });
    vi.stubGlobal("fetch", fetcher);
    render(<AssetProfilesAdminView token="admin" />);
    fireEvent.click(await screen.findByRole("button", { name: "Nuevo AssetProfile" }));
    expect(screen.getByDisplayValue("DEFAULT_ONLY")).toBeInTheDocument();
    expect(screen.queryByDisplayValue("PUBLISHED_CUSTOM")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Asset Classes & Attributes" }));
    fireEvent.click(await screen.findByRole("button", { name: "Crear clase de activo…" }));
    const type = screen.getByLabelText("Tipo de activo de la clase");
    expect(type.tagName).toBe("SELECT");
    expect(type).toBeRequired();
    expect(type).toHaveTextContent("PUBLISHED_CUSTOM");
    expect(type).not.toHaveTextContent("DEFAULT_ONLY");
    fireEvent.change(screen.getByLabelText("Código de clase"), { target: { value: "CLASS-21" } });
    fireEvent.change(screen.getByLabelText("Título de clase"), { target: { value: "Published tenant class" } });
    fireEvent.change(type, { target: { value: "PUBLISHED_CUSTOM" } });
    reason();
    fireEvent.submit(screen.getByRole("form", { name: "Crear clase de activo" }));
    await waitFor(() => expect(fetcher.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true));
    const [, request] = fetcher.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(String(request?.body))).toMatchObject({ asset_type: "PUBLISHED_CUSTOM" });
  });

  it("blocks class creation without effective tenant content but preserves actions on pinned classes", async () => {
    const record = { id: 21, class_code: "CLASS-21", title: "Pinned class", version: 3, status: "DRAFT" };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/admin/profiles")
          ? send({
              items: [],
              default_content: { asset_types: ["DEFAULT_ONLY"] },
              effective_tenant_content: null,
              effective_tenant_profile: null,
              allowed_actions: ["admin.configure", "admin.publish"],
            })
          : url.endsWith("/21")
            ? send(record)
            : send({ items: [record] })
      )
    );
    render(<AssetProfilesAdminView token="admin" />);
    fireEvent.click(screen.getByRole("button", { name: "Asset Classes & Attributes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Publique un AssetProfile tenant vigente");
    expect(screen.queryByRole("button", { name: "Crear clase de activo…" })).not.toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "Ver Asset Classes & Attributes 21" }));
    expect(await screen.findByRole("button", { name: "Publicar clase independiente…" })).toBeVisible();
  });

  it("loads backend profile defaults and keeps configuration separate from activation", async () => {
    const defaults = {
      scope: { type: "tenant", workspace_id: null },
      skill_role_references: [],
      separation_of_duties: { author_cannot_publish: true },
    };
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        send({ items: [], default_content: defaults, allowed_actions: ["admin.configure", "admin.publish"] })
      )
    );
    render(<AssetProfilesAdminView token="admin" />);
    fireEvent.click(await screen.findByRole("button", { name: "Nuevo AssetProfile" }));
    expect(screen.getByRole("form", { name: "Crear AssetProfile" })).toBeVisible();
    expect(screen.getByLabelText("Separación de funciones · author cannot publish")).toBeDisabled();
    expect(screen.queryByRole("button", { name: /Activar activo/ })).not.toBeInTheDocument();
  });

  it("submits authoritative backend defaults and protects mandatory adoption boundaries", async () => {
    const defaults = {
      scope: { type: "tenant", workspace_id: null },
      asset_types: ["CUSTOM_BACKEND_TYPE"],
      custom_server_policy: "backend-only default",
      cmms_adoption_independent_from_preparer: true,
      require_external_adoption_evidence: true,
      separation_of_duties: { author_cannot_publish: true },
    };
    const fetcher = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? send({ id: 2, version: 1 })
        : send({ items: [], default_content: defaults, allowed_actions: ["admin.configure"] })
    );
    vi.stubGlobal("fetch", fetcher);
    render(<AssetProfilesAdminView token="admin" />);
    fireEvent.click(await screen.findByRole("button", { name: "Nuevo AssetProfile" }));
    expect(screen.getByLabelText("cmms adoption independent from preparer")).toBeDisabled();
    expect(screen.getByLabelText("require external adoption evidence")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Código AssetProfile"), { target: { value: "SERVER_DEFAULTS" } });
    fireEvent.change(screen.getByLabelText("Nombre AssetProfile"), { target: { value: "Server-provided profile" } });
    fireEvent.change(screen.getByLabelText("Motivo de configuración"), {
      target: { value: "Publish server-governed policy" },
    });
    fireEvent.submit(screen.getByRole("form", { name: "Crear AssetProfile" }));
    await waitFor(() => expect(fetcher.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true));
    const [, request] = fetcher.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(String(request?.body)).content_json).toEqual(defaults);
    expect(request?.headers).toMatchObject({ "If-Match": '"0"', "Idempotency-Key": expect.any(String) });
  });

  it("can rebuild structured policy rows from the server template after deleting every row", async () => {
    const defaults = {
      scope: { type: "tenant", workspace_id: null },
      criticality: { criteria: [{ code: "SAFETY", weight: "1", min: "0", max: "5" }] },
    };
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => send({ items: [], default_content: defaults, allowed_actions: ["admin.configure"] }))
    );
    render(<AssetProfilesAdminView token="admin" />);
    fireEvent.click(await screen.findByRole("button", { name: "Nuevo AssetProfile" }));
    fireEvent.click(
      screen.getByRole("button", { name: "Eliminar Metodología de criticidad · Criterios 1", hidden: true })
    );
    fireEvent.click(screen.getByRole("button", { name: "Añadir Metodología de criticidad · Criterios", hidden: true }));
    expect(screen.getByLabelText("Metodología de criticidad · Criterios · Elemento 1 · code")).toHaveValue("");
    expect(screen.getByLabelText("Metodología de criticidad · Criterios · Elemento 1 · weight")).toHaveValue("");
    expect(screen.queryByLabelText(/JSON/)).not.toBeInTheDocument();
  });

  it("does not invent a local policy if the server defaults are missing", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => send({ items: [], allowed_actions: ["admin.configure"] }))
    );
    render(<AssetProfilesAdminView token="admin" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("La API no devolvió la plantilla");
    expect(screen.queryByRole("button", { name: "Nuevo AssetProfile" })).not.toBeInTheDocument();
  });
});

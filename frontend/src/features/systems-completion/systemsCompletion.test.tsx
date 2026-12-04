import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FieldCommandForm } from "../field-operations/FieldForms";
import CompletionCommandForm from "./CompletionForm";
import CompletionProfilesAdminView from "./CompletionProfilesAdminView";
import SystemsCompletionWorkspace from "./SystemsCompletionWorkspace";
import { commissioningTabs, completionTabs, entities } from "./views";
import { minimalEvidence, permits, type Row } from "./api";

const base = "/api/v1/systems-completion/projects/27";
const environment = { token: "completion", base, profile: null, revision: 0 };
const document = { document_id: 10, attachment_id: 11 };
const send = (value: Row, status = 200) => new Response(JSON.stringify(value), { status });
const documents = { items: [{ ...document, document_number: "CDE-10", revision: "A" }] };
const chooseDocument = (label: string) => {
  const control = screen.getByLabelText(label) as HTMLSelectElement;
  Array.from(control.options).forEach((option) => {
    option.selected = option.value === "10:11";
  });
  fireEvent.change(control);
};
const reason = (label = "Motivo operacional") =>
  fireEvent.change(screen.getByLabelText(label), { target: { value: "Controlled completion operator decision" } });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("O3C authority, frozen records and native command contract", () => {
  it("keeps all required views inside two existing operational modules", () => {
    for (const name of [
      "Systemization",
      "Systems Register",
      "Subsystems",
      "Completion Packages",
      "Completion Items",
      "Completion Requirements",
      "Check Sheets",
      "Punch",
      "Mechanical Completion",
      "Turnover Dossiers",
      "Handover",
      "Readiness",
      "Look-Ahead",
      "Trace",
      "History",
    ])
      expect(completionTabs).toContain(name);
    for (const name of [
      "Pre-Commissioning Packages",
      "Pre-Commissioning Procedures",
      "Pre-Commissioning Executions",
      "RFC",
      "Commissioning Packages",
      "Commissioning Procedures",
      "Functional Tests",
      "Deficiencies",
      "RFSU",
      "Start-Up",
    ])
      expect(commissioningTabs).toContain(name);
    expect(entities["Functional Tests"].create?.spec.fields?.find((item) => item.key === "test_kind")?.catalog).toBe(
      "test_types"
    );
    expect(entities["Completion Packages"].create?.duty).toBe("completion.prepare");
    expect(entities["Check Sheet Templates"].create?.duty).toBe("completion.prepare");
    expect(entities["Vendor Documents"].create?.spec.pins?.[0].types).not.toContain("MATERIAL_ACCEPTANCE");
    expect(
      entities["Commissioning Procedures"].create?.spec.pins?.find((item) => item.key === "engineering_references")
        ?.types
    ).toEqual(["IFC_RELEASE", "ENGINEERING_REVISION", "ENGINEERING_DESIGN_PACKAGE", "ENGINEERING_REVIEW"]);
  });

  it("does not infer native consumer rights from completion permissions", () => {
    expect(permits(["systems_completion.mc.approve"], "mc.approve")).toBe(true);
    expect(permits(["quality.acceptance.approve"], "mc.approve")).toBe(false);
    expect(permits(["progress.capture"], "read")).toBe(false);
    expect(permits(["systems_completion.commissioning.verify"], "commissioning.verify")).toBe(true);
  });

  it("removes rich snapshot metadata from editable typed pins without changing identity or hashes", () => {
    expect(minimalEvidence({ ...document, source_hash: "a".repeat(64), document_version: 8, binding_id: 16 })).toEqual({
      ...document,
      source_hash: "a".repeat(64),
    });
    expect(
      minimalEvidence({
        source_type: "QUALITY_ACCEPTANCE",
        source_id: 9,
        source_version: 3,
        source_hash: "b".repeat(64),
        facts: { quantity: "5" },
      })
    ).toEqual({ source_type: "QUALITY_ACCEPTANCE", source_id: 9, source_version: 3, source_hash: "b".repeat(64) });
  });

  it("preserves legacy FieldCommandForm defaults and supports explicit initial evidence for a draft edit", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => send(documents))
    );
    const submit = vi.fn(async () => ({ id: 5 }));
    render(
      <FieldCommandForm
        label="Actualizar borrador"
        spec={{
          fields: [
            { key: "title", label: "Título", required: true },
            { key: "document_references", label: "Evidencia", kind: "document", multiple: true, required: true },
          ],
        }}
        initialValues={{ title: "Existing title", document_references: [document] }}
        environment={environment}
        busy={false}
        submit={submit}
      />
    );
    expect(screen.getByLabelText("Título")).toHaveValue("Existing title");
    await screen.findByRole("option", { name: /CDE-10/ });
    expect((screen.getByLabelText("Evidencia") as HTMLSelectElement).selectedOptions[0].value).toBe("10:11");
    reason();
    fireEvent.click(screen.getByRole("button", { name: "Actualizar borrador" }));
    await waitFor(() =>
      expect(submit).toHaveBeenCalledWith(
        expect.objectContaining({ title: "Existing title", document_references: [document] })
      )
    );
  });

  it("captures the selected approved check sheet version and hash, not a current profile template", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("document-targets")
          ? send(documents)
          : url.endsWith("/check-sheets/5")
            ? send({
                id: 5,
                version: 4,
                source_hash: "a".repeat(64),
                code: "FROZEN-SHEET",
                items: [
                  {
                    code: "BOUNDARY",
                    label: "Boundary physically verified",
                    response_type: "PASS_FAIL",
                    required: true,
                    evidence_required: true,
                  },
                ],
              })
            : send({ items: [{ id: 5, code: "FROZEN-SHEET", title: "Approved check", status: "APPROVED" }] })
      )
    );
    const submit = vi.fn(async () => ({ id: 9 }));
    render(
      <CompletionCommandForm
        label="Capturar check sheet"
        spec={{ checkSheet: true, fields: [{ key: "execution_code", label: "Ejecución", required: true }] }}
        environment={{ ...environment, profile: { check_sheet_types: ["NEW-PROFILE-V9"] } }}
        busy={false}
        submit={submit}
      />
    );
    await screen.findByRole("option", { name: /FROZEN-SHEET/ });
    fireEvent.change(screen.getByLabelText("Plantilla de completitud"), { target: { value: "5" } });
    await screen.findByLabelText("BOUNDARY Respuesta");
    fireEvent.change(screen.getByLabelText("BOUNDARY Respuesta"), { target: { value: "PASS" } });
    await screen.findByRole("option", { name: /CDE-10/ });
    chooseDocument("BOUNDARY Evidencia CDE");
    fireEvent.change(screen.getByLabelText("Ejecución"), { target: { value: "EXEC-1" } });
    reason();
    fireEvent.click(screen.getByRole("button", { name: "Capturar check sheet" }));
    await waitFor(() =>
      expect(submit).toHaveBeenCalledWith(
        expect.objectContaining({
          template_id: 5,
          template_version: 4,
          template_hash: "a".repeat(64),
          responses: [{ code: "BOUNDARY", value: "PASS", evidence_references: [document] }],
        })
      )
    );
    expect(screen.queryByText("NEW-PROFILE-V9")).not.toBeInTheDocument();
  });

  it("does not submit a required check without its explicit response", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("document-targets")
          ? send(documents)
          : url.endsWith("/check-sheets/5")
            ? send({
                id: 5,
                version: 4,
                source_hash: "a".repeat(64),
                items: [
                  {
                    code: "CHECK",
                    label: "Verify",
                    response_type: "BOOLEAN",
                    required: true,
                    evidence_required: false,
                  },
                ],
              })
            : send({ items: [{ id: 5, code: "FROZEN" }] })
      )
    );
    const submit = vi.fn(async () => ({ id: 9 }));
    render(
      <CompletionCommandForm
        label="Capturar"
        spec={{ checkSheet: true }}
        environment={environment}
        busy={false}
        submit={submit}
      />
    );
    await screen.findByRole("option", { name: /FROZEN/ });
    fireEvent.change(screen.getByLabelText("Plantilla de completitud"), { target: { value: "5" } });
    await screen.findByLabelText("CHECK Respuesta");
    reason();
    fireEvent.click(screen.getByRole("button", { name: "Capturar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Responda CHECK");
    expect(submit).not.toHaveBeenCalled();
  });

  it("records decimal measurements and completed procedure steps separately from verification", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("document-targets")
          ? send(documents)
          : send({
              id: 7,
              criteria: [
                {
                  code: "PRESS",
                  label: "Pressure",
                  kind: "NUMERIC",
                  mandatory: true,
                  uom: "bar",
                  lower_limit: "1.1",
                  upper_limit: "2.5",
                },
              ],
            })
      )
    );
    const submit = vi.fn(async () => ({ id: 8 }));
    render(
      <CompletionCommandForm
        label="Presentar mediciones"
        spec={{
          body: { action: "submit" },
          measurements: { collection: "/commissioning-procedures", parentKey: "procedure_id" },
        }}
        record={{
          procedure_id: 7,
          procedure_snapshot: {
            steps: [{ code: "STEP-1", instruction: "Apply safe controlled pressure", mandatory: true }],
          },
        }}
        environment={environment}
        busy={false}
        submit={submit}
      />
    );
    fireEvent.change(await screen.findByLabelText("PRESS Valor"), { target: { value: "1.23000001" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /STEP-1/ }));
    reason();
    fireEvent.click(screen.getByRole("button", { name: "Presentar mediciones" }));
    await waitFor(() =>
      expect(submit).toHaveBeenCalledWith(
        expect.objectContaining({
          action: "submit",
          measurements: [{ code: "PRESS", uom: "bar", value: "1.23000001" }],
          completed_step_codes: ["STEP-1"],
        })
      )
    );
  });

  it("requires operators to confirm mandatory steps rather than auto-checking them on PASS", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        send({
          id: 7,
          criteria: [{ code: "STATE", label: "State", kind: "QUALITATIVE", mandatory: true, expected: "OPEN" }],
        })
      )
    );
    const submit = vi.fn(async () => ({ id: 8 }));
    render(
      <CompletionCommandForm
        label="Presentar resultado"
        spec={{ measurements: { collection: "/tests", parentKey: "test_id" } }}
        record={{
          test_id: 7,
          procedure_snapshot: { steps: [{ code: "ISOLATE", instruction: "Verify isolation", mandatory: true }] },
        }}
        environment={environment}
        busy={false}
        submit={submit}
      />
    );
    fireEvent.change(await screen.findByLabelText("STATE Valor"), { target: { value: "OPEN" } });
    reason();
    fireEvent.click(screen.getByRole("button", { name: "Presentar resultado" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Confirme el paso completado ISOLATE");
    expect(submit).not.toHaveBeenCalled();
  });

  it("preserves operator views but exposes no mutation in archived workspaces", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/configuration")
          ? send({ profile: { code: "SC", content_json: {} }, allowed_actions: ["read", "system.edit"] })
          : send({ items: [] })
      )
    );
    render(<SystemsCompletionWorkspace token="completion" workspaceId={27} readOnly />);
    const nav = await screen.findByRole("navigation", { name: "Systems Completion Manager submodules" });
    fireEvent.click(within(nav).getByRole("button", { name: "Systemization" }));
    await screen.findByRole("table", { name: "Systemization" });
    expect(screen.queryByRole("button", { name: "Crear plan de sistematización…" })).not.toBeInTheDocument();
    expect(screen.getByText(/Workspace archivado/)).toBeVisible();
  });

  it.each(["Systems Register", "Handover"])(
    "renders unique detail facts and descriptive headers for %s without React key errors",
    async (view) => {
      const record = {
        id: 81,
        version: 3,
        system_code: "SYS-KEYS",
        acceptance_code: "ACCEPT-KEYS",
        title: "Governed record",
        status: "APPROVED",
        from_party: "Synthetic constructor",
        to_party: "Synthetic owner",
      };
      vi.stubGlobal(
        "fetch",
        vi.fn(async (url: string) =>
          url.includes("/configuration")
            ? send({ profile: { code: "SC", content_json: {} }, allowed_actions: ["read"] })
            : url.endsWith("/81")
              ? send(record)
              : send({ items: [record] })
        )
      );
      const consoleError = vi.spyOn(console, "error");
      try {
        render(<SystemsCompletionWorkspace token="completion" workspaceId={27} readOnly />);
        const nav = await screen.findByRole("navigation", { name: "Systems Completion Manager submodules" });
        fireEvent.click(within(nav).getByRole("button", { name: view }));
        fireEvent.click(await screen.findByRole("button", { name: `Ver ${view} 81` }));
        const detail = await screen.findByRole("region", { name: "Registro de completitud seleccionado" });
        const titles = Array.from(detail.querySelectorAll("dt"), (item) => item.textContent);
        expect(new Set(titles).size).toBe(titles.length);
        expect(within(detail).getAllByText("Versión", { exact: true })).toHaveLength(1);
        if (view === "Handover") {
          expect(within(detail).getByText("Parte que entrega", { exact: true })).toBeVisible();
          expect(
            within(screen.getByRole("table", { name: view })).getByRole("columnheader", {
              name: "Parte que entrega",
            })
          ).toBeVisible();
        }
        expect(consoleError).not.toHaveBeenCalled();
      } finally {
        consoleError.mockRestore();
      }
    }
  );

  it("surfaces a genuine completion collection 404 as an error, never a successful empty read", async () => {
    const fetcher = vi.fn(async (url: string) =>
      url.includes("/configuration")
        ? send({ profile: { code: "SC", content_json: {} }, allowed_actions: ["read"] })
        : url.includes("/systems?")
          ? send({ detail: "Completion collection not found" }, 404)
          : send({ items: [] })
    );
    vi.stubGlobal("fetch", fetcher);
    render(<SystemsCompletionWorkspace token="completion" workspaceId={27} readOnly />);
    const nav = await screen.findByRole("navigation", { name: "Systems Completion Manager submodules" });
    fireEvent.click(within(nav).getByRole("button", { name: "Systems Register" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Completion collection not found");
    expect(screen.getByRole("button", { name: "Reintentar consulta" })).toBeVisible();
    expect(fetcher.mock.calls.every(([url]) => url.startsWith(base))).toBe(true);
  });

  it("uses distinct commissioning entry views and does not infer a certificate from dashboard readiness", async () => {
    const fetcher = vi.fn(async (url: string, _init?: RequestInit) =>
      url.includes("/configuration")
        ? send({ profile: { code: "SC", content_json: {} }, allowed_actions: ["read", "mc.approve", "rfsu.approve"] })
        : send({ state: "READY", counts: { systems: 2 } })
    );
    vi.stubGlobal("fetch", fetcher);
    render(<SystemsCompletionWorkspace token="completion" workspaceId={27} mode="commissioning" />);
    await screen.findByRole("navigation", { name: "Commissioning Manager submodules" });
    expect(screen.getByRole("button", { name: "RFC" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Emitir Ready for Start-Up" })).not.toBeInTheDocument();
    await screen.findByText("READY");
    expect(
      fetcher.mock.calls.every(
        (call) =>
          call.length === 1 ||
          !(call[1] as RequestInit | undefined)?.method ||
          (call[1] as RequestInit).method === "GET"
      )
    ).toBe(true);
  });

  it("uses If-Match zero plus an idempotency key for initial domain creation", async () => {
    let created: Row | null = null;
    const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        created = { id: 81, version: 1, status: "DRAFT", ...JSON.parse(String(init.body)) };
        return send(created ?? {}, 201);
      }
      if (url.includes("/configuration"))
        return send({ profile: { code: "SC", content_json: {} }, allowed_actions: ["read", "system.edit"] });
      if (url.includes("/document-targets")) return send(documents);
      if (url.endsWith("/systemization-plans/81")) return send(created ?? {});
      return send({ items: created ? [created] : [] });
    });
    vi.stubGlobal("fetch", fetcher);
    render(<SystemsCompletionWorkspace token="completion" workspaceId={27} />);
    const nav = await screen.findByRole("navigation", { name: "Systems Completion Manager submodules" });
    fireEvent.click(within(nav).getByRole("button", { name: "Systemization" }));
    fireEvent.click(await screen.findByRole("button", { name: "Crear plan de sistematización…" }));
    fireEvent.change(screen.getByLabelText("Código"), { target: { value: "SYSPLAN-1" } });
    fireEvent.change(screen.getByLabelText("Título"), { target: { value: "Controlled systemization" } });
    fireEvent.change(screen.getByLabelText("Vigente desde"), { target: { value: "2026-11-22" } });
    fireEvent.change(screen.getByLabelText("Estrategia de sistematización"), {
      target: { value: "System boundaries by physical scope" },
    });
    await screen.findByRole("option", { name: /CDE-10/ });
    chooseDocument("Evidencia CDE");
    reason();
    fireEvent.click(screen.getByRole("button", { name: "Crear plan de sistematización" }));
    await waitFor(() => expect(fetcher.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true));
    const mutation = fetcher.mock.calls.find(([, init]) => init?.method === "POST");
    expect(mutation?.[1]?.headers).toMatchObject({ "If-Match": '"0"', "Idempotency-Key": expect.any(String) });
    expect(JSON.parse(String(mutation?.[1]?.body))).toMatchObject({
      code: "SYSPLAN-1",
      document_references: [document],
    });
  });

  it("keeps published profiles immutable and offers explicit succession only", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        send({
          items: [{ id: 3, code: "SC", name: "Completion profile", status: "published", version: 2, content_json: {} }],
          default_content: {},
          allowed_actions: ["admin.configure", "admin.publish"],
        })
      )
    );
    render(<CompletionProfilesAdminView token="completion" />);
    fireEvent.click(await screen.findByRole("button", { name: "Ver Perfiles de completitud SC" }));
    expect(screen.getByRole("button", { name: "Crear sucesor del perfil…" })).toBeVisible();
    expect(screen.queryByRole("form", { name: "Guardar perfil de completitud" })).not.toBeInTheDocument();
  });

  it("edits catalogs as lines without losing a trailing new line and keeps policy rules visible and mandatory", async () => {
    const fetcher = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? send({ id: 3, version: 1 })
        : send({
            items: [],
            default_content: {
              scope: { type: "tenant", workspace_id: null },
              system_types: ["PROCESS"],
              punch_categories: { A: { blocking: true, allow_open_turnover: false } },
              readiness_policies: { require_mc_before_rfc: true },
              separation_of_duties: { author_cannot_publish: true },
            },
            allowed_actions: ["admin.configure"],
          })
    );
    vi.stubGlobal("fetch", fetcher);
    render(<CompletionProfilesAdminView token="completion" />);
    fireEvent.click(await screen.findByRole("button", { name: "Nuevo perfil de completitud" }));
    fireEvent.change(screen.getByLabelText("Código del perfil de completitud"), { target: { value: "SC-CUSTOM" } });
    fireEvent.change(screen.getByLabelText("Nombre del perfil de completitud"), {
      target: { value: "Custom methodology" },
    });
    const editor = screen.getByLabelText("Tipos de sistema");
    fireEvent.change(editor, { target: { value: "PROCESS\nCUSTOM\n" } });
    expect(editor).toHaveValue("PROCESS\nCUSTOM\n");
    fireEvent.change(screen.getByLabelText("Nueva categoría de punch"), { target: { value: "C" } });
    fireEvent.click(screen.getByRole("button", { name: "Añadir categoría de punch" }));
    reason("Motivo de configuración");
    fireEvent.click(screen.getByRole("button", { name: "Crear perfil de completitud" }));
    await waitFor(() => expect(fetcher.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true));
    const mutation = fetcher.mock.calls.find(([, init]) => init?.method === "POST");
    expect(mutation?.[1]?.headers).toMatchObject({ "If-Match": '"0"' });
    expect(JSON.parse(String(mutation?.[1]?.body))).toMatchObject({
      content_json: {
        system_types: ["PROCESS", "CUSTOM"],
        punch_categories: {
          A: { blocking: true, allow_open_turnover: false },
          C: { blocking: false, allow_open_turnover: false },
        },
      },
    });
  });
});

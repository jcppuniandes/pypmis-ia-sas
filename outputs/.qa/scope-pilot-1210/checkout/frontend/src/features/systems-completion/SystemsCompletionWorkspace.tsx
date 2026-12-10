import { useState, type FormEvent } from "react";
import CompactModuleHeader from "../enterprise-structure/components/CompactModuleHeader";
import { Evidence, Facts, Field, Input, Records, ReasonCodes, Select } from "../progress-foundation/Fields";
import { FieldCommandForm } from "../field-operations/FieldForms";
import CompletionCommandForm from "./CompletionForm";
import { commissioningTabs, completionTabs, entities, type Entity } from "./views";
import {
  isRow,
  minimalEvidence,
  permits,
  positiveId,
  projectRoot,
  query,
  rows,
  text,
  useCommands,
  useRead,
  versionOf,
  type Row,
  type Scope,
} from "./api";
import "../progress-foundation/progressFoundation.css";
import "../quality/quality.css";
import "./systemsCompletion.css";

export function CompletionReadState({
  loading,
  error,
  retry,
}: {
  loading: boolean;
  error: string;
  retry?: () => void;
}) {
  return error ? (
    <p className="progressError" role="alert">
      {error}
      {retry ? (
        <button type="button" onClick={retry}>
          Reintentar consulta
        </button>
      ) : null}
    </p>
  ) : loading ? (
    <p role="status">Consultando Systems Completion…</p>
  ) : null;
}

function Paging({ data, after, change }: { data: Row | null; after: string; change: (value: string) => void }) {
  const next = data?.next_after_id ?? data?.next_cursor;
  return after || positiveId(next) ? (
    <div className="completionActions">
      {after ? (
        <button type="button" onClick={() => change("")}>
          Primera página
        </button>
      ) : null}
      {positiveId(next) ? (
        <button type="button" onClick={() => change(text(next))}>
          Página siguiente
        </button>
      ) : null}
    </div>
  ) : null;
}

function EntityPanel({ label, entity, scope }: { label: string; entity: Entity; scope: Scope }) {
  const [after, setAfter] = useState("");
  const [selected, setSelected] = useState("");
  const [editor, setEditor] = useState("");
  const [expected, setExpected] = useState("0");
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [applied, setApplied] = useState<Record<string, string>>({});
  const list = useRead(
    scope.token,
    scope.base,
    query(entity.path, { limit: 50, after_id: after, ...applied }),
    scope.revision
  );
  const detail = useRead(
    scope.token,
    scope.base,
    positiveId(selected) ? `${entity.path}/${selected}` : null,
    scope.revision
  );
  const record = detail.data ?? rows(list.data).find((row) => text(row.id) === selected);
  const version = versionOf(record?.version);
  const status = text(record?.status).toUpperCase();
  const create = entity.create && scope.can(entity.create.duty) ? entity.create : null;
  const actions = (entity.actions ?? []).filter(
    (action) => scope.can(action.duty) && action.states.includes(status) && version !== undefined
  );
  const editable =
    create &&
    record &&
    status === "DRAFT" &&
    ["/systemization-plans", "/systems", "/subsystems", "/packages", "/check-sheets"].includes(entity.path);
  const show = (value: Row) => {
    setSelected(text(value.id));
    setEditor("");
  };
  return (
    <section className="progressPanel" aria-label={label}>
      <h2>{label}</h2>
      <details className="completionFilters">
        <summary>Filtrar por contexto canónico</summary>
        <form
          className="progressForm"
          onSubmit={(event) => {
            event.preventDefault();
            setApplied(filters);
            setAfter("");
            setSelected("");
          }}
        >
          {[
            ["system_id", "Sistema ID"],
            ["subsystem_id", "Subsistema ID"],
            ["package_id", "Paquete ID"],
          ].map(([key, title]) => (
            <Input
              key={key}
              label={title}
              type="number"
              value={filters[key] ?? ""}
              onChange={(value) => setFilters((old) => ({ ...old, [key]: value }))}
            />
          ))}
          <button type="submit">Aplicar filtros</button>
        </form>
      </details>
      <CompletionReadState {...list} retry={scope.reload} />
      {list.data ? (
        <>
          <Records label={label} items={rows(list.data)} columns={[["id", "ID"], ...entity.columns]} select={show} />
          <Paging
            data={list.data}
            after={after}
            change={(value) => {
              setAfter(value);
              setSelected("");
            }}
          />
        </>
      ) : null}
      {create ? (
        <button
          type="button"
          aria-expanded={editor === "create"}
          onClick={() => {
            setEditor(editor === "create" ? "" : "create");
            setExpected("0");
          }}
        >
          {create.name}…
        </button>
      ) : null}
      {create && editor === "create" ? (
        <section className="completionDetail">
          {entity.stream ? (
            <>
              <p>
                Una nueva línea comienza en versión 0. Para una sucesora indique la versión vigente y el ID anterior; no
                reutilice un certificado sustituido.
              </p>
              <Input label="Versión esperada de la línea" type="number" value={expected} onChange={setExpected} />
            </>
          ) : null}
          <CompletionCommandForm
            key={`create:${entity.path}`}
            label={create.name}
            spec={create.spec}
            environment={scope}
            busy={scope.busy || list.loading}
            submit={async (body) => {
              const match = entity.stream ? Number(expected) : 0;
              if (!Number.isSafeInteger(match) || match < 0) return null;
              const result = await scope.command(entity.path, body, match);
              if (result) {
                setAfter("");
                show(result);
              }
              return result;
            }}
          />
        </section>
      ) : null}
      <CompletionReadState {...detail} retry={scope.reload} />
      {record ? (
        <section className="completionDetail" aria-label="Registro de completitud seleccionado">
          <h3>
            {label} #{text(record.id)}
          </h3>
          <Facts
            values={[
              ["ID", record.id],
              ["Versión", record.version],
              ...entity.columns
                .filter(([key]) => key !== "id" && key !== "version")
                .map(([key, title]): [string, unknown] => [title, record[key]]),
            ]}
          />
          <ReasonCodes codes={record.blockers ?? record.reason_codes} />
          <Evidence title="Fuentes, plantillas y linaje fijados" value={record} />
          <div className="completionActions">
            {actions.map((action) => (
              <button
                type="button"
                key={action.name}
                disabled={scope.busy || detail.loading}
                aria-expanded={editor === action.name}
                onClick={() => setEditor(editor === action.name ? "" : action.name)}
              >
                {action.name}…
              </button>
            ))}
          </div>
          {editable ? (
            <button
              type="button"
              disabled={scope.busy || detail.loading}
              aria-expanded={editor === "edit"}
              onClick={() => setEditor(editor === "edit" ? "" : "edit")}
            >
              Editar borrador…
            </button>
          ) : null}
          {editable && editor === "edit" ? (
            <CompletionCommandForm
              key={`edit:${selected}:${version}`}
              label="Guardar borrador de completitud"
              spec={{
                ...create.spec,
                fields: create.spec.fields?.filter(
                  (field) =>
                    ![
                      "code",
                      "system_code",
                      "subsystem_code",
                      "package_code",
                      "systemization_plan_id",
                      "system_id",
                      "subsystem_id",
                      "parent_system_id",
                    ].includes(field.key)
                ),
                body: {
                  ...create.spec.body,
                  ...Object.fromEntries(
                    (create.spec.fields ?? [])
                      .filter(
                        (field) =>
                          [
                            "code",
                            "system_code",
                            "subsystem_code",
                            "package_code",
                            "systemization_plan_id",
                            "system_id",
                            "subsystem_id",
                            "parent_system_id",
                          ].includes(field.key) && record[field.key] !== undefined
                      )
                      .map((field) => [field.key, minimalEvidence(record[field.key])])
                  ),
                },
              }}
              initialRecord={record}
              environment={scope}
              busy={scope.busy || detail.loading}
              submit={async (body) => {
                const result = await scope.command(`${entity.path}/${selected}`, body, version, "PUT");
                if (result) show(result);
                return result;
              }}
            />
          ) : null}
          {actions
            .filter((action) => action.name === editor)
            .map((action) => (
              <CompletionCommandForm
                key={`${action.name}:${version}`}
                label={action.name}
                spec={{ ...action.spec, body: { ...action.spec?.body, action: action.action } }}
                environment={scope}
                record={record}
                busy={scope.busy || detail.loading}
                submit={async (body) => {
                  const result = await scope.command(`${entity.path}/${selected}/actions`, body, version);
                  if (result) show(result);
                  return result;
                }}
              />
            ))}
        </section>
      ) : null}
    </section>
  );
}

const stages = ["COMPLETION", "RFC", "RFSU", "TURNOVER", "DOSSIER", "AS_BUILT"];
const stagePackages: Record<string, [string, string]> = {
  COMPLETION: ["/packages", "Paquete Completion"],
  RFC: ["/precommissioning-packages", "Paquete Pre-Commissioning"],
  RFSU: ["/commissioning-packages", "Paquete Commissioning"],
  TURNOVER: ["/turnover-packages", "Paquete Turnover"],
  DOSSIER: ["/turnover-packages", "Paquete Turnover"],
  AS_BUILT: ["/turnover-packages", "Paquete Turnover"],
};

function QueryRecords({ data, label }: { data: Row; label: string }) {
  const containers: [string, unknown][] = Object.entries(data).flatMap(([key, value]) => {
    if (Array.isArray(value)) return [[key, value] as [string, unknown]];
    if (isRow(value) && Array.isArray(value.items)) return [[key, value] as [string, unknown]];
    if (key === "items" && isRow(value)) return Object.entries(value);
    return [];
  });
  return (
    <>
      {containers.map(([key, value]) => (
        <Records
          key={key}
          label={`${label} ${key}`}
          items={rows(value)}
          columns={[
            ["id", "ID"],
            ["code", "Código"],
            ["title", "Título"],
            ["status", "Estado"],
            ["requirement_code", "Requisito"],
            ["event_type", "Acción"],
            ["due_date", "Vence"],
          ]}
        />
      ))}
    </>
  );
}

function QueryPanel({ name, scope }: { name: string; scope: Scope }) {
  const dashboard = name.endsWith("Dashboard");
  const readiness = name === "Readiness";
  const history = name === "History";
  const trace = name === "Trace";
  const [stage, setStage] = useState("COMPLETION");
  const [system, setSystem] = useState("");
  const [subsystem, setSubsystem] = useState("");
  const [packageId, setPackageId] = useState("");
  const [horizon, setHorizon] = useState("14");
  const [asOf, setAsOf] = useState("");
  const [after, setAfter] = useState("");
  const [path, setPath] = useState<string | null>(
    dashboard ? "/dashboard" : history ? "/history" : name === "Look-Ahead" ? "/lookahead" : null
  );
  const [assess, setAssess] = useState(false);
  const [assessmentVersion, setAssessmentVersion] = useState("0");
  const result = useRead(
    scope.token,
    scope.base,
    path === null ? null : query(path, { limit: 50, after_id: after }),
    scope.revision
  );
  const list = useRead(
    scope.token,
    scope.base,
    readiness && result.data
      ? query("/readiness-assessments", { system_id: system, subsystem_id: subsystem, limit: 100 })
      : null,
    scope.revision
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setAfter("");
    setAssess(false);
    const next = readiness
      ? query("/readiness", {
          stage,
          system_id: system,
          subsystem_id: subsystem,
          package_id: packageId,
          as_of: asOf ? new Date(asOf).toISOString() : undefined,
        })
      : trace
        ? query("/trace", { system_id: system })
        : history
          ? "/history"
          : query("/lookahead", {
              horizon_days: horizon,
              system_id: system,
              subsystem_id: subsystem,
              as_of: asOf ? new Date(asOf).toISOString() : undefined,
            });
    if (next === path) scope.reload();
    setPath(next);
  };
  const target = {
    system_id: Number(system),
    subsystem_id: positiveId(subsystem) ? Number(subsystem) : null,
    package_id: positiveId(packageId) ? Number(packageId) : null,
  };
  return (
    <section className="progressPanel" aria-label={name}>
      <h2>{name}</h2>
      {!dashboard ? (
        <form className="progressForm" onSubmit={submit}>
          {readiness ? (
            <Select
              label="Etapa de readiness"
              value={stage}
              values={stages}
              onChange={(value) => {
                setStage(value);
                setPackageId("");
                setPath(null);
                setAssessmentVersion("0");
              }}
              required
            />
          ) : null}
          {!history ? (
            <Input
              label="Sistema ID de consulta"
              value={system}
              type="number"
              onChange={(value) => {
                setSystem(value);
                setAssess(false);
                setPath(null);
              }}
              required={readiness || trace}
            />
          ) : null}
          {!trace && !history ? (
            <Input
              label="Subsistema ID de consulta"
              value={subsystem}
              type="number"
              onChange={(value) => {
                setSubsystem(value);
                setAssess(false);
                setPath(null);
              }}
            />
          ) : null}
          {readiness ? (
            <Input
              label={stagePackages[stage][1] + " ID de consulta"}
              value={packageId}
              type="number"
              onChange={(value) => {
                setPackageId(value);
                setAssess(false);
                setPath(null);
              }}
              required={stage !== "COMPLETION"}
            />
          ) : null}
          {!trace && !history ? (
            <Input label="Vigencia consultada" type="datetime-local" value={asOf} onChange={setAsOf} />
          ) : null}
          {!readiness && !trace && !history ? (
            <Input label="Horizonte en días" type="number" value={horizon} onChange={setHorizon} />
          ) : null}
          <button type="submit">Consultar {name}</button>
        </form>
      ) : null}
      <CompletionReadState {...result} retry={scope.reload} />
      {result.data ? (
        <>
          <Facts
            values={Object.entries(result.data).filter(([, value]) =>
              ["string", "number", "boolean"].includes(typeof value)
            )}
          />
          {isRow(result.data.counts) ? <Facts values={Object.entries(result.data.counts)} /> : null}
          <ReasonCodes codes={result.data.blockers ?? result.data.missing ?? result.data.reason_codes} />
          <QueryRecords data={result.data} label={name} />
          <Evidence title="Fuentes y criterios de la consulta" value={result.data} />
          <Paging data={result.data} after={after} change={setAfter} />
          {readiness && scope.can("readiness.assess") ? (
            <>
              <p>
                Consultar no emite certificados. Esta acción conserva una evaluación explícita; no aprueba MC, RFC, RFSU
                ni Turnover.
              </p>
              <button type="button" disabled={result.loading} onClick={() => setAssess(!assess)}>
                Registrar evaluación de readiness…
              </button>
              {assess ? (
                <section className="completionDetail">
                  <CompletionReadState {...list} retry={scope.reload} />
                  <Records
                    label="Evaluaciones registradas del sistema"
                    items={rows(list.data)}
                    columns={[
                      ["id", "ID"],
                      ["stage", "Etapa"],
                      ["readiness_state", "Estado"],
                      ["version", "Versión"],
                    ]}
                  />
                  <Input
                    label="Versión esperada de evaluación"
                    type="number"
                    value={assessmentVersion}
                    onChange={setAssessmentVersion}
                  />
                  <FieldCommandForm
                    label="Registrar evaluación de readiness"
                    spec={{}}
                    environment={scope}
                    busy={scope.busy}
                    submit={async (body) => {
                      const value = Number(assessmentVersion);
                      if (!Number.isSafeInteger(value) || value < 0) return null;
                      const row = await scope.command("/readiness/assess", { ...body, stage, target }, value);
                      if (row) {
                        setAssessmentVersion(text(row.version));
                        setAssess(false);
                      }
                      return row;
                    }}
                  />
                </section>
              ) : null}
            </>
          ) : null}
        </>
      ) : null}
    </section>
  );
}

export default function SystemsCompletionWorkspace({
  token,
  workspaceId,
  mode = "completion",
  readOnly = false,
}: {
  token: string;
  workspaceId: number;
  mode?: "completion" | "commissioning";
  readOnly?: boolean;
}) {
  const title = mode === "commissioning" ? "Commissioning Manager" : "Systems Completion Manager";
  const tabs = mode === "commissioning" ? commissioningTabs : completionTabs;
  const [tab, setTab] = useState(tabs[0]);
  const commands = useCommands(token, projectRoot(workspaceId), readOnly);
  const configuration = useRead(token, projectRoot(workspaceId), "/configuration", commands.revision);
  const profile = isRow(configuration.data?.profile) ? configuration.data.profile : null;
  const allowed = configuration.data?.allowed_actions;
  const scope: Scope = {
    ...commands,
    token,
    base: projectRoot(workspaceId),
    workspaceId,
    profile: isRow(profile?.content_json) ? profile.content_json : null,
    can: (duty) => !readOnly && permits(allowed, duty),
  };
  return (
    <section className="progressFoundation systemsCompletion" aria-label={title}>
      <CompactModuleHeader
        title={title}
        eyebrow="USER MODE · CANONICAL PROJECT · O3C"
        description="Sistemas, completitud, puesta en servicio y entrega gobernada. Las fuentes mantienen su autoridad."
        tone="user"
        metrics={[
          { label: "Perfil", value: text(profile?.code) || "Sin perfil publicado" },
          { label: "Workspace", value: workspaceId },
        ]}
        actions={
          <button type="button" disabled={commands.busy} onClick={commands.reload}>
            Actualizar Systems Completion
          </button>
        }
      />
      {readOnly ? <p>Workspace archivado · Systems Completion de solo lectura.</p> : null}
      <CompletionReadState {...configuration} retry={commands.reload} />
      {commands.error ? (
        <p className="progressError" role="alert">
          {commands.error}
        </p>
      ) : null}
      {commands.message ? <p role="status">{commands.message}</p> : null}
      {permits(allowed, "read") ? (
        <>
          <p className="completionBoundary">
            Quality Accepted ≠ Mechanical Completion ≠ RFC ≠ RFSU ≠ Turnover. Ninguna consulta libera AWP, certifica
            avance, modifica P6, crea costos o activa CMMS.
          </p>
          <div className="completionViewSelect">
            <Field label="Vista del módulo">
              <select aria-label="Vista del módulo" value={tab} onChange={(event) => setTab(event.target.value)}>
                {tabs.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <nav className="progressTabs completionTabs" aria-label={`${title} submodules`}>
            {tabs.map((name) => (
              <button type="button" key={name} aria-pressed={tab === name} onClick={() => setTab(name)}>
                {name}
              </button>
            ))}
          </nav>
          {entities[tab] ? (
            <EntityPanel key={tab} label={tab} entity={entities[tab]} scope={scope} />
          ) : (
            <QueryPanel key={tab} name={tab} scope={scope} />
          )}
        </>
      ) : null}
    </section>
  );
}

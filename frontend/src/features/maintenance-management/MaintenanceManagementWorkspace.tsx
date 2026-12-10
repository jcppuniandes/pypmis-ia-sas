import { useRef, useState, type FormEvent } from "react";
import CompactModuleHeader from "../enterprise-structure/components/CompactModuleHeader";
import { Evidence, Facts, Field, Input, Records, Select } from "../progress-foundation/Fields";
import {
  encodeMaintenanceFields,
  creationVersion,
  isRow,
  permits,
  positiveId,
  projectRoot,
  query,
  rows,
  text,
  useCommands,
  useRead,
  versionOf,
  type MaintenanceField,
  type Row,
  type Scope,
} from "./api";
import {
  entities,
  maintenanceTabs,
  queryPaths,
  targetOptions,
  type MaintenanceAction,
  type MaintenanceEntity,
} from "./forms";
import "../progress-foundation/progressFoundation.css";
import "./maintenanceManagement.css";
import CalendarRules, { CalendarCompliance } from "./CalendarRules";

type Environment = Scope & { targets: Row | null; recoveryAvailable?: boolean };

function ReadState({ loading, error, retry }: { loading: boolean; error: string; retry?: () => void }) {
  if (error)
    return (
      <p className="progressError" role="alert">
        {error}{" "}
        {retry ? (
          <button type="button" onClick={retry}>
            Reintentar consulta
          </button>
        ) : null}
      </p>
    );
  return loading ? <p role="status">Consultando mantenimiento…</p> : null;
}

function optionLabel(row: Row) {
  return [
    row.code ?? row.asset_code ?? row.location_code ?? row.template_code ?? row.email ?? row.full_name ?? row.name,
    `#${text(row.id)}`,
    row.status,
  ]
    .map(text)
    .filter(Boolean)
    .join(" · ");
}

const localTargets: Record<string, string> = {
  requests: "/requests",
  work_orders: "/work-orders",
  schedules: "/schedules",
  due_events: "/due-events",
  failure_events: "/failure-events",
};

function TargetField({
  field,
  value,
  change,
  environment,
  disabled,
}: {
  field: MaintenanceField;
  value: string;
  change: (value: string) => void;
  environment: Environment;
  disabled: boolean;
}) {
  const path = field.target ? localTargets[field.target] : undefined;
  const [userCursor, setUserCursor] = useState("");
  const [priorUsers, setPriorUsers] = useState<Row[]>([]);
  const pagingUsers = field.target === "users" && Boolean(userCursor);
  const references = useRead(
    environment.token,
    environment.base,
    path ? query(path, { limit: 200 }) : pagingUsers ? query("/targets", { after_user_id: userCursor }) : null,
    environment.revision
  );
  const targetData = pagingUsers ? references.data : environment.targets;
  const options = path ? rows(references.data) : [...priorUsers, ...targetOptions(field.target ?? "", targetData)];
  const nextUser = text(targetData?.next_user_id);
  return (
    <div className="maintenanceReference">
      <Select
        label={field.label}
        value={value}
        onChange={change}
        required={field.required}
        disabled={disabled || references.loading || Boolean(references.error)}
        options={options.map((row) => ({ ...row, title: optionLabel(row) }))}
      />
      <ReadState {...references} retry={environment.reload} />
      {field.target === "users" && positiveId(nextUser) && nextUser !== userCursor ? (
        <button
          type="button"
          disabled={disabled || references.loading}
          onClick={() => {
            setPriorUsers(options);
            setUserCursor(nextUser);
          }}
        >
          Más usuarios: {field.label}
        </button>
      ) : null}
    </div>
  );
}

function CounterContinuity({ scope }: { scope: Environment }) {
  const [segment, setSegment] = useState("");
  const [feedback, setFeedback] = useState("");
  return (
    <>
      {scope.can("pm.approve") && (
        <details>
          <summary>Autorizar reinicio o reemplazo</summary>
          <p>
            Para un reinicio seleccione el mismo instrumento anterior y nuevo. Para un reemplazo seleccione el nuevo
            instrumento del activo.
          </p>
          <MaintenanceCommandForm
            scope={scope}
            label="Registrar tramo de contador"
            path="/counter/segments"
            version={0}
            evidence
            onSaved={(saved) => {
              setSegment(text(saved.id));
              setFeedback("Tramo autorizado: " + text(saved.id) + ". Saldo acumulado: " + text(saved.balance));
            }}
            fields={[
              { key: "asset_id", label: "Activo del contador", target: "assets", required: true },
              ...[
                ["original_meter", "Instrumento original de la serie"],
                ["old_meter", "Instrumento anterior"],
                ["new_meter", "Instrumento nuevo"],
              ].map(([key, label]) => ({ key, label, target: "meters", required: true })),
              { key: "final_value", label: "Lectura final anterior", kind: "decimal", min: 0, required: true },
              { key: "initial_value", label: "Lectura inicial del tramo", kind: "decimal", min: 0, required: true },
              { key: "uom", label: "Unidad del instrumento", required: true },
              { key: "effective_at", label: "Fecha efectiva del cambio", kind: "datetime", required: true },
            ]}
          />
        </details>
      )}
      {scope.can("reading.record") && (
        <details>
          <summary>Registrar lectura de un tramo</summary>
          <label>
            ID del tramo autorizado
            <input value={segment} onChange={(e) => setSegment(e.target.value)} inputMode="numeric" />
          </label>
          {/^[1-9]\d*$/.test(segment) && (
            <MaintenanceCommandForm
              key={segment}
              scope={scope}
              label="Lectura posterior al cambio"
              path={"/counter/segments/" + segment + "/readings"}
              version={0}
              evidence
              onSaved={() => setFeedback("Lectura de tramo guardada.")}
              fields={[
                { key: "value", label: "Lectura del instrumento", kind: "decimal", min: 0, required: true },
                { key: "uom", label: "Unidad de la lectura", required: true },
                { key: "observed_at", label: "Fecha de observación", kind: "datetime", required: true },
              ]}
            />
          )}
        </details>
      )}
      {feedback && <p role="status">{feedback}</p>}
    </>
  );
}

export function MaintenanceCommandForm({
  label,
  fields = [],
  scope,
  version,
  path,
  evidence = false,
  onSaved,
  fixed = {},
}: {
  label: string;
  fields?: MaintenanceField[];
  scope: Environment;
  version: number;
  path: string;
  evidence?: boolean;
  onSaved: (saved: Row) => void;
  fixed?: Row;
}) {
  const [values, setValues] = useState<Record<string, string>>({
    priority: "NORMAL",
    severity: "NORMAL",
    usage_kind: "LABOR",
  });
  const [reason, setReason] = useState("");
  const [documentId, setDocument] = useState("");
  const [attachmentId, setAttachment] = useState("");
  const [documentHash, setDocumentHash] = useState("");
  const [error, setError] = useState("");
  const [resolving, setResolving] = useState(false);
  const submitLock = useRef(false);
  const busy = scope.busy || resolving;
  const documents = rows(scope.targets?.documents);
  const antecedentVersion = version === 0 && ["/task-executions", "/resource-usages"].includes(path);
  const change = (key: string, value: string) => setValues((current) => ({ ...current, [key]: value }));
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitLock.current || busy) return;
    submitLock.current = true;
    setResolving(true);
    setError("");
    try {
      const body: Row = { ...encodeMaintenanceFields(fields, values), ...fixed, reason: reason.trim() };
      if (reason.trim().length < 8) throw new Error("Indique un motivo de al menos ocho caracteres.");
      if (
        fields.some((field) => field.key === "functional_location_id") &&
        !body.asset_id &&
        !body.functional_location_id
      )
        throw new Error("Seleccione el activo o la ubicación funcional que recibe el mantenimiento.");
      if (evidence) {
        if (!positiveId(documentId) || !positiveId(attachmentId))
          throw new Error("Seleccione documento y attachment canónicos como evidencia.");
        Object.assign(body, {
          evidence_documents: [
            {
              document_id: Number(documentId),
              attachment_id: Number(attachmentId),
              ...(documentHash ? { source_hash: documentHash } : {}),
            },
          ],
        });
      }
      const currentVersion = antecedentVersion ? await creationVersion(scope.token, scope.base, path, body) : version;
      const saved = await scope.command(path, body, currentVersion);
      if (saved) onSaved(saved);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Revise los campos de la operación.");
    } finally {
      setResolving(false);
      submitLock.current = false;
    }
  };
  return (
    <form className="maintenanceForm" aria-label={label} onSubmit={submit}>
      <h4>{label}</h4>
      <div className="maintenanceFormGrid">
        {fields
          .filter((field) => !field.when || values[field.when.key] === field.when.value)
          .map((field) =>
            field.target ? (
              <TargetField
                key={field.key}
                field={field}
                value={values[field.key] ?? ""}
                change={(next) => change(field.key, next)}
                environment={scope}
                disabled={busy}
              />
            ) : field.kind === "textarea" ? (
              <Field key={field.key} label={field.label}>
                <textarea
                  aria-label={field.label}
                  required={field.required}
                  value={values[field.key] ?? ""}
                  disabled={busy}
                  onChange={(event) => change(field.key, event.target.value)}
                />
              </Field>
            ) : field.choices ? (
              <Select
                key={field.key}
                label={field.label}
                value={values[field.key] ?? ""}
                onChange={(next) => change(field.key, next)}
                values={field.choices}
                required={field.required}
                disabled={busy}
              />
            ) : (
              <Input
                key={field.key}
                label={field.label}
                value={values[field.key] ?? ""}
                onChange={(next) => change(field.key, next)}
                type={
                  field.kind === "datetime"
                    ? "datetime-local"
                    : field.kind === "number" || field.kind === "decimal"
                      ? "number"
                      : "text"
                }
                required={field.required}
                disabled={busy}
              />
            )
          )}
      </div>
      {evidence ? (
        <fieldset className="maintenanceEvidenceFields">
          <legend>Evidencia documental CDE</legend>
          <p>
            Referencie la identidad del documento y su attachment canónico. El servidor comprueba acceso, binding y
            vigencia; no se carga un archivo paralelo.
          </p>
          {documents.length ? (
            <Select
              label="Evidencia CDE disponible"
              value={attachmentId}
              disabled={busy}
              onChange={(next) => {
                const selected = documents.find((document) => text(document.attachment_id) === next);
                setDocument(text(selected?.document_id));
                setAttachment(text(selected?.attachment_id));
                setDocumentHash(text(selected?.sha256 ?? selected?.source_hash));
              }}
              options={documents.map((document) => ({
                id: document.attachment_id,
                title: `${text(document.title)} · documento ${text(document.document_id)} / attachment ${text(document.attachment_id)}`,
              }))}
            />
          ) : null}
          <div className="maintenanceFormGrid">
            <Input
              label="Documento CDE ID"
              type="number"
              value={documentId}
              onChange={(next) => {
                setDocument(next);
                setDocumentHash("");
              }}
              required
              disabled={busy}
            />
            <Input
              label="Attachment CDE ID"
              type="number"
              value={attachmentId}
              onChange={(next) => {
                setAttachment(next);
                setDocumentHash("");
              }}
              required
              disabled={busy}
            />
          </div>
        </fieldset>
      ) : null}
      <Field label="Motivo operacional">
        <textarea
          aria-label="Motivo operacional"
          required
          minLength={8}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          disabled={busy}
        />
      </Field>
      {error ? (
        <p className="progressError" role="alert">
          {error}
        </p>
      ) : null}
      <p className="maintenanceVersion">
        {antecedentVersion
          ? "La versión If-Match se consulta en la orden vigente antes del comando."
          : `If-Match ${version}.`}{" "}
        La acción utiliza una clave idempotente y no inicia otra transición automáticamente.
      </p>
      <button type="submit" disabled={busy}>
        {busy ? "Registrando…" : `Confirmar ${label.toLowerCase()}`}
      </button>
    </form>
  );
}

function EntityPanel({ entity, scope }: { entity: MaintenanceEntity; scope: Environment }) {
  const [selected, setSelected] = useState("");
  const [editor, setEditor] = useState<"create" | MaintenanceAction | null>(null);
  const [after, setAfter] = useState("");
  const list = useRead(scope.token, scope.base, query(entity.path, { limit: 50, after_id: after }), scope.revision);
  const detail = useRead(
    scope.token,
    scope.base,
    positiveId(selected) ? `${entity.path}/${selected}` : null,
    scope.revision
  );
  const record = detail.data;
  const version = versionOf(record?.version);
  const current = record && !detail.loading && !detail.error && version !== undefined;
  const actions = (entity.actions ?? []).filter(
    (action) => current && scope.can(action.duty) && action.states.includes(text(record.status).toUpperCase())
  );
  const canCreate = entity.duty && scope.can(entity.duty);
  const next = list.data?.next_after_id ?? list.data?.next_cursor;
  return (
    <section className="progressPanel" aria-label={entity.label}>
      <h3>{entity.label}</h3>
      <ReadState {...list} retry={scope.reload} />
      {list.data ? (
        <Records
          label={entity.label}
          items={rows(list.data)}
          columns={[["id", "ID"], ...entity.columns]}
          select={(row) => {
            setSelected(text(row.id));
            setEditor(null);
          }}
        />
      ) : null}
      <div className="maintenanceActions">
        {canCreate ? (
          <button
            type="button"
            aria-expanded={editor === "create"}
            onClick={() => setEditor(editor === "create" ? null : "create")}
          >
            Crear {entity.label.toLowerCase()}
          </button>
        ) : null}
        {after ? (
          <button
            type="button"
            onClick={() => {
              setAfter("");
              setSelected("");
              setEditor(null);
            }}
          >
            Primera página
          </button>
        ) : null}
        {positiveId(next) ? (
          <button
            type="button"
            onClick={() => {
              setAfter(text(next));
              setSelected("");
              setEditor(null);
            }}
          >
            Página siguiente
          </button>
        ) : null}
      </div>
      {canCreate && editor === "create" ? (
        <MaintenanceCommandForm
          key={`${entity.path}:create`}
          label={`Crear ${entity.label.toLowerCase()}`}
          fields={entity.fields}
          evidence={entity.evidence}
          scope={scope}
          path={entity.path}
          version={0}
          onSaved={() => setEditor(null)}
        />
      ) : null}
      {selected ? <ReadState {...detail} retry={scope.reload} /> : null}
      {record ? (
        <section className="maintenanceDetail" aria-label="Detalle de mantenimiento">
          <h4>Registro seleccionado</h4>
          <Facts
            values={[
              ["ID", record.id],
              ["Código", record.code],
              ["Estado", record.status],
              ["Versión", record.version],
              ["Hash", record.source_hash],
            ]}
          />
          <div className="maintenanceActions">
            {actions.map((action) => (
              <button key={action.key} type="button" disabled={scope.busy} onClick={() => setEditor(action)}>
                {action.label}
              </button>
            ))}
          </div>
          {editor &&
          editor !== "create" &&
          actions.some((action) => action.key === editor.key) &&
          version !== undefined ? (
            <MaintenanceCommandForm
              key={`${selected}:${editor.key}:${version}`}
              label={editor.label}
              fields={editor.fields}
              evidence={editor.evidence}
              scope={scope}
              path={`${entity.path}/${selected}/${editor.key}`}
              version={version}
              onSaved={() => setEditor(null)}
            />
          ) : null}
          <Evidence title="Identidad fuentes y evidencia del registro" value={record} />
          {entity.path === "/task-executions" && record.result === "FAIL" && scope.recoveryAvailable && (
            <RecoveryPanel key={selected} scope={scope} record={record} />
          )}
        </section>
      ) : null}
    </section>
  );
}

function RecoveryPanel({ scope, record }: { scope: Environment; record: Row }) {
  const chain = useRead(scope.token, scope.base, "/task-recovery/" + record.id, scope.revision);
  const work = useRead(scope.token, scope.base, "/work-orders/" + record.work_order_id, scope.revision);
  const events = rows(chain.data);
  const last = events[events.length - 1];
  const allowed = last?.kind === "AUTHORIZE" ? "work.execute" : "work.approve";
  const run = allowed === "work.execute";
  return (
    <section aria-label="Retrabajo de tarea">
      <h4>Retrabajo de tarea</h4>
      <ReadState {...chain} />
      <ReadState {...work} />
      <ul>
        {events.map((e) => (
          <li key={text(e.id)}>
            {text(e.sequence)}: {text(e.kind)} — actor {text(e.actor)}, {text(e.recorded_at)}
          </li>
        ))}
      </ul>
      {chain.data && work.data?.status === "IN_PROGRESS" && last?.kind !== "PASS" && scope.can(allowed) && (
        <MaintenanceCommandForm
          key={text(last?.id)}
          scope={scope}
          version={Number(work.data.version)}
          path={run ? "/task-recovery/attempt" : "/task-recovery/authorize"}
          fixed={{ task_id: record.id, parent_id: last?.id ?? null }}
          evidence
          label={run ? "Registrar intento sucesor" : "Autorizar retrabajo"}
          fields={
            run
              ? [{ key: "result", label: "Resultado", kind: "select", choices: ["PASS", "FAIL"], required: true }]
              : []
          }
          onSaved={() => {}}
        />
      )}
    </section>
  );
}

function QueryPanel({ tab, scope }: { tab: string; scope: Environment }) {
  const [after, setAfter] = useState("");
  const path = queryPaths[tab] ?? "/dashboard";
  const result = useRead(
    scope.token,
    scope.base,
    tab === "Historial" ? query(path, { limit: 50, after_id: after }) : path,
    scope.revision
  );
  const data = result.data;
  const facts: [string, unknown][] = data
    ? Object.entries(isRow(data.counts) ? data.counts : data)
        .filter(([, value]) => typeof value === "number" || typeof value === "string")
        .map(([key, value]) => [key.replace(/_/g, " "), value])
    : [];
  const items = rows(data);
  return (
    <section className="progressPanel" aria-label={tab}>
      <h3>{tab}</h3>
      <ReadState {...result} retry={scope.reload} />
      {data ? (
        <>
          {facts.length ? <Facts values={facts} /> : null}
          {items.length ? (
            <Records
              label={tab}
              items={items}
              columns={
                tab === "Historial"
                  ? [
                      ["id", "ID"],
                      ["entity_type", "Entidad"],
                      ["entity_id", "Registro"],
                      ["event_type", "Evento"],
                      ["created_at", "Fecha"],
                    ]
                  : [
                      ["id", "ID"],
                      ["code", "Código"],
                      ["status", "Estado"],
                      ["priority", "Prioridad"],
                      ["planned_start", "Fecha planificada"],
                    ]
              }
            />
          ) : null}
          {tab === "Historial" ? (
            <div className="maintenanceActions" aria-label="Paginación del historial">
              {after ? (
                <button type="button" onClick={() => setAfter("")} disabled={result.loading}>
                  Primera página del historial
                </button>
              ) : null}
              {positiveId(data.next_after_id) ? (
                <button type="button" onClick={() => setAfter(text(data.next_after_id))} disabled={result.loading}>
                  Página siguiente del historial
                </button>
              ) : null}
            </div>
          ) : null}
          {tab === "Cumplimiento PM" ? (
            <p>
              Los indicadores se derivan de la programación y ejecución registradas. No certifican un módulo avanzado de
              Reliability.
            </p>
          ) : null}
          {tab === "Backlog y look ahead" ? (
            <p>Horizonte de mantenimiento local; no crea ni modifica un cronograma P6.</p>
          ) : null}
          <Evidence title="Datos completos de la consulta de mantenimiento" value={data} />
        </>
      ) : null}
    </section>
  );
}

export default function MaintenanceManagementWorkspace({
  token,
  workspaceId,
  readOnly = false,
  initialTab = "Resumen",
}: {
  token: string;
  workspaceId: number;
  readOnly?: boolean;
  initialTab?: string;
}) {
  const [selectedTab, setTab] = useState(initialTab);
  const commands = useCommands(token, projectRoot(workspaceId), readOnly);
  const configuration = useRead(token, projectRoot(workspaceId), "/configuration", commands.revision);
  const tabs = configuration.data?.recurrence_available
    ? [...maintenanceTabs, "Recurrencia preventiva", "Cumplimiento por obligaciones"]
    : maintenanceTabs;
  const tab = tabs.includes(selectedTab) ? selectedTab : "Resumen";
  const allowed = configuration.data?.allowed_actions;
  const canRead = permits(allowed, "read");
  const targets = useRead(token, projectRoot(workspaceId), canRead ? "/targets" : null, commands.revision);
  const scope: Environment = {
    ...commands,
    token,
    workspaceId,
    base: projectRoot(workspaceId),
    profile: isRow(configuration.data?.profile) ? configuration.data.profile : null,
    targets: targets.data,
    recoveryAvailable: configuration.data?.recovery_available === true,
    can: (duty) =>
      !readOnly &&
      !configuration.loading &&
      !configuration.error &&
      !targets.loading &&
      !targets.error &&
      permits(allowed, duty),
  };
  return (
    <section className="progressFoundation maintenanceManagement" aria-label="Maintenance Work Management">
      <CompactModuleHeader
        eyebrow="USER MODE · PROJECT CANÓNICO · O4B"
        title="Maintenance Work Management"
        description="Planificación preventiva y ejecución gobernada sobre el maestro de activos O4A."
        tone="user"
        metrics={[
          { label: "Workspace", value: workspaceId },
          { label: "Perfil de origen", value: text(scope.profile?.code) || "Sin perfil publicado" },
        ]}
        actions={
          <button type="button" onClick={commands.reload} disabled={commands.busy}>
            Actualizar mantenimiento
          </button>
        }
      />
      <ReadState {...configuration} retry={commands.reload} />
      {readOnly ? <p>Workspace archivado · sólo lectura.</p> : null}
      {commands.error ? (
        <p className="progressError" role="alert">
          {commands.error}
        </p>
      ) : null}
      {commands.message ? <p role="status">{commands.message}</p> : null}
      {canRead ? (
        <>
          <p className="maintenanceBoundary">
            Solicitud, autorización, inicio, terminación y retorno a servicio son decisiones distintas. Consumos no
            generan costos reales ni inventario; no se escribe en un CMMS externo.
          </p>
          <ReadState {...targets} retry={commands.reload} />
          <div className="maintenanceMobileSelect">
            <Select label="Submódulo de mantenimiento" value={tab} onChange={setTab} values={tabs} required />
          </div>
          <nav className="progressTabs maintenanceTabs" aria-label="Submódulos de mantenimiento">
            {tabs.map((name) => (
              <button key={name} type="button" aria-pressed={tab === name} onClick={() => setTab(name)}>
                {name}
              </button>
            ))}
          </nav>
          {tab === "Cumplimiento por obligaciones" ? (
            <CalendarCompliance key={workspaceId} scope={scope} />
          ) : tab === "Recurrencia preventiva" ? (
            <>
              <CalendarRules key={workspaceId} scope={scope} />
              <CounterContinuity key={`counter-${workspaceId}`} scope={scope} />
            </>
          ) : entities[tab] ? (
            <EntityPanel key={`${workspaceId}:${tab}`} entity={entities[tab]} scope={scope} />
          ) : (
            <QueryPanel key={`${workspaceId}:${tab}`} tab={tab} scope={scope} />
          )}
        </>
      ) : configuration.data && !configuration.error ? (
        <p role="alert">No tiene permiso de lectura de mantenimiento para este Workspace.</p>
      ) : null}
    </section>
  );
}

import { useRef, useState, type FormEvent } from "react";
import { apiFetchFile } from "../../api/client";
import CompactModuleHeader from "../enterprise-structure/components/CompactModuleHeader";
import { FieldCommandForm } from "../field-operations/FieldForms";
import { Evidence, Facts, Field, Input, Records, ReasonCodes, Select } from "../progress-foundation/Fields";
import CompletionCommandForm from "../systems-completion/CompletionForm";
import { actionSpec, assetTabs, entities, normalizeBody, operationsTabs, type Entity } from "./forms";
import {
  isRow,
  creationVersion,
  permits,
  positiveId,
  projectRoot,
  query,
  root,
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
import "../systems-completion/systemsCompletion.css";
import "./assetInformation.css";

export function AssetReadState({ loading, error, retry }: { loading: boolean; error: string; retry?: () => void }) {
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
    <p role="status">Consultando Asset Information…</p>
  ) : null;
}

function Checks({ data }: { data: Row }) {
  const checks = rows(data.checks);
  return (
    <>
      <Facts
        values={[
          ["Estado de readiness", data.state ?? data.readiness_state],
          ["Identidad de evaluación", data.id],
          ["Hash de evidencia", data.evidence_hash ?? data.basis_hash],
        ]}
      />
      <Records
        label="Controles de readiness"
        items={checks}
        columns={[
          ["code", "Control"],
          ["state", "Estado"],
          ["detail", "Detalle"],
        ]}
      />
      <ReasonCodes codes={data.blockers ?? data.reason_codes ?? data.missing} />
      <Evidence title="Fuentes exactas y snapshot de readiness" value={data} />
    </>
  );
}

function initialForm(entity: Entity, profile: Row | null): Row | undefined {
  if (entity.path === "/criticality-assessments" && isRow(profile?.criticality))
    return { scores: rows(profile.criticality.criteria).map((row) => ({ criterion_code: row.code, score: "" })) };
  return undefined;
}

export function EntityPanel({ name, entity, scope }: { name: string; entity: Entity; scope: Scope }) {
  const [selected, setSelected] = useState("");
  const [editor, setEditor] = useState("");
  const [after, setAfter] = useState("");
  const [resolvingVersion, setResolvingVersion] = useState(false);
  const creationLock = useRef(false);
  const [downloadError, setDownloadError] = useState("");
  const list = useRead(scope.token, scope.base, query(entity.path, { limit: 50, after_id: after }), scope.revision);
  const detail = useRead(
    scope.token,
    scope.base,
    positiveId(selected) && entity.detail !== false ? `${entity.path}/${selected}` : null,
    scope.revision
  );
  const record = detail.data ?? rows(list.data).find((row) => text(row.id) === selected);
  const status = text(record?.status).toUpperCase();
  const version = versionOf(record?.version);
  const create =
    entity.create && (scope.can(entity.create.duty) || (entity.path === "/candidates" && scope.can("asset.revise")))
      ? entity.create
      : undefined;
  const currentRecord =
    entity.detail === false ? !list.loading && !list.error : detail.data && !detail.loading && !detail.error;
  const actions = (entity.actions ?? []).filter(
    (action) => currentRecord && scope.can(action.duty) && action.states.includes(status) && version !== undefined
  );
  const select = (row: Row) => {
    setSelected(text(row.id));
    setEditor("");
  };
  const next = list.data?.next_cursor ?? list.data?.next_after_id;
  const safeColumns = entity.columns.filter(
    ([key], index, values) => key !== "id" && values.findIndex(([other]) => other === key) === index
  );
  const download = async () => {
    setDownloadError("");
    try {
      const blob = await apiFetchFile(`${scope.base}/cmms-export-artifacts/${selected}/content`, {
        token: scope.token,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = text(record?.filename) || `cmms-package-${selected}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setDownloadError(cause instanceof Error ? cause.message : "No fue posible descargar la exportación.");
    }
  };
  return (
    <section className="progressPanel" aria-label={name}>
      <h3>{name}</h3>
      <AssetReadState {...list} retry={scope.reload} />
      {list.data ? (
        <Records label={name} items={rows(list.data)} columns={[["id", "ID"], ...safeColumns]} select={select} />
      ) : null}
      <div className="assetActions">
        {after ? (
          <button
            type="button"
            onClick={() => {
              setAfter("");
              setSelected("");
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
            }}
          >
            Página siguiente
          </button>
        ) : null}
        {create ? (
          <button
            type="button"
            aria-expanded={editor === "create"}
            onClick={() => {
              setEditor(editor === "create" ? "" : "create");
            }}
          >
            {create.name}…
          </button>
        ) : null}
      </div>
      {create && editor === "create" ? (
        <section className="assetDetail">
          <p>
            La creación simple utiliza versión 0. Para sucesoras y aceptación operacional se consulta la versión vigente
            del antecedente seleccionado. Los registros anteriores se conservan.
          </p>
          <CompletionCommandForm
            key={`create:${entity.path}`}
            label={create.name}
            spec={create.spec}
            environment={scope}
            busy={scope.busy || list.loading || resolvingVersion}
            initialRecord={initialForm(entity, scope.profile)}
            submit={async (body) => {
              if (creationLock.current) return null;
              creationLock.current = true;
              setResolvingVersion(true);
              try {
                const clean = normalizeBody(body, entity.foundation);
                if (entity.path === "/candidates" && clean.successor_of_asset_id && !scope.can("asset.revise"))
                  throw new Error("La revisión de un activo requiere el permiso asset_information.asset.revise.");
                if (entity.path === "/candidates" && !clean.successor_of_asset_id && !scope.can("candidate.prepare"))
                  throw new Error("Un candidato inicial requiere el permiso asset_information.candidate.prepare.");
                const match = await creationVersion(scope.token, scope.base, entity.path, clean);
                const result = await scope.command(entity.path, clean, match);
                if (result?.id) select(result);
                return result;
              } finally {
                creationLock.current = false;
                setResolvingVersion(false);
              }
            }}
          />
        </section>
      ) : null}
      <AssetReadState {...detail} retry={scope.reload} />
      {record ? (
        <section className="assetDetail" aria-label={`Detalle ${name}`}>
          <h4>
            {name} #{text(record.id)}
          </h4>
          <Facts
            values={[
              ["Identidad del registro", record.id],
              ["Versión vigente", record.version],
              ...safeColumns
                .filter(([key]) => key !== "version")
                .map(([key, label]): [string, unknown] => [label, record[key]]),
            ]}
          />
          <Evidence title="Snapshot, referencias y trazabilidad del registro" value={record} />
          {rows(record.attributes).length ? (
            <Records
              label="Atributos definidos de la clase"
              items={rows(record.attributes)}
              columns={[
                ["attribute_code", "Atributo"],
                ["title", "Título"],
                ["data_type", "Tipo"],
                ["required", "Obligatorio"],
                ["unit_code", "UOM"],
              ]}
            />
          ) : null}
          {rows(record.checks).length ? <Checks data={record} /> : null}
          <div className="assetActions">
            {actions.map((action) => (
              <button
                key={action.name}
                type="button"
                disabled={scope.busy || detail.loading}
                aria-expanded={editor === action.name}
                onClick={() => setEditor(editor === action.name ? "" : action.name)}
              >
                {action.name}…
              </button>
            ))}
          </div>
          {actions
            .filter((action) => editor === action.name)
            .map((action) => (
              <CompletionCommandForm
                key={`${selected}:${version}:${action.name}`}
                label={action.name}
                spec={actionSpec(action)}
                initialRecord={action.path.endsWith("/revisions") ? record : undefined}
                environment={scope}
                busy={scope.busy || detail.loading}
                submit={async (body) => {
                  const result = await scope.command(
                    entity.path + action.path.replace("{id}", selected),
                    normalizeBody(body),
                    version,
                    action.method
                  );
                  if (result) {
                    setEditor("");
                    if (text(result.id) === selected) select(result);
                  }
                  return result;
                }}
              />
            ))}
          {entity.path === "/cmms-export-artifacts" ? (
            <button type="button" onClick={() => void download()}>
              Descargar archivo preparado
            </button>
          ) : null}
          {downloadError ? (
            <p role="alert" className="progressError">
              {downloadError}
            </p>
          ) : null}
        </section>
      ) : null}
    </section>
  );
}

function ReadinessPanel({ name, scope }: { name: string; scope: Scope }) {
  const documentation = name === "Documentation Readiness";
  const stage = name === "Asset Readiness" ? "ASSET" : name === "CMMS Readiness" ? "CMMS" : "OPERATIONS";
  const [identity, setIdentity] = useState("");
  const [subjectKind, setSubjectKind] = useState("CANDIDATE");
  const [asOf, setAsOf] = useState("");
  const [path, setPath] = useState<string | null>(null);
  const [persist, setPersist] = useState(false);
  const result = useRead(scope.token, scope.base, path, scope.revision);
  const collection = documentation
    ? subjectKind === "ASSET"
      ? "/assets"
      : "/candidates"
    : stage === "ASSET"
      ? "/candidates"
      : stage === "CMMS"
        ? "/cmms-packages"
        : "/assets";
  const subjects = useRead(scope.token, scope.base, collection, scope.revision);
  const assessed = useRead(
    scope.token,
    scope.base,
    documentation
      ? null
      : `/${stage === "ASSET" ? "asset" : stage === "CMMS" ? "cmms" : "operations"}-readiness-assessments`,
    scope.revision
  );
  const [queriedId, setQueriedId] = useState("");
  const [queriedAsOf, setQueriedAsOf] = useState("");
  function consult(event: FormEvent) {
    event.preventDefault();
    if (!positiveId(identity)) return;
    setPersist(false);
    setQueriedId(identity);
    setQueriedAsOf(asOf);
    const time = asOf ? new Date(asOf).toISOString() : undefined;
    setPath(
      documentation
        ? query("/documents/readiness", { subject_kind: subjectKind, subject_id: identity, as_of: time })
        : query(`/readiness/${stage}/${identity}`, { as_of: time })
    );
  }
  return (
    <section className="progressPanel" aria-label={name}>
      <h3>{name}</h3>
      <p>
        Consultar es sólo lectura. Registrar una evaluación, aceptar una entrega, activar un activo y adoptar en CMMS
        son decisiones independientes.
      </p>
      <form className="progressForm" onSubmit={consult} aria-label={`Consultar ${name}`}>
        {documentation ? (
          <Select
            label="Tipo de sujeto documental"
            value={subjectKind}
            values={["CANDIDATE", "ASSET"]}
            onChange={(value) => {
              setSubjectKind(value);
              setIdentity("");
              setPath(null);
            }}
          />
        ) : null}
        <Select
          label={
            documentation
              ? "Sujeto documental"
              : stage === "ASSET"
                ? "Candidato a evaluar"
                : stage === "CMMS"
                  ? "Paquete CMMS a evaluar"
                  : "Activo a evaluar"
          }
          value={identity}
          options={rows(subjects.data).map((row) => ({
            ...row,
            code: row.code ?? row.asset_code ?? row.candidate_code ?? row.id,
            name: row.title ?? row.name ?? row.status,
          }))}
          onChange={(value) => {
            setIdentity(value);
            setPath(null);
          }}
          required
        />
        <Input label="Observación histórica opcional" type="datetime-local" value={asOf} onChange={setAsOf} />
        <button type="submit" disabled={!positiveId(identity) || subjects.loading}>
          Consultar readiness
        </button>
      </form>
      <AssetReadState {...subjects} retry={scope.reload} />
      <AssetReadState {...result} retry={scope.reload} />
      {result.data ? (
        <>
          <Checks data={result.data} />
          {!documentation &&
          scope.can(
            stage === "CMMS" ? "cmms.validate" : stage === "OPERATIONS" ? "operations.assess" : "readiness.assess"
          ) &&
          queriedId === identity &&
          !queriedAsOf &&
          asOf === queriedAsOf &&
          !result.loading &&
          !result.error &&
          positiveId(queriedId) ? (
            <>
              <button type="button" onClick={() => setPersist(!persist)}>
                Registrar evaluación explícita…
              </button>
              {persist ? (
                <FieldCommandForm
                  label="Registrar evaluación explícita"
                  spec={{}}
                  environment={scope}
                  busy={scope.busy}
                  submit={async (body) => {
                    const subjectVersion = versionOf(result.data?.subject_version);
                    if (!subjectVersion) throw new Error("La consulta no devuelve una versión de sujeto válida.");
                    const row = await scope.command(`/readiness/${stage}/${queriedId}`, body, subjectVersion);
                    if (row) setPersist(false);
                    return row;
                  }}
                />
              ) : null}
            </>
          ) : null}
        </>
      ) : null}
      {!documentation ? (
        <>
          <h4>Evaluaciones conservadas</h4>
          <AssetReadState {...assessed} retry={scope.reload} />
          {assessed.data ? (
            <Records
              label="Evaluaciones conservadas"
              items={rows(assessed.data)}
              columns={[
                ["id", "Evaluación ID"],
                ["state", "Estado"],
                ["version", "Versión"],
                ["evidence_hash", "Hash de evidencia"],
              ]}
            />
          ) : null}
        </>
      ) : null}
    </section>
  );
}

function QueryPanel({ name, scope }: { name: string; scope: Scope }) {
  const [entityType, setEntityType] = useState("AssetCandidate");
  const [identity, setIdentity] = useState("");
  const [path, setPath] = useState<string | null>(name === "Asset Dashboard" ? "/dashboard" : null);
  const result = useRead(scope.token, scope.base, path, scope.revision);
  const [profileId, setProfileId] = useState("");
  const profiles = useRead(
    scope.token,
    scope.base,
    name === "CMMS Mappings" ? "/reference-targets?target_kind=CMMS_PROFILE" : null,
    scope.revision
  );
  const mappings = useRead(
    scope.token,
    root,
    name === "CMMS Mappings" && positiveId(profileId) ? `/admin/cmms-profiles/${profileId}/field-mappings` : null,
    scope.revision
  );
  if (name === "CMMS Mappings")
    return (
      <section className="progressPanel" aria-label={name}>
        <h3>{name}</h3>
        <p>
          Contrato publicado de campos externos. Sólo ADMIN configura y publica; esta vista no conecta ni escribe en
          CMMS.
        </p>
        <Select label="Perfil CMMS publicado" value={profileId} options={rows(profiles.data)} onChange={setProfileId} />
        <AssetReadState {...profiles} retry={scope.reload} />
        <AssetReadState {...mappings} retry={scope.reload} />
        {mappings.data ? (
          <>
            <Records
              label="Campos CMMS publicados"
              items={rows(mappings.data)}
              columns={[
                ["entity", "Entidad"],
                ["source_path", "Origen"],
                ["target_field", "Campo destino"],
                ["format", "Formato"],
              ]}
            />
            <Evidence title="Contrato CMMS versionado" value={mappings.data} />
          </>
        ) : null}
      </section>
    );
  return (
    <section className="progressPanel" aria-label={name}>
      <h3>{name}</h3>
      {name !== "Asset Dashboard" ? (
        <form
          className="progressForm"
          onSubmit={(event) => {
            event.preventDefault();
            setPath(
              query(name === "History" ? "/history" : "/trace", {
                entity_type: entityType,
                ...(name === "History" ? { entity_id: identity } : { identity }),
              })
            );
          }}
          aria-label={`Consultar ${name}`}
        >
          <Select
            label="Entidad canónica de trazabilidad"
            value={entityType}
            values={[
              "AssetCandidate",
              "AssetEquipment",
              "FunctionalLocation",
              "AssetTechnicalData",
              "AssetCriticalityAssessment",
              "CMMSHandoverPackage",
            ]}
            onChange={setEntityType}
          />
          <Input label="Identidad de trazabilidad" type="number" value={identity} onChange={setIdentity} required />
          <button type="submit" disabled={!positiveId(identity)}>
            Consultar {name}
          </button>
        </form>
      ) : null}
      <AssetReadState {...result} retry={scope.reload} />
      {result.data ? (
        <>
          <Facts
            values={Object.entries(result.data)
              .filter(([, value]) => ["number", "string", "boolean"].includes(typeof value))
              .map(([key, value]) => [key.replace(/_/g, " "), value])}
          />
          {isRow(result.data.counts) ? (
            <Facts
              values={Object.entries(result.data.counts).map(([key, value]) => [
                `Registros ${key.replace(/_/g, " ")}`,
                value,
              ])}
            />
          ) : null}
          {rows(result.data).length ? (
            <Records
              label={`Resultados ${name}`}
              items={rows(result.data)}
              columns={[
                ["id", "Registro ID"],
                ["entity_type", "Entidad"],
                ["event_type", "Evento"],
                ["created_at", "Fecha"],
              ]}
            />
          ) : null}
          <Evidence title="Linaje y evidencia de la consulta" value={result.data} />
        </>
      ) : null}
    </section>
  );
}

export default function AssetInformationWorkspace({
  token,
  workspaceId,
  mode = "assets",
  readOnly = false,
}: {
  token: string;
  workspaceId: number;
  mode?: "assets" | "operations";
  readOnly?: boolean;
}) {
  const tabs = mode === "operations" ? operationsTabs : assetTabs;
  const [selectedTab, setTab] = useState(tabs[0]);
  const tab = tabs.includes(selectedTab) ? selectedTab : tabs[0];
  const commands = useCommands(token, projectRoot(workspaceId), readOnly);
  const configuration = useRead(token, projectRoot(workspaceId), "/configuration", commands.revision);
  const profileRecord = isRow(configuration.data?.profile) ? configuration.data.profile : null;
  const allowed = configuration.data?.allowed_actions;
  const scope: Scope = {
    ...commands,
    token,
    base: projectRoot(workspaceId),
    workspaceId,
    profile: isRow(profileRecord?.content_json) ? profileRecord.content_json : null,
    can: (duty) => !readOnly && !configuration.loading && !configuration.error && permits(allowed, duty),
  };
  const title = mode === "operations" ? "Operations Readiness & CMMS Handover" : "Asset Information Manager";
  return (
    <section className="progressFoundation systemsCompletion assetInformation" aria-label={title}>
      <CompactModuleHeader
        eyebrow="USER MODE · CANONICAL PROJECT · O4A"
        title={title}
        description="Información del activo y preparación operacional gobernada, con fuentes nativas, versiones y decisiones independientes."
        tone="user"
        metrics={[
          { label: "Workspace", value: workspaceId },
          { label: "Perfil", value: text(profileRecord?.code) || "Sin perfil publicado" },
        ]}
        actions={
          <button type="button" onClick={commands.reload} disabled={commands.busy}>
            Actualizar Asset Information
          </button>
        }
      />
      <AssetReadState {...configuration} retry={commands.reload} />
      {readOnly ? <p>Workspace archivado · sólo lectura.</p> : null}
      {commands.error ? (
        <p className="progressError" role="alert">
          {commands.error}
        </p>
      ) : null}
      {commands.message ? <p role="status">{commands.message}</p> : null}
      {permits(allowed, "read") ? (
        <>
          <p className="assetBoundary">
            Turnover aceptado ≠ activo activado ≠ operación aceptada ≠ adopción externa CMMS. Aquí no se ejecutan
            órdenes de trabajo, inventario ni conexiones al CMMS.
          </p>
          <div className="assetViewSelect">
            <Field label="Submódulo de Asset Information">
              <select
                aria-label="Submódulo de Asset Information"
                value={tab}
                onChange={(event) => setTab(event.target.value)}
              >
                {tabs.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <nav className="progressTabs assetTabs" aria-label={`${title} submódulos`}>
            {tabs.map((name) => (
              <button key={name} type="button" aria-pressed={name === tab} onClick={() => setTab(name)}>
                {name}
              </button>
            ))}
          </nav>
          {entities[tab] ? (
            <EntityPanel key={`${workspaceId}:${tab}`} name={tab} entity={entities[tab]} scope={scope} />
          ) : tab.endsWith("Readiness") ? (
            <ReadinessPanel key={`${workspaceId}:${tab}`} name={tab} scope={scope} />
          ) : (
            <QueryPanel key={`${workspaceId}:${tab}`} name={tab} scope={scope} />
          )}
        </>
      ) : configuration.data && !configuration.error ? (
        <p role="alert">No tiene permiso de lectura de Asset Information para este Workspace.</p>
      ) : null}
    </section>
  );
}

import { useState, type FormEvent } from "react";
import CompactModuleHeader from "../enterprise-structure/components/CompactModuleHeader";
import { Evidence, Field, Input, Records, Select } from "../progress-foundation/Fields";
import { FieldCommandForm } from "../field-operations/FieldForms";
import { isRow, permits, profilesRoot, rows, text, useCommands, useRead, versionOf, type Row } from "./api";
import { CompletionReadState } from "./SystemsCompletionWorkspace";
import "../progress-foundation/progressFoundation.css";
import "./systemsCompletion.css";

const labels: Record<string, string> = {
  scope: "Ámbito del perfil",
  type: "Tipo de ámbito",
  workspace_id: "Workspace ID",
  inherit_to_descendants: "Heredar a descendientes",
  effective_from: "Vigencia desde ISO 8601",
  effective_to: "Vigencia hasta ISO 8601",
  system_types: "Tipos de sistema",
  completion_item_types: "Tipos de ítem",
  completion_types: "Tipos de completitud",
  completion_requirement_types: "Tipos de requisito",
  check_sheet_types: "Tipos de check sheet",
  boundary_types: "Tipos de límite",
  punch_categories: "Categorías de punch",
  precommissioning_activity_types: "Actividades de precommissioning",
  commissioning_procedure_types: "Tipos de procedimiento commissioning",
  test_types: "Tipos de prueba",
  commissioning_event_types: "Tipos de evento",
  deficiency_types: "Tipos de deficiencia",
  certificate_types: "Tipos de certificado",
  turnover_document_types: "Tipos documentales de turnover",
  required_turnover_document_types: "Documentos mínimos de turnover",
  readiness_policies: "Condiciones obligatorias de readiness",
  separation_of_duties: "Separación de funciones obligatoria",
  lookahead_days: "Horizonte Look-Ahead días",
  blocking: "Bloqueante",
  allow_open_turnover: "Admisible abierto en entrega",
};

function CatalogEditor({
  label,
  value,
  change,
}: {
  label: string;
  value: unknown[];
  change: (value: unknown) => void;
}) {
  const [raw, setRaw] = useState(value.map(text).join("\n"));
  return (
    <Field label={label}>
      <textarea
        aria-label={label}
        value={raw}
        onChange={(event) => {
          setRaw(event.target.value);
          change(
            event.target.value
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean)
          );
        }}
        rows={Math.min(8, Math.max(3, value.length))}
      />
      <small>Un código por línea. No se interpretan nombres como identidades operacionales.</small>
    </Field>
  );
}

function ValueEditor({
  name,
  value,
  change,
  path = "",
  immutable = false,
}: {
  name: string;
  value: unknown;
  change: (value: unknown) => void;
  path?: string;
  immutable?: boolean;
}) {
  const label = labels[name] ?? name.replace(/_/g, " ");
  const identity = path ? `${path} · ${label}` : label;
  if (Array.isArray(value)) return <CatalogEditor label={identity} value={value} change={change} />;
  if (isRow(value))
    return (
      <div className="completionProfileGroup">
        {Object.entries(value).map(([key, nested]) => (
          <ValueEditor
            key={key}
            name={key}
            value={nested}
            path={identity}
            immutable={immutable}
            change={(next) => change({ ...value, [key]: next })}
          />
        ))}
      </div>
    );
  if (typeof value === "boolean")
    return (
      <Select
        label={identity}
        value={String(value)}
        values={["true", "false"]}
        disabled={immutable}
        onChange={(next) => change(next === "true")}
      />
    );
  if (name === "type" && path.includes("Ámbito"))
    return <Select label={identity} value={text(value)} values={["tenant", "workspace"]} onChange={change} required />;
  return (
    <Input
      label={identity}
      value={text(value)}
      type={typeof value === "number" || name === "workspace_id" ? "number" : "text"}
      onChange={(next) =>
        change(
          next === "" && value === null
            ? null
            : typeof value === "number" || name === "workspace_id"
              ? next === ""
                ? null
                : Number(next)
              : next
        )
      }
    />
  );
}

function PunchEditor({ value, change }: { value: Row; change: (value: Row) => void }) {
  const [newCode, setNewCode] = useState("");
  return (
    <>
      {Object.entries(value).map(([code, rule]) => (
        <fieldset className="completionGroup" key={code}>
          <legend>{code}</legend>
          <ValueEditor name={code} value={rule} change={(next) => change({ ...value, [code]: next })} />
          <button
            type="button"
            onClick={() => change(Object.fromEntries(Object.entries(value).filter(([key]) => key !== code)))}
          >
            Eliminar categoría {code}
          </button>
        </fieldset>
      ))}
      <Input label="Nueva categoría de punch" value={newCode} onChange={setNewCode} />
      <button
        type="button"
        disabled={!newCode.trim() || Object.prototype.hasOwnProperty.call(value, newCode.trim())}
        onClick={() => {
          change({ ...value, [newCode.trim()]: { blocking: false, allow_open_turnover: false } });
          setNewCode("");
        }}
      >
        Añadir categoría de punch
      </button>
    </>
  );
}

function ProfileEditor({
  content,
  record,
  busy,
  submit,
}: {
  content: Row;
  record?: Row;
  busy: boolean;
  submit: (body: Row) => Promise<Row | null>;
}) {
  const [body, setBody] = useState<Row>(() => structuredClone(content));
  const [code, setCode] = useState("");
  const [name, setName] = useState(text(record?.name));
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const save = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      await submit({ ...(record ? {} : { code }), name, content_json: body, reason });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Perfil no válido.");
    }
  };
  return (
    <form
      aria-label={record ? "Guardar perfil de completitud" : "Crear perfil de completitud"}
      onSubmit={(event) => void save(event)}
    >
      <fieldset disabled={busy} className="completionGroup">
        {!record ? <Input label="Código del perfil de completitud" value={code} onChange={setCode} required /> : null}
        <Input label="Nombre del perfil de completitud" value={name} onChange={setName} required />
        {Object.entries(body).map(([key, value]) => (
          <details className="completionProfileSection" key={key} open={key === "scope"}>
            <summary>{labels[key] ?? key.replace(/_/g, " ")}</summary>
            {["readiness_policies", "separation_of_duties"].includes(key) ? (
              <p>
                Estas reglas obligatorias conservan la autoridad y la independencia de las decisiones; no se pueden
                desactivar.
              </p>
            ) : null}
            {key === "punch_categories" && isRow(value) ? (
              <PunchEditor value={value} change={(next) => setBody((old) => ({ ...old, [key]: next }))} />
            ) : (
              <ValueEditor
                name={key}
                value={value}
                immutable={["readiness_policies", "separation_of_duties"].includes(key)}
                change={(next) => setBody((old) => ({ ...old, [key]: next }))}
              />
            )}
          </details>
        ))}
        <Field label="Motivo de configuración">
          <input
            aria-label="Motivo de configuración"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            required
            minLength={8}
            maxLength={3000}
          />
        </Field>
        {error ? (
          <p className="progressError" role="alert">
            {error}
          </p>
        ) : null}
        <button type="submit">{record ? "Guardar perfil de completitud" : "Crear perfil de completitud"}</button>
      </fieldset>
    </form>
  );
}

export default function CompletionProfilesAdminView({ token }: { token: string }) {
  const commands = useCommands(token, profilesRoot);
  const result = useRead(token, profilesRoot, "", commands.revision);
  const [selected, setSelected] = useState("");
  const [editor, setEditor] = useState("");
  const record = rows(result.data).find((row) => text(row.id) === selected);
  const content = isRow(record?.content_json)
    ? record.content_json
    : isRow(result.data?.default_content)
      ? result.data.default_content
      : null;
  const version = versionOf(record?.version);
  const status = text(record?.status).toUpperCase();
  const canConfigure = permits(result.data?.allowed_actions, "admin.configure");
  const canPublish = permits(result.data?.allowed_actions, "admin.publish");
  const show = (row: Row | null) => {
    if (row?.id) {
      setSelected(text(row.id));
      setEditor("");
    }
    return row;
  };
  return (
    <section className="progressFoundation systemsCompletion" aria-label="Systems Completion Profiles">
      <CompactModuleHeader
        title="Systems Completion Profiles"
        eyebrow="ADMIN MODE · SYSTEMS COMPLETION · O3C"
        description="Catálogos, metodología de punch, requisitos y separación de funciones. Publicar no emite certificados ni activa activos."
        tone="admin"
        metrics={[{ label: "Perfiles", value: rows(result.data).length }]}
        actions={
          <button type="button" onClick={commands.reload}>
            Actualizar perfiles Completion
          </button>
        }
      />
      <CompletionReadState {...result} retry={commands.reload} />
      {commands.error ? (
        <p className="progressError" role="alert">
          {commands.error}
        </p>
      ) : null}
      {commands.message ? <p role="status">{commands.message}</p> : null}
      {result.data ? (
        <section className="progressPanel">
          <Records
            label="Perfiles de completitud"
            items={rows(result.data)}
            columns={[
              ["id", "ID"],
              ["code", "Código"],
              ["name", "Nombre"],
              ["revision", "Revisión"],
              ["version", "Versión"],
              ["status", "Estado"],
            ]}
            select={show}
          />
          {canConfigure ? (
            <button
              type="button"
              onClick={() => {
                setSelected("");
                setEditor("create");
              }}
            >
              Nuevo perfil de completitud
            </button>
          ) : null}
          {editor === "create" && canConfigure && content ? (
            <ProfileEditor
              key="new"
              content={content}
              busy={commands.busy}
              submit={async (body) => show(await commands.command("", body, 0))}
            />
          ) : null}
          {record && content ? (
            <section className="completionDetail">
              <h3>
                {text(record.name)} · {status}
              </h3>
              <Evidence title="Perfil versionado y hash de configuración" value={record} />
              {status === "DRAFT" && canConfigure && version ? (
                <ProfileEditor
                  key={`${selected}:${version}`}
                  record={record}
                  content={content}
                  busy={commands.busy}
                  submit={async (body) => show(await commands.command(`/${selected}`, body, version, "PUT"))}
                />
              ) : null}
              {status === "DRAFT" && canPublish && version ? (
                <button type="button" onClick={() => setEditor("publish")}>
                  Publicar perfil de completitud…
                </button>
              ) : null}
              {status === "PUBLISHED" && canConfigure && version ? (
                <button type="button" onClick={() => setEditor("successor")}>
                  Crear sucesor del perfil…
                </button>
              ) : null}
              {version &&
              ((editor === "publish" && status === "DRAFT" && canPublish) ||
                (editor === "successor" && status === "PUBLISHED" && canConfigure)) ? (
                <FieldCommandForm
                  label={editor === "publish" ? "Publicar perfil de completitud" : "Crear sucesor del perfil"}
                  spec={{}}
                  environment={{ token, base: profilesRoot, profile: content, revision: commands.revision }}
                  busy={commands.busy}
                  submit={async (body) => show(await commands.command(`/${selected}/${editor}`, body, version))}
                />
              ) : null}
            </section>
          ) : null}
        </section>
      ) : null}
    </section>
  );
}

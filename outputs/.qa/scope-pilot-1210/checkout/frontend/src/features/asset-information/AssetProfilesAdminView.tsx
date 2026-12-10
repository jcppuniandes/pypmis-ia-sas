import { useState, type FormEvent } from "react";
import CompactModuleHeader from "../enterprise-structure/components/CompactModuleHeader";
import { FieldCommandForm } from "../field-operations/FieldForms";
import { Evidence, Field, Input, Records, Select } from "../progress-foundation/Fields";
import { AssetReadState, EntityPanel } from "./AssetInformationWorkspace";
import {
  isRow,
  permits,
  positiveId,
  root,
  rows,
  text,
  useCommands,
  useRead,
  versionOf,
  type Row,
  type Scope,
} from "./api";
import type { Entity } from "./forms";
import "./assetInformation.css";

const labels: Record<string, string> = {
  scope: "Ámbito",
  type: "Tipo",
  workspace_id: "Workspace ID",
  inherit_to_descendants: "Heredar a descendientes",
  effective_from: "Vigencia desde ISO",
  effective_to: "Vigencia hasta ISO",
  separation_of_duties: "Separación de funciones",
  functional_location_types: "Tipos de ubicación",
  asset_types: "Tipos de activo",
  required_document_categories: "Documentos obligatorios",
  skill_role_references: "Roles canónicos IDs",
  criticality: "Metodología de criticidad",
  criteria: "Criterios",
  bands: "Bandas",
};

function emptyLike(value: unknown): unknown {
  if (Array.isArray(value)) return [];
  if (isRow(value)) return Object.fromEntries(Object.entries(value).map(([key, nested]) => [key, emptyLike(nested)]));
  if (typeof value === "boolean") return true;
  if (typeof value === "number") return 0;
  return "";
}

export function PolicyControl({
  name,
  value,
  change,
  path = "",
  immutable = false,
  template,
}: {
  name: string;
  value: unknown;
  change: (value: unknown) => void;
  path?: string;
  immutable?: boolean;
  template?: unknown;
}) {
  const locked =
    immutable || ["cmms_adoption_independent_from_preparer", "require_external_adoption_evidence"].includes(name);
  const label = path
    ? `${path} · ${labels[name] ?? name.replace(/_/g, " ")}`
    : (labels[name] ?? name.replace(/_/g, " "));
  if (Array.isArray(value))
    return (
      <fieldset className="assetAdminGroup">
        <legend>{label}</legend>
        <div className="assetProfileArray">
          {value.map((entry, index) => (
            <div className="assetAdminGroup" key={index}>
              <PolicyControl
                name={`Elemento ${index + 1}`}
                value={entry}
                path={label}
                immutable={locked}
                template={Array.isArray(template) ? template[0] : undefined}
                change={(next) => change(value.map((row, i) => (i === index ? next : row)))}
              />
              {!locked ? (
                <button type="button" onClick={() => change(value.filter((_, i) => i !== index))}>
                  Eliminar {label} {index + 1}
                </button>
              ) : null}
            </div>
          ))}
        </div>
        {!locked ? (
          <button
            type="button"
            onClick={() =>
              change([
                ...value,
                value.length || (Array.isArray(template) && template.length)
                  ? emptyLike(value[0] ?? (template as unknown[])[0])
                  : name === "skill_role_references"
                    ? 0
                    : "",
              ])
            }
          >
            Añadir {label}
          </button>
        ) : null}
      </fieldset>
    );
  if (isRow(value))
    return (
      <div className="assetAdminGroup">
        <h5>{label}</h5>
        <div className="assetAdminGrid">
          {Object.entries(value).map(([key, nested]) => (
            <PolicyControl
              key={key}
              name={key}
              path={label}
              value={nested}
              immutable={locked || name === "separation_of_duties"}
              template={isRow(template) ? template[key] : undefined}
              change={(next) =>
                change({
                  ...value,
                  ...(name === "scope" && key === "type" && next === "tenant" ? { workspace_id: null } : {}),
                  [key]: next,
                })
              }
            />
          ))}
        </div>
      </div>
    );
  if (typeof value === "boolean")
    return (
      <Select
        label={label}
        value={String(value)}
        values={["true", "false"]}
        disabled={locked}
        onChange={(next) => change(next === "true")}
      />
    );
  if (name === "type" && path.includes("Ámbito"))
    return (
      <Select
        label={label}
        value={text(value)}
        values={["tenant", "workspace"]}
        onChange={change}
        disabled={locked}
        required
      />
    );
  const number = typeof value === "number" || name === "workspace_id" || path.includes("Roles canónicos IDs");
  return (
    <Input
      label={label}
      value={text(value)}
      disabled={locked}
      type={number ? "number" : "text"}
      onChange={(next) =>
        change(
          next === "" && (value === null || name === "workspace_id" || name.startsWith("effective_"))
            ? null
            : number
              ? Number(next)
              : next
        )
      }
    />
  );
}

function ProfileEditor({
  content,
  template,
  record,
  busy,
  submit,
}: {
  content: Row;
  template: Row;
  record?: Row;
  busy: boolean;
  submit: (body: Row) => Promise<Row | null>;
}) {
  const [policy, setPolicy] = useState<Row>(() => structuredClone(content));
  const [code, setCode] = useState("");
  const [name, setName] = useState(text(record?.name));
  const [reason, setReason] = useState("");
  const save = async (event: FormEvent) => {
    event.preventDefault();
    await submit({ ...(record ? {} : { code }), name, content_json: policy, reason });
  };
  return (
    <form aria-label={record ? "Guardar AssetProfile" : "Crear AssetProfile"} onSubmit={(event) => void save(event)}>
      <fieldset disabled={busy} className="assetAdminGroup">
        {!record ? <Input label="Código AssetProfile" value={code} onChange={setCode} required /> : null}
        <Input label="Nombre AssetProfile" value={name} onChange={setName} required />
        <p>
          Catálogos administrados, referencias canónicas de roles y condiciones obligatorias. Publicar requiere
          independencia del autor; no activa activos.
        </p>
        {Object.entries(policy).map(([key, value]) => (
          <details key={key} className="assetAdminGroup" open={key === "scope"}>
            <summary>{labels[key] ?? key.replace(/_/g, " ")}</summary>
            <PolicyControl
              name={key}
              value={value}
              template={template[key]}
              immutable={key === "separation_of_duties"}
              change={(next) => setPolicy((current) => ({ ...current, [key]: next }))}
            />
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
        <button type="submit">{record ? "Guardar AssetProfile" : "Crear AssetProfile"}</button>
      </fieldset>
    </form>
  );
}

const classEntity: Entity = {
  path: "/admin/asset-classes",
  columns: [
    ["class_code", "Código de clase"],
    ["title", "Título"],
    ["status", "Estado"],
    ["version", "Versión"],
  ],
  create: {
    name: "Crear clase de activo",
    duty: "admin.configure",
    spec: {
      fields: [
        { key: "class_code", label: "Código de clase", required: true },
        { key: "title", label: "Título de clase", required: true },
        { key: "asset_type", label: "Tipo de activo de la clase", catalog: "asset_types", required: true },
        { key: "description", label: "Descripción de clase", kind: "notes" },
        { key: "supersedes_id", label: "Clase publicada antecesora ID", kind: "id" },
      ],
    },
  },
  actions: [
    {
      name: "Definir atributo de clase",
      duty: "admin.configure",
      path: "/{id}/attributes",
      states: ["DRAFT"],
      spec: {
        fields: [
          { key: "attribute_code", label: "Código de atributo", required: true },
          { key: "title", label: "Título de atributo", required: true },
          {
            key: "data_type",
            label: "Tipo de dato del atributo",
            required: true,
            choices: [
              "TEXT",
              "INTEGER",
              "DECIMAL",
              "DATE",
              "BOOLEAN",
              "ENUM",
              "UNIT_NUMERIC",
              "REFERENCE",
              "DOCUMENT_REFERENCE",
            ],
          },
          { key: "required", label: "Atributo obligatorio", kind: "boolean", initial: "false" },
          { key: "unit_code", label: "UOM administrada del atributo" },
          { key: "_enum_values", label: "Valores ENUM separados por coma" },
          { key: "_reference_types", label: "Tipos de referencia permitidos separados por coma" },
          { key: "lower_limit", label: "Límite inferior", kind: "decimal" },
          { key: "upper_limit", label: "Límite superior", kind: "decimal" },
        ],
      },
    },
    { name: "Publicar clase independiente", duty: "admin.publish", path: "/{id}/publish", states: ["DRAFT"], spec: {} },
  ],
};
const cmmsEntity: Entity = {
  path: "/admin/cmms-profiles",
  detail: false,
  columns: [
    ["code", "Código"],
    ["title", "Título"],
    ["target_system", "Sistema destino"],
    ["status", "Estado"],
    ["version", "Versión"],
  ],
  create: {
    name: "Crear perfil CMMS",
    duty: "admin.configure",
    spec: {
      fields: [
        { key: "code", label: "Código perfil CMMS", required: true },
        { key: "title", label: "Título perfil CMMS", required: true },
        { key: "target_system", label: "Sistema externo de referencia", required: true },
        { key: "supersedes_id", label: "Perfil CMMS antecesor ID", kind: "id" },
      ],
      groups: [
        {
          key: "rules",
          label: "Reglas del contrato CMMS",
          single: true,
          fields: [
            { key: "_allowed_uoms", label: "UOM permitidas separadas por coma" },
            { key: "_required_document_types", label: "Categorías documentales requeridas separadas por coma" },
            {
              key: "require_parent_in_package",
              label: "Padre debe estar en paquete",
              kind: "boolean",
              initial: "true",
            },
            {
              key: "require_operations_acceptance",
              label: "Exigir aceptación operacional",
              kind: "boolean",
              initial: "false",
            },
            {
              key: "adopter_must_differ_from_approver",
              label: "Adoptante distinto del aprobador",
              kind: "boolean",
              initial: "false",
            },
            { key: "maximum_export_bytes", label: "Límite de exportación bytes", kind: "integer", initial: "5242880" },
          ],
        },
      ],
    },
  },
  actions: [
    {
      name: "Definir mapping de campo CMMS",
      duty: "admin.configure",
      path: "/{id}/field-mappings",
      states: ["DRAFT"],
      spec: {
        fields: [
          {
            key: "entity",
            label: "Entidad del mapping",
            required: true,
            choices: ["ASSET", "LOCATION", "ATTRIBUTE", "SPARE", "DOCUMENT", "MAINTENANCE", "WARRANTY"],
          },
          { key: "source_path", label: "Ruta de origen administrada", required: true },
          { key: "target_field", label: "Campo destino CMMS", required: true },
          { key: "required", label: "Campo requerido", kind: "boolean", initial: "false" },
          {
            key: "format",
            label: "Formato destino",
            required: true,
            initial: "STRING",
            choices: ["STRING", "INTEGER", "NUMBER", "BOOLEAN", "DATE", "DATETIME"],
          },
          { key: "max_length", label: "Longitud máxima", kind: "integer" },
          { key: "_enum_values", label: "Valores destino permitidos separados por coma" },
          { key: "uom", label: "UOM exacta del mapping" },
        ],
      },
    },
    {
      name: "Publicar contrato CMMS independiente",
      duty: "admin.publish",
      path: "/{id}/publish",
      states: ["DRAFT"],
      spec: {},
    },
  ],
};

function MappingInspector({ scope }: { scope: Scope }) {
  const [identity, setIdentity] = useState("");
  const profiles = useRead(scope.token, root, "/admin/cmms-profiles", scope.revision);
  const mappings = useRead(
    scope.token,
    root,
    positiveId(identity) ? `/admin/cmms-profiles/${identity}/field-mappings` : null,
    scope.revision
  );
  return (
    <section className="progressPanel">
      <h3>Mappings del contrato CMMS</h3>
      <Select
        label="Perfil para inspeccionar mappings"
        value={identity}
        options={rows(profiles.data)}
        onChange={setIdentity}
      />
      <AssetReadState {...profiles} retry={scope.reload} />
      <AssetReadState {...mappings} retry={scope.reload} />
      {mappings.data ? (
        <>
          <Records
            label="Mappings de campos del perfil"
            items={rows(mappings.data)}
            columns={[
              ["entity", "Entidad"],
              ["source_path", "Origen"],
              ["target_field", "Destino"],
              ["format", "Formato"],
            ]}
          />
          <Evidence title="Mappings y hashes fijados" value={mappings.data} />
        </>
      ) : null}
    </section>
  );
}

export default function AssetProfilesAdminView({ token }: { token: string }) {
  const commands = useCommands(token, root);
  const profiles = useRead(token, root, "/admin/profiles", commands.revision);
  const [tab, setTab] = useState("Asset Profiles");
  const [selected, setSelected] = useState("");
  const [editor, setEditor] = useState("");
  const record = rows(profiles.data).find((row) => text(row.id) === selected);
  const defaults = isRow(profiles.data?.default_content) ? profiles.data.default_content : null;
  const content = isRow(record?.content_json) ? record.content_json : null;
  const tenantContent = isRow(profiles.data?.effective_tenant_content) ? profiles.data.effective_tenant_content : null;
  const tenantProfile = isRow(profiles.data?.effective_tenant_profile) ? profiles.data.effective_tenant_profile : null;
  const hasTenantCatalog = Array.isArray(tenantContent?.asset_types) && tenantContent.asset_types.length > 0;
  const allowed = profiles.data?.allowed_actions;
  const scope: Scope = {
    ...commands,
    token,
    base: root,
    workspaceId: 0,
    profile: tenantContent,
    can: (duty) => !profiles.loading && !profiles.error && permits(allowed, duty),
  };
  const version = versionOf(record?.version);
  const status = text(record?.status).toUpperCase();
  const show = (row: Row | null) => {
    if (row?.id) {
      setSelected(text(row.id));
      setEditor("");
    }
    return row;
  };
  return (
    <section className="progressFoundation systemsCompletion assetInformation" aria-label="Asset Profiles ADMIN">
      <CompactModuleHeader
        eyebrow="ADMIN MODE · ASSET INFORMATION · O4A"
        title="Asset Profiles & CMMS Contracts"
        description="Políticas, clases, atributos y contratos de campos publicados. Sin catálogos paralelos de Vendor, UOM o Facility ni conexiones al CMMS."
        metrics={[
          { label: "AssetProfiles", value: rows(profiles.data).length },
          { label: "Perfil tenant", value: text(tenantProfile?.code) || "Sin publicado vigente" },
        ]}
        actions={
          <button type="button" onClick={commands.reload}>
            Actualizar configuración de activos
          </button>
        }
      />
      <AssetReadState {...profiles} retry={commands.reload} />
      {commands.error ? (
        <p role="alert" className="progressError">
          {commands.error}
        </p>
      ) : null}
      {commands.message ? <p role="status">{commands.message}</p> : null}
      <nav className="assetActions" aria-label="Configuración de Asset Information">
        {["Asset Profiles", "Asset Classes & Attributes", "CMMS Profiles & Mappings"].map((name) => (
          <button type="button" key={name} aria-pressed={name === tab} onClick={() => setTab(name)}>
            {name}
          </button>
        ))}
      </nav>
      {tab === "Asset Profiles" && profiles.data ? (
        <section className="progressPanel">
          <h3>Asset Profiles</h3>
          <Records
            label="AssetProfiles gobernados"
            items={rows(profiles.data)}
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
          {!defaults ? (
            <p role="alert">
              La API no devolvió la plantilla de configuración. Actualice antes de crear un AssetProfile.
            </p>
          ) : null}
          {scope.can("admin.configure") && defaults ? (
            <button
              type="button"
              onClick={() => {
                setSelected("");
                setEditor("create");
              }}
            >
              Nuevo AssetProfile
            </button>
          ) : null}
          {editor === "create" && defaults ? (
            <ProfileEditor
              key="new"
              content={defaults}
              template={defaults}
              busy={commands.busy}
              submit={async (body) => show(await commands.command("/admin/profiles", body, 0))}
            />
          ) : null}
          {record && content ? (
            <section className="assetDetail">
              <h4>
                {text(record.name)} · {status}
              </h4>
              <Evidence title="AssetProfile versionado" value={record} />
              {status === "DRAFT" && version && scope.can("admin.configure") ? (
                <ProfileEditor
                  key={`${selected}:${version}`}
                  content={content}
                  template={content}
                  record={record}
                  busy={commands.busy}
                  submit={async (body) =>
                    show(await commands.command(`/admin/profiles/${selected}`, body, version, "PUT"))
                  }
                />
              ) : null}
              {version &&
              ((status === "DRAFT" && scope.can("admin.publish")) ||
                (status === "PUBLISHED" && scope.can("admin.configure"))) ? (
                <>
                  <button type="button" onClick={() => setEditor(status === "DRAFT" ? "publish" : "successor")}>
                    {status === "DRAFT" ? "Publicar AssetProfile independiente…" : "Preparar revisión sucesora…"}
                  </button>
                  {["publish", "successor"].includes(editor) ? (
                    <FieldCommandForm
                      label={
                        editor === "publish" ? "Publicar AssetProfile independiente" : "Preparar revisión sucesora"
                      }
                      spec={{}}
                      environment={scope}
                      busy={commands.busy}
                      submit={async (body) =>
                        show(await commands.command(`/admin/profiles/${selected}/${editor}`, body, version))
                      }
                    />
                  ) : null}
                </>
              ) : null}
            </section>
          ) : null}
        </section>
      ) : null}
      {tab === "Asset Classes & Attributes" && profiles.data ? (
        <>
          {!hasTenantCatalog ? (
            <p role="alert">Publique un AssetProfile tenant vigente antes de crear clases de activo.</p>
          ) : null}
          <EntityPanel
            key="classes"
            name="Asset Classes & Attributes"
            entity={{ ...classEntity, create: hasTenantCatalog ? classEntity.create : undefined }}
            scope={scope}
          />
        </>
      ) : null}
      {tab === "CMMS Profiles & Mappings" && profiles.data ? (
        <>
          <EntityPanel key="cmms-profiles" name="CMMS Profiles" entity={cmmsEntity} scope={scope} />
          <MappingInspector scope={scope} />
        </>
      ) : null}
    </section>
  );
}

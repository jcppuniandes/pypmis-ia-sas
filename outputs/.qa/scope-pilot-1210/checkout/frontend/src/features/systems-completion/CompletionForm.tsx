import { useState } from "react";
import { Evidence, Field, Input, Select } from "../progress-foundation/Fields";
import { FieldCommandForm, ReadState } from "../field-operations/FieldForms";
import { encodeFields, type FieldSpec, type FormValue } from "../field-operations/formValues";
import { SourceControl, type PinField } from "../quality/QualityForms";
import { isRow, minimalEvidence, positiveId, query, rows, text, useRead, type Row, type Scope } from "./api";

type Environment = Pick<Scope, "token" | "base" | "profile" | "revision">;
export type GroupSpec = { key: string; label: string; fields: FieldSpec[]; required?: boolean; single?: boolean };
export type FormSpec = {
  fields?: FieldSpec[];
  body?: Row;
  groups?: GroupSpec[];
  pins?: (PinField & { multiple?: boolean })[];
  references?: {
    key: string;
    label: string;
    kinds: string[];
    sourceTypes?: string[];
    multiple?: boolean;
    required?: boolean;
  }[];
  idLists?: { key: string; label: string; required?: boolean }[];
  catalogs?: { key: string; label: string; catalog: string; required?: boolean }[];
  checkSheet?: boolean;
  measurements?: { collection: string; parentKey: string };
};

function CanonicalReference({
  label,
  kinds,
  value,
  change,
  environment,
}: {
  label: string;
  kinds: string[];
  value: Row | undefined;
  change: (value: Row | undefined) => void;
  environment: Environment;
}) {
  const [kind, setKind] = useState(kinds[0]);
  const source = useRead(
    environment.token,
    environment.base,
    query("/reference-targets", { target_kind: kind, limit: 100 }),
    environment.revision
  );
  return (
    <fieldset className="completionGroup">
      <legend>{label}</legend>
      <Select
        label={`Clase ${label}`}
        value={kind}
        values={kinds}
        onChange={(next) => {
          setKind(next);
          change(undefined);
        }}
      />
      <Field label={label}>
        <select
          aria-label={label}
          value={text(value?.target_id)}
          onChange={(event) => {
            const selected = rows(source.data).find((row) => text(row.id ?? row.target_id) === event.target.value);
            change(
              selected
                ? {
                    target_kind: kind,
                    target_id: Number(selected.id ?? selected.target_id),
                    ...(selected.source_hash ? { source_hash: selected.source_hash } : {}),
                  }
                : undefined
            );
          }}
        >
          <option value="">Seleccionar identidad canónica</option>
          {rows(source.data).map((row) => (
            <option key={text(row.id ?? row.target_id)} value={text(row.id ?? row.target_id)}>
              {[row.code, row.title ?? row.name, row.status].map(text).filter(Boolean).join(" · ") ||
                `#${text(row.id ?? row.target_id)}`}
            </option>
          ))}
        </select>
      </Field>
      <ReadState {...source} />
    </fieldset>
  );
}

function ReferenceChoice({
  field,
  value,
  change,
  environment,
  index,
}: {
  field: NonNullable<FormSpec["references"]>[number];
  value: Row | undefined;
  change: (value: Row | undefined) => void;
  environment: Environment;
  index: number;
}) {
  const [mode, setMode] = useState("CANONICAL");
  const label = field.multiple ? `${field.label} ${index + 1}` : field.label;
  return (
    <div>
      {field.sourceTypes?.length ? (
        <Select
          label={`Identidad de ${label}`}
          value={mode}
          values={["CANONICAL", "PINNED_SOURCE"]}
          onChange={(next) => {
            setMode(next);
            change(undefined);
          }}
        />
      ) : null}
      {mode === "PINNED_SOURCE" ? (
        <SourceControl
          field={{ key: field.key, label, types: field.sourceTypes ?? [] }}
          value={value}
          change={change}
          environment={environment}
          asOf=""
        />
      ) : (
        <CanonicalReference label={label} kinds={field.kinds} value={value} change={change} environment={environment} />
      )}
    </div>
  );
}

function DocumentSelector({
  label,
  value,
  change,
  environment,
  multiple = false,
}: {
  label: string;
  value: unknown;
  change: (value: FormValue) => void;
  environment: Environment;
  multiple?: boolean;
}) {
  const source = useRead(environment.token, environment.base, "/document-targets", environment.revision);
  const choices = rows(source.data);
  const identity = (row: Row) => `${text(row.document_id)}:${text(row.attachment_id)}`;
  const selected = Array.isArray(value) ? value.filter(isRow).map(identity) : isRow(value) ? [identity(value)] : [];
  return (
    <div className="completionWide">
      <Field label={label}>
        <select
          aria-label={label}
          multiple={multiple}
          value={multiple ? selected : (selected[0] ?? "")}
          onChange={(event) => {
            const ids = Array.from(event.target.selectedOptions, (option) => option.value);
            const pins = choices
              .filter((row) => ids.includes(identity(row)))
              .map((row) => ({
                document_id: Number(row.document_id),
                attachment_id: Number(row.attachment_id),
                ...(text(row.source_hash ?? row.sha256) ? { source_hash: text(row.source_hash ?? row.sha256) } : {}),
              }));
            change(multiple ? pins : (pins[0] ?? ""));
          }}
        >
          {!multiple ? <option value="">Seleccionar evidencia CDE existente</option> : null}
          {choices.map((row) => (
            <option key={identity(row)} value={identity(row)}>
              {text(row.document_number ?? row.document_id)} · rev {text(row.document_revision ?? row.revision)} ·
              adjunto {text(row.attachment_id)}
            </option>
          ))}
        </select>
      </Field>
      <ReadState {...source} />
    </div>
  );
}

function SmallControl({
  field,
  value,
  change,
  environment,
  prefix,
}: {
  field: FieldSpec;
  value: FormValue;
  change: (value: FormValue) => void;
  environment: Environment;
  prefix: string;
}) {
  const label = `${prefix} ${field.label}`;
  if (field.kind === "document")
    return <DocumentSelector {...{ label, value, change, environment }} multiple={field.multiple} />;
  if (field.kind === "pin")
    return (
      <SourceControl
        field={{ key: field.key, label, types: field.sourceTypes ?? [] }}
        value={isRow(value) ? value : undefined}
        change={(next) => change(next ?? "")}
        environment={environment}
        asOf=""
      />
    );
  const catalog = field.catalog ? environment.profile?.[field.catalog] : undefined;
  const choices = Array.isArray(catalog)
    ? catalog.map((row) => (isRow(row) ? text(row.code) : text(row))).filter(Boolean)
    : isRow(catalog)
      ? Object.keys(catalog)
      : field.choices;
  if (choices?.length || field.kind === "boolean")
    return (
      <Select
        label={label}
        value={text(value)}
        values={field.kind === "boolean" ? ["true", "false"] : choices}
        onChange={change}
      />
    );
  if (field.kind === "notes")
    return (
      <Field label={label}>
        <textarea aria-label={label} value={text(value)} onChange={(event) => change(event.target.value)} />
      </Field>
    );
  return (
    <Input
      label={label}
      value={text(value)}
      type={
        field.kind === "datetime"
          ? "datetime-local"
          : field.kind === "date"
            ? "date"
            : ["id", "integer"].includes(field.kind ?? "")
              ? "number"
              : "text"
      }
      onChange={change}
    />
  );
}

export function RowGroup({
  spec,
  values,
  change,
  environment,
}: {
  spec: GroupSpec;
  values: Record<string, FormValue>[];
  change: (value: Record<string, FormValue>[]) => void;
  environment: Environment;
}) {
  return (
    <fieldset className="completionGroup">
      <legend>
        {spec.label}
        {spec.required ? " requerido" : ""}
      </legend>
      {values.map((value, index) => (
        <section className="completionGroupRow" key={index}>
          {!spec.single ? (
            <h4>
              {spec.label} {index + 1}
            </h4>
          ) : null}
          {spec.fields.map((field) => (
            <SmallControl
              key={field.key}
              field={field}
              value={value[field.key] ?? ""}
              environment={environment}
              prefix={spec.single ? spec.label : `${spec.label} ${index + 1}`}
              change={(next) => change(values.map((row, i) => (i === index ? { ...row, [field.key]: next } : row)))}
            />
          ))}
          {!spec.single ? (
            <button type="button" onClick={() => change(values.filter((_, i) => i !== index))}>
              Eliminar {spec.label} {index + 1}
            </button>
          ) : null}
        </section>
      ))}
      {!spec.single ? (
        <button
          type="button"
          onClick={() =>
            change([...values, Object.fromEntries(spec.fields.map((field) => [field.key, field.initial ?? ""]))])
          }
        >
          Añadir {spec.label}
        </button>
      ) : null}
    </fieldset>
  );
}

function FrozenResponses({
  template,
  values,
  change,
  environment,
}: {
  template: Row;
  values: Row[];
  change: (value: Row[]) => void;
  environment: Environment;
}) {
  return (
    <fieldset className="completionGroup">
      <legend>Respuestas de plantilla seleccionada</legend>
      <Evidence title="Plantilla canónica y versión aplicada" value={template} />
      {rows(template.items ?? template.template_items ?? template.items_snapshot).map((item) => {
        const code = text(item.code);
        const response = values.find((row) => row.code === code) ?? { code };
        const update = (value: Row) =>
          change([...values.filter((row) => row.code !== code), { ...response, ...value }]);
        const kind = text(item.response_type);
        return (
          <section className="completionGroupRow" key={code}>
            <h4>
              {code} · {text(item.label)}
            </h4>
            <p>
              {item.required ? "Respuesta obligatoria" : "Opcional"}
              {item.evidence_required ? " · Evidencia CDE requerida" : ""} · {text(item.uom)}
            </p>
            {["PASS_FAIL", "BOOLEAN"].includes(kind) ? (
              <Select
                label={`${code} Respuesta`}
                value={typeof response.value === "boolean" ? String(response.value) : text(response.value)}
                values={kind === "BOOLEAN" ? ["true", "false"] : ["PASS", "FAIL"]}
                onChange={(value) => update({ value: kind === "BOOLEAN" ? value === "true" : value })}
              />
            ) : (
              <Input label={`${code} Respuesta`} value={text(response.value)} onChange={(value) => update({ value })} />
            )}
            <DocumentSelector
              label={`${code} Evidencia CDE`}
              value={response.evidence_references}
              multiple
              change={(value) => update({ evidence_references: value })}
              environment={environment}
            />
          </section>
        );
      })}
    </fieldset>
  );
}

const canonicalLists = (value: unknown) => (Array.isArray(value) ? value.filter(isRow) : []);

function formValue(value: unknown): FormValue {
  if (isRow(value) || Array.isArray(value)) return minimalEvidence(value) as FormValue;
  if (typeof value === "boolean") return String(value);
  return text(value);
}

export default function CompletionCommandForm({
  label,
  spec,
  environment,
  busy,
  submit,
  record,
  initialRecord,
}: {
  label: string;
  spec: FormSpec;
  environment: Environment;
  busy: boolean;
  submit: (body: Row) => Promise<Row | null>;
  record?: Row | null;
  initialRecord?: Row;
}) {
  const [error, setError] = useState("");
  const [pins, setPins] = useState<Record<string, (Row | undefined)[]>>({});
  const [references, setReferences] = useState<Record<string, (Row | undefined)[]>>({});
  const [groups, setGroups] = useState<Record<string, Record<string, FormValue>[]>>(() =>
    Object.fromEntries(
      (spec.groups ?? []).map((group) => {
        const captured =
          group.single && isRow(initialRecord?.[group.key])
            ? [initialRecord[group.key] as Row]
            : rows(initialRecord?.[group.key]);
        const values = captured.length
          ? captured.map((row) =>
              Object.fromEntries(
                group.fields.map((field) => [field.key, formValue(row[field.key]) || field.initial || ""])
              )
            )
          : group.single
            ? [Object.fromEntries(group.fields.map((field) => [field.key, field.initial ?? ""]))]
            : [];
        return [group.key, values];
      })
    )
  );
  const [lists, setLists] = useState<Record<string, string>>({});
  const [catalogs, setCatalogs] = useState<Record<string, string[]>>({});
  const [templateId, setTemplateId] = useState("");
  const [responses, setResponses] = useState<Row[]>([]);
  const [measurements, setMeasurements] = useState<Row[]>([]);
  const [completedSteps, setCompletedSteps] = useState<string[]>([]);
  const templates = useRead(
    environment.token,
    environment.base,
    spec.checkSheet ? "/check-sheets" : null,
    environment.revision
  );
  const template = useRead(
    environment.token,
    environment.base,
    spec.checkSheet && positiveId(templateId) ? `/check-sheets/${templateId}` : null,
    environment.revision
  );
  const criteriaParent = spec.measurements && record?.[spec.measurements.parentKey];
  const definition = useRead(
    environment.token,
    environment.base,
    spec.measurements && positiveId(criteriaParent) ? `${spec.measurements.collection}/${text(criteriaParent)}` : null,
    environment.revision
  );
  const criteria = canonicalLists(definition.data?.criteria ?? definition.data?.criteria_snapshot);
  const frozenProcedure = isRow(record?.procedure_snapshot) ? record.procedure_snapshot : null;
  const procedureSteps = rows(frozenProcedure?.steps ?? definition.data?.steps);
  const cleanGroups = () =>
    Object.fromEntries(
      (spec.groups ?? []).map((group) => {
        const items = groups[group.key] ?? [];
        if (group.required && !items.length) throw new Error(`Complete ${group.label}.`);
        const encoded = items.map((row) => {
          const result = encodeFields(
            group.fields.filter((field) => field.kind !== "pin"),
            row
          );
          for (const field of group.fields.filter((field) => field.kind === "pin")) {
            if (field.required && !isRow(row[field.key])) throw new Error(`Consulte ${field.label}.`);
            if (isRow(row[field.key])) result[field.key] = row[field.key];
          }
          return result;
        });
        return [group.key, group.single ? (encoded[0] ?? {}) : encoded];
      })
    );
  return (
    <section className="completionForm">
      {(spec.pins ?? []).map((field) => {
        const values = pins[field.key] ?? (field.multiple ? [] : [undefined]);
        return (
          <fieldset className="completionGroup" key={field.key}>
            <legend>{field.label}</legend>
            {values.map((value, index) => (
              <div key={index}>
                <SourceControl
                  field={{ ...field, label: field.multiple ? `${field.label} ${index + 1}` : field.label }}
                  value={value}
                  change={(next) =>
                    setPins((old) => ({ ...old, [field.key]: values.map((row, i) => (i === index ? next : row)) }))
                  }
                  environment={environment}
                  asOf=""
                />
                {field.multiple ? (
                  <button
                    type="button"
                    onClick={() => setPins((old) => ({ ...old, [field.key]: values.filter((_, i) => i !== index) }))}
                  >
                    Eliminar referencia {index + 1}
                  </button>
                ) : null}
              </div>
            ))}
            {field.multiple ? (
              <button type="button" onClick={() => setPins((old) => ({ ...old, [field.key]: [...values, undefined] }))}>
                Añadir {field.label}
              </button>
            ) : null}
          </fieldset>
        );
      })}
      {(spec.references ?? []).map((field) => {
        const values = references[field.key] ?? (field.multiple ? [] : [undefined]);
        return (
          <fieldset className="completionGroup" key={field.key}>
            <legend>{field.label}</legend>
            {values.map((value, index) => (
              <div key={index}>
                <ReferenceChoice
                  {...{ field, value, environment, index }}
                  change={(next) =>
                    setReferences((old) => ({
                      ...old,
                      [field.key]: values.map((row, i) => (i === index ? next : row)),
                    }))
                  }
                />
                {field.multiple ? (
                  <button
                    type="button"
                    onClick={() =>
                      setReferences((old) => ({ ...old, [field.key]: values.filter((_, i) => i !== index) }))
                    }
                  >
                    Eliminar {field.label} {index + 1}
                  </button>
                ) : null}
              </div>
            ))}
            {field.multiple ? (
              <button
                type="button"
                onClick={() => setReferences((old) => ({ ...old, [field.key]: [...values, undefined] }))}
              >
                Añadir {field.label}
              </button>
            ) : null}
          </fieldset>
        );
      })}
      {(spec.groups ?? []).map((group) => (
        <RowGroup
          key={group.key}
          spec={group}
          values={groups[group.key] ?? []}
          change={(value) => setGroups((old) => ({ ...old, [group.key]: value }))}
          environment={environment}
        />
      ))}
      {(spec.idLists ?? []).map((field) => (
        <Input
          key={field.key}
          label={field.label}
          value={lists[field.key] ?? ""}
          onChange={(value) => setLists((old) => ({ ...old, [field.key]: value }))}
        />
      ))}
      {(spec.catalogs ?? []).map((field) => {
        const catalog = environment.profile?.[field.catalog];
        const choices = Array.isArray(catalog)
          ? catalog.map((value) => (isRow(value) ? text(value.code) : text(value)))
          : isRow(catalog)
            ? Object.keys(catalog)
            : [];
        return (
          <Field key={field.key} label={field.label}>
            <select
              aria-label={field.label}
              multiple
              value={catalogs[field.key] ?? []}
              onChange={(event) =>
                setCatalogs((old) => ({
                  ...old,
                  [field.key]: Array.from(event.target.selectedOptions, (option) => option.value),
                }))
              }
            >
              {choices.map((choice) => (
                <option key={choice} value={choice}>
                  {choice}
                </option>
              ))}
            </select>
          </Field>
        );
      })}
      {spec.checkSheet ? (
        <>
          <Select
            label="Plantilla de completitud"
            value={templateId}
            options={rows(templates.data)}
            onChange={(value) => {
              setTemplateId(value);
              setResponses([]);
            }}
          />
          <ReadState {...templates} />
          <ReadState {...template} />
          {template.data ? (
            <FrozenResponses
              template={template.data}
              values={responses}
              change={setResponses}
              environment={environment}
            />
          ) : null}
        </>
      ) : null}
      {spec.measurements ? (
        <fieldset className="completionGroup">
          <legend>Resultados contra criterios aprobados</legend>
          <ReadState {...definition} />
          {definition.data ? <Evidence title="Definición y criterios aplicables" value={definition.data} /> : null}
          {procedureSteps.length ? (
            <fieldset className="completionGroup">
              <legend>Pasos efectivamente completados</legend>
              {procedureSteps.map((step) => (
                <label className="completionStep" key={text(step.code)}>
                  <input
                    type="checkbox"
                    checked={completedSteps.includes(text(step.code))}
                    onChange={(event) =>
                      setCompletedSteps((old) =>
                        event.target.checked
                          ? [...old, text(step.code)]
                          : old.filter((code) => code !== text(step.code))
                      )
                    }
                  />
                  {text(step.code)} · {text(step.instruction)}
                  {step.mandatory ? " · obligatorio" : ""}
                </label>
              ))}
            </fieldset>
          ) : null}
          {criteria.map((criterion) => {
            const code = text(criterion.code);
            const value = measurements.find((row) => row.code === code) ?? {
              code,
              ...(criterion.uom ? { uom: criterion.uom } : {}),
            };
            return (
              <section className="completionGroupRow" key={code}>
                <h4>
                  {code} · {text(criterion.label)}
                </h4>
                <p>
                  {text(criterion.kind)} · {text(criterion.uom)} · mínimo {text(criterion.lower_limit)} · máximo{" "}
                  {text(criterion.upper_limit)} · esperado {text(criterion.expected)}
                </p>
                <Input
                  label={`${code} Valor`}
                  value={text(value[criterion.kind === "NUMERIC" ? "value" : "text"])}
                  onChange={(next) =>
                    setMeasurements([
                      ...measurements.filter((row) => row.code !== code),
                      { ...value, [criterion.kind === "NUMERIC" ? "value" : "text"]: next },
                    ])
                  }
                />
              </section>
            );
          })}
        </fieldset>
      ) : null}
      {error ? (
        <p className="progressError" role="alert">
          {error}
        </p>
      ) : null}
      <FieldCommandForm
        label={label}
        spec={{ fields: spec.fields, body: spec.body }}
        initialValues={
          initialRecord
            ? Object.fromEntries((spec.fields ?? []).map((field) => [field.key, formValue(initialRecord[field.key])]))
            : undefined
        }
        environment={environment}
        busy={busy || template.loading || definition.loading}
        submit={async (body) => {
          setError("");
          try {
            const extra: Row = cleanGroups();
            for (const field of spec.pins ?? []) {
              const values = pins[field.key] ?? [];
              if ((field.required && !values.length) || values.some((value) => !value))
                throw new Error(`Consulte y fije ${field.label}.`);
              if (values.length) extra[field.key] = field.multiple ? values : values[0];
              else if (field.multiple) extra[field.key] = [];
            }
            for (const field of spec.references ?? []) {
              const values = references[field.key] ?? [];
              if ((field.required && !values.length) || values.some((value) => !value))
                throw new Error(`Seleccione ${field.label}.`);
              if (values.length) extra[field.key] = field.multiple ? values : values[0];
              else if (field.multiple) extra[field.key] = [];
            }
            for (const field of spec.idLists ?? []) {
              const input = (lists[field.key] ?? "").trim();
              const ids = input ? input.split(/[\s,;]+/) : [];
              if ((field.required && !ids.length) || ids.some((id) => !positiveId(id)))
                throw new Error(`${field.label}: indique IDs separados por coma.`);
              extra[field.key] = ids.map(Number);
            }
            for (const field of spec.catalogs ?? []) {
              if (field.required && !catalogs[field.key]?.length) throw new Error(`Seleccione ${field.label}.`);
              extra[field.key] = catalogs[field.key] ?? [];
            }
            if (spec.checkSheet) {
              if (!positiveId(templateId) || !template.data)
                throw new Error("Seleccione una plantilla canónica antes de ejecutar.");
              for (const item of rows(
                template.data.items ?? template.data.template_items ?? template.data.items_snapshot
              )) {
                const value = responses.find((row) => row.code === item.code);
                if (item.required && (value?.value === undefined || value.value === ""))
                  throw new Error(`Responda ${text(item.code)}.`);
                if (item.evidence_required && !rows(value?.evidence_references).length)
                  throw new Error(`Seleccione evidencia para ${text(item.code)}.`);
              }
              Object.assign(extra, {
                template_id: Number(templateId),
                template_version: template.data.version,
                template_hash: template.data.source_hash,
                responses,
              });
            }
            if (spec.measurements) {
              if (!definition.data || !criteria.length)
                throw new Error("No hay criterios canónicos disponibles para esta ejecución.");
              for (const item of criteria)
                if (
                  item.mandatory &&
                  !measurements.some((row) => row.code === item.code && (row.value !== undefined || text(row.text)))
                )
                  throw new Error(`Complete el criterio ${text(item.code)}.`);
              extra.measurements = measurements;
              for (const step of procedureSteps)
                if (step.mandatory && !completedSteps.includes(text(step.code)))
                  throw new Error(`Confirme el paso completado ${text(step.code)}.`);
              extra.completed_step_codes = completedSteps;
            }
            return await submit({ ...body, ...extra });
          } catch (cause) {
            setError(cause instanceof Error ? cause.message : "Datos de completitud inválidos.");
            return null;
          }
        }}
      />
    </section>
  );
}

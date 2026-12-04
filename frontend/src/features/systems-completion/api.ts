export { useCommands, useRead, isRow, positiveId, query, rows, text, versionOf } from "../contracts-foundation/api";
export type { Row, Scope } from "../contracts-foundation/api";
export const projectRoot = (id: number) => `/api/v1/systems-completion/projects/${id}`;
export const profilesRoot = "/api/v1/systems-completion/admin/profiles";
export const permits = (actions: unknown, duty: string) =>
  Array.isArray(actions) && actions.some((value) => value === duty || value === `systems_completion.${duty}`);
import { isRow } from "../contracts-foundation/api";

export function minimalEvidence(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(minimalEvidence);
  if (!isRow(value)) return value;
  const fields =
    value.document_id && value.attachment_id
      ? ["document_id", "attachment_id", "source_hash"]
      : value.source_type && value.source_id
        ? ["source_type", "source_id", "source_version", "source_hash"]
        : value.target_kind
          ? ["target_kind", "target_id", "schedule_version_id", "external_id", "source_hash"]
          : Object.keys(value);
  return Object.fromEntries(
    fields
      .filter((key) => value[key] !== undefined && value[key] !== null)
      .map((key) => [key, minimalEvidence(value[key])])
  );
}

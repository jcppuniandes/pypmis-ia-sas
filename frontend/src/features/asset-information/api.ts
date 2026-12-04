import { apiFetch } from "../../api/client";
import { positiveId, versionOf, type Row } from "../contracts-foundation/api";

export { isRow, positiveId, query, rows, text, useCommands, useRead, versionOf } from "../contracts-foundation/api";
export type { Row, Scope } from "../contracts-foundation/api";
export const root = "/api/v1/asset-information";
export const projectRoot = (id: number) => `${root}/projects/${id}`;
export const permits = (actions: unknown, duty: string) =>
  Array.isArray(actions) && actions.some((value) => value === duty || value === `asset_information.${duty}`);
// Creation tokens belong to the selected antecedent, not to the new record.
// CMMS profile/package successors are explicitly new version-0 commands.
export async function creationVersion(token: string, base: string, path: string, body: Row) {
  let antecedent: string | undefined;
  if (path === "/operations-acceptances") {
    if (!positiveId(body.preparation_id)) throw new Error("Seleccione una preparación operacional válida.");
    antecedent = `/operations-acceptance-preparations/${body.preparation_id}`;
  } else if (path === "/candidates" && positiveId(body.successor_of_asset_id)) {
    antecedent = `/assets/${body.successor_of_asset_id}`;
  } else if (path === "/candidates" && positiveId(body.supersedes_candidate_id)) {
    antecedent = `/candidates/${body.supersedes_candidate_id}`;
  } else if (positiveId(body.supersedes_id) && !["/cmms-packages", "/admin/cmms-profiles"].includes(path)) {
    antecedent = `${path}/${body.supersedes_id}`;
  }
  if (!antecedent) return 0;
  const record = await apiFetch<Row>(base + antecedent, { token });
  const version = versionOf(record.version);
  if (!version) throw new Error("El antecedente no devuelve una versión vigente válida. Actualice la consulta.");
  return version;
}

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { workspaceContextApi } from "../workspace-context/api";
import type { MyWorkspace } from "../workspace-context/types";

export default function ScopeMenuEntry({ token, view }: { token: string; view: "scope-items" | "plan-items" }) {
  const [projects, setProjects] = useState<MyWorkspace[] | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    workspaceContextApi.list(token, { workspace_type: "PROJECT", status: "ACTIVE" }).then(
      (rows) => { if (active) setProjects(rows.filter(p => p.workspace_type === "PROJECT" && p.status === "ACTIVE")); },
      () => { if (active) setError(true); }
    );
    return () => { active = false; };
  }, [token]);
  return <section aria-label="Seleccionar proyecto de Alcance">
    <h2>{view === "scope-items" ? "Scope Items" : "Plan Items"}</h2>
    <p>Selecciona el espacio de proyecto autorizado para continuar.</p>
    {error ? <p role="alert">No se pudieron consultar tus proyectos. Vuelve a cargar para reintentar.</p>
      : projects === null ? <p role="status">Consultando proyectos…</p>
      : !projects.length ? <p>No tienes un espacio de proyecto activo asignado.</p>
      : <ul>{projects.map(p => <li key={p.workspace_id}><Link to={`/workspaces/${p.workspace_id}/scope-manager?view=${view}`}>{p.workspace_name} · {p.record_code}</Link></li>)}</ul>}
  </section>;
}

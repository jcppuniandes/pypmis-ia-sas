import { useState } from "react";
import { query, rows, text, useRead, type Scope } from "./api";

export function CalendarCompliance({ scope }: { scope: Scope }) {
  const [params, setParams] = useState<Record<string, string> | null>(null);
  const [offset, setOffset] = useState(0);
  const [detail, setDetail] = useState(false);
  const report = useRead(
    scope.token,
    scope.base,
    params ? query("/recurrence/calendar-compliance", { ...params, offset, limit: 40 }) : null,
    scope.revision
  );
  const data = report.data;
  return (
    <section className="progressPanel">
      <h3>Cumplimiento de obligaciones preventivas</h3>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          setOffset(0);
          setDetail(false);
          setParams(
            Object.fromEntries(["start", "end", "cutoff"].map((k) => [k, new Date(String(f.get(k))).toISOString()]))
          );
        }}
      >
        <label>
          Inicio del período
          <input type="datetime-local" name="start" required />
        </label>
        <label>
          Fin del período
          <input type="datetime-local" name="end" step="any" required />
        </label>
        <label>
          Fecha de corte
          <input type="datetime-local" name="cutoff" step="any" required />
        </label>
        <button>Consultar al corte</button>
      </form>
      {report.error && <p role="alert">{report.error}</p>}
      {data && (
        <>
          <p>
            Incluye fechas y umbrales exigibles aun sin orden. Excluye fechas futuras. Reglas con lecturas
            insuficientes: {Array.isArray(data.insufficient_rules) ? data.insufficient_rules.length : 0}.
          </p>
          <button onClick={() => setDetail(true)}>
            En plazo: {data.on_time_pct == null ? "N/A" : Number(data.on_time_pct).toFixed(1) + "%"}
          </button>
          <button onClick={() => setDetail(true)}>
            Ejecutadas: {data.executed_pct == null ? "N/A" : Number(data.executed_pct).toFixed(1) + "%"}
          </button>
          {detail && (
            <>
              <p>
                {text(data.denominator)} exigibles; {text(data.late)} tardías; {text(data.pending)} pendientes.
              </p>
              <ul>
                {rows(data).map((r, i) => (
                  <li key={i}>
                    {Array.isArray(r.key) ? String(r.key[0]) : ""}: {text(r.due_at)} — {text(r.state)}
                  </li>
                ))}
              </ul>
              {offset > 0 && <button onClick={() => setOffset(0)}>Volver al inicio</button>}
              {data.next_offset != null && (
                <button onClick={() => setOffset(Number(data.next_offset))}>Más obligaciones</button>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}

export default function CalendarRules({ scope }: { scope: Scope }) {
  const [after, setAfter] = useState("");
  const [id, setId] = useState("");
  const [cursor, setCursor] = useState("");
  const [selected, setSelected] = useState<number[]>([]);
  const [reason, setReason] = useState("");
  const [feedback, setFeedback] = useState("");
  const [cutoff, setCutoff] = useState("");
  const [basis, setBasis] = useState("calendar");
  const list = useRead(scope.token, scope.base, query("/recurrence/rules", { after }), scope.revision);
  const rule = rows(list.data).find((r) => text(r.id) === id);
  const version = Number(rule?.version);
  const path = "/recurrence/rules/" + id;
  const page = useRead(
    scope.token,
    scope.base,
    version === 2
      ? query(path + "/preview", {
          start: text(rule?.starts_at),
          end: text(rule?.ends_at),
          after: cursor,
          limit: 25,
        })
      : null,
    scope.revision
  );
  function reset(next: string) {
    setId(next);
    setCursor("");
    setSelected([]);
    setFeedback("");
    setReason("");
  }
  return (
    <section className="progressPanel" aria-label="Recurrencia preventiva">
      <h3>Recurrencia preventiva</h3>
      {scope.can("pm.prepare") && (
        <details>
          <summary>Preparar revisión</summary>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              const result = await scope.command(
                "/recurrence/rules",
                {
                  schedule_id: Number(f.get("schedule")),
                  series: f.get("series"),
                  ...(basis === "calendar"
                    ? { months: Number(f.get("months")) }
                    : { meter_id: Number(f.get("meter")), anchor: f.get("anchor"), step: f.get("step") }),
                  zone: f.get("zone"),
                  starts_at: new Date(String(f.get("start"))).toISOString(),
                  ends_at: new Date(String(f.get("end"))).toISOString(),
                  reason: f.get("reason"),
                },
                0
              );
              if (result) {
                setAfter("");
                reset(text(result.id));
              }
            }}
          >
            <label>
              Base de programación
              <select value={basis} onChange={(e) => setBasis(e.target.value)}>
                <option value="calendar">Calendario</option>
                <option value="meter">Contador</option>
              </select>
            </label>
            <label>
              ID de programación O4B aprobada
              <input name="schedule" type="number" min="1" required />
            </label>
            <label>
              Serie
              <input name="series" required />
            </label>
            {basis === "calendar" ? (
              <label>
                Intervalo en meses
                <input name="months" type="number" min="1" max="120" defaultValue="1" required />
              </label>
            ) : (
              <>
                <label>
                  ID de medidor
                  <input name="meter" type="number" min="1" required />
                </label>
                <label>
                  Lectura de referencia
                  <input name="anchor" inputMode="decimal" required />
                </label>
                <label>
                  Intervalo de contador
                  <input name="step" inputMode="decimal" required />
                </label>
              </>
            )}
            <label>
              Zona de la recurrencia
              <input name="zone" defaultValue="America/Bogota" required />
            </label>
            <label>
              Inicio de vigencia (hora del navegador)
              <input name="start" type="datetime-local" required />
            </label>
            <label>
              Fin de vigencia (hora del navegador)
              <input name="end" type="datetime-local" required />
            </label>
            <label>
              Motivo
              <input name="reason" minLength={8} required />
            </label>
            <button disabled={scope.busy}>Guardar borrador</button>
          </form>
        </details>
      )}
      {list.error && <p role="alert">{list.error}</p>}
      <label>
        Revisión
        <select value={id} onChange={(e) => reset(e.target.value)}>
          <option value="">Seleccione una revisión</option>
          {rows(list.data).map((r) => (
            <option key={text(r.id)} value={text(r.id)}>
              {text(r.series)} / rev. {text(r.revision)} / {Number(r.version) === 2 ? "Aprobada" : "Borrador"}
            </option>
          ))}
        </select>
      </label>
      {after && (
        <button
          onClick={() => {
            setAfter("");
            reset("");
          }}
        >
          Primera página de reglas
        </button>
      )}
      {list.data?.next_after != null && (
        <button
          onClick={() => {
            setAfter(text(list.data?.next_after));
            reset("");
          }}
        >
          Más reglas
        </button>
      )}
      {rule && (
        <>
          <p>
            Vigencia: {text(rule.starts_at)} a {text(rule.ends_at)}. Zona: {text(rule.zone)}.
          </p>
          {(scope.can("pm.approve") || scope.can("pm.prepare")) && (
            <label>
              Motivo de la decisión
              <input value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
          )}
          {version === 1 && scope.can("pm.approve") && (
            <button
              disabled={scope.busy || reason.trim().length < 8}
              onClick={() => scope.command(path + "/approve", { reason }, version)}
            >
              Aprobar revisión
            </button>
          )}
          {page.error && <p role="alert">{page.error}</p>}
          {version === 2 && (
            <>
              <p>La proyección no crea vencimientos ni órdenes.</p>
              {rows(page.data).map((r) => {
                const n = Number(r.ordinal);
                return (
                  <label key={n}>
                    <input
                      type="checkbox"
                      disabled={!scope.can("pm.prepare")}
                      checked={selected.includes(n)}
                      onChange={(e) =>
                        setSelected(e.target.checked ? [...selected, n] : selected.filter((x) => x !== n))
                      }
                    />
                    {text(r.local)}
                  </label>
                );
              })}
              {cursor && (
                <button
                  onClick={() => {
                    setCursor("");
                    setSelected([]);
                  }}
                >
                  Primera página de fechas
                </button>
              )}
              {page.data?.next_after != null && (
                <button
                  onClick={() => {
                    setCursor(text(page.data?.next_after));
                    setSelected([]);
                  }}
                >
                  Más fechas
                </button>
              )}
              {scope.can("pm.prepare") && (
                <button
                  disabled={scope.busy || !selected.length || reason.trim().length < 8}
                  onClick={async () => {
                    const r = await scope.command(path + "/materialize", { reason, ordinals: selected }, version);
                    if (r) {
                      const ids = rows(r).filter(i => i.occurrence_id != null).map(i => text(i.occurrence_id));
                      setFeedback(`Nuevas: ${r.new}; existentes: ${r.existing}; rechazadas: ${r.rejected}.` +
                        (ids.length ? " Para preparar una orden, use el ID de ocurrencia en Órdenes de trabajo: " + ids.join(", ") : ""));
                      setSelected([]);
                    }
                  }}
                >
                  Confirmar fechas seleccionadas
                </button>
              )}
              {scope.can("pm.prepare") && (
                <>
                  <label>
                    Corte de evaluación (hora del navegador)
                    <input type="datetime-local" value={cutoff} onChange={(e) => setCutoff(e.target.value)} />
                  </label>
                  <button
                    disabled={scope.busy || !selected.length || !cutoff || reason.trim().length < 8}
                    onClick={async () => {
                      const r = await scope.command(
                        path + "/evaluate",
                        { reason, ordinals: selected, cutoff: new Date(cutoff).toISOString() },
                        version
                      );
                      if (r)
                        setFeedback(
                          rows(r)
                            .map((i) => `#${i.ordinal}: ${i.state} (${i.due_id ?? i.reason})`)
                            .join("; ")
                        );
                    }}
                  >
                    Evaluar vencimientos
                  </button>
                </>
              )}
            </>
          )}
          {feedback && <p role="status">{feedback}</p>}
        </>
      )}
    </section>
  );
}

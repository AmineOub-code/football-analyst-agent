import type { Answer, Step } from "../types";

const TOOL_LABELS: Record<string, string> = {
  find_entity: "Recherche de nom",
  player_stats: "Stats joueur",
  team_results: "Résultats équipe",
  shot_map: "Carte des tirs",
  predict_xg: "Modèle xG",
  run_sql: "Requête SQL",
};

function args(a: Record<string, unknown>) {
  if (typeof a.query === "string") return <code className="sql">{a.query}</code>;
  return (
    <span className="args">
      {Object.entries(a)
        .filter(([, v]) => v !== null && v !== undefined && v !== "")
        .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`)
        .join(" · ")}
    </span>
  );
}

export function Trace({ steps, answer }: { steps: Step[]; answer?: Answer }) {
  return (
    <details className="trace">
      <summary>
        Étapes de l'agent
        {answer && (
          <span className="muted">
            {" "}· {(answer.latency_ms / 1000).toFixed(1)} s · {answer.input_tokens + answer.output_tokens} tokens
          </span>
        )}
      </summary>
      <ol>
        {steps.map((s, i) => {
          if (s.type === "tool")
            return (
              <li key={i} className={s.error ? "step error" : "step"}>
                <span className="badge tool">{TOOL_LABELS[s.name] ?? s.name}</span> {args(s.args)}
                <span className="ms">{s.latency_ms} ms</span>
                {s.error && <div className="neg small">{s.error}</div>}
              </li>
            );
          if (s.type === "verify")
            return (
              <li key={i} className="step">
                <span className={s.ok ? "badge ok" : "badge ko"}>Vérification</span>{" "}
                {s.checked.length === 0
                  ? "aucun chiffre"
                  : `${s.supported.length + s.derived.length}/${s.checked.length} chiffres sourcés`}
                {s.unsupported.length > 0 && <span className="neg"> · non sourcés : {s.unsupported.join(", ")}</span>}
              </li>
            );
          return (
            <li key={i} className="step">
              <span className="badge llm">LLM</span>{" "}
              {s.tool_calls.length ? `décide d'appeler ${s.tool_calls.map((c) => c.name).join(", ")}` : "rédige la réponse"}
              <span className="ms">{s.latency_ms} ms</span>
            </li>
          );
        })}
      </ol>
    </details>
  );
}

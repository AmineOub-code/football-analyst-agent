import { useState } from "react";
import { predictXg } from "../api";
import type { Shot, ShotMapData } from "../types";

// Repère StatsBomb : terrain 120 x 80 yards, but attaqué en x = 120.
// Affichage : demi-terrain vertical, but en haut. svgX = y, svgY = 120 - x.
const toSvg = (x: number, y: number) => ({ cx: y, cy: 120 - x });
const radius = (xg: number) => 0.7 + 2.4 * Math.sqrt(Math.max(xg, 0));

function Pitch({ children, onClick }: { children?: React.ReactNode; onClick?: (x: number, y: number) => void }) {
  const handleClick = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!onClick) return;
    const svg = e.currentTarget;
    const pt = svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const p = pt.matrixTransform(svg.getScreenCTM()!.inverse());
    if (p.x < 0 || p.x > 80 || p.y < 0 || p.y > 60) return;
    onClick(120 - p.y, p.x);
  };
  return (
    <svg viewBox="-2 -4 84 66" className="pitch" onClick={handleClick} role="img" aria-label="Demi-terrain">
      <rect x="0" y="0" width="80" height="60" className="pitch-grass" />
      <g className="pitch-lines">
        <rect x="0" y="0" width="80" height="60" />
        <rect x="18" y="0" width="44" height="18" />
        <rect x="30" y="0" width="20" height="6" />
        <rect x="36" y="-2" width="8" height="2" className="goal" />
        <circle cx="40" cy="12" r="0.35" className="spot" />
        <path d="M 32 18 A 10 10 0 0 0 48 18" />
        <path d="M 30 60 A 10 10 0 0 1 50 60" />
      </g>
      {children}
    </svg>
  );
}

function ShotDots({ shots, onHover }: { shots: Shot[]; onHover: (s: Shot | null) => void }) {
  // Les buts sont dessinés en dernier pour rester visibles.
  const ordered = [...shots].sort((a, b) => Number(a.is_goal) - Number(b.is_goal));
  return (
    <g>
      {ordered.map((s, i) => {
        const { cx, cy } = toSvg(s.x, s.y);
        if (cy > 60) return null;
        return (
          <circle
            key={i}
            cx={cx}
            cy={cy}
            r={radius(s.statsbomb_xg)}
            className={s.is_goal ? "shot goal-shot" : "shot miss-shot"}
            onMouseEnter={() => onHover(s)}
            onMouseLeave={() => onHover(null)}
          />
        );
      })}
    </g>
  );
}

const BODY_PARTS: Record<string, string> = {
  Head: "tête",
  "Right Foot": "pied droit",
  "Left Foot": "pied gauche",
  Other: "autre",
};

const fmt = (n: number, d = 2) => n.toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });

export function ShotMap({ data }: { data: ShotMapData }) {
  const [hover, setHover] = useState<Shot | null>(null);
  const s = data.summary;
  const diff = s.goals_minus_xg;
  return (
    <div className="card">
      <div className="card-head">
        <h3>{data.title}</h3>
        <span className="muted">Carte des tirs</span>
      </div>
      <div className="kpis">
        <div><strong>{s.shots}</strong><span>tirs</span></div>
        <div><strong>{s.goals}</strong><span>buts</span></div>
        <div><strong>{fmt(s.xg_statsbomb)}</strong><span>xG StatsBomb</span></div>
        <div><strong>{fmt(s.xg_model)}</strong><span>xG modèle</span></div>
        <div>
          <strong className={diff >= 0 ? "pos" : "neg"}>{diff >= 0 ? "+" : ""}{fmt(diff)}</strong>
          <span>buts − xG</span>
        </div>
      </div>
      <Pitch>
        <ShotDots shots={data.shots} onHover={setHover} />
      </Pitch>
      <div className="tooltip-line">
        {hover ? (
          <>
            <strong>{hover.player}</strong> · {hover.minute}e contre {hover.opponent} ({hover.match_date}) ·{" "}
            {hover.is_goal ? "but" : "raté"} · xG {fmt(hover.statsbomb_xg)} · {BODY_PARTS[hover.body_part] ?? hover.body_part}
            {hover.shot_type === "Penalty" ? " · penalty" : ""}
          </>
        ) : (
          <span className="muted">Survolez un tir. Taille du point = xG ; point plein = but.</span>
        )}
      </div>
      {data.other_matching_players?.length ? (
        <p className="muted small">Autres joueurs du même nom : {data.other_matching_players.join(", ")}.</p>
      ) : null}
    </div>
  );
}

export function XgExplorer() {
  const [point, setPoint] = useState<{ x: number; y: number } | null>(null);
  const [bodyPart, setBodyPart] = useState("Right Foot");
  const [result, setResult] = useState<{ xg: number; distance_yards: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const evaluate = async (x: number, y: number, part = bodyPart) => {
    setPoint({ x, y });
    setError(null);
    try {
      setResult(await predictXg(x, y, part));
    } catch {
      setError("API indisponible.");
    }
  };

  return (
    <div className="card">
      <div className="card-head">
        <h3>Simulateur de xG</h3>
        <div className="toggle">
          {[["Right Foot", "Pied"], ["Head", "Tête"]].map(([v, label]) => (
            <button
              key={v}
              className={bodyPart === v ? "active" : ""}
              onClick={() => {
                setBodyPart(v);
                if (point) evaluate(point.x, point.y, v);
              }}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="muted small">Cliquez sur le terrain : le modèle estime la probabilité de marquer depuis ce point.</p>
      <Pitch onClick={(x, y) => evaluate(x, y)}>
        {point && (
          <circle {...toSvg(point.x, point.y)} r={result ? radius(result.xg) : 1} className="shot probe" />
        )}
      </Pitch>
      <div className="tooltip-line">
        {error ? (
          <span className="neg">{error}</span>
        ) : result ? (
          <>
            xG estimé : <strong>{fmt(result.xg, 3)}</strong> · distance {fmt(result.distance_yards, 1)} yards
          </>
        ) : (
          <span className="muted">Aucun tir simulé.</span>
        )}
      </div>
    </div>
  );
}

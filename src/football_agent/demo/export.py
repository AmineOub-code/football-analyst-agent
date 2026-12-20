"""Exporte les données de la démo navigateur : `demo/football-agent-data.js`.

La démo tourne sans serveur (le portfolio interdit toute requête réseau) : les données sont donc
livrées dans un fichier JavaScript qui définit `window.FA_DATA`. Ce sont les mêmes vues DuckDB que
celles des outils de l'agent (v_player_stats, v_team_matches, v_shots), compactées :

- stats joueurs par compétition : lignes de v_player_stats, telles quelles ;
- matchs et résultats par équipe : lignes de v_team_matches (xG à 2 décimales, comme la vue) ;
- tous les tirs : x, y, but, partie du corps, type, xG StatsBomb et xG de notre modèle (×100 000) ;
- une grille de xG calculée avec le modèle servi (`models/xg_model.joblib`), pour le simulateur :
  attaque vers x = 120, pas de 2 yards sur x ∈ [60, 120] et y ∈ [0, 80], pour 3 parties du corps
  et 0, 1 ou 2 défenseurs dans le cône. Entrées fixées : tir dans le jeu (« Open Play »), jeu
  normal, technique normale, sans pression, pas de face-à-face, ni centre ni passe en profondeur,
  pas de freeze frame (les autres variables prennent les valeurs par défaut du modèle).
  Le penalty utilise le taux observé, comme l'outil `predict_xg`.

Usage : python -m football_agent.demo.export [--out demo/football-agent-data.js]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

from football_agent.config import COMPETITIONS, ROOT
from football_agent.data.build import freeze_frame_features, shot_geometry
from football_agent.data.quality import connect_readonly
from football_agent.ml.features import prepare

GRID = {"x0": 60, "x1": 120, "y0": 0, "y1": 80, "step": 2}
BODIES = ["Right Foot", "Left Foot", "Head"]
DEFENDERS = [0, 1, 2]
XG_SCALE = 100_000  # xG des tirs stockés en entiers (5 décimales)

PSTATS_COLS = [
    "matches", "starts", "minutes", "goals", "penalty_goals", "assists", "shots",
    "xg_statsbomb", "xg_model", "npxg_statsbomb", "key_passes", "passes", "passes_completed",
]  # fmt: skip


def _idx(values: list[str]) -> dict[str, int]:
    return {v: i for i, v in enumerate(values)}


def _num(v: Any) -> Any:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float):
        return int(v) if v.is_integer() else round(v, 3)
    return v


def xg_grid(model_bundle: dict[str, Any]) -> dict[str, Any]:
    """xG du modèle servi sur une grille (valeurs ×1000, entiers)."""
    xs = list(range(GRID["x0"], GRID["x1"] + 1, GRID["step"]))
    ys = list(range(GRID["y0"], GRID["y1"] + 1, GRID["step"]))
    rows = []
    for body in BODIES:
        for n_def in DEFENDERS:
            for y in ys:
                for x in xs:
                    # x = 120 est sur la ligne de but : on décale d'un dixième pour garder un angle défini
                    dist, angle = shot_geometry(min(x, 119.9), y)
                    rows.append(
                        {
                            "distance": dist,
                            "angle": angle,
                            "body_part": body,
                            "shot_type": "Open Play",
                            "play_pattern": "Regular Play",
                            "technique": "Normal",
                            "first_time": False,
                            "one_on_one": False,
                            "under_pressure": False,
                            "assist_cross": False,
                            "assist_through_ball": False,
                            **freeze_frame_features(x, y, None),
                            "n_def_in_cone": n_def,
                        }
                    )
    proba = model_bundle["model"].predict_proba(prepare(pd.DataFrame(rows)))[:, 1]
    n = len(xs) * len(ys)
    values = {}
    for k, (body, n_def) in enumerate((b, d) for b in BODIES for d in DEFENDERS):
        values[f"{body}|{n_def}"] = [int(round(1000 * p)) for p in proba[k * n : (k + 1) * n]]
    return {
        **GRID,
        "nx": len(xs),
        "ny": len(ys),
        "scale": 1000,
        "bodies": BODIES,
        "defenders": DEFENDERS,
        "values": values,
        "penalty": round(float(model_bundle["penalty_rate"]), 3),
        "model": model_bundle["name"],
        "fixed": "Open Play, sans pression, sans face-à-face, sans freeze frame",
    }


def build_payload(db_path: Path, model_path: Path) -> dict[str, Any]:
    import joblib

    con = connect_readonly(db_path)
    q = lambda sql: con.execute(sql).df()  # noqa: E731

    comps = [label for _, _, label in COMPETITIONS]
    comp_i = _idx(comps)

    # équipes des matchs d'abord (ce sont elles que l'outil team_results résout), puis les éventuels libellés
    # propres à v_player_stats (ex. « Marseille » côté joueurs, « Olympique de Marseille » côté matchs)
    teams = sorted(set(q("SELECT home_team AS t FROM matches UNION SELECT away_team FROM matches")["t"]))
    n_match_teams = len(teams)
    teams += sorted(set(q("SELECT DISTINCT team FROM v_player_stats")["team"]) - set(teams))
    team_i = _idx(teams)

    players = q(
        "SELECT p.player_id, p.display_name, p.player_name, COALESCE(SUM(a.minutes), 0) AS minutes "
        "FROM players p LEFT JOIN appearances a USING (player_id) GROUP BY ALL ORDER BY p.player_id"
    )
    player_i = {int(pid): i for i, pid in enumerate(players["player_id"])}

    matches = q("SELECT * FROM matches ORDER BY match_date, match_id")
    match_i = {int(mid): i for i, mid in enumerate(matches["match_id"])}

    pstats = q("SELECT * FROM v_player_stats ORDER BY player_id, competition_label")
    team_matches = q("SELECT * FROM v_team_matches ORDER BY match_date, match_id, team")
    shots = q("SELECT * FROM v_shots ORDER BY match_date, match_id, period, minute")

    body_codes = sorted(shots["body_part"].dropna().unique().tolist())
    type_codes = sorted(shots["shot_type"].dropna().unique().tolist())
    stage_codes = sorted(matches["stage"].dropna().unique().tolist())

    payload: dict[str, Any] = {
        "version": 1,
        "generated": dt.date.today().isoformat(),
        "source": "StatsBomb Open Data",
        "comps": comps,
        "teams": teams,
        "nMatchTeams": n_match_teams,  # teams[:nMatchTeams] : équipes résolues par team_results
        "stages": stage_codes,
        "players": [[r.display_name, r.player_name, int(r.minutes)] for r in players.itertuples(index=False)],
        "matches": [
            [
                comp_i[r.competition_label],
                str(r.match_date)[:10],
                stage_codes.index(r.stage),
                team_i[r.home_team],
                team_i[r.away_team],
                int(r.home_score),
                int(r.away_score),
            ]
            for r in matches.itertuples(index=False)
        ],
        "pstatsCols": ["player", "team", "comp", *PSTATS_COLS],
        "pstats": [
            [player_i[int(r["player_id"])], team_i[r["team"]], comp_i[r["competition_label"]]]
            + [_num(r[c]) for c in PSTATS_COLS]
            for r in pstats.to_dict(orient="records")
        ],
        # [match, équipe, adversaire, domicile ? 1 : 0, buts pour, buts contre, V/N/D, xG pour ×100, xG contre ×100]
        "teamMatches": [
            [
                match_i[int(r.match_id)],
                team_i[r.team],
                team_i[r.opponent],
                1 if r.venue == "domicile" else 0,
                int(r.goals_for),
                int(r.goals_against),
                r.result,
                int(round(100 * float(r.xg_for))),
                int(round(100 * float(r.xg_against))),
            ]
            for r in team_matches.itertuples(index=False)
        ],
        "bodyParts": body_codes,
        "shotTypes": type_codes,
        "xgScale": XG_SCALE,
        # tirs en colonnes : un tableau par champ, même ordre partout
        "shots": {
            "m": [match_i[int(v)] for v in shots["match_id"]],
            "t": [team_i[v] for v in shots["team"]],
            "o": [team_i[v] for v in shots["opponent"]],
            "p": [player_i[int(v)] for v in shots["player_id"]],
            "min": [int(v) for v in shots["minute"]],
            "x": [round(float(v), 3) for v in shots["x"]],
            "y": [round(float(v), 3) for v in shots["y"]],
            "g": [int(bool(v)) for v in shots["is_goal"]],
            "b": [body_codes.index(v) if v in body_codes else -1 for v in shots["body_part"]],
            "s": [type_codes.index(v) if v in type_codes else -1 for v in shots["shot_type"]],
            "sb": [int(round(XG_SCALE * float(v))) for v in shots["statsbomb_xg"].fillna(0)],
            "xm": [int(round(XG_SCALE * float(v))) for v in shots["xg_model"].fillna(0)],
            # valeurs affichées par l'outil (arrondi Python à 3 décimales), ×1000
            "sb3": [int(round(1000 * round(float(v), 3))) for v in shots["statsbomb_xg"].fillna(0)],
            "xm3": [int(round(1000 * round(float(v), 3))) for v in shots["xg_model"].fillna(0)],
        },
        "xgGrid": xg_grid(joblib.load(model_path)),
    }
    con.close()
    return payload


def write_js(payload: dict[str, Any], out: Path) -> int:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    js = (
        "/* Données de la démo Football Analyst Agent : StatsBomb Open Data, générées par\n"
        "   python -m football_agent.demo.export (ne pas éditer à la main). */\n"
        "(function (root) {\n"
        "  var data = " + body + ";\n"
        "  if (typeof module !== 'undefined' && module.exports) module.exports = data; else root.FA_DATA = data;\n"
        "})(typeof window !== 'undefined' ? window : globalThis);\n"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(js, encoding="utf-8")
    return len(js.encode("utf-8"))


def main() -> None:
    from football_agent.config import get_settings

    s = get_settings()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "demo" / "football-agent-data.js")
    args = parser.parse_args()
    size = write_js(build_payload(s.db_path, s.model_path), args.out)
    print(f"{args.out} : {size / 1024:.0f} Ko")


if __name__ == "__main__":
    main()

"""Transforme les JSON StatsBomb en base DuckDB analytique.

Tables : matches, players, appearances, events, shots.
Vues pour l'agent : v_shots, v_player_stats, v_team_matches.
Usage : python -m football_agent.data.build
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from football_agent.config import COMPETITIONS, get_settings

log = logging.getLogger(__name__)

LABELS = {(c, s): label for c, s, label in COMPETITIONS}
GOAL_X, GOAL_Y = 120.0, 40.0  # centre du but attaqué (repère StatsBomb : terrain 120 x 80)
POST_LEFT, POST_RIGHT = (120.0, 36.0), (120.0, 44.0)


def _name(obj: dict | None) -> str | None:
    return obj.get("name") if isinstance(obj, dict) else None


def _clock(txt: str | None) -> float | None:
    if not txt:
        return None
    mm, ss = txt.split(":")
    return int(mm) + int(ss) / 60


# ---------------------------------------------------------------- géométrie des tirs


def shot_geometry(x: float, y: float) -> tuple[float, float]:
    """Distance (en yards) au centre du but et angle d'ouverture du but (en radians)."""
    dist = math.hypot(GOAL_X - x, GOAL_Y - y)
    a = math.atan2(POST_LEFT[1] - y, POST_LEFT[0] - x)
    b = math.atan2(POST_RIGHT[1] - y, POST_RIGHT[0] - x)
    angle = abs(b - a)
    if angle > math.pi:
        angle = 2 * math.pi - angle
    return dist, angle


def _in_triangle(p: tuple[float, float], a, b, c) -> bool:
    def sign(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])

    d1, d2, d3 = sign(p, a, b), sign(p, b, c), sign(p, c, a)
    has_neg = d1 < 0 or d2 < 0 or d3 < 0
    has_pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (has_neg and has_pos)


def freeze_frame_features(x: float, y: float, frame: list[dict] | None) -> dict[str, Any]:
    """Résume la position des joueurs au moment du tir (freeze frame StatsBomb)."""
    out: dict[str, Any] = {
        "ff_available": frame is not None,
        "n_def_in_cone": None,
        "n_opp_within_5": None,
        "gk_dist_to_goal": None,
        "gk_in_cone": None,
    }
    if not frame:
        return out
    opps = [f for f in frame if not f.get("teammate")]
    gk = [f for f in opps if _name(f.get("position")) == "Goalkeeper"]
    field = [f for f in opps if f not in gk]
    shooter = (x, y)
    out["n_def_in_cone"] = sum(_in_triangle(tuple(f["location"][:2]), shooter, POST_LEFT, POST_RIGHT) for f in field)
    out["n_opp_within_5"] = sum(math.dist(f["location"][:2], shooter) <= 5 for f in opps)
    if gk:
        g = gk[0]["location"][:2]
        out["gk_dist_to_goal"] = math.dist(g, (GOAL_X, GOAL_Y))
        out["gk_in_cone"] = _in_triangle(tuple(g), shooter, POST_LEFT, POST_RIGHT)
    return out


# ---------------------------------------------------------------- lecture des fichiers


def load_matches(raw: Path) -> pd.DataFrame:
    rows = []
    for comp_id, season_id, label in COMPETITIONS:
        for m in json.loads((raw / "matches" / f"{comp_id}_{season_id}.json").read_text(encoding="utf-8")):
            ht, at = m["home_team"], m["away_team"]
            rows.append(
                {
                    "match_id": m["match_id"],
                    "competition": m["competition"]["competition_name"],
                    "season": m["season"]["season_name"],
                    "competition_label": label,
                    "match_date": pd.to_datetime(m["match_date"]).date(),
                    "stage": _name(m.get("competition_stage")),
                    "match_week": m.get("match_week"),
                    "home_team": ht["home_team_name"],
                    "away_team": at["away_team_name"],
                    "home_score": m["home_score"],
                    "away_score": m["away_score"],
                    "stadium": _name(m.get("stadium")),
                    "referee": _name(m.get("referee")),
                    "home_manager": ", ".join(x.get("nickname") or x["name"] for x in ht.get("managers") or []) or None,
                    "away_manager": ", ".join(x.get("nickname") or x["name"] for x in at.get("managers") or []) or None,
                }
            )
    return pd.DataFrame(rows)


def _match_end_minutes(events: list[dict]) -> float:
    regular = [e for e in events if e["period"] <= 4]
    last = max(regular, key=lambda e: (e["period"], e["minute"], e["second"]))
    return last["minute"] + last["second"] / 60


def load_match(raw: Path, match_id: int) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    events = json.loads((raw / "events" / f"{match_id}.json").read_text(encoding="utf-8"))
    lineups = json.loads((raw / "lineups" / f"{match_id}.json").read_text(encoding="utf-8"))
    end = _match_end_minutes(events)

    players, apps = [], []
    for team in lineups:
        for p in team["lineup"]:
            players.append(
                {
                    "player_id": p["player_id"],
                    "player_name": p["player_name"],
                    "nickname": p.get("player_nickname"),
                    "country": _name(p.get("country")),
                }
            )
            if not p["positions"]:
                continue
            minutes = 0.0
            for pos in p["positions"]:
                if (pos.get("from_period") or 0) >= 5:
                    continue
                start = _clock(pos["from"]) or 0.0
                stop = _clock(pos["to"]) if pos["to"] else end
                minutes += max(0.0, (stop or end) - start)
            apps.append(
                {
                    "match_id": match_id,
                    "team": team["team_name"],
                    "player_id": p["player_id"],
                    "started": p["positions"][0]["start_reason"] == "Starting XI",
                    "position": p["positions"][0]["position"],
                    "minutes": round(min(minutes, end), 1),
                }
            )

    ev_rows, shot_rows = [], []
    for e in events:
        etype = e["type"]["name"]
        loc = e.get("location") or [None, None]
        pas = e.get("pass") or {}
        row = {
            "event_id": e["id"],
            "match_id": match_id,
            "idx": e["index"],
            "period": e["period"],
            "minute": e["minute"],
            "second": e["second"],
            "type": etype,
            "team": _name(e.get("team")),
            "player_id": (e.get("player") or {}).get("id"),
            "position": _name(e.get("position")),
            "x": loc[0],
            "y": loc[1],
            "play_pattern": _name(e.get("play_pattern")),
            "under_pressure": bool(e.get("under_pressure", False)),
            "possession": e.get("possession"),
            "possession_team": _name(e.get("possession_team")),
            "pass_end_x": (pas.get("end_location") or [None, None])[0],
            "pass_end_y": (pas.get("end_location") or [None, None])[1],
            "pass_recipient_id": (pas.get("recipient") or {}).get("id"),
            "pass_outcome": _name(pas.get("outcome")),  # NULL = passe réussie
            "pass_type": _name(pas.get("type")),
            "pass_goal_assist": bool(pas.get("goal_assist", False)),
            "pass_shot_assist": bool(pas.get("shot_assist", False)),
            "pass_cross": bool(pas.get("cross", False)),
            "pass_through_ball": bool(pas.get("through_ball", False)),
        }
        ev_rows.append(row)
        if etype == "Shot":
            s = e["shot"]
            x, y = loc[0], loc[1]
            dist, angle = shot_geometry(x, y)
            end_loc = s.get("end_location") or [None, None, None]
            shot_rows.append(
                {
                    "event_id": e["id"],
                    "match_id": match_id,
                    "period": e["period"],
                    "minute": e["minute"],
                    "second": e["second"],
                    "team": row["team"],
                    "player_id": row["player_id"],
                    "x": x,
                    "y": y,
                    "end_x": end_loc[0],
                    "end_y": end_loc[1],
                    "outcome": _name(s.get("outcome")),
                    "is_goal": _name(s.get("outcome")) == "Goal",
                    "body_part": _name(s.get("body_part")),
                    "technique": _name(s.get("technique")),
                    "shot_type": _name(s.get("type")),
                    "play_pattern": row["play_pattern"],
                    "first_time": bool(s.get("first_time", False)),
                    "one_on_one": bool(s.get("one_on_one", False)),
                    "under_pressure": row["under_pressure"],
                    "key_pass_id": s.get("key_pass_id"),
                    "distance": dist,
                    "angle": angle,
                    "statsbomb_xg": s.get("statsbomb_xg"),
                    **freeze_frame_features(x, y, s.get("freeze_frame")),
                }
            )
    return ev_rows, shot_rows, players, apps


# ---------------------------------------------------------------- vues


VIEWS = """
CREATE OR REPLACE VIEW v_shots AS
SELECT s.event_id, s.match_id, m.competition_label, m.match_date,
       s.team, CASE WHEN s.team = m.home_team THEN m.away_team ELSE m.home_team END AS opponent,
       p.display_name AS player, s.player_id, s.period, s.minute, s.x, s.y, s.end_x, s.end_y,
       s.outcome, s.is_goal, s.body_part, s.technique, s.shot_type, s.play_pattern,
       s.first_time, s.one_on_one, s.under_pressure, s.distance, s.angle,
       s.n_def_in_cone, s.gk_dist_to_goal, s.statsbomb_xg, s.xg_model,
       kp.pass_type AS assist_pass_type, kp.pass_cross AS assist_cross, kp.pass_through_ball AS assist_through_ball,
       pk.display_name AS assist_player
FROM shots s
JOIN matches m USING (match_id)
LEFT JOIN players p ON p.player_id = s.player_id
LEFT JOIN events kp ON kp.event_id = s.key_pass_id
LEFT JOIN players pk ON pk.player_id = kp.player_id
WHERE s.period <= 4;

CREATE OR REPLACE VIEW v_player_stats AS
WITH apps AS (
    SELECT a.player_id, a.team, m.competition_label,
           COUNT(*)::INT AS matches, SUM(a.started::INT)::INT AS starts, ROUND(SUM(a.minutes))::INT AS minutes
    FROM appearances a JOIN matches m USING (match_id)
    WHERE a.minutes > 0
    GROUP BY ALL
), sh AS (
    SELECT player_id, team, competition_label,
           COUNT(*) AS shots,
           SUM(is_goal::INT) AS goals,
           SUM((is_goal AND shot_type = 'Penalty')::INT) AS penalty_goals,
           SUM((shot_type = 'Penalty')::INT) AS penalties_taken,
           ROUND(SUM(statsbomb_xg), 2) AS xg_statsbomb,
           ROUND(SUM(xg_model), 2) AS xg_model,
           ROUND(SUM(CASE WHEN shot_type <> 'Penalty' THEN statsbomb_xg ELSE 0 END), 2) AS npxg_statsbomb
    FROM v_shots GROUP BY ALL
), ps AS (
    SELECT e.player_id, e.team, m.competition_label,
           SUM(e.pass_goal_assist::INT) AS assists,
           SUM((e.pass_goal_assist OR e.pass_shot_assist)::INT) AS key_passes,
           COUNT(*) AS passes,
           SUM((e.pass_outcome IS NULL)::INT) AS passes_completed
    FROM events e JOIN matches m USING (match_id)
    WHERE e.type = 'Pass' AND e.period <= 4
    GROUP BY ALL
)
SELECT p.display_name AS player, apps.player_id, apps.team, apps.competition_label,
       apps.matches, apps.starts, apps.minutes,
       COALESCE(sh.goals, 0)::INT AS goals, COALESCE(sh.penalty_goals, 0)::INT AS penalty_goals,
       COALESCE(ps.assists, 0)::INT AS assists, COALESCE(sh.shots, 0)::INT AS shots,
       COALESCE(sh.xg_statsbomb, 0) AS xg_statsbomb, COALESCE(sh.xg_model, 0) AS xg_model,
       COALESCE(sh.npxg_statsbomb, 0) AS npxg_statsbomb,
       COALESCE(ps.key_passes, 0)::INT AS key_passes,
       COALESCE(ps.passes, 0)::INT AS passes, COALESCE(ps.passes_completed, 0)::INT AS passes_completed
FROM apps
JOIN players p USING (player_id)
LEFT JOIN sh USING (player_id, team, competition_label)
LEFT JOIN ps USING (player_id, team, competition_label);

CREATE OR REPLACE VIEW v_team_matches AS
WITH sides AS (
    SELECT match_id, competition_label, match_date, stage, home_team AS team, away_team AS opponent,
           'domicile' AS venue, home_score AS goals_for, away_score AS goals_against FROM matches
    UNION ALL
    SELECT match_id, competition_label, match_date, stage, away_team, home_team,
           'extérieur', away_score, home_score FROM matches
), xg AS (
    SELECT match_id, team, ROUND(SUM(statsbomb_xg), 2) AS xg FROM v_shots GROUP BY ALL
)
SELECT s.*, CASE WHEN goals_for > goals_against THEN 'V' WHEN goals_for = goals_against THEN 'N' ELSE 'D' END
       AS result,
       COALESCE(xf.xg, 0) AS xg_for, COALESCE(xa.xg, 0) AS xg_against
FROM sides s
LEFT JOIN xg xf ON xf.match_id = s.match_id AND xf.team = s.team
LEFT JOIN xg xa ON xa.match_id = s.match_id AND xa.team = s.opponent;
"""


def build(db_path: Path | None = None, raw_dir: Path | None = None) -> dict[str, int]:
    s = get_settings()
    raw = raw_dir or s.data_dir / "raw"
    db = db_path or s.db_path
    db.parent.mkdir(parents=True, exist_ok=True)

    matches = load_matches(raw)
    all_ev, all_shots, all_players, all_apps = [], [], [], []
    for mid in matches["match_id"]:
        ev, sh, pl, ap = load_match(raw, int(mid))
        all_ev += ev
        all_shots += sh
        all_players += pl
        all_apps += ap

    players = (
        pd.DataFrame(all_players)
        .sort_values("nickname", na_position="last")
        .drop_duplicates("player_id")
        .assign(display_name=lambda d: d["nickname"].fillna(d["player_name"]))
    )
    events = pd.DataFrame(all_ev)
    shots = pd.DataFrame(all_shots)
    shots["xg_model"] = float("nan")
    apps = pd.DataFrame(all_apps)

    tmp = db.with_suffix(".tmp.duckdb")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    for name, df in {
        "matches": matches,
        "players": players,
        "appearances": apps,
        "events": events,
        "shots": shots,
    }.items():
        con.register("df", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM df")
        con.unregister("df")
    con.execute("ALTER TABLE shots ALTER xg_model TYPE DOUBLE")
    con.execute(VIEWS)
    counts = {
        t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ("matches", "players", "appearances", "events", "shots")
    }
    con.close()
    tmp.replace(db)
    log.info("base construite : %s", counts)
    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    counts = build()
    from football_agent.data.quality import run_checks

    problems = run_checks()
    print(json.dumps(counts, indent=2))
    if problems:
        print("Contrôles qualité en échec :")
        for p in problems:
            print(" -", p)
        raise SystemExit(1)
    print("Contrôles qualité : OK")


if __name__ == "__main__":
    main()

"""Génère un petit jeu de données au format StatsBomb pour tester tout le pipeline sans téléchargement."""

from __future__ import annotations

import json
import math
import random
import uuid
from pathlib import Path

from football_agent.config import COMPETITIONS

TEAMS = {
    (7, 108): [
        ("Paris Saint-Germain", "Olympique de Marseille"),
        ("Paris Saint-Germain", "Lens"),
        ("Monaco", "Paris Saint-Germain"),
    ],
    (7, 235): [
        ("Paris Saint-Germain", "Olympique de Marseille"),
        ("Lorient", "Paris Saint-Germain"),
        ("Paris Saint-Germain", "Nice"),
    ],
    (43, 106): [("Argentina", "France"), ("Morocco", "Spain"), ("France", "England")],
    (55, 282): [("Spain", "England"), ("France", "Portugal"), ("Germany", "Spain")],
}
PLAYERS = {
    "Paris Saint-Germain": [
        (1, "Lionel Andrés Messi Cuccittini", "Lionel Messi"),
        (2, "Kylian Mbappé Lottin", "Kylian Mbappé"),
        (3, "Achraf Hakimi Mouh", "Achraf Hakimi"),
    ],
    "France": [
        (2, "Kylian Mbappé Lottin", "Kylian Mbappé"),
        (10, "Antoine Griezmann", None),
        (11, "Ousmane Dembélé", None),
    ],
    "Argentina": [
        (1, "Lionel Andrés Messi Cuccittini", "Lionel Messi"),
        (12, "Julián Álvarez", None),
        (13, "Ángel Fabián Di María Hernández", "Ángel Di María"),
    ],
}


def _players(team: str) -> list[tuple[int, str, str | None]]:
    if team in PLAYERS:
        return PLAYERS[team]
    base = 1000 + 10 * (abs(hash(team)) % 500)
    return [(base + i, f"{team} Joueur {i}", None) for i in range(3)]


def _ev(idx: int, minute: int, etype: str, team: str, player: tuple | None, loc=None, **extra) -> dict:
    e = {
        "id": str(uuid.UUID(int=random.getrandbits(128))),
        "index": idx,
        "period": 1 if minute < 45 else 2,
        "timestamp": "00:00:00.000",
        "minute": minute,
        "second": idx % 60,
        "type": {"name": etype},
        "possession": idx,
        "possession_team": {"name": team},
        "play_pattern": {"name": "Regular Play"},
        "team": {"name": team},
    }
    if player:
        e["player"] = {"id": player[0], "name": player[1]}
        e["position"] = {"name": "Center Forward"}
    if loc:
        e["location"] = loc
    e.update(extra)
    return e


def make_match(match_id: int, home: str, away: str, rng: random.Random) -> tuple[dict, list, list, dict]:
    events, idx = [], 1
    score = {home: 0, away: 0}
    for team in (home, away):
        opp = away if team == home else home
        squad = _players(team)
        for _ in range(rng.randint(14, 22)):
            minute = rng.randint(1, 89)
            x, y = rng.uniform(88, 118), rng.uniform(18, 62)
            dist = math.hypot(120 - x, 40 - y)
            head = rng.random() < 0.15
            xg = 1 / (1 + math.exp(0.28 * dist - 1.4 + (0.9 if head else 0)))
            goal = rng.random() < xg
            shooter, assister = rng.sample(squad, 2)
            pass_ev = _ev(
                idx,
                minute,
                "Pass",
                team,
                assister,
                [x - 12, y],
                **{
                    "pass": {
                        "end_location": [x, y],
                        "recipient": {"id": shooter[0], "name": shooter[1]},
                        "goal_assist": goal,
                        "shot_assist": not goal,
                        "cross": rng.random() < 0.3,
                    }
                },
            )
            idx += 1
            frame = [
                {
                    "location": [rng.uniform(x, 120), rng.uniform(30, 50)],
                    "player": {"id": 9000, "name": "D"},
                    "position": {"name": "Center Back"},
                    "teammate": False,
                },
                {
                    "location": [rng.uniform(116, 120), rng.uniform(37, 43)],
                    "player": {"id": 9001, "name": "G"},
                    "position": {"name": "Goalkeeper"},
                    "teammate": False,
                },
            ]
            shot = _ev(
                idx,
                minute,
                "Shot",
                team,
                shooter,
                [x, y],
                shot={
                    "statsbomb_xg": round(xg, 4),
                    "end_location": [120, 40, 1],
                    "key_pass_id": pass_ev["id"],
                    "body_part": {"name": "Head" if head else "Right Foot"},
                    "type": {"name": "Open Play"},
                    "technique": {"name": "Normal"},
                    "outcome": {"name": "Goal" if goal else "Saved"},
                    "freeze_frame": frame,
                },
            )
            idx += 1
            events += [pass_ev, shot]
            score[team] += int(goal)
        del opp
    events.sort(key=lambda e: (e["minute"], e["index"]))
    events.append(_ev(idx, 93, "Half End", home, None))
    for i, e in enumerate(events):
        e["index"] = i + 1
    lineups = []
    for team in (home, away):
        lineups.append(
            {
                "team_name": team,
                "lineup": [
                    {
                        "player_id": pid,
                        "player_name": name,
                        "player_nickname": nick,
                        "country": {"name": "X"},
                        "positions": [
                            {
                                "position": "Center Forward",
                                "from": "00:00",
                                "to": None,
                                "from_period": 1,
                                "to_period": None,
                                "start_reason": "Starting XI",
                                "end_reason": "Final Whistle",
                            }
                        ],
                    }
                    for pid, name, nick in _players(team)
                ],
            }
        )
    match = {
        "match_id": match_id,
        "match_date": "2023-01-01",
        "home_team": {"home_team_name": home},
        "away_team": {"away_team_name": away},
        "home_score": score[home],
        "away_score": score[away],
    }
    return match, events, lineups, score


def write_raw(raw: Path, seed: int = 7) -> None:
    rng = random.Random(seed)
    random.seed(seed)
    match_id = 1
    for comp_id, season_id, label in COMPETITIONS:
        comp_name, season = label.rsplit(" ", 1)
        matches = []
        for home, away in TEAMS[(comp_id, season_id)]:
            m, events, lineups, _ = make_match(match_id, home, away, rng)
            m.update(
                {
                    "competition": {"competition_name": comp_name},
                    "season": {"season_name": season},
                    "competition_stage": {
                        "name": "Final" if (home, away) == ("Argentina", "France") else "Group Stage"
                    },
                    "match_week": 1,
                }
            )
            matches.append(m)
            for kind, payload in (("events", events), ("lineups", lineups)):
                (raw / kind).mkdir(parents=True, exist_ok=True)
                (raw / kind / f"{match_id}.json").write_text(json.dumps(payload), encoding="utf-8")
            match_id += 1
        (raw / "matches").mkdir(parents=True, exist_ok=True)
        (raw / "matches" / f"{comp_id}_{season_id}.json").write_text(json.dumps(matches), encoding="utf-8")

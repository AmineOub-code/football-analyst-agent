"""Contrôles de qualité de la base : chaque règle renvoie une liste de problèmes (vide = OK)."""

from __future__ import annotations

from pathlib import Path

import duckdb

from football_agent.config import get_settings

CHECKS: dict[str, str] = {
    # Le score officiel doit être égal aux buts reconstruits depuis les événements
    # (tirs marqués + buts contre son camp), hors séance de tirs au but.
    "score_reconstruit": """
        WITH g AS (
            SELECT match_id, team, COUNT(*) AS n FROM events
            WHERE period <= 4 AND (
                (type = 'Shot' AND event_id IN (SELECT event_id FROM shots WHERE is_goal))
                OR type = 'Own Goal For')
            GROUP BY ALL)
        SELECT m.match_id, m.home_team, m.away_team, m.home_score, m.away_score,
               COALESCE(h.n, 0) AS home_rebuilt, COALESCE(a.n, 0) AS away_rebuilt
        FROM matches m
        LEFT JOIN g h ON h.match_id = m.match_id AND h.team = m.home_team
        LEFT JOIN g a ON a.match_id = m.match_id AND a.team = m.away_team
        WHERE COALESCE(h.n, 0) <> m.home_score OR COALESCE(a.n, 0) <> m.away_score
    """,
    "event_id_unique": "SELECT event_id FROM events GROUP BY 1 HAVING COUNT(*) > 1",
    "coordonnees_hors_terrain": """
        SELECT event_id FROM events
        WHERE x IS NOT NULL AND (x < 0 OR x > 120.5 OR y < 0 OR y > 80.5)
    """,
    "xg_hors_bornes": "SELECT event_id FROM shots WHERE statsbomb_xg < 0 OR statsbomb_xg > 1",
    "tir_sans_joueur": "SELECT event_id FROM shots WHERE player_id IS NULL",
    "minutes_aberrantes": "SELECT match_id, player_id FROM appearances WHERE minutes < 0 OR minutes > 135",
    "match_sans_evenement": "SELECT match_id FROM matches WHERE match_id NOT IN (SELECT DISTINCT match_id FROM events)",
}


def connect_readonly(db_path: Path | None = None) -> duckdb.DuckDBPyConnection:
    """Connexion en lecture seule, sans accès externe (fichiers, réseau).

    Toujours passer par cette fonction : DuckDB refuse d'ouvrir un même fichier avec deux
    configurations différentes dans un même processus.
    """
    return duckdb.connect(
        str(db_path or get_settings().db_path), read_only=True, config={"enable_external_access": False}
    )


def run_checks(db_path: Path | None = None) -> list[str]:
    con = connect_readonly(db_path)
    problems = []
    try:
        for name, sql in CHECKS.items():
            rows = con.execute(sql).fetchall()
            if rows:
                problems.append(f"{name} : {len(rows)} ligne(s), ex. {rows[0]}")
    finally:
        con.close()
    return problems

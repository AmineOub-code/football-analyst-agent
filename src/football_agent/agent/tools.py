"""Outils de l'agent. Chaque outil renvoie un dictionnaire JSON-sérialisable.

Les mêmes fonctions sont exposées à l'agent LangGraph, à l'API et au serveur MCP.
"""

from __future__ import annotations

import math
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb
import joblib
import pandas as pd
from rapidfuzz import fuzz, process

from football_agent.agent.sql_guard import UnsafeSQLError, validate_sql
from football_agent.config import get_settings
from football_agent.data.build import freeze_frame_features, shot_geometry
from football_agent.data.quality import connect_readonly
from football_agent.ml.features import prepare

COMPETITION_ALIASES = {
    "ligue 1 2021/2022": "Ligue 1 2021/2022",
    "ligue 1 2022/2023": "Ligue 1 2022/2023",
    "coupe du monde 2022": "Coupe du monde 2022",
    "euro 2024": "Euro 2024",
}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(text.lower().replace("-", " ").split())


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    out = []
    for row in df.to_dict(orient="records"):
        clean = {}
        for k, v in row.items():
            if isinstance(v, float) and math.isnan(v):
                v = None
            elif isinstance(v, pd.Timestamp):
                v = v.date().isoformat()
            elif hasattr(v, "isoformat"):
                v = v.isoformat()
            elif hasattr(v, "item"):
                v = v.item()
            clean[k] = round(v, 3) if isinstance(v, float) else v
        out.append(clean)
    return out


class FootballDB:
    """Accès en lecture seule à la base DuckDB, sûr entre threads (un curseur par appel)."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.path = db_path or get_settings().db_path
        if not Path(self.path).exists():
            raise FileNotFoundError(f"Base introuvable : {self.path}. Lancez `make data` d'abord.")
        self._con = connect_readonly(Path(self.path))
        self._lock = threading.Lock()
        self._players = self.df(
            "SELECT p.player_id, p.display_name, p.player_name, COALESCE(SUM(a.minutes), 0) AS minutes "
            "FROM players p LEFT JOIN appearances a USING (player_id) GROUP BY ALL"
        )
        self._teams = sorted(
            set(self.df("SELECT home_team AS t FROM matches UNION SELECT away_team FROM matches")["t"])
        )

    def df(self, sql: str, params: list | None = None, timeout_s: float | None = None) -> pd.DataFrame:
        cur = self._con.cursor()
        timer = None
        if timeout_s:
            timer = threading.Timer(timeout_s, cur.interrupt)
            timer.start()
        try:
            return cur.execute(sql, params or []).df()
        finally:
            if timer:
                timer.cancel()
            cur.close()

    # ------------------------------------------------------------------ résolution des noms

    def resolve_player(self, name: str, limit: int = 5) -> list[dict[str, Any]]:
        """Score de 0 à 100 : nom complet, surnom, ou un seul mot (« Messi », « Mbappe »).
        À score égal, le joueur le plus utilisé passe devant (Kylian avant Ethan Mbappé)."""
        q = _norm(name)
        single = len(q.split()) == 1
        scored = []
        for r in self._players.itertuples():
            disp, full = _norm(r.display_name), _norm(r.player_name)
            score = max(fuzz.ratio(q, disp), fuzz.ratio(q, full), fuzz.token_set_ratio(q, disp))
            if single:
                score = max([score] + [fuzz.ratio(q, tok) for tok in set(disp.split() + full.split())])
            else:
                score = max(score, fuzz.token_set_ratio(q, full))
            scored.append((round(score, 1), r.minutes, r))
        scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
        return [
            {"player": r.display_name, "player_id": int(r.player_id), "score": score, "minutes": int(minutes)}
            for score, minutes, r in scored[:limit]
        ]

    def resolve_team(self, name: str, limit: int = 3) -> list[dict[str, Any]]:
        aliases = {"psg": "Paris Saint-Germain", "om": "Olympique de Marseille", "ol": "Olympique Lyonnais"}
        key = _norm(name)
        if key in aliases:
            return [{"team": aliases[key], "score": 100.0}]
        hits = process.extract(key, {t: _norm(t) for t in self._teams}, scorer=fuzz.WRatio, limit=limit)
        return [{"team": t, "score": round(score, 1)} for _, score, t in hits]


def _competition(value: str | None) -> str | None:
    if not value:
        return None
    key = _norm(value)
    for alias, label in COMPETITION_ALIASES.items():
        if _norm(alias) == key:
            return label
    for alias, label in COMPETITION_ALIASES.items():
        if key in _norm(alias) or _norm(alias) in key:
            return label
    return value


class Toolbox:
    """Les outils, branchés sur une base. Les docstrings servent de description pour le LLM."""

    def __init__(self, db: FootballDB) -> None:
        self.db = db
        self.settings = get_settings()

    def _player(self, name: str) -> tuple[dict | None, list[dict]]:
        hits = self.db.resolve_player(name)
        if hits and hits[0]["score"] >= 85:
            return hits[0], hits
        return None, hits

    def _team(self, name: str) -> str | None:
        hits = self.db.resolve_team(name)
        return hits[0]["team"] if hits and hits[0]["score"] >= 80 else None

    # ------------------------------------------------------------------ outils

    def find_entity(self, name: str, kind: str = "player") -> dict[str, Any]:
        """Retrouve le nom exact d'un joueur ou d'une équipe à partir d'un nom approximatif.

        Args:
            name: nom tel que l'utilisateur l'écrit (ex. "Mbappe", "PSG").
            kind: "player" ou "team".
        """
        hits = self.db.resolve_team(name) if kind == "team" else self.db.resolve_player(name)
        return {"query": name, "candidates": close} if (close := _close(hits)) else _absent(name)

    def player_stats(self, player: str, competition: str | None = None) -> dict[str, Any]:
        """Statistiques d'un joueur par compétition : matchs, minutes, buts, passes décisives, tirs,
        xG (StatsBomb et notre modèle), passes clés.

        Args:
            player: nom du joueur (approximatif accepté).
            competition: "Ligue 1 2021/2022", "Ligue 1 2022/2023", "Coupe du monde 2022" ou "Euro 2024".
                Vide = toutes les compétitions.
        """
        if not player:
            return {
                "error": "player est obligatoire. Pour un classement ou un meilleur joueur, utilise run_sql : "
                "SELECT player, goals FROM v_player_stats WHERE competition_label = '...' ORDER BY goals DESC LIMIT 1"
            }
        best, hits = self._player(player)
        if best is None:
            return _unknown(player, hits)
        sql = "SELECT * EXCLUDE (player_id) FROM v_player_stats WHERE player_id = ?"
        params: list[Any] = [best["player_id"]]
        comp = _competition(competition)
        if comp:
            sql += " AND competition_label = ?"
            params.append(comp)
        rows = _records(self.db.df(sql + " ORDER BY competition_label", params))
        out = {"player": best["player"], "competition": comp, "rows": rows, **_homonyms(hits)}
        if not rows:
            out["note"] = f"{best['player']} n'a joué aucun match dans les données pour ce filtre."
        return out

    def team_results(self, team: str, competition: str | None = None, opponent: str | None = None) -> dict[str, Any]:
        """Résultats d'une équipe (date, adversaire, score, résultat V/N/D, xG pour et contre) et bilan.

        Args:
            team: nom de l'équipe (ex. "PSG", "France").
            competition: compétition à filtrer (facultatif).
            opponent: adversaire à filtrer (facultatif).
        """
        name = self._team(team)
        if not name:
            return _unknown(team, self.db.resolve_team(team))
        sql = "SELECT * EXCLUDE (match_id) FROM v_team_matches WHERE team = ?"
        params: list[Any] = [name]
        comp = _competition(competition)
        if comp:
            sql += " AND competition_label = ?"
            params.append(comp)
        if opponent:
            opp = self._team(opponent)
            if not opp:
                return _unknown(opponent, self.db.resolve_team(opponent))
            if opp == name:
                return {"error": "opponent est l'équipe elle-même. Laisse-le vide pour tous ses adversaires."}
            sql += " AND opponent = ?"
            params.append(opp)
        df = self.db.df(sql + " ORDER BY match_date", params)
        if df.empty:
            return {"team": name, "competition": comp, "matches": [], "note": NO_DATA}
        summary = {
            "matches": int(len(df)),
            "wins": int((df["result"] == "V").sum()),
            "draws": int((df["result"] == "N").sum()),
            "losses": int((df["result"] == "D").sum()),
            "goals_for": int(df["goals_for"].sum()),
            "goals_against": int(df["goals_against"].sum()),
            "xg_for": round(float(df["xg_for"].sum()), 2),
            "xg_against": round(float(df["xg_against"].sum()), 2),
        }
        return {"team": name, "competition": comp, "summary": summary, "matches": _records(df)}

    def shot_map(
        self,
        player: str | None = None,
        team: str | None = None,
        competition: str | None = None,
        opponent: str | None = None,
    ) -> dict[str, Any]:
        """Carte des tirs d'un joueur ou d'une équipe : coordonnées, but ou non, xG de chaque tir, et résumé.
        L'interface affiche la carte ; toi, utilise le résumé.

        Args:
            player: nom du joueur (facultatif si team est donné).
            team: nom de l'équipe (facultatif si player est donné).
            competition: compétition à filtrer (facultatif).
            opponent: adversaire à filtrer (facultatif).
        """
        where, params, title = [], [], []
        if player:
            best, hits = self._player(player)
            if best is None:
                return _unknown(player, hits)
            where.append("player_id = ?")
            params.append(best["player_id"])
            title.append(best["player"])
        if team:
            name = self._team(team)
            if not name:
                return _unknown(team, self.db.resolve_team(team))
            where.append("team = ?")
            params.append(name)
            title.append(name)
        if not where:
            return {"error": "Indique un joueur ou une équipe."}
        comp = _competition(competition)
        if comp:
            where.append("competition_label = ?")
            params.append(comp)
        if opponent:
            opp = self._team(opponent)
            if not opp:
                return _unknown(opponent, self.db.resolve_team(opponent))
            where.append("opponent = ?")
            params.append(opp)
            title.append(f"contre {opp}")
        df = self.db.df(
            "SELECT player, opponent, competition_label, match_date, minute, x, y, is_goal, shot_type, body_part,"
            " statsbomb_xg, xg_model FROM v_shots WHERE " + " AND ".join(where) + " ORDER BY match_date, minute",
            params,
        )
        title_text = " · ".join(title + ([comp] if comp else []))
        if df.empty:
            return {"title": title_text, "shots": [], "note": NO_DATA}
        summary = {
            "shots": int(len(df)),
            "goals": int(df["is_goal"].sum()),
            "xg_statsbomb": round(float(df["statsbomb_xg"].sum()), 2),
            "xg_model": round(float(df["xg_model"].sum()), 2),
            "goals_minus_xg": round(float(df["is_goal"].sum() - df["statsbomb_xg"].sum()), 2),
            "headers": int((df["body_part"] == "Head").sum()),
            "penalties": int((df["shot_type"] == "Penalty").sum()),
            "avg_distance_yards": round(float((((120 - df["x"]) ** 2 + (40 - df["y"]) ** 2) ** 0.5).mean()), 1),
        }
        return {
            **(_homonyms(hits) if player else {}),
            "title": title_text,
            "summary": summary,
            "shots": _records(df),
            "_display": "shot_map",
        }

    def predict_xg(
        self,
        x: float,
        y: float,
        body_part: str = "Right Foot",
        shot_type: str = "Open Play",
        defenders_in_cone: int = 1,
        under_pressure: bool = False,
        one_on_one: bool = False,
    ) -> dict[str, Any]:
        """Prédit le xG d'un tir hypothétique avec notre modèle.

        Repère StatsBomb : terrain de 120 x 80 yards, on attaque le but situé en x = 120, centré en y = 40.
        Le point de penalty est en (108, 40).

        Args:
            x: position du tireur en longueur (0 à 120).
            y: position en largeur (0 à 80).
            body_part: "Right Foot", "Left Foot" ou "Head".
            shot_type: "Open Play", "Free Kick", "Corner" ou "Penalty".
            defenders_in_cone: nombre de défenseurs entre le tireur et le but.
            under_pressure: le tireur est-il pressé ?
            one_on_one: face-à-face avec le gardien ?
        """
        bundle = load_model()
        dist, angle = shot_geometry(x, y)
        if shot_type == "Penalty":
            return {
                "xg": round(bundle["penalty_rate"], 3),
                "distance_yards": round(dist, 1),
                "method": "taux observé",
            }
        row = pd.DataFrame(
            [
                {
                    "distance": dist,
                    "angle": angle,
                    "body_part": body_part,
                    "shot_type": shot_type,
                    "play_pattern": "Regular Play",
                    "technique": "Normal",
                    "first_time": False,
                    "one_on_one": one_on_one,
                    "under_pressure": under_pressure,
                    "assist_cross": False,
                    "assist_through_ball": False,
                    **freeze_frame_features(x, y, None),
                    "n_def_in_cone": defenders_in_cone,
                }
            ]
        )
        p = float(bundle["model"].predict_proba(prepare(row))[0, 1])
        return {
            "xg": round(p, 3),
            "distance_yards": round(dist, 1),
            "angle_degrees": round(math.degrees(angle), 1),
            "model": bundle["name"],
        }

    def run_sql(self, query: str) -> dict[str, Any]:
        """Exécute une requête SQL SELECT (DuckDB) en lecture seule, pour les questions que les autres outils
        ne couvrent pas (classements, comparaisons, agrégats). Tables : v_player_stats, v_shots,
        v_team_matches, matches, players. Résultat limité à 200 lignes.

        Args:
            query: une requête SELECT unique.
        """
        try:
            safe = validate_sql(query, self.settings.sql_row_limit)
        except UnsafeSQLError as exc:
            return {"error": str(exc)}
        try:
            df = self.db.df(safe, timeout_s=self.settings.sql_timeout_s)
        except duckdb.Error as exc:
            # DuckDB propose les colonnes proches (« Candidate bindings ») : c'est ce qui permet au LLM de se corriger.
            detail = " ".join(str(exc).split("LINE 1")[0].split())
            return {"error": f"Erreur SQL : {detail}", "query": safe}
        if df.empty:
            return {"query": safe, "rows": [], "note": NO_DATA}
        return {"query": safe, "columns": list(df.columns), "rows": _records(df), "row_count": int(len(df))}

    def as_dict(self) -> dict[str, Any]:
        return {
            name: getattr(self, name)
            for name in ("find_entity", "player_stats", "team_results", "shot_map", "predict_xg", "run_sql")
        }


# « Aucune ligne » ne veut pas dire « zéro » : un bilan à 0 but faisait répondre « il n'a pas marqué » pour un joueur
# ou un match absent des données.
NO_DATA = (
    "Aucune donnée pour ce filtre. Ne conclus pas à zéro : dis que les données ne couvrent pas la question, ou "
    "corrige le filtre (competition_label vaut 'Ligue 1 2021/2022', 'Ligue 1 2022/2023', 'Coupe du monde 2022' "
    "ou 'Euro 2024')."
)
MIN_CLOSE = 70  # sous ce score, les noms « proches » n'ont rien à voir (Haaland → Amallah)


def _close(hits: list[dict]) -> list[dict]:
    return [h for h in hits if h["score"] >= MIN_CLOSE]


def _absent(name: str) -> dict[str, Any]:
    return {"error": f"« {name} » n'est pas dans les données. Dis-le, sans proposer d'autre nom."}


def _unknown(name: str, hits: list[dict]) -> dict[str, Any]:
    close = _close(hits)
    return {"error": f"« {name} » est ambigu ou mal orthographié.", "candidates": close} if close else _absent(name)


def _homonyms(hits: list[dict]) -> dict[str, Any]:
    """Signale les autres joueurs qui correspondent aussi bien à la recherche (ex. plusieurs Dembélé)."""
    others = [h["player"] for h in hits[1:] if h["score"] >= 95]
    return {"other_matching_players": others} if others else {}


@lru_cache
def load_model() -> dict[str, Any]:
    path = get_settings().model_path
    if not path.exists():
        raise FileNotFoundError(f"Modèle introuvable : {path}. Lancez `make train` d'abord.")
    return joblib.load(path)

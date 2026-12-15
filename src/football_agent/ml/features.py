"""Variables du modèle xG (probabilité qu'un tir devienne un but)."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

NUMERIC = ["distance", "log_distance", "angle", "n_def_in_cone", "n_opp_within_5", "gk_dist_to_goal"]
BOOLEAN = ["first_time", "one_on_one", "under_pressure", "gk_in_cone", "assist_cross", "assist_through_ball"]
CATEGORICAL = ["body_part_group", "shot_type", "play_pattern", "technique"]
FEATURES = NUMERIC + BOOLEAN + CATEGORICAL

SHOTS_SQL = """
SELECT s.event_id, s.match_id, m.competition_label, s.player_id, s.is_goal, s.statsbomb_xg,
       s.distance, s.angle, s.n_def_in_cone, s.n_opp_within_5, s.gk_dist_to_goal, s.gk_in_cone,
       s.first_time, s.one_on_one, s.under_pressure, s.body_part, s.shot_type, s.play_pattern, s.technique,
       COALESCE(kp.pass_cross, FALSE) AS assist_cross,
       COALESCE(kp.pass_through_ball, FALSE) AS assist_through_ball
FROM shots s
JOIN matches m USING (match_id)
LEFT JOIN events kp ON kp.event_id = s.key_pass_id
WHERE s.period <= 4
"""


def body_part_group(part: str | None) -> str:
    if part == "Head":
        return "Head"
    if part in ("Right Foot", "Left Foot"):
        return "Foot"
    return "Other"


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Nettoie et complète les variables ; fonctionne aussi sur une ligne construite à la main."""
    out = df.copy()
    out["body_part_group"] = out["body_part"].map(body_part_group)
    for col in BOOLEAN:
        out[col] = out[col].fillna(False).astype(float)
    for col in ("distance", "angle", "n_def_in_cone", "n_opp_within_5", "gk_dist_to_goal"):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype(float)
    for col in CATEGORICAL:
        out[col] = out[col].fillna("Unknown").astype(str)
    # Sans freeze frame, on suppose la configuration la plus fréquente plutôt que de jeter le tir.
    out["n_def_in_cone"] = out["n_def_in_cone"].fillna(1.0)
    out["n_opp_within_5"] = out["n_opp_within_5"].fillna(1.0)
    out["gk_dist_to_goal"] = out["gk_dist_to_goal"].fillna(2.0)
    out["log_distance"] = np.log1p(out["distance"])
    return out


def load_shots(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return prepare(con.execute(SHOTS_SQL).df())

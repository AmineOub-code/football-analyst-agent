"""Données et modèle : construction de la base, contrôles qualité, entraînement."""

import json
import math

import duckdb
import pytest

from football_agent.data.build import freeze_frame_features, shot_geometry
from football_agent.data.quality import connect_readonly, run_checks


def test_shot_geometry_penalty_spot():
    dist, angle = shot_geometry(108, 40)
    assert dist == pytest.approx(12.0)
    assert math.degrees(angle) == pytest.approx(36.87, abs=0.05)  # 2 * atan(4 / 12)


def test_shot_geometry_wide_angle_is_smaller():
    assert shot_geometry(118, 10)[1] < shot_geometry(118, 40)[1]


def test_freeze_frame_counts_defender_in_cone_and_goalkeeper():
    frame = [
        {"location": [110, 40], "position": {"name": "Center Back"}, "teammate": False},
        {"location": [119, 40], "position": {"name": "Goalkeeper"}, "teammate": False},
        {"location": [100, 70], "position": {"name": "Left Back"}, "teammate": False},
        {"location": [104, 40], "position": {"name": "Striker"}, "teammate": True},
    ]
    f = freeze_frame_features(102, 40, frame)
    assert f["n_def_in_cone"] == 1
    assert f["gk_in_cone"] is True
    assert f["gk_dist_to_goal"] == pytest.approx(1.0)


def test_freeze_frame_missing():
    assert freeze_frame_features(100, 40, None)["ff_available"] is False


def test_build_creates_tables_and_views(built_db):
    con = connect_readonly(built_db)
    assert con.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 12
    assert con.execute("SELECT COUNT(*) FROM v_shots").fetchone()[0] > 300
    messi = con.execute("SELECT DISTINCT player FROM v_player_stats WHERE player_id = 1").fetchone()[0]
    assert messi == "Lionel Messi"  # le surnom est préféré au nom complet


def test_quality_checks_pass(built_db):
    assert run_checks(built_db) == []


def test_quality_detects_wrong_score(built_db, tmp_path):
    bad = tmp_path / "bad.duckdb"
    bad.write_bytes(built_db.read_bytes())
    con = duckdb.connect(str(bad))
    con.execute("UPDATE matches SET home_score = home_score + 1 WHERE match_id = 1")
    con.close()
    assert any(p.startswith("score_reconstruit") for p in run_checks(bad))


def test_training_writes_model_reports_and_oof_predictions(trained, built_db, workdir):
    assert trained["selected_model"] in ("logistic_regression", "gradient_boosting")
    test = trained["test_euro_2024"]["notre_modele"]
    assert 0 < test["log_loss"] < 1 and 0.5 <= test["roc_auc"] <= 1
    con = connect_readonly(built_db)
    missing = con.execute("SELECT COUNT(*) FROM shots WHERE period <= 4 AND xg_model IS NULL").fetchone()[0]
    assert missing == 0
    reports = workdir / "reports"
    assert json.loads((reports / "xg_metrics.json").read_text())["selected_model"]
    assert "Euro 2024" in (reports / "xg_report.md").read_text()

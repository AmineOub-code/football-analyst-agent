"""Outils de l'agent sur la base synthétique."""


def test_find_player_tolerates_typos_and_accents(toolbox):
    assert toolbox.find_entity("mbape")["candidates"][0]["player"] == "Kylian Mbappé"
    assert toolbox.find_entity("Messi")["candidates"][0]["player"] == "Lionel Messi"


def test_team_alias(toolbox):
    assert toolbox.find_entity("PSG", "team")["candidates"][0]["team"] == "Paris Saint-Germain"


def test_player_stats_match_shots(toolbox):
    out = toolbox.player_stats("Messi", "coupe du monde 2022")
    assert out["competition"] == "Coupe du monde 2022"
    row = out["rows"][0]
    shots = toolbox.shot_map(player="Messi", competition="Coupe du monde 2022")
    assert row["goals"] == shots["summary"]["goals"]
    assert row["shots"] == shots["summary"]["shots"]


def test_unknown_player_returns_candidates_not_a_guess(toolbox):
    out = toolbox.player_stats("Zzyzx Qwerty")
    assert "error" in out and out["candidates"]


def test_team_results_summary_is_consistent(toolbox):
    out = toolbox.team_results("PSG")
    s = out["summary"]
    assert s["matches"] == len(out["matches"]) == s["wins"] + s["draws"] + s["losses"]


def test_shot_map_requires_a_subject(toolbox):
    assert "error" in toolbox.shot_map()


def test_predict_xg_is_monotonic_in_distance(toolbox):
    near = toolbox.predict_xg(114, 40)["xg"]
    far = toolbox.predict_xg(92, 40)["xg"]
    assert 0 < far < near < 1


def test_predict_xg_penalty_uses_observed_rate(toolbox):
    assert toolbox.predict_xg(108, 40, shot_type="Penalty")["method"] == "taux observé"


def test_run_sql_guarded(toolbox):
    ok = toolbox.run_sql("SELECT team, COUNT(*) AS n FROM v_team_matches GROUP BY team")
    assert ok["row_count"] > 0 and ok["query"].endswith("LIMIT 200")
    assert "error" in toolbox.run_sql("DROP TABLE matches")
    assert "error" in toolbox.run_sql("SELECT nope FROM v_shots")


def test_database_is_read_only(toolbox):
    import duckdb
    import pytest

    with pytest.raises(duckdb.Error):
        toolbox.db.df("CREATE TABLE x (a INT)")


def test_empty_results_explain_themselves(toolbox):
    assert "note" in toolbox.player_stats("Messi", "Euro 2024")
    assert "note" in toolbox.shot_map(player="Messi", competition="Euro 2024")["summary"]

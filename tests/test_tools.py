"""Outils de l'agent sur la base synthétique."""

from football_agent.agent.tools import _unknown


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


def test_unknown_player_is_absent_and_a_typo_returns_candidates(toolbox):
    # Proposer des noms sans rapport faisait répondre le LLM sur un autre joueur.
    for out in (toolbox.player_stats("Zzyzx Qwerty"), toolbox.find_entity("Zzyzx Qwerty")):
        assert "pas dans les données" in out["error"] and "candidates" not in out
    typo = _unknown("Mesi", [{"player": "Lionel Messi", "score": 78.0}, {"player": "Messias", "score": 60.0}])
    assert [c["player"] for c in typo["candidates"]] == ["Lionel Messi"]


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
    # Sans donnée, pas de bilan à zéro : le LLM en concluait « il n'a pas marqué ».
    for out in (
        toolbox.shot_map(player="Messi", competition="Euro 2024"),
        toolbox.team_results("PSG", competition="Euro 2024"),
    ):
        assert "zéro" in out["note"] and "summary" not in out
    assert "zéro" in toolbox.run_sql("SELECT goals FROM v_player_stats WHERE goals > 999")["note"]


def test_errors_tell_the_llm_what_to_do_next(toolbox):
    assert "run_sql" in toolbox.player_stats(None, "Euro 2024")["error"]
    assert "Laisse-le vide" in toolbox.team_results("PSG", opponent="PSG")["error"]
    wrong_column = "SELECT player FROM v_player_stats WHERE competition = 'Euro 2024'"
    assert "competition_label" in toolbox.run_sql(wrong_column)["error"]  # colonnes proposées par DuckDB

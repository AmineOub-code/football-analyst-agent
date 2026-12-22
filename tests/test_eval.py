"""Le script d'évaluation note correctement les réponses."""

import yaml

from football_agent.agent.fake_llm import ScriptedLLM, call, say
from football_agent.agent.graph import build_graph
from football_agent.eval.run_eval import GOLDEN, grade, run, write_report


def test_golden_file_is_well_formed():
    items = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    assert len(items) >= 15
    assert len({i["id"] for i in items}) == len(items)
    for item in items:
        assert item["tools"] and ("sql" in item or item.get("expect_refusal"))


def test_grade_numbers_names_and_refusals():
    assert grade({"decimals": 2}, [4.23], "Il cumule 4,23 xG.")
    assert grade({"decimals": 2}, [4.23], "Il cumule environ 4,2 xG.")
    assert not grade({"decimals": 2}, [4.23], "Il cumule 4 xG.")
    assert grade({}, ["Kai Havertz", 3], "C'est Havertz, avec 3 buts.")
    assert not grade({}, ["Kai Havertz", 3], "C'est Kane, avec 3 buts.")
    assert grade({"expect_refusal": True}, [], "Les données ne couvrent que les matchs du PSG.")


def test_run_and_report(toolbox, built_db, tmp_path):
    item = {
        "id": "t",
        "question": "Combien de matchs du PSG ?",
        "tools": ["team_results"],
        "sql": "SELECT COUNT(*) FROM v_team_matches WHERE team = 'Paris Saint-Germain'",
    }
    n = toolbox.team_results("PSG")["summary"]["matches"]
    graph = build_graph(toolbox, ScriptedLLM([call("team_results", team="PSG"), say(f"{n} matchs.")]))
    report = run(graph, [item], built_db)
    assert report["summary"]["accuracy"] == 1.0 and report["summary"]["tool_selection"] == 1.0
    assert write_report(report, "fake", tmp_path).exists()


def test_verifier_bench_rejects_wrong_goal_counts_and_keeps_true_numbers(toolbox):
    from football_agent.eval.verifier_bench import bench

    wrong_goals, altered, true_refused = bench(toolbox).values()
    assert wrong_goals[1] and wrong_goals[0] == 0
    assert altered[0] < altered[1] / 2  # valeurs synthétiques minuscules : beaucoup de coïncidences
    assert true_refused[1] and true_refused[0] == 0

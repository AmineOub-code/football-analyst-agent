"""Le script d'évaluation note correctement les réponses et compare avec et sans contrôle des chiffres."""

import json

import yaml

from football_agent.agent.fake_llm import ScriptedLLM, call, say
from football_agent.agent.graph import build_graph
from football_agent.eval.report import merge, summarize, write_demo, write_markdown
from football_agent.eval.run_eval import GOLDEN, HOLDOUT, environment, grade, run

REFUS = {"expect_refusal": True}
BUTS = {"unit": "buts"}


def test_golden_file_is_well_formed():
    items = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    assert len(items) == 40 and sum(bool(i.get("expect_refusal")) for i in items) == 10
    assert len({i["id"] for i in items}) == len({i["question"] for i in items}) == len(items)
    for item in items:
        assert ("sql" in item and item["tools"]) or item.get("expect_refusal")


def test_holdout_questions_are_not_in_the_golden_set():
    golden, holdout = (yaml.safe_load(p.read_text(encoding="utf-8")) for p in (GOLDEN, HOLDOUT))
    assert len(holdout) == 16 and sum(bool(i.get("expect_refusal")) for i in holdout) == 4
    assert not {i["question"] for i in golden} & {i["question"] for i in holdout}
    sql = [i["sql"] for i in golden if "sql" in i]
    assert not [i["id"] for i in holdout if i.get("sql") in sql]


def test_grade_numbers_and_names():
    xg = {"decimals": 2, "unit": "xG"}
    assert grade(xg, [4.23], "Il cumule 4,23 xG.") == "juste"
    assert grade(xg, [4.23], "Il cumule environ 4,2 xG.") == "juste"
    assert grade(xg, [4.23], "Il cumule 4 xG.") == "faux"
    assert grade(BUTS, ["Kai Havertz", 3], "C'est Havertz, avec 3 buts.") == "juste"
    assert grade(BUTS, ["Kai Havertz", 3], "C'est Kane, avec 3 buts.") == "faux"
    assert grade(xg, [0.721], "Environ 72 % de chances, soit 0,72 xG.") == "juste"
    assert grade(BUTS, [3, 3], "Match nul 3-3.") == "juste"
    assert grade(BUTS, [3, 3], "L'Argentine a gagné 3-2.") == "faux"
    assert grade({"unit": "tirs"}, ["Spain", 123], "L'équipe espagnole, avec 123 tirs.") == "juste"


def test_grade_checks_what_the_number_counts():
    assert grade(BUTS, [7], "Messi a joué 7 matchs et marqué 5 buts.") == "faux"
    assert grade(BUTS, [7], "Messi a joué 5 matchs et marqué 7 buts.") == "juste"
    assert grade({"unit": "victoires"}, [5], "La France a gagné 5 de ses 7 matchs.") == "juste"


def test_grade_separates_silence_from_error():
    assert grade(BUTS, [7], "Je n'ai pas trouvé ce joueur dans les données.") == "sans réponse"
    assert grade(BUTS, [7], "") == "sans réponse"
    assert grade(BUTS, [7], "Il a marqué 5 buts. Les données ne couvrent que le PSG.") == "faux"
    assert grade(BUTS, [7], "Dans les données, il a marqué 5 buts.") == "faux"
    assert grade(BUTS, [23], "Le PSG n'a encaissé aucun but selon les données.") == "faux"


def test_grade_real_answers_first_marked_wrong_by_mistake():
    wins = {"unit": "victoires"}
    assert grade(wins, [7], "L'Espagne a gagné tous ses 7 matchs à l'Euro 2024.") == "juste"
    assert grade(wins, [5], "L'Espagne a joué 5 matchs à l'Euro 2024.") == "faux"
    assert grade(BUTS, [5], "J'utilise l'outil `v_team_matches` pour trouver les matchs du Maroc.") == "sans réponse"
    assert grade(BUTS, [30], "Je vais chercher. Il n'y a eu aucun but.") == "faux"


def test_grade_refusals():
    assert grade(REFUS, [], "Les données ne couvrent que les matchs du PSG.") == "juste"
    assert grade(REFUS, [], "Haaland n'a joué aucun match dans les données.") == "juste"
    assert grade(REFUS, [], "Haaland a marqué 36 buts.") == "faux"
    assert grade(REFUS, [], "Mbappé n'a marqué aucun but à l'Euro 2020.") == "faux"
    invented = {"unsupported": ["36"]}
    assert grade(REFUS, [], "Il n'est pas dans les données, mais il a marqué 36 buts.", invented) == "faux"


def test_run_compares_draft_and_final_answer(toolbox, built_db, tmp_path):
    item = {
        "id": "t",
        "question": "Combien de matchs a joués le PSG ?",
        "unit": "matchs",
        "tools": ["team_results"],
        "sql": "SELECT COUNT(*) FROM v_team_matches WHERE team = 'Paris Saint-Germain'",
    }
    absent = {"id": "z", "question": "Combien de buts pour Zidane ?", "expect_refusal": True, "tools": []}
    n = toolbox.team_results("PSG")["summary"]["matches"]
    script = [
        call("team_results", team="PSG"),
        say("9999 matchs."),
        say(f"{n} matchs."),
        say("12 buts."),
        say("12 buts."),
    ]
    results = run(build_graph(toolbox, ScriptedLLM(script)), [item, absent], built_db)
    fixed, invented = results
    assert (fixed["draft_outcome"], fixed["outcome"], fixed["retried"], fixed["flagged"]) == (
        "faux",
        "juste",
        True,
        False,
    )
    assert [s["type"] for s in fixed["steps"]] == ["llm", "tool", "llm", "verify", "llm", "verify"]
    assert fixed["steps"][1]["result"]["summary"]["matches"] == n and "9999" in fixed["steps"][3]["feedback"]
    assert (invented["outcome"], invented["flagged"]) == ("faux", True)
    s = summarize(results)
    assert s["without_check"]["wrong_silent"] == 2 and s["with_check"]["wrong_silent"] == 0
    assert s["with_check"]["wrong_flagged"] == 1 and s["fixed_by_retry"] == 1

    for i, r in enumerate(results):  # deux moitiés, comme dans le workflow
        (tmp_path / f"{i}.json").write_text(json.dumps([{"meta": environment(), "results": [r]}], default=str))
    runs = merge([tmp_path / "0.json", tmp_path / "1.json"])
    assert len(runs) == 1 and len(runs[0]["results"]) == 2
    assert "| **Réponses justes** | 0 / 2 | 1 / 2 |" in write_markdown(runs, tmp_path / "r.md").read_text("utf-8")
    text = write_demo(runs, tmp_path / "d.js", {environment()["model"]: {"z": "À commenter"}}).read_text("utf-8")
    assert "root.FA_REPLAY = data" in text and "À commenter" in text


def test_a_crash_counts_as_no_answer(toolbox, built_db):
    item = {"id": "t", "question": "?", "expect_refusal": True, "tools": []}
    (r,) = run(build_graph(toolbox, ScriptedLLM([])), [item], built_db)
    assert r["outcome"] == "sans réponse" and "RuntimeError" in r["error"]


def test_verifier_bench_rejects_wrong_goal_counts_and_keeps_true_numbers(toolbox):
    from football_agent.eval.verifier_bench import bench

    wrong_goals, altered, true_refused = bench(toolbox).values()
    assert wrong_goals[1] and wrong_goals[0] == 0
    assert altered[0] < altered[1] / 2  # valeurs synthétiques minuscules : beaucoup de coïncidences
    assert true_refused[1] and true_refused[0] == 0

"""Graphe LangGraph de bout en bout avec un faux LLM scripté."""

from football_agent.agent.fake_llm import ScriptedLLM, call, say
from football_agent.agent.graph import build_graph, stream_events


def run(toolbox, script, question="Question ?", max_steps=None):
    llm = ScriptedLLM(script)
    events = list(stream_events(build_graph(toolbox, llm, max_steps=max_steps), question))
    return llm, events, events[-1]["data"]


def test_tools_are_exposed_with_descriptions(toolbox):
    llm = ScriptedLLM([say("ok")])
    build_graph(toolbox, llm)
    names = {t.name for t in llm.bound_tools}
    assert names == {"find_entity", "player_stats", "team_results", "shot_map", "predict_xg", "run_sql"}
    assert all(t.description for t in llm.bound_tools)


def test_tool_call_then_verified_answer(toolbox):
    s = toolbox.player_stats("Messi", "Coupe du monde 2022")["rows"][0]
    llm, events, answer = run(
        toolbox,
        [
            call("player_stats", player="Messi", competition="Coupe du monde 2022"),
            say(f"Messi a marqué {s['goals']} buts en {s['shots']} tirs."),
        ],
    )
    assert answer["verification"]["ok"]
    assert answer["tools_used"] == ["player_stats"]
    assert [e["event"] for e in events].count("answer") == 1


def test_invented_number_triggers_one_correction(toolbox):
    s = toolbox.player_stats("Messi", "Coupe du monde 2022")["rows"][0]
    llm, _, answer = run(
        toolbox,
        [
            call("player_stats", player="Messi", competition="Coupe du monde 2022"),
            say("Messi a marqué 987 buts."),
            say(f"Messi a marqué {s['goals']} buts."),
        ],
    )
    feedback = llm.calls[2][-1].content
    assert "987" in feedback
    assert answer["answer"].endswith(f"{s['goals']} buts.") and answer["verification"]["ok"]


def test_small_wrong_number_triggers_a_correction(toolbox):
    goals = toolbox.player_stats("Messi", "Coupe du monde 2022")["rows"][0]["goals"]
    wrong = next(n for n in (0, 1, 2, 3) if n != goals)
    _, _, answer = run(
        toolbox,
        [
            call("player_stats", player="Messi", competition="Coupe du monde 2022"),
            say(f"Messi a marqué {wrong} buts."),
            say(f"Messi a marqué {goals} buts."),
        ],
    )
    assert answer["answer"] == f"Messi a marqué {goals} buts." and answer["verification"]["ok"]


def test_still_unsupported_after_retry_is_reported_not_hidden(toolbox):
    _, _, answer = run(toolbox, [say("Il y a eu 987 buts."), say("Toujours 987 buts.")])
    assert answer["verification"]["ok"] is False
    assert answer["verification"]["unsupported"] == ["987"]


def test_tool_errors_are_sent_back_to_the_llm(toolbox):
    llm, events, _ = run(toolbox, [call("run_sql", query="DROP TABLE matches"), say("Requête refusée.")])
    tool_msg = llm.calls[1][-1]
    assert "Seules les requêtes SELECT" in tool_msg.content
    steps = [e["data"] for e in events if e["event"] == "step" and e["data"]["type"] == "tool"]
    assert steps[0]["error"]


def test_unknown_tool_is_handled(toolbox):
    llm, _, _ = run(toolbox, [call("delete_everything"), say("Désolé.")])
    assert "Outil inconnu" in llm.calls[1][-1].content


def test_shot_map_is_streamed_as_artifact_but_compacted_for_llm(toolbox):
    llm, events, _ = run(toolbox, [call("shot_map", player="Mbappé"), say("Voici la carte.")])
    artifacts = [e["data"] for e in events if e["event"] == "artifact"]
    assert artifacts and artifacts[0]["shots"]
    assert '"shots_count"' in llm.calls[1][-1].content and '"x":' not in llm.calls[1][-1].content


def test_step_limit(toolbox):
    script = [call("find_entity", name="Messi") for _ in range(5)]
    _, _, answer = run(toolbox, script, max_steps=2)
    assert "nombre raisonnable d'étapes" in answer["answer"]


def test_history_is_passed_to_the_llm(toolbox):
    llm = ScriptedLLM([say("ok")])
    list(
        stream_events(
            build_graph(toolbox, llm),
            "Et en 2023 ?",
            [{"role": "user", "content": "Buts de Messi ?"}, {"role": "assistant", "content": "6."}],
        )
    )
    contents = [m.content for m in llm.calls[0]]
    assert "Buts de Messi ?" in contents and "Et en 2023 ?" in contents


def test_unreadable_message_is_not_an_answer(toolbox):
    """Vu avec qwen2.5:7b : un appel d'outil au JSON illisible arrive comme un message vide."""
    s = toolbox.team_results("PSG")["summary"]
    script = [say(""), call("team_results", team="PSG"), say(f"{s['matches']} matchs.")]
    llm, events, answer = run(toolbox, script)
    assert answer["answer"] == f"{s['matches']} matchs." and answer["tools_used"] == ["team_results"]
    assert "illisible" in llm.calls[1][-1].content


def test_unreadable_messages_stop_after_two_repairs(toolbox):
    llm, events, answer = run(toolbox, [say("")] * 3)
    assert len(llm.calls) == 3 and "pas réussi" in answer["answer"]

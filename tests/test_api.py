"""API FastAPI avec un faux LLM."""

import json

import pytest
from fastapi.testclient import TestClient

from football_agent.agent.fake_llm import ScriptedLLM, call, say
from football_agent.api.main import create_app


@pytest.fixture
def client_factory(toolbox):
    def make(script):
        return TestClient(create_app(toolbox, ScriptedLLM(script)))

    return make


def parse_sse(text):
    events = []
    for block in text.replace("\r\n", "\n").strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "data" in lines:
            events.append((lines.get("event"), json.loads(lines["data"])))
    return events


def test_health(client_factory):
    r = client_factory([]).get("/api/health")
    assert r.status_code == 200 and r.json()["database"] is True


def test_chat_streams_steps_then_answer(client_factory, toolbox):
    n = toolbox.team_results("PSG")["summary"]["matches"]
    c = client_factory([call("team_results", team="PSG"), say(f"Le PSG a joué {n} matchs.")])
    r = c.post("/api/chat", json={"question": "Combien de matchs du PSG ?"})
    assert r.status_code == 200
    events = parse_sse(r.text)
    kinds = [e for e, _ in events]
    assert kinds[-1] == "answer" and "step" in kinds
    assert events[-1][1]["verification"]["ok"]


def test_chat_sync_and_metrics(client_factory):
    c = client_factory([call("shot_map", player="Messi"), say("Voici la carte des tirs.")])
    body = c.post("/api/chat/sync", json={"question": "Carte de Messi"}).json()
    assert body["artifacts"][0]["shots"]
    metrics = c.get("/metrics").text
    assert 'fa_tool_calls_total{status="ok",tool="shot_map"} 1.0' in metrics
    assert 'fa_chat_requests_total{status="ok"} 1.0' in metrics


def test_llm_failure_becomes_a_clean_error(client_factory):
    c = client_factory([])  # script vide : le faux LLM lève une exception
    r = c.post("/api/chat", json={"question": "Bonjour ?"})
    events = parse_sse(r.text)
    assert events[-1][0] == "error"
    assert 'fa_chat_requests_total{status="error"} 1.0' in c.get("/metrics").text


def test_input_validation(client_factory):
    c = client_factory([])
    assert c.post("/api/chat", json={"question": ""}).status_code == 422
    assert c.post("/api/xg", json={"x": 500, "y": 40}).status_code == 422


def test_direct_endpoints(client_factory):
    c = client_factory([])
    assert c.get("/api/shots", params={"player": "Mbappé"}).json()["summary"]["shots"] > 0
    assert c.get("/api/shots", params={"player": "Zzyzx Qwerty"}).status_code == 404
    assert 0 < c.post("/api/xg", json={"x": 110, "y": 40}).json()["xg"] < 1

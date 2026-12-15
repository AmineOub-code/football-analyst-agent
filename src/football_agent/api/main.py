"""API FastAPI : chat en streaming (SSE), outils en accès direct, métriques Prometheus, interface web.

Lancement : uvicorn football_agent.api.main:app --port 8000
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import iterate_in_threadpool

from football_agent.agent.graph import build_graph, stream_events
from football_agent.agent.tools import FootballDB, Toolbox
from football_agent.config import ROOT, get_settings

log = logging.getLogger("football_agent.api")
WEB_DIST = ROOT / "web" / "dist"

EXAMPLES = [
    "Combien de buts Mbappé a-t-il marqués à la Coupe du monde 2022, et pour combien de xG ?",
    "Montre-moi la carte des tirs de Messi en Ligue 1 2022/2023.",
    "Quel est le bilan du PSG contre Marseille ?",
    "Qui sont les 5 joueurs avec le plus de xG à l'Euro 2024 ?",
    "Quel est le xG d'une tête à 6 mètres du but, face au but ?",
    "Quelle équipe a le plus surperformé son xG à la Coupe du monde 2022 ?",
]


class Turn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=20)


class XGRequest(BaseModel):
    x: float = Field(ge=0, le=120)
    y: float = Field(ge=0, le=80)
    body_part: str = "Right Foot"
    shot_type: str = "Open Play"
    defenders_in_cone: int = Field(1, ge=0, le=11)
    under_pressure: bool = False
    one_on_one: bool = False


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter("fa_chat_requests_total", "Questions reçues", ["status"], registry=self.registry)
        self.latency = Histogram(
            "fa_chat_latency_seconds",
            "Durée de réponse de l'agent",
            registry=self.registry,
            buckets=(0.5, 1, 2, 5, 10, 20, 40, 80),
        )
        self.tools = Counter("fa_tool_calls_total", "Appels d'outils", ["tool", "status"], registry=self.registry)
        self.tokens = Counter("fa_llm_tokens_total", "Tokens consommés", ["direction"], registry=self.registry)
        self.verification = Counter(
            "fa_verification_total",
            "Résultat de la vérification des chiffres",
            ["result"],
            registry=self.registry,
        )

    def observe(self, events: list[dict[str, Any]]) -> None:
        for ev in events:
            d = ev["data"]
            if ev["event"] == "step" and d["type"] == "tool":
                self.tools.labels(d["name"], "error" if d.get("error") else "ok").inc()
            if ev["event"] == "answer":
                self.latency.observe(d["latency_ms"] / 1000)
                self.tokens.labels("input").inc(d["input_tokens"])
                self.tokens.labels("output").inc(d["output_tokens"])
                ok = (d.get("verification") or {}).get("ok")
                self.verification.labels("ok" if ok else "unsupported_numbers").inc()


def create_app(toolbox: Toolbox | None = None, llm: Any | None = None) -> FastAPI:
    app = FastAPI(title="Football Analyst Agent", version="0.1.0")
    state: dict[str, Any] = {"toolbox": toolbox, "llm": llm, "graph": None}
    metrics = Metrics()

    def get_toolbox() -> Toolbox:
        if state["toolbox"] is None:
            try:
                state["toolbox"] = Toolbox(FootballDB())
            except FileNotFoundError as exc:
                raise HTTPException(503, str(exc)) from exc
        return state["toolbox"]

    def get_graph():
        if state["graph"] is None:
            if state["llm"] is None:
                from football_agent.agent.llm import get_llm

                state["llm"] = get_llm()
            state["graph"] = build_graph(get_toolbox(), state["llm"])
        return state["graph"]

    def run_logged(question: str, history: list[dict[str, str]]):
        request_id = uuid.uuid4().hex[:12]
        collected: list[dict[str, Any]] = []
        status = "ok"
        try:
            for event in stream_events(get_graph(), question, history):
                collected.append(event)
                yield event
        except Exception as exc:
            status = "error"
            log.exception("échec de l'agent (%s)", request_id)
            yield {
                "event": "error",
                "data": {
                    "message": f"L'agent a rencontré une erreur : {type(exc).__name__}. Le serveur LLM est-il lancé ?"
                },
            }
        finally:
            metrics.requests.labels(status).inc()
            metrics.observe(collected)
            answer = next((e["data"] for e in collected if e["event"] == "answer"), {})
            log.info(
                json.dumps(
                    {
                        "request_id": request_id,
                        "status": status,
                        "question": question,
                        "tools": answer.get("tools_used"),
                        "latency_ms": answer.get("latency_ms"),
                        "verified": (answer.get("verification") or {}).get("ok"),
                    },
                    ensure_ascii=False,
                )
            )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        s = get_settings()
        return {
            "status": "ok",
            "database": s.db_path.exists(),
            "xg_model": s.model_path.exists(),
            "llm_model": s.llm_model,
            "llm_base_url": s.llm_base_url,
        }

    @app.get("/api/examples")
    def examples() -> list[str]:
        return EXAMPLES

    @app.post("/api/chat")
    async def chat(req: ChatRequest) -> EventSourceResponse:
        history = [t.model_dump() for t in req.history]

        async def events():
            async for ev in iterate_in_threadpool(run_logged(req.question, history)):
                yield {"event": ev["event"], "data": json.dumps(ev["data"], ensure_ascii=False, default=str)}

        return EventSourceResponse(events())

    @app.post("/api/chat/sync")
    def chat_sync(req: ChatRequest) -> dict[str, Any]:
        events = list(run_logged(req.question, [t.model_dump() for t in req.history]))
        errors = [e["data"] for e in events if e["event"] == "error"]
        if errors:
            raise HTTPException(502, errors[0]["message"])
        answer = next(e["data"] for e in events if e["event"] == "answer")
        return {
            **answer,
            "steps": [e["data"] for e in events if e["event"] == "step"],
            "artifacts": [e["data"] for e in events if e["event"] == "artifact"],
        }

    @app.get("/api/shots")
    def shots(
        player: str | None = None,
        team: str | None = None,
        competition: str | None = None,
        opponent: str | None = None,
    ) -> dict[str, Any]:
        result = get_toolbox().shot_map(player=player, team=team, competition=competition, opponent=opponent)
        if "error" in result:
            raise HTTPException(404, result)
        return result

    @app.get("/api/players")
    def players(search: str = "") -> dict[str, Any]:
        return get_toolbox().find_entity(search, "player")

    @app.post("/api/xg")
    def xg(req: XGRequest) -> dict[str, Any]:
        return get_toolbox().predict_xg(**req.model_dump())

    @app.get("/metrics")
    def prometheus() -> Response:
        return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)

    @app.middleware("http")
    async def timing(request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Response-Time-ms"] = str(round((time.perf_counter() - t0) * 1000))
        return response

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    if WEB_DIST.exists():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            file = WEB_DIST / path
            if path and file.is_file() and WEB_DIST in file.resolve().parents:
                return FileResponse(file)
            return FileResponse(WEB_DIST / "index.html")

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = create_app()


def _web_dist() -> Path:  # pour les tests
    return WEB_DIST

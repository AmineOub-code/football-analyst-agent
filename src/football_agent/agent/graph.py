"""Graphe LangGraph de l'agent : agent ⇄ outils, puis vérification des chiffres.

    Message vide ou appel d'outil illisible : le LLM recommence (2 fois max).

    question → [agent] → appels d'outils ? → [tools] → [agent] → ... → [verify]
                                                         ↑                     │
                                                         └── chiffres non sourcés (1 reprise max)

Chaque étape est tracée (durée, tokens, arguments, erreurs) pour l'API, l'interface et l'évaluation.
"""

from __future__ import annotations

import json
import operator
import time
from collections.abc import Iterator
from typing import Annotated, Any, Protocol, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from football_agent.agent.prompts import SYSTEM_PROMPT, UNREADABLE_FEEDBACK, VERIFY_FEEDBACK
from football_agent.agent.tools import Toolbox
from football_agent.agent.verifier import Verification, verify_answer
from football_agent.config import get_settings

MAX_ROWS_FOR_LLM = 25
MAX_REPAIRS = 2


class ChatModel(Protocol):
    def bind_tools(self, tools: list[Any]) -> ChatModel: ...
    def invoke(self, messages: list[AnyMessage]) -> AIMessage: ...


class AgentState(TypedDict, total=False):
    question: str
    messages: Annotated[list[AnyMessage], add_messages]
    tool_outputs: Annotated[list[dict[str, Any]], operator.add]
    trace: Annotated[list[dict[str, Any]], operator.add]
    steps: int
    retries: int
    repairs: int
    verification: dict[str, Any] | None


def compact_for_llm(result: dict[str, Any]) -> str:
    """Le LLM reçoit une version courte (les listes longues sont tronquées) ; l'interface reçoit tout."""
    out = {}
    for k, v in result.items():
        if k.startswith("_"):
            continue
        if k == "shots" and isinstance(v, list):
            out["shots_count"] = len(v)  # la carte est affichée par l'interface, le résumé suffit au LLM
            continue
        if isinstance(v, list) and len(v) > MAX_ROWS_FOR_LLM:
            out[k] = v[:MAX_ROWS_FOR_LLM]
            out[f"{k}_truncated"] = f"{len(v) - MAX_ROWS_FOR_LLM} lignes non affichées sur {len(v)}"
        else:
            out[k] = v
    return json.dumps(out, ensure_ascii=False, default=str)


def check_answer(answer: str, results: list[dict[str, Any]], question: str) -> Verification:
    """Compare la réponse à ce que le LLM a vu, pas aux coordonnées de tirs réservées à l'interface."""
    return verify_answer(answer, [json.loads(compact_for_llm(r)) for r in results], question)


def make_tools(toolbox: Toolbox) -> list[StructuredTool]:
    return [StructuredTool.from_function(fn, name=name, parse_docstring=True) for name, fn in toolbox.as_dict().items()]


def _usage(msg: AIMessage) -> dict[str, int]:
    u = getattr(msg, "usage_metadata", None) or {}
    return {"input_tokens": int(u.get("input_tokens", 0)), "output_tokens": int(u.get("output_tokens", 0))}


def build_graph(toolbox: Toolbox, llm: ChatModel, max_steps: int | None = None):
    max_steps = max_steps or get_settings().agent_max_steps
    functions = toolbox.as_dict()
    model = llm.bind_tools(make_tools(toolbox))

    def agent(state: AgentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        msg = model.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        step = {
            "type": "llm",
            "latency_ms": round((time.perf_counter() - t0) * 1000),
            **_usage(msg),
            "tool_calls": [{"name": c["name"], "args": c["args"]} for c in msg.tool_calls],
        }
        update = {"messages": [msg], "steps": state.get("steps", 0) + 1, "trace": [step]}
        if not msg.tool_calls and (msg.invalid_tool_calls or not str(msg.content).strip()):
            # Appel d'outil au JSON illisible : le serveur rend un message vide. Il passait pour une réponse.
            step["unreadable"] = "; ".join(str(c["args"]) for c in msg.invalid_tool_calls)
            update["messages"] = [AIMessage(step["unreadable"] or "(vide)"), HumanMessage(UNREADABLE_FEEDBACK)]
            update["repairs"] = state.get("repairs", 0) + 1
        return update

    def tools(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        messages, outputs, trace = [], [], []
        for call in last.tool_calls:
            t0 = time.perf_counter()
            fn = functions.get(call["name"])
            try:
                result = fn(**call["args"]) if fn else {"error": f"Outil inconnu : {call['name']}"}
            except Exception as exc:  # l'erreur est renvoyée au LLM pour qu'il se corrige
                result = {"error": f"{type(exc).__name__} : {exc}"}
            latency = round((time.perf_counter() - t0) * 1000)
            messages.append(ToolMessage(compact_for_llm(result), tool_call_id=call["id"], name=call["name"]))
            outputs.append({"tool": call["name"], "args": call["args"], "result": result})
            trace.append(
                {
                    "type": "tool",
                    "name": call["name"],
                    "args": call["args"],
                    "latency_ms": latency,
                    "error": result.get("error"),
                }
            )
        return {"messages": messages, "tool_outputs": outputs, "trace": trace}

    def verify(state: AgentState) -> dict[str, Any]:
        answer = state["messages"][-1].content or ""
        results = [o["result"] for o in state.get("tool_outputs", [])]
        report = check_answer(answer, results, state["question"])
        update: dict[str, Any] = {
            "verification": report.as_dict(),
            "trace": [{"type": "verify", **report.as_dict()}],
        }
        if not report.ok and state.get("retries", 0) < 1:
            update["messages"] = [HumanMessage(VERIFY_FEEDBACK.format(numbers=", ".join(report.unsupported)))]
            update["retries"] = state.get("retries", 0) + 1
        return update

    def give_up(state: AgentState) -> dict[str, Any]:
        msg = AIMessage(
            "Je n'ai pas réussi à répondre en un nombre raisonnable d'étapes. "
            "Peux-tu reformuler ou préciser ta question ?"
        )
        return {
            "messages": [msg],
            "verification": {
                "ok": True,
                "checked": [],
                "supported": [],
                "derived": [],
                "unsupported": [],
                "note": "limite d'étapes atteinte",
            },
        }

    def after_agent(state: AgentState) -> str:
        last = state["messages"][-1]
        if isinstance(last, HumanMessage):  # message illisible
            return "agent" if state["repairs"] <= MAX_REPAIRS and state["steps"] < max_steps else "give_up"
        if last.tool_calls:
            return "tools" if state["steps"] < max_steps else "give_up"
        return "verify"

    def after_verify(state: AgentState) -> str:
        return "agent" if isinstance(state["messages"][-1], HumanMessage) else END

    g = StateGraph(AgentState)
    g.add_node("agent", agent)
    g.add_node("tools", tools)
    g.add_node("verify", verify)
    g.add_node("give_up", give_up)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", after_agent, ["agent", "tools", "verify", "give_up"])
    g.add_edge("tools", "agent")
    g.add_conditional_edges("verify", after_verify, ["agent", END])
    g.add_edge("give_up", END)
    return g.compile()


def initial_state(question: str, history: list[dict[str, str]] | None = None) -> AgentState:
    msgs: list[AnyMessage] = []
    for turn in history or []:
        msgs.append(HumanMessage(turn["content"]) if turn["role"] == "user" else AIMessage(turn["content"]))
    msgs.append(HumanMessage(question))
    return {
        "question": question,
        "messages": msgs,
        "tool_outputs": [],
        "trace": [],
        "steps": 0,
        "retries": 0,
        "repairs": 0,
        "verification": None,
    }


def final_answer(state: AgentState) -> str:
    for msg in reversed(state["messages"]):
        if isinstance(msg, AIMessage) and not msg.tool_calls:
            return str(msg.content)
    return ""


def artifacts(state: AgentState) -> list[dict[str, Any]]:
    """Résultats à afficher dans l'interface (cartes des tirs)."""
    return [o["result"] for o in state.get("tool_outputs", []) if o["result"].get("_display")]


def stream_events(graph, question: str, history: list[dict[str, str]] | None = None) -> Iterator[dict[str, Any]]:
    """Événements pour l'interface : étapes de l'agent, puis la réponse finale vérifiée."""
    state: dict[str, Any] = dict(initial_state(question, history))
    t0 = time.perf_counter()
    for update in graph.stream(initial_state(question, history), stream_mode="updates"):
        for _node, delta in update.items():
            for key, value in (delta or {}).items():
                if key in ("messages", "tool_outputs", "trace"):
                    state[key] = state.get(key, []) + list(value)
                else:
                    state[key] = value
            for step in (delta or {}).get("trace", []):
                yield {"event": "step", "data": step}
            for out in (delta or {}).get("tool_outputs", []):
                if out["result"].get("_display"):
                    yield {"event": "artifact", "data": out["result"]}
    yield {
        "event": "answer",
        "data": {
            "answer": final_answer(state),
            "verification": state.get("verification"),
            "latency_ms": round((time.perf_counter() - t0) * 1000),
            "input_tokens": sum(s.get("input_tokens", 0) for s in state["trace"] if s["type"] == "llm"),
            "output_tokens": sum(s.get("output_tokens", 0) for s in state["trace"] if s["type"] == "llm"),
            "tools_used": [s["name"] for s in state["trace"] if s["type"] == "tool"],
        },
    }

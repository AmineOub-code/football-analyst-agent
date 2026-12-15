"""Faux LLM scripté : teste le graphe de bout en bout sans serveur de modèle (tests et CI)."""

from __future__ import annotations

import itertools
from typing import Any

from langchain_core.messages import AIMessage

_ids = itertools.count(1)


def call(tool: str, /, **args: Any) -> AIMessage:
    """Réponse du LLM qui appelle un outil."""
    return AIMessage("", tool_calls=[{"name": tool, "args": args, "id": f"call_{next(_ids)}"}])


def say(text: str, input_tokens: int = 100, output_tokens: int = 20) -> AIMessage:
    """Réponse finale du LLM."""
    return AIMessage(
        text,
        usage_metadata={
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        },
    )


class ScriptedLLM:
    def __init__(self, script: list[AIMessage]) -> None:
        self.script = list(script)
        self.calls: list[list[Any]] = []
        self.bound_tools: list[Any] = []

    def bind_tools(self, tools: list[Any]) -> ScriptedLLM:
        self.bound_tools = tools
        return self

    def invoke(self, messages: list[Any]) -> AIMessage:
        self.calls.append(list(messages))
        if not self.script:
            raise RuntimeError("Le script du faux LLM est épuisé.")
        return self.script.pop(0)

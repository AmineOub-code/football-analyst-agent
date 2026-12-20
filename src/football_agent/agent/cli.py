"""Poser une question à l'agent depuis le terminal.

Usage : fa-ask "Combien de buts Messi a-t-il marqués à la Coupe du monde 2022 ?"
"""

from __future__ import annotations

import argparse
import json
import sys

from openai import APIConnectionError

from football_agent.agent.graph import build_graph, stream_events
from football_agent.agent.llm import get_llm
from football_agent.agent.tools import FootballDB, Toolbox


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyste football IA")
    parser.add_argument("question")
    parser.add_argument("--trace", action="store_true", help="affiche chaque étape de l'agent")
    args = parser.parse_args()

    try:
        _run(args.question, args.trace)
    except FileNotFoundError as exc:  # base ou modèle xG absents
        sys.exit(f"Erreur : {exc}")
    except APIConnectionError:
        llm = get_llm()
        base_url = getattr(llm, "openai_api_base", None) or "?"
        sys.exit(
            f"Erreur : impossible de joindre le LLM ({base_url}).\n"
            "Lancez Ollama (`ollama serve` puis `ollama pull qwen2.5:7b-instruct`) "
            "ou configurez une API dans .env (voir .env.example)."
        )


def _run(question: str, trace: bool) -> None:
    graph = build_graph(Toolbox(FootballDB()), get_llm())
    for event in stream_events(graph, question):
        data = event["data"]
        if event["event"] == "step" and trace:
            if data["type"] == "tool":
                print(f"  → {data['name']}({json.dumps(data['args'], ensure_ascii=False)}) {data['latency_ms']} ms")
            elif data["type"] == "verify":
                print(
                    f"  ✓ vérification : {len(data['supported']) + len(data['derived'])} chiffre(s) sourcé(s), "
                    f"{len(data['unsupported'])} non sourcé(s)"
                )
        elif event["event"] == "answer":
            v = data["verification"] or {}
            print("\n" + data["answer"] + "\n")
            badge = "chiffres vérifiés" if v.get("ok") else f"chiffres NON vérifiés : {v.get('unsupported')}"
            print(f"[{badge} · {data['latency_ms']} ms · {data['input_tokens']}+{data['output_tokens']} tokens]")


if __name__ == "__main__":
    main()

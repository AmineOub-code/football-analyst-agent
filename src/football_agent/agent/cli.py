"""Poser une question à l'agent depuis le terminal.

Usage : fa-ask "Combien de buts Messi a-t-il marqués à la Coupe du monde 2022 ?"
"""

from __future__ import annotations

import argparse
import json

from football_agent.agent.graph import build_graph, stream_events
from football_agent.agent.llm import get_llm
from football_agent.agent.tools import FootballDB, Toolbox


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyste football IA")
    parser.add_argument("question")
    parser.add_argument("--trace", action="store_true", help="affiche chaque étape de l'agent")
    args = parser.parse_args()

    graph = build_graph(Toolbox(FootballDB()), get_llm())
    for event in stream_events(graph, args.question):
        data = event["data"]
        if event["event"] == "step" and args.trace:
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

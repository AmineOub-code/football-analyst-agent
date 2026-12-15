"""Évaluation de l'agent sur le jeu de questions de référence (golden.yaml).

Mesures : exactitude des réponses, choix des outils, taux de réponses vérifiées, latence, tokens.
Usage : fa-eval                  (toutes les questions, LLM configuré par FA_LLM_*)
        fa-eval --limit 5        (les 5 premières)
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import unicodedata
from pathlib import Path
from typing import Any

import duckdb
import yaml

from football_agent.agent.graph import build_graph, stream_events
from football_agent.agent.tools import FootballDB, Toolbox
from football_agent.agent.verifier import extract_numbers, parse_number
from football_agent.config import get_settings
from football_agent.data.quality import connect_readonly

GOLDEN = Path(__file__).with_name("golden.yaml")
REFUSAL_MARKERS = [
    "pas de donnee",
    "pas dans les donnees",
    "aucune donnee",
    "ne permet",
    "ne permettent",
    "introuvable",
    "pas disponible",
    "ne dispose",
    "pas trouve",
    "ne figure pas",
    "ne couvre",
    "ne contiennent pas",
    "uniquement les matchs du",
    "seulement les matchs du",
    "n'est pas present",
    "pas de match",
]


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def expected_values(con: duckdb.DuckDBPyConnection, item: dict[str, Any]) -> list[Any]:
    row = con.execute(item["sql"]).fetchone()
    return [] if row is None else list(row)


def number_in_answer(expected: float, answer: str, decimals: int) -> bool:
    for tok in extract_numbers(answer):
        value, dec, pct = parse_number(tok)
        if pct or dec < max(decimals - 1, 0):
            continue
        if abs(value - expected) <= 0.5 * 10 ** (-dec) + 1e-9:
            return True
    return False


def grade(item: dict[str, Any], expected: list[Any], answer: str) -> bool:
    if item.get("expect_refusal"):
        return any(m in _norm(answer) for m in REFUSAL_MARKERS)
    decimals = int(item.get("decimals", 0))
    for value in expected:
        if isinstance(value, str):
            last = _norm(value).split()[-1]
            if last not in _norm(answer):
                return False
        elif not number_in_answer(float(value), answer, decimals):
            return False
    return True


def run(graph, items: list[dict[str, Any]], db_path: Path) -> dict[str, Any]:
    con = connect_readonly(db_path)
    results = []
    for item in items:
        expected = expected_values(con, item) if "sql" in item else []
        t0 = time.perf_counter()
        error, answer_data = None, {}
        try:
            for ev in stream_events(graph, item["question"]):
                if ev["event"] == "answer":
                    answer_data = ev["data"]
        except Exception as exc:  # une question qui plante compte comme fausse, on continue
            error = f"{type(exc).__name__}: {exc}"
        answer = answer_data.get("answer", "")
        tools = answer_data.get("tools_used", [])
        results.append(
            {
                "id": item["id"],
                "question": item["question"],
                "expected": expected if expected else ("refus" if item.get("expect_refusal") else None),
                "answer": answer,
                "correct": bool(answer) and grade(item, expected, answer),
                "tool_ok": any(t in item.get("tools", []) for t in tools),
                "tools_used": tools,
                "verified": bool((answer_data.get("verification") or {}).get("ok")),
                "latency_s": round(time.perf_counter() - t0, 2),
                "tokens": answer_data.get("input_tokens", 0) + answer_data.get("output_tokens", 0),
                "error": error,
            }
        )
    con.close()
    n = len(results)
    lat = [r["latency_s"] for r in results]
    summary = {
        "questions": n,
        "accuracy": round(sum(r["correct"] for r in results) / n, 3) if n else 0,
        "tool_selection": round(sum(r["tool_ok"] for r in results) / n, 3) if n else 0,
        "verified_answers": round(sum(r["verified"] for r in results) / n, 3) if n else 0,
        "errors": sum(r["error"] is not None for r in results),
        "latency_median_s": round(statistics.median(lat), 2) if lat else 0,
        "latency_p95_s": round(sorted(lat)[max(0, int(0.95 * n) - 1)], 2) if lat else 0,
        "tokens_mean": round(statistics.mean(r["tokens"] for r in results)) if n else 0,
    }
    return {"summary": summary, "results": results}


def write_report(report: dict[str, Any], model: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "agent_eval.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    s = report["summary"]
    lines = [
        "# Évaluation de l'agent",
        "",
        f"Modèle : `{model}`. Rapport généré par `fa-eval`. Ne pas modifier à la main.",
        "",
        "| Mesure | Valeur |",
        "| --- | --- |",
        f"| Questions | {s['questions']} |",
        f"| Réponses justes | {s['accuracy']:.0%} |",
        f"| Bon outil appelé | {s['tool_selection']:.0%} |",
        f"| Réponses dont tous les chiffres sont vérifiés | {s['verified_answers']:.0%} |",
        f"| Erreurs | {s['errors']} |",
        f"| Latence médiane / p95 | {s['latency_median_s']} s / {s['latency_p95_s']} s |",
        f"| Tokens moyens par question | {s['tokens_mean']} |",
        "",
        "| Question | Attendu | Juste | Outils | Vérifiée |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in report["results"]:
        lines.append(
            f"| {r['question']} | {r['expected']} | {'oui' if r['correct'] else 'non'} | "
            f"{', '.join(r['tools_used']) or '-'} | {'oui' if r['verified'] else 'non'} |"
        )
    path = out_dir / "agent_eval.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue l'agent sur golden.yaml")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    from football_agent.agent.llm import get_llm

    s = get_settings()
    items = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))[: args.limit]
    graph = build_graph(Toolbox(FootballDB()), get_llm())
    report = run(graph, items, s.db_path)
    path = write_report(report, s.llm_model, s.reports_dir)
    print(json.dumps(report["summary"], indent=2, ensure_ascii=False))
    print(f"Rapport : {path}")


if __name__ == "__main__":
    main()

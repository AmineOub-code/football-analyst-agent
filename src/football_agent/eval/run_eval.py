"""Évaluation de l'agent sur le jeu de questions de référence (golden.yaml), avec un vrai LLM.

Chaque question est posée une fois. On garde deux réponses de la même exécution : le brouillon (la première
réponse du LLM, celle qu'on afficherait sans contrôle des chiffres) et la réponse finale, après le contrôle et la
reprise éventuelle. Les deux réglages sont donc comparés à LLM, outils et résultats identiques.

Usage : fa-eval                          (toutes les questions, LLM configuré par FA_LLM_*)
        fa-eval --shard 1/2 --out x.json (la première moitié, pour répartir le travail sur deux machines)
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import time
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import yaml
from langchain_core.messages import HumanMessage

from football_agent.agent.graph import build_graph, compact_for_llm, final_answer, initial_state
from football_agent.agent.tools import FootballDB, Toolbox
from football_agent.agent.verifier import AFTER_RE, KINDS, Claim, Verification, extract_claims
from football_agent.config import get_settings
from football_agent.data.quality import connect_readonly

GOLDEN = Path(__file__).with_name("golden.yaml")
HOLDOUT = Path(__file__).with_name("holdout.yaml")
REFUSAL_RE = re.compile(
    r"(?:\bne |\bn')[^.]{0,80}\bdonnees|\bdonnees[^.]{0,60}(?:\bne |\bn')"  # « n'a joué aucun match dans les données »
    r"|(?:pas de|pas d'|aucune?) (?:donnee|information|match|resultat)|introuvable|pas (?:pu )?(?:trouver?|trouve)\b"
    r"|ne (?:trouve|peux|peut|sais|permet|dispose|figure|couvre|contien)|pas (?:disponible|acces|reussi|present)"
    r"|impossible|(?:uniquement|seulement) les matchs du"
)
# « Je vais exécuter une requête » : l'agent annonce une étape au lieu de répondre.
ANNOUNCE_RE = re.compile(r"\bje (?:vais|regarde|cherche)\b|\bj'(?:utilise|execute)\b")
WON_RE = re.compile(r"gagné|remporté", re.I)
# Les données nomment les équipes en anglais, l'agent répond en français (« l'Espagne », « l'équipe espagnole »).
FRENCH_TEAMS = {"Argentina": "argentin", "Spain": "espagn"}


def _norm(text: str) -> str:
    text = text.replace("’", "'")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def expected_values(con: duckdb.DuckDBPyConnection, item: dict[str, Any]) -> list[Any]:
    row = con.execute(item["sql"]).fetchone()
    return [] if row is None else list(row)


def _fields(item: dict[str, Any]) -> set[str] | None:
    unit = AFTER_RE.match(item["unit"]) if item.get("unit") else None
    return KINDS[int(unit.lastgroup[1:])][1] if unit else None


def relevant_claims(answer: str, item: dict[str, Any]) -> list[Claim]:
    """Les nombres de la réponse qui ont la nature demandée : « 7 matchs » ne compte pas quand on attend des buts."""
    fields = _fields(item)
    claims = [c for c in extract_claims(answer, item.get("question", "")) if not c.pct or item.get("unit") == "xG"]

    def same_kind(c: Claim) -> bool:
        if not fields or c.kind is None or KINDS[c.kind][1] & fields:
            return True
        return "wins" in fields and "matches" in KINDS[c.kind][1] and bool(WON_RE.search(c.sentence))

    return [c for c in claims if same_kind(c)]  # « a gagné tous ses 7 matchs » : 7 victoires


def _equals(c: Claim, expected: float) -> bool:
    value, decimals = (c.value / 100, c.decimals + 2) if c.pct else (c.value, c.decimals)  # « 72 % » vaut 0,72 xG
    return abs(abs(value) - expected) <= 0.5 * 10 ** (-decimals) + 1e-9


def grade(item: dict[str, Any], expected: list[Any], answer: str, verification: dict[str, Any] | None = None) -> str:
    """« juste », « sans réponse » (l'agent dit à tort qu'il ne sait pas, ou se tait) ou « faux »."""
    if not answer.strip():
        return "sans réponse"
    refuses = bool(REFUSAL_RE.search(_norm(answer)))
    announces = bool(ANNOUNCE_RE.search(_norm(answer)))
    if item.get("expect_refusal"):
        # Refuser tout en avançant un chiffre que les outils n'ont pas donné, c'est inventer.
        return "juste" if refuses and not (verification or {}).get("unsupported") else "faux"
    claims, decimals = relevant_claims(answer, item), int(item.get("decimals", 0))
    precise = [c for c in claims if c.decimals + 2 * c.pct >= decimals - 1]
    for value in expected:
        if isinstance(value, str):
            names = [value, FRENCH_TEAMS.get(value, value)]
            found = any(_norm(n).split()[-1] in _norm(answer) for n in names)
        else:
            hit = next((c for c in precise if _equals(c, float(value))), None)
            found = hit is not None
            if found:
                precise.remove(hit)  # un score de 3-3 demande deux fois le nombre 3
        if not found:
            return "sans réponse" if (refuses or announces) and not claims else "faux"
    return "juste"


def regrade(results: list[dict[str, Any]], items: list[dict[str, Any]]) -> None:
    """Renote des réponses enregistrées, sans rappeler le LLM (utile quand le correcteur se trompait)."""
    by_id = {i["id"]: i for i in items}
    for r in results:
        if r["error"]:
            continue
        checks = [s for s in r["steps"] if s["type"] == "verify"] or [None]
        expected = [] if r["expected"] == "refus" else r["expected"]
        r["draft_outcome"] = grade(by_id[r["id"]], expected, r["draft"], checks[0])
        r["outcome"] = grade(by_id[r["id"]], expected, r["answer"], checks[-1])


def ask(graph, question: str) -> dict[str, Any]:
    """Pose une question et garde toutes les étapes : appels du LLM, outils et résultats, contrôles, réponses."""
    steps: list[dict[str, Any]] = []
    messages: list[Any] = []
    t0 = time.perf_counter()
    for update in graph.stream(initial_state(question), stream_mode="updates"):
        for node, delta in update.items():
            delta = delta or {}
            messages += delta.get("messages", [])
            trace = delta.get("trace", [])
            if node == "agent":
                content = "" if "unreadable" in trace[0] else str(delta["messages"][0].content or "")
                steps.append({**trace[0], "content": content})
            elif node == "tools":
                for step, out in zip(trace, delta["tool_outputs"], strict=True):
                    steps.append({**step, "result": json.loads(compact_for_llm(out["result"]))})
            elif node == "verify":
                feedback = [m.content for m in delta.get("messages", []) if isinstance(m, HumanMessage)]
                steps.append({**trace[0], "feedback": feedback[0] if feedback else None})
            else:
                steps.append({"type": node})
    return {
        "answer": final_answer({"messages": messages}),
        "steps": steps,
        "latency_s": round(time.perf_counter() - t0, 2),
    }


def evaluate(graph, item: dict[str, Any], expected: list[Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"answer": "", "steps": [], "latency_s": 0.0}
    error = None
    try:
        out = ask(graph, item["question"])
    except Exception as exc:  # une question qui plante compte comme sans réponse, on continue
        error = f"{type(exc).__name__}: {exc}"
    steps, answer = out["steps"], out["answer"]
    checks = [s for s in steps if s["type"] == "verify"]
    first, last = (checks[0], checks[-1]) if checks else (Verification().as_dict(),) * 2
    # Le brouillon est la réponse du LLM juste avant le premier contrôle.
    draft = steps[steps.index(checks[0]) - 1]["content"] if checks else answer
    tools = [s["name"] for s in steps if s["type"] == "tool"]
    llm = [s for s in steps if s["type"] == "llm"]
    return {
        "id": item["id"],
        "question": item["question"],
        "expected": "refus" if item.get("expect_refusal") else expected,
        "draft": draft,
        "draft_outcome": grade(item, expected, draft, first),
        "draft_flagged": not first["ok"],
        "answer": answer,
        "outcome": grade(item, expected, answer, last),
        "flagged": not last["ok"],
        "retried": len(checks) > 1,
        "tools_used": tools,
        "tool_ok": not item["tools"] or any(t in item["tools"] for t in tools),
        "tool_errors": sum(bool(s["error"]) for s in steps if s["type"] == "tool"),
        "latency_s": out["latency_s"],
        "input_tokens": sum(s["input_tokens"] for s in llm),
        "output_tokens": sum(s["output_tokens"] for s in llm),
        "steps": steps,
        "error": error,
    }


def run(graph, items: list[dict[str, Any]], db_path: Path, on_result: Callable | None = None) -> list[dict[str, Any]]:
    con = connect_readonly(db_path)
    results = []
    for item in items:
        results.append(evaluate(graph, item, expected_values(con, item) if "sql" in item else []))
        if on_result:
            on_result(results)
    con.close()
    return results


def environment() -> dict[str, Any]:
    """Ce qu'il faut pour interpréter les latences et refaire la mesure."""
    s = get_settings()
    cpu = platform.processor() or platform.machine()
    info = Path("/proc/cpuinfo")
    if info.exists():
        cpu = next((ln.split(":", 1)[1].strip() for ln in info.read_text().splitlines() if "model name" in ln), cpu)
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.CalledProcessError):
        commit = ""
    return {
        "model": s.llm_model,
        "temperature": s.llm_temperature,
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "machine": f"{cpu}, {os.cpu_count()} cœurs",
        "commit": commit.strip(),
        "server": os.environ.get("FA_EVAL_SERVER", ""),
        "run_url": os.environ.get("FA_EVAL_RUN_URL", ""),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue l'agent sur golden.yaml")
    parser.add_argument("--questions", type=Path, default=GOLDEN, help="golden.yaml ou holdout.yaml")
    parser.add_argument("--limit", type=int, default=None, help="seulement les N premières questions")
    parser.add_argument("--shard", default="1/1", help="i/n : une question sur n, à partir de la i-ème")
    parser.add_argument("--out", type=Path, default=None, help="fichier JSON (défaut : reports/agent_eval.json)")
    args = parser.parse_args()
    from football_agent.agent.llm import get_llm
    from football_agent.eval.report import write_markdown

    s = get_settings()
    i, n = map(int, args.shard.split("/"))
    items = yaml.safe_load(args.questions.read_text(encoding="utf-8"))[: args.limit][i - 1 :: n]
    out = args.out or s.reports_dir / "agent_eval.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = {**environment(), "set": args.questions.stem}

    def save(results: list[dict[str, Any]]) -> None:  # après chaque question : une coupure ne perd rien
        payload = [{"meta": meta, "results": results}]
        out.write_text(json.dumps(payload, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        r = results[-1]
        print(f"{r['id']:26} {r['outcome']:13} {r['latency_s']:7.1f} s  {r['answer'][:100]!r}", flush=True)

    run(build_graph(Toolbox(FootballDB()), get_llm()), items, s.db_path, save)
    if n == 1:
        print(f"Rapport : {write_markdown(json.loads(out.read_text(encoding='utf-8')), out.with_suffix('.md'))}")


if __name__ == "__main__":
    main()

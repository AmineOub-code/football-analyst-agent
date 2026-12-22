"""Rapport d'évaluation et données de la démo, à partir des exécutions enregistrées par run_eval.

Usage : python -m football_agent.eval.report resultats/*.json
        → reports/agent_eval.json, reports/agent_eval.md, demo/football-replay-data.js
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any

import yaml

from football_agent.config import ROOT, get_settings
from football_agent.eval.run_eval import GOLDEN, HOLDOUT, regrade

COMMENTS = ROOT / "demo" / "comments.yaml"
DEMO_ROWS = 8  # lignes de résultat affichées par la démo


def merge(paths: list[Path]) -> list[dict[str, Any]]:
    """Regroupe par jeu de questions et par modèle les fichiers produits par `fa-eval --shard`."""
    runs: dict[tuple[str, str], dict[str, Any]] = {}
    for path in paths:
        for part in json.loads(path.read_text(encoding="utf-8")):
            key = (part["meta"].get("set", "golden"), part["meta"]["model"])
            run = runs.setdefault(key, {"meta": {**part["meta"], "machines": []}, "results": []})
            for machine in part["meta"].get("machines") or [part["meta"]["machine"]]:
                if machine not in run["meta"]["machines"]:
                    run["meta"]["machines"].append(machine)
            run["results"] += part["results"]
    for run in runs.values():
        run["results"].sort(key=lambda r: (r["expected"] == "refus", r["id"]))
    return [runs[k] for k in sorted(runs)]  # golden avant holdout


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(results)
    latencies = sorted(r["latency_s"] for r in results)

    def side(outcome: str, flagged: str | None) -> dict[str, int]:
        wrong = [r for r in results if r[outcome] == "faux"]
        right = [r for r in results if r[outcome] == "juste"]
        return {
            "correct": len(right),
            "correct_answers": sum(r["expected"] != "refus" for r in right),
            "correct_refusals": sum(r["expected"] == "refus" for r in right),
            "no_answer": sum(r[outcome] == "sans réponse" for r in results),
            "wrong_silent": sum(not (flagged and r[flagged]) for r in wrong),
            "wrong_flagged": sum(bool(flagged and r[flagged]) for r in wrong),
            "correct_flagged": sum(bool(flagged and r[flagged]) for r in right),
        }

    return {
        "questions": n,
        "refusal_questions": sum(r["expected"] == "refus" for r in results),
        "without_check": side("draft_outcome", None),
        "with_check": side("outcome", "flagged"),
        "retried": sum(r["retried"] for r in results),
        "fixed_by_retry": sum(
            r["retried"] and r["draft_outcome"] != "juste" and r["outcome"] == "juste" for r in results
        ),
        "broken_by_retry": sum(
            r["retried"] and r["draft_outcome"] == "juste" and r["outcome"] != "juste" for r in results
        ),
        "tool_ok": sum(r["tool_ok"] for r in results),
        "tool_errors": sum(r["tool_errors"] for r in results),
        "errors": sum(r["error"] is not None for r in results),
        "latency_median_s": round(statistics.median(latencies), 1) if n else 0,
        "latency_p95_s": round(latencies[max(0, round(0.95 * n) - 1)], 1) if n else 0,
        "tokens_mean": round(statistics.mean(r["input_tokens"] + r["output_tokens"] for r in results)) if n else 0,
    }


def _cell(value: Any) -> str:
    if isinstance(value, list):
        value = ", ".join(str(round(v, 2)) if isinstance(v, float) else str(v) for v in value)
    return " ".join(str(value).split()).replace("|", "\\|")


def _summary_tables(runs: list[dict[str, Any]]) -> list[str]:
    sums = [summarize(r["results"]) for r in runs]
    out: list[str] = []
    head = ["Mesure"]
    for run in runs:
        head += [f"{run['meta']['model']}, sans contrôle", f"{run['meta']['model']}, avec contrôle"]
    out += ["", "| " + " | ".join(head) + " |", "| --- " * len(head) + "|"]

    def row(label: str, cells: list[Any]) -> None:
        out.append(f"| {label} | " + " | ".join(str(c) for c in cells) + " |")

    def both(label: str, key: str, total: str | None = None) -> None:
        cells = []
        for s in sums:
            answerable = s["questions"] - s["refusal_questions"]
            size = {"all": s["questions"], "answers": answerable, "refusals": s["refusal_questions"], None: None}[total]
            cells += [f"{s[w][key]}" + (f" / {size}" if size else "") for w in ("without_check", "with_check")]
        row(label, cells)

    both("**Réponses justes**", "correct", "all")
    both("dont questions chiffrées", "correct_answers", "answers")
    both("dont « je ne sais pas » attendus", "correct_refusals", "refusals")
    both("**Réponses fausses affichées sans avertissement**", "wrong_silent")
    both("Réponses fausses affichées avec un avertissement", "wrong_flagged")
    both("Sans réponse alors que la donnée existe", "no_answer")
    both("Réponses justes affichées avec un avertissement", "correct_flagged")
    names = [r["meta"]["model"] for r in runs]
    out += ["", "| Mesure | " + " | ".join(names) + " |", "| --- " * (len(names) + 1) + "|"]
    row("Réponses renvoyées à corriger", [s["retried"] for s in sums])
    row("Corrigées / abîmées par la reprise", [f"{s['fixed_by_retry']} / {s['broken_by_retry']}" for s in sums])
    row("Bon outil appelé", [f"{s['tool_ok']} / {s['questions']}" for s in sums])
    row("Appels d'outils en erreur", [s["tool_errors"] for s in sums])
    row("Questions interrompues par une erreur", [s["errors"] for s in sums])
    row("Latence médiane / p95", [f"{s['latency_median_s']} s / {s['latency_p95_s']} s" for s in sums])
    row("Jetons moyens par question", [s["tokens_mean"] for s in sums])
    return out


SETS = {
    "golden": "Jeu de référence (golden.yaml)",
    "holdout": "Jeu réservé (holdout.yaml), jamais utilisé pour corriger l'agent",
}


def write_markdown(runs: list[dict[str, Any]], path: Path) -> Path:
    out = [
        "# Évaluation de l'agent avec un vrai LLM",
        "",
        "Rapport généré par `fa-eval`. Ne pas modifier à la main.",
        "",
    ]
    for run in runs:
        m = run["meta"]
        machines = " ; ".join(m.get("machines") or [m["machine"]])
        out.append(
            f"- `{m['model']}`, {m.get('set', 'golden')}, température {m['temperature']}, {m['date']}, {machines}"
            + (f", {m['server']}" if m.get("server") else "")
            + (f", [exécution]({m['run_url']})" if m.get("run_url") else "")
            + f", commit `{m['commit']}`"
        )
    for name, title in SETS.items():
        if group := [r for r in runs if r["meta"].get("set", "golden") == name]:
            out += ["", f"## {title}", *_summary_tables(group)]
    out += [
        "",
        "« Sans contrôle » : la première réponse du LLM. « Avec contrôle » : la réponse finale de la même exécution,",
        "après vérification des chiffres et reprise éventuelle. « Avec un avertissement » : un nombre de la réponse",
        "n'est dans aucun résultat d'outil. Une réponse juste peut donc être signalée : le LLM a répondu de mémoire.",
    ]
    for run in runs:
        out += ["", f"## Détail : {run['meta']['model']}, {run['meta'].get('set', 'golden')}", ""]
        out += ["| Question | Attendu | Sans contrôle | Avec contrôle | Signalée | Outils | Durée | Réponse finale |"]
        out += ["| --- " * 8 + "|"]
        for r in run["results"]:
            tools = ", ".join(dict.fromkeys(r["tools_used"])) or "aucun"
            cells = [r["question"], r["expected"], r["draft_outcome"], r["outcome"], "oui" if r["flagged"] else ""]
            out.append("| " + " | ".join(_cell(c) for c in [*cells, tools, f"{r['latency_s']} s", r["answer"]]) + " |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path


def _shorten(result: dict[str, Any]) -> dict[str, Any]:
    """La démo montre le début des longues listes, et dit combien de lignes manquent."""
    short = {}
    for k, v in result.items():
        if isinstance(v, list) and len(v) > DEMO_ROWS:
            short[k] = v[:DEMO_ROWS]
            short[f"{k}_hidden"] = len(v) - DEMO_ROWS
        else:
            short[k] = v
    return short


def write_demo(runs: list[dict[str, Any]], path: Path, comments: dict[str, dict[str, str]] | None = None) -> Path:
    """Toutes les exécutions, réussies ou non : la démo ne choisit pas ses questions."""
    data = {"runs": []}
    for run in runs:
        model, items = run["meta"]["model"], []
        for r in run["results"]:
            steps = [{**s, "result": _shorten(s["result"])} if s["type"] == "tool" else s for s in r["steps"]]
            comment = (comments or {}).get(model, {}).get(r["id"])
            items.append({**{k: v for k, v in r.items() if k != "draft"}, "steps": steps, "comment": comment})
        data["runs"].append(
            {"meta": {"set": "golden", **run["meta"]}, "summary": summarize(run["results"]), "results": items}
        )
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str).replace("</", "<\\/")
    path.write_text(
        "// Exécutions réelles de l'agent, enregistrées par .github/workflows/eval-llm.yml. Fichier généré par\n"
        "// python -m football_agent.eval.report. Ne pas modifier. Données : StatsBomb Open Data.\n"
        f"(function (root) {{ var data = {body};\n"
        "if (typeof module !== 'undefined' && module.exports) module.exports = data; else root.FA_REPLAY = data;\n"
        "})(typeof window !== 'undefined' ? window : globalThis);\n",
        encoding="utf-8",
    )
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Rapport et données de la démo")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--reports", type=Path, default=get_settings().reports_dir)
    parser.add_argument("--demo", type=Path, default=ROOT / "demo" / "football-replay-data.js")
    args = parser.parse_args()
    runs = merge(args.files)
    for run in runs:
        questions = HOLDOUT if run["meta"].get("set") == "holdout" else GOLDEN
        regrade(run["results"], yaml.safe_load(questions.read_text(encoding="utf-8")))
    args.reports.mkdir(parents=True, exist_ok=True)
    full = json.dumps(runs, indent=1, ensure_ascii=False, default=str)
    (args.reports / "agent_eval.json").write_text(full, encoding="utf-8")
    write_markdown(runs, args.reports / "agent_eval.md")
    comments = yaml.safe_load(COMMENTS.read_text(encoding="utf-8")) if COMMENTS.exists() else {}
    write_demo(runs, args.demo, comments)
    print(
        json.dumps(
            {f"{r['meta']['model']} {r['meta'].get('set')}": summarize(r["results"]) for r in runs},
            indent=1,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

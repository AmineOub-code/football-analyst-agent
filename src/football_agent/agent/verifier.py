"""Vérification des chiffres : chaque nombre de la réponse doit venir d'un résultat d'outil.

Un nombre est accepté s'il apparaît dans les résultats d'outils (à l'arrondi près de la réponse),
s'il se déduit de deux chiffres de synthèse par une différence, un ratio ou un pourcentage,
ou s'il figure déjà dans la question. Les années et saisons sont ignorées.

Les déductions ne portent que sur les chiffres de synthèse vus par le LLM (pas sur les centaines de
coordonnées d'une carte des tirs) : sinon presque n'importe quel nombre finirait par « s'expliquer ».
"""

from __future__ import annotations

import itertools
import json
import re
from dataclasses import dataclass, field
from typing import Any

NUMBER_RE = re.compile(r"(?<![\w/])[-−]?\d+(?:[   ]\d{3})*(?:[.,]\d+)?\s?%?(?![\w/])")
SEASON_RE = re.compile(r"\b(19|20)\d{2}\s*[/-]\s*(19|20)?\d{2}\b")
DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b")
MAX_PAIRWISE = 120  # au-delà, pas de déduction : trop de combinaisons possibles


@dataclass
class Verification:
    checked: list[str] = field(default_factory=list)
    supported: list[str] = field(default_factory=list)
    derived: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.unsupported

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "checked": self.checked,
            "supported": self.supported,
            "derived": self.derived,
            "unsupported": self.unsupported,
        }


def parse_number(token: str) -> tuple[float, int, bool]:
    """Renvoie (valeur, nombre de décimales, est un pourcentage). Gère « 13,87 », « 1 304 », « 72 % »."""
    t = token.strip().replace("−", "-")
    pct = t.endswith("%")
    t = t.rstrip("%").strip()
    t = re.sub(r"[   ]", "", t)
    t = t.replace(",", ".")
    decimals = len(t.split(".")[1]) if "." in t else 0
    return float(t), decimals, pct


def extract_numbers(text: str) -> list[str]:
    cleaned = SEASON_RE.sub(" ", DATE_RE.sub(" ", text))
    out = []
    for m in NUMBER_RE.finditer(cleaned):
        tok = m.group(0).strip()
        value, _, pct = parse_number(tok)
        if not pct and 1900 <= value <= 2100 and float(value).is_integer():
            continue  # une année
        out.append(tok)
    return out


def collect_values(obj: Any) -> set[float]:
    """Toutes les valeurs numériques d'un résultat d'outil, y compris dans les textes."""
    values: set[float] = set()
    if isinstance(obj, bool):
        return values
    if isinstance(obj, int | float):
        values.add(float(obj))
    elif isinstance(obj, str):
        for tok in NUMBER_RE.findall(obj):
            try:
                values.add(parse_number(tok)[0])
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            values |= collect_values(v)
    elif isinstance(obj, list | tuple):
        for v in obj:
            values |= collect_values(v)
    return values


def _matches(value: float, decimals: int, candidate: float) -> bool:
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    return abs(candidate - value) <= tol


def _values(outputs: list[Any]) -> set[float]:
    values: set[float] = set()
    for out in outputs:
        if isinstance(out, str):
            try:
                out = json.loads(out)
            except json.JSONDecodeError:
                pass
        values |= collect_values(out)
    return values


def verify_answer(
    answer: str, tool_outputs: list[Any], question: str = "", derivable: list[Any] | None = None
) -> Verification:
    """tool_outputs : résultats complets ; derivable : chiffres de synthèse autorisés pour les déductions
    (par défaut les mêmes résultats)."""
    question_values = {parse_number(t)[0] for t in extract_numbers(question)}
    pool = sorted(_values(tool_outputs) | question_values)
    deriv = sorted(_values(derivable if derivable is not None else tool_outputs))
    small_pool = deriv if len(deriv) <= MAX_PAIRWISE else []
    report = Verification()
    for tok in extract_numbers(answer):
        value, decimals, pct = parse_number(tok)
        report.checked.append(tok)
        targets = [value]
        if pct:
            targets.append(value / 100)
        if any(_matches(t, decimals if t == value else decimals + 2, c) for t in targets for c in pool):
            report.supported.append(tok)
            continue
        if value in (0, 1, 2, 3) and not pct and decimals == 0:
            report.supported.append(tok)  # petits entiers de discours (« deux matchs », « 1 tir »)
            continue
        found = False
        for a, b in itertools.permutations(small_pool, 2):
            # Différence : acceptée à l'arrondi près. Ratio et pourcentage : seulement pour un nombre
            # décimal ou un pourcentage (un entier « déduit » par division serait presque toujours fortuit).
            cands = [a - b]
            if b and (pct or decimals > 0):
                cands += [100 * a / b] if pct else [a / b]
            if any(_matches(value, decimals, c) for c in cands):
                found = True
                break
        (report.derived if found else report.unsupported).append(tok)
    return report

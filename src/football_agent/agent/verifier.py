"""Vérification des chiffres : chaque nombre de la réponse doit venir du bon champ d'un résultat d'outil.

Le mot voisin donne la nature du nombre : « 8 buts » ou « Buts : 8 » est comparé aux champs de buts, pas aux tirs
ni aux minutes. Un nombre est accepté :

1. s'il est dans un champ de cette nature (à l'arrondi de la réponse près), ou s'il en est la somme sur les lignes ;
2. s'il se déduit de deux chiffres d'une même ligne (buts − xG, buts / tirs), ou de deux valeurs du même champ quand
   la phrase compare (« 3 buts de plus ») ;
3. s'il figure dans la question, sauf quand il affirme une statistique : « Oui, 47 buts » reste vérifié.

Un nombre sans nature reconnue (« 12 mètres ») est cherché dans tous les champs. Les années, dates, saisons et
« Ligue 1 » sont ignorées. Limites : le sujet de la phrase n'est pas contrôlé (les buts de Messi attribués à Mbappé
passent si les deux sont dans les résultats), « un but » non plus. « Aucun but » vaut 0 et doit être dans les données.
"""

from __future__ import annotations

import itertools
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

NUMBER_RE = re.compile(r"(?<![\w/])[-−]?\d+(?:[ \u202f\xa0]\d{3})*(?:[.,]\d+)?\s?%?(?![\w/])")
SEASON_RE = re.compile(r"\b(19|20)\d{2}\s*[/-]\s*(19|20)?\d{2}\b|\bLigue [12]\b")
DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b")
MAX_PAIRWISE = 120  # au-delà, pas de différence : trop de combinaisons possibles

GOALS = {"goals", "goals_for", "goals_against", "home_score", "away_score"}
XG = {"xg", "xg_statsbomb", "xg_model", "npxg_statsbomb", "statsbomb_xg", "xg_for", "xg_against"}
# Nature d'un nombre : (mots français, champs des outils). L'ordre compte : « passes décisives » avant « passes ».
KINDS: list[tuple[str, set[str]]] = [
    (r"xg\b|buts? attendus?|expected goals", XG | {"goals_minus_xg"}),
    (r"passes? décisives?", {"assists"}),
    (r"passes? clés?", {"key_passes"}),
    (r"passes?\b", {"passes", "passes_completed"}),
    (r"(?:buts? )?(?:sur )?penalt(?:y|ys|ies)\b", {"penalties", "penalty_goals"}),
    (r"(?:buts? )?encaissés?\b", GOALS - {"goals", "goals_for"}),
    (r"buts?\b|réalisations?\b", GOALS),
    (r"(?:tirs? )?de la tête", {"headers", "shots", "goals"}),
    (r"tirs?\b|frappes?\b|tentatives?\b", {"shots", "shots_count"}),
    (r"victoires?\b|succès\b|(?:matchs? )?(?:gagnés?|remportés?)\b", {"wins"}),
    (r"(?:matchs? )?nuls?\b", {"draws"}),
    (r"défaites?\b|(?:matchs? )?perdus?\b", {"losses"}),
    (r"(?:fois |comme )?titulaires?\b|titularisations?\b", {"starts"}),
    (r"matchs?\b|rencontres?\b|apparitions?\b", {"matches", "row_count"}),
    (r"minutes?\b", {"minutes", "minute"}),
]
KNOWN = set().union({"player", "team", "opponent"}, *(fields for _, fields in KINDS))  # un nom n'est pas un alias SQL
DENOMINATORS = {"matches", "shots", "passes", "goals"}
SKIPPED = {"query", "candidates", "title", "note", "stage"}  # du texte ou des scores de recherche, pas des données

NOUN = "|".join(f"(?P<k{i}>{words})" for i, (words, _) in enumerate(KINDS))
AFTER_RE = re.compile(rf"[\s*]*(?:seuls? |autres )?(?:{NOUN})", re.I)
BEFORE_RE = re.compile(rf"\b(?:{NOUN})[\s*]*(?::|=|(?:est|était) de|de)?[\s*+]*$", re.I)
VERB_RE = re.compile(rf"\b(?=gagné|remporté|perdu|encaissé)(?:{NOUN})\s*$", re.I)  # « perdu 3 matchs » : 3 défaites
SCORE_RE = re.compile(r"\s?[-–]\s?\d+(?![\d/]|[.,]\d)")  # « 3-1 »
OPERATOR_RE = re.compile(r"\s?[-−–+*/]\s\d")  # le nombre emporte parfois l'espace qui le suit
BARE_RE = re.compile(r"[\s*]*(?:$|[).,;:!?(|]|(?:en|à|au|pour|contre|et|dont|face|chez)\b|marqué|encaissé)", re.I)
XG_OF_RE = re.compile(
    r"\bxg (?:d'|de |du |des )[^.,;:]*(?:est|était) (?:de )?[\s*]*$", re.I
)  # « le xG d'un penalty est de 0,72 »
SMALL_TALK_RE = re.compile(r"\s*(?:premi|derni|meilleur|joueur|équipe|compétition|saison)", re.I)
# « N'a marqué aucun but », « n'a pas encaissé de but » : affirme 0. Pas pour les matchs : « aucun match dans les
# données » est une bonne façon de dire qu'on ne sait pas.
ZERO_RE = re.compile(rf"\b(?:aucune?|pas (?:\w+ )?de|aucune? \w+ n'(?:a|ont) \w+ de) (?:{NOUN})", re.I)
NO_ZERO = {"xg", "matches"}
COMPARE_RE = re.compile(r"écart|différence|de plus|de moins|devance|avance|retard", re.I)
NEGATION_RE = re.compile(r"\b(?:pas|non|jamais|faux|inexact)\b", re.I)
XG_KIND = next(i for i, (_, fields) in enumerate(KINDS) if "xg" in fields)
WORDS = "deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split()  # noqa: SIM905
WORD_VALUES = {w: float(i) for i, w in enumerate(WORDS, start=2)}
TOKEN_RE = re.compile(rf"{NUMBER_RE.pattern}|\b(?:{'|'.join(WORDS)})\b", re.I)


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


@dataclass
class Claim:
    """Un nombre de la réponse. kind : indice dans KINDS, None si la nature est inconnue."""

    token: str
    value: float
    decimals: int
    pct: bool
    kind: int | None
    sentence: str


def parse_number(token: str) -> tuple[float, int, bool]:
    """Renvoie (valeur, nombre de décimales, est un pourcentage). Gère « 13,87 », « 1 304 », « 72 % », « douze »."""
    if token.lower() in WORD_VALUES:
        return WORD_VALUES[token.lower()], 0, False
    t = token.strip().replace("−", "-")
    pct = t.endswith("%")
    t = t.rstrip("%").strip()
    t = re.sub(r"[ \u202f\xa0]", "", t)
    t = t.replace(",", ".")
    decimals = len(t.split(".")[1]) if "." in t else 0
    return float(t), decimals, pct


def _kind(match: re.Match | None) -> int | None:
    return int(match.lastgroup[1:]) if match and match.lastgroup else None


def extract_claims(text: str, question: str = "") -> Iterator[Claim]:
    text = SEASON_RE.sub(" ", DATE_RE.sub(" ", text))
    if re.search(r"^\s*1[.)]\s", text, re.M) and re.search(r"^\s*2[.)]\s", text, re.M):
        text = re.sub(r"^\s*\d+[.)]\s", "", text, flags=re.M)  # numéros d'une liste
    asked = _kind(re.search(rf"combien de (?:{NOUN})", question, re.I))
    for line in text.splitlines():
        for m in ZERO_RE.finditer(line):
            kind = _kind(m)
            if kind is not None and not (KINDS[kind][1] & NO_ZERO):
                yield Claim(m.group(0), 0.0, 0, False, kind, line)
        previous = asked  # « Messi 7, Giroud 4 » : un nombre nu garde la nature du précédent
        for m in TOKEN_RE.finditer(line):
            tok, rest, before = m.group(0).strip(), line[m.end() :], line[: m.start()]
            is_score = tok.isdigit() and (SCORE_RE.match(rest) or re.search(r"\d\s?[-–]\s?$", before))
            kind = None if is_score else _kind(VERB_RE.search(before)) or _kind(AFTER_RE.match(rest))
            if kind is None and tok.lower() in WORD_VALUES:
                continue  # « ces deux joueurs » : pas une statistique
            value, decimals, pct = parse_number(tok)
            if value <= 3 and SMALL_TALK_RE.match(rest):
                continue  # « les 3 meilleurs buteurs »
            operand = not is_score and (OPERATOR_RE.match(rest) or re.search(r"\d\s[-−–+*/]\s$", before))
            if operand:  # « xG est de 8 - 4,23 » : 8 n'est pas du xG
                kind = previous = None
            elif kind is None and not is_score:
                kind = XG_KIND if XG_OF_RE.search(before) else _kind(BEFORE_RE.search(before))
            if kind is None and not pct and 1900 <= value <= 2100 and value.is_integer():
                continue  # une année
            if kind is None and not pct:
                if is_score:
                    kind = next(i for i, (_, fields) in enumerate(KINDS) if fields is GOALS)
                elif BARE_RE.match(rest):
                    kind = previous
            previous = kind if kind is not None and not pct else previous
            start = max(before.rfind(". "), before.rfind("? "), before.rfind("! ")) + 1
            end = re.search(r"[.!?](?:\s|$)", rest)
            sentence = before[start:] + tok + (rest[: end.start()] if end else rest)
            yield Claim(tok, value, decimals, pct, kind, sentence)


def extract_numbers(text: str) -> list[str]:
    return [c.token for c in extract_claims(text)]


def collect_rows(obj: Any) -> list[dict[str, list[float]]]:
    """Lignes de chiffres d'un résultat d'outil : {champ: valeurs}. Une liste ajoute la somme de ses colonnes."""
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except json.JSONDecodeError:
            return [{"": [parse_number(t)[0] for t in extract_numbers(obj)]}]
    if isinstance(obj, list | tuple):
        rows = [r for v in obj for r in collect_rows(v)] if all(isinstance(v, dict) for v in obj) else []
        totals: dict[str, float] = {}
        for r in rows:
            for k in r.keys() & KNOWN:
                totals[k] = totals.get(k, 0.0) + sum(r[k])
        return [*rows, {k: [v] for k, v in totals.items()}] if len(rows) > 1 else rows
    if not isinstance(obj, dict):
        return []
    row: dict[str, list[float]] = {}
    nested: list[dict[str, list[float]]] = []
    for k, v in obj.items():
        if k in SKIPPED or isinstance(v, bool) or v is None:
            continue
        if isinstance(v, int | float):
            row[k] = [float(v)]
        elif isinstance(v, str):
            row[k] = [parse_number(t)[0] for t in extract_numbers(v)]
        elif isinstance(v, list) and any(isinstance(x, int | float) for x in v):
            row[k] = [float(x) for x in v if isinstance(x, int | float)]
        else:
            nested += collect_rows(v)
    return [row, *nested]


def _matches(value: float, decimals: int, candidate: float) -> bool:
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    return abs(candidate - value) <= tol


def _derived(claim: Claim, rows: list[dict[str, list[float]]], same_field: list[float]) -> Iterator[float]:
    """Valeurs déductibles : écart entre deux valeurs du même champ, puis écart ou ratio dans une même ligne."""
    if COMPARE_RE.search(claim.sentence) and not claim.pct and len(same_field) <= MAX_PAIRWISE:
        yield from (abs(a - b) for a, b in itertools.combinations(same_field, 2))
    if not (claim.pct or claim.decimals):
        return  # un entier « déduit » par division serait presque toujours fortuit
    fields = KINDS[claim.kind][1] if claim.kind is not None else None
    for row in rows:
        single = {k: v[0] for k, v in row.items() if len(v) == 1}
        for (ka, a), (kb, b) in itertools.permutations(single.items(), 2):
            if not claim.pct and fields and ka in KNOWN and ka not in fields and kb not in fields:
                continue
            if b and (kb in DENOMINATORS or kb not in KNOWN):
                yield 100 * a / b if claim.pct else a / b
            if not claim.pct and ka in GOALS | XG and kb in GOALS | XG:
                yield abs(a - b)


def verify_answer(answer: str, tool_outputs: list[Any], question: str = "") -> Verification:
    """tool_outputs : les résultats tels que le LLM les a vus (il ne peut pas citer honnêtement autre chose)."""
    rows = [r for out in tool_outputs for r in collect_rows(out)]
    asked = {c.value for c in extract_claims(question)}
    report = Verification()
    for c in extract_claims(answer, question):
        report.checked.append(c.token)
        # Un champ inconnu (alias SQL : « n », « total ») peut contenir n'importe quelle statistique.
        fields = KINDS[c.kind][1] if c.kind is not None and not c.pct else None
        pool = [v for r in rows for k, vs in r.items() if not fields or k in fields or k not in KNOWN for v in vs]
        value = abs(c.value)  # « -2 » et « 2 de moins » désignent le même écart
        targets = [(value, c.decimals), (value / 100, c.decimals + 2)] if c.pct else [(value, c.decimals)]
        if any(_matches(t, d, abs(v)) for t, d in targets for v in pool) or (
            value in asked and (not fields or NEGATION_RE.search(c.sentence))
        ):
            report.supported.append(c.token)
        elif any(_matches(value, c.decimals, v) for v in _derived(c, rows, pool)):
            report.derived.append(c.token)
        else:
            report.unsupported.append(c.token)
    return report

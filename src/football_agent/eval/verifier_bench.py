"""Mesure le vérificateur sans LLM : faux nombres acceptés et vrais nombres refusés, sur la vraie base.

Pour chaque joueur ayant marqué, des phrases à trous sont remplies avec les vraies valeurs, puis chaque nombre est
remplacé par une valeur proche mais fausse. Lancement : python -m football_agent.eval.verifier_bench
"""

from __future__ import annotations

from football_agent.agent.graph import check_answer
from football_agent.agent.tools import FootballDB, Toolbox

TEMPLATES = [
    "{p} a marqué {goals} buts en {matches} matchs, pour {xg_statsbomb} xG.",
    "Avec {shots} tirs et {assists} passes décisives, {p} a joué {minutes} minutes.",
    "- Buts : {goals}\n- Tirs : {shots}\n- xG : {xg_statsbomb}",
    "{p} en a marqué {goals}, dont {penalty_goals} sur penalty.",
]


def _fr(value: float) -> str:
    return f"{value:.2f}".replace(".", ",") if isinstance(value, float) else str(value)


def bench(toolbox: Toolbox) -> dict[str, tuple[int, int]]:
    totals = [0, 0], [0, 0], [0, 0]
    scorers = toolbox.db.df("SELECT player, competition_label AS c FROM v_player_stats WHERE goals > 0 ORDER BY 1, 2")
    for player, competition in scorers.itertuples(index=False):
        result = toolbox.player_stats(player, competition)
        if result["player"] != player or len(result["rows"]) != 1:
            continue
        row = result["rows"][0]
        values = {k: v for k, v in row.items() if isinstance(v, int | float)}

        def refused(template: str, shown: dict, player=player, result=result) -> list[str]:
            text = template.format(p=player, **{k: _fr(v) for k, v in shown.items()})
            return check_answer(text, [result], "").unsupported

        for n in set(range(13)) - {row["goals"]}:
            totals[0][0] += not refused("{p} a marqué {goals} buts.", {"goals": n})
            totals[0][1] += 1
        for template in TEMPLATES:
            used = [k for k in values if "{" + k + "}" in template]
            totals[2][0] += len(refused(template, values))
            totals[2][1] += len(used)
            for key in used:
                for gap in (-3, -2, -1, 1, 2, 3):
                    wrong = values[key] + (gap * 0.21 if isinstance(values[key], float) else gap)
                    if wrong >= 0:
                        totals[1][0] += not refused(template, {**values, key: wrong})
                        totals[1][1] += 1
    names = ("faux nombres de buts (0 à 12) acceptés", "nombres altérés acceptés", "vrais nombres refusés")
    return {name: (hits, total) for name, (hits, total) in zip(names, totals, strict=True)}


if __name__ == "__main__":
    for name, (hits, total) in bench(Toolbox(FootballDB())).items():
        print(f"{name} : {hits} / {total} ({hits / total:.1%})")

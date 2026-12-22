import pytest

from football_agent.agent.verifier import extract_numbers, parse_number, verify_answer

TOOL = {"summary": {"shots": 31, "goals": 8, "xg_statsbomb": 4.23, "penalties": 2}}


def test_parse_french_numbers():
    assert parse_number("13,87") == (13.87, 2, False)
    assert parse_number("1 304") == (1304.0, 0, False)
    assert parse_number("72 %") == (72.0, 0, True)


def test_years_seasons_and_dates_are_ignored():
    text = "En 2022, saison 2021/2022 (2022-23), le 2022-12-18 : 8 buts."
    assert extract_numbers(text) == ["8"]


def test_supported_numbers():
    assert verify_answer("8 buts sur 31 tirs pour 4,23 xG.", [TOOL]).ok


def test_rounding_to_answer_precision():
    assert verify_answer("environ 4,2 xG", [TOOL]).ok


def test_derived_difference_and_percentage():
    r = verify_answer("+3,77 au-dessus de l'attendu, 25,8 % de conversion.", [TOOL])
    assert r.ok and r.derived == ["3,77", "25,8 %"]


def test_invented_numbers_are_flagged():
    r = verify_answer("Il a marqué 9 buts pour 5,1 xG.", [TOOL])
    assert not r.ok and r.unsupported == ["9", "5,1"]


def test_integer_cannot_be_derived_by_division():
    # 17,7 / 2 ≈ 9 : une coïncidence ne doit pas valider un entier inventé
    r = verify_answer("9 buts", [{"a": 17.7, "b": 2}])
    assert not r.ok


def test_large_pools_are_not_used_for_derivation():
    big = {"values": list(range(500))}
    assert not verify_answer("0,37 xG", [big, {"goals": 8}]).ok


def test_numbers_from_the_question_are_accepted():
    assert verify_answer("Oui, 12 mètres, c'est le point de penalty.", [], "Un tir à 12 mètres ?").ok


# --- chaque nombre est comparé au champ que désigne le mot voisin

MBAPPE = {
    "player": "Kylian Mbappé",
    "competition": "Coupe du monde 2022",
    "rows": [
        {
            "competition_label": "Coupe du monde 2022",
            "matches": 7,
            "starts": 6,
            "minutes": 654,
            "goals": 8,
            "penalty_goals": 2,
            "assists": 2,
            "shots": 31,
            "xg_statsbomb": 4.23,
        }
    ],
}


@pytest.mark.parametrize("n", [0, 1, 2, 3, 6, 7, 31])
def test_wrong_goal_count_is_flagged_even_if_the_number_exists_elsewhere(n):
    r = verify_answer(f"Mbappé a marqué {n} buts à la Coupe du monde 2022.", [MBAPPE])
    assert r.unsupported == [str(n)]


@pytest.mark.parametrize(
    "answer",
    [
        "Mbappé a marqué 2 buts.",
        "Mbappé en a marqué 2.",
        "Buts : 2",
        "Mbappé a marqué douze buts.",
        "Oui, Mbappé a marqué 47 buts.",
        "3 passes décisives",
        "Mbappé a joué 6 matchs.",
    ],
)
def test_false_claims_are_flagged(answer):
    question = "Combien de buts pour Mbappé, 47 buts ?"
    assert not verify_answer(answer, [MBAPPE], question).ok
    assert not verify_answer("Il a marqué 2 buts.", []).ok  # aucun outil appelé


@pytest.mark.parametrize(
    "answer",
    [
        "Mbappé a marqué 8 buts, dont 2 sur penalty, en 7 matchs (654 minutes), pour 4,23 xG.",
        "Il en a marqué 8 et a délivré deux passes décisives.",
        "- **Buts** : 8\n- Tirs : 31\n- xG : 4,2",
        "8 buts pour 4,2 buts attendus, soit 1,14 but par match et 25,8 % de réussite.",
        "Non, il n'a pas marqué 47 buts, mais 8.",
    ],
)
def test_true_claims_are_accepted(answer):
    r = verify_answer(answer, [MBAPPE], "Mbappé a-t-il marqué 47 buts ?")
    assert r.ok, r.unsupported


def test_totals_gaps_rankings_and_scores():
    rows = [{"player": "Kylian Mbappé", "goals": 8}, {"player": "Lionel Messi", "goals": 7}]
    ranking = {"query": "SELECT player, goals FROM v LIMIT 10", "rows": rows, "row_count": 2}
    ok = "Les 2 meilleurs buteurs :\n1. Mbappé : 8 buts\n2. Messi : 7 buts\nSoit 15 buts, et 1 but d'écart."
    assert verify_answer(ok, [ranking]).ok
    assert not verify_answer("Mbappé a marqué 10 buts.", [ranking]).ok  # 10 ne vient que du LIMIT de la requête
    team = {"summary": {"matches": 4, "wins": 3, "losses": 1}, "matches": [{"goals_for": 3, "goals_against": 0}]}
    assert verify_answer("3 victoires, 1 match perdu, dernier score 3-0.", [team]).ok
    assert not verify_answer("2 victoires, dernier score 2-0.", [team]).ok


def test_unknown_sql_alias_can_hold_any_statistic():
    assert verify_answer("28 buts de la tête.", [{"rows": [{"n": 28}]}]).ok
    assert not verify_answer("27 buts de la tête.", [{"rows": [{"n": 28}]}]).ok


def test_true_numbers_refused_in_real_llm_answers():
    """Phrases écrites par qwen2.5 pendant l'évaluation : la première version les refusait à tort."""
    assert verify_answer("Le xG d'un penalty est de 0.721.", [{"xg": 0.721, "distance_yards": 12.0}]).ok
    row = {"rows": [{"goals": 8, "xg_statsbomb": 4.23}]}
    assert verify_answer("Le total de xG de Mbappé à la Coupe du monde 2022 selon StatsBomb est de 4.23.", [row]).ok
    assert verify_answer("L'écart entre ses buts et son xG est de 8 - 4.23 = 3.77.", [row]).ok
    assert not verify_answer("L'écart entre ses buts et son xG est de 8 - 4.23 = 3.87.", [row]).ok


def test_no_goal_is_a_claim_of_zero():
    """« Aucune donnée » n'est pas « zéro but »."""
    absent = {"team": "Lyon", "matches": [], "note": "Aucune donnée pour ce filtre."}
    for text in (
        "Lyon n'a pas marqué de but contre Lens.",
        "Le PSG n'a encaissé aucun but.",
        "Aucun joueur n'a marqué de buts.",
    ):
        assert not verify_answer(text, [absent]).ok, text
    assert verify_answer("Griezmann n'a marqué aucun but.", [{"rows": [{"goals": 0, "shots": 6}]}]).ok
    assert verify_answer("Lyon n'a joué aucun match contre Lens dans les données.", [absent]).ok

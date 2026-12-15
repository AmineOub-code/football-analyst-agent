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
    r = verify_answer("0,37 xG", [big], derivable=[{"goals": 8}])
    assert not r.ok


def test_numbers_from_the_question_are_accepted():
    assert verify_answer("Oui, 12 mètres, c'est le point de penalty.", [], "Un tir à 12 mètres ?").ok

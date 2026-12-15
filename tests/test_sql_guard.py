import pytest

from football_agent.agent.sql_guard import UnsafeSQLError, validate_sql


@pytest.mark.parametrize(
    "query",
    [
        "SELECT player, goals FROM v_player_stats ORDER BY goals DESC",
        "WITH t AS (SELECT * FROM v_shots) SELECT COUNT(*) FROM t",
        "SELECT m.home_team FROM matches m JOIN v_team_matches t USING (match_id)",
    ],
)
def test_allowed_queries_get_a_limit(query):
    assert validate_sql(query, 50).endswith("LIMIT 50")


def test_large_limit_is_capped():
    assert validate_sql("SELECT * FROM v_shots LIMIT 100000", 200).endswith("LIMIT 200")


@pytest.mark.parametrize(
    "query",
    [
        "DROP TABLE shots",
        "DELETE FROM matches",
        "UPDATE matches SET home_score = 9",
        "SELECT * FROM shots",  # table brute non exposée
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT read_text('/etc/passwd')",
        "SELECT * FROM glob('*')",
        "SELECT 1; SELECT 2",
        "ATTACH 'x.db'",
        "COPY v_shots TO 'x.csv'",
        "INSTALL httpfs",
        "PRAGMA version",
        "SELECT * FROM main.v_shots",
        "SELECT * FROM",
    ],
)
def test_dangerous_or_invalid_queries_are_refused(query):
    with pytest.raises(UnsafeSQLError):
        validate_sql(query)

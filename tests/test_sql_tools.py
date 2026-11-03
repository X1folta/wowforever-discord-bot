import pytest

from wowbot.sql_tools import MAX_ROWS, UnsafeSql, validate_sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM quests WHERE zone ILIKE 'Westfall'",
        "SELECT id AS quest_id, name_en FROM quests ORDER BY random() LIMIT 1",
        "SELECT q.name_en FROM quest_givers g JOIN quests q ON q.id = g.quest_id",
        "WITH t AS (SELECT zone, count(*) AS n FROM quests GROUP BY zone) SELECT * FROM t ORDER BY n DESC",
        "SELECT name_en FROM bot_read.npcs WHERE similarity(name_en, 'Gryan') > 0.3",
    ],
)
def test_safe_reads_pass(sql):
    assert "LIMIT" in validate_sql(sql).upper()


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE entities",
        "DELETE FROM quests",
        "UPDATE quests SET level = 1",
        "INSERT INTO quests (id) VALUES (1)",
        "SELECT 1; DROP TABLE entities",
        "SELECT * INTO copy FROM quests",
        "SELECT * FROM quests FOR UPDATE",
        "SELECT * FROM entities",
        "SELECT * FROM answers",
        "SELECT * FROM feedback",
        "SELECT * FROM pg_catalog.pg_user",
        "SELECT * FROM pg_user",
        "SELECT * FROM public.quests",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT pg_sleep(100)",
        "SELECT set_config('role', 'wowbot', true)",
        "WITH t AS (SELECT * FROM entities) SELECT * FROM t",
        "SELECT * FROM quests WHERE id IN (SELECT message_id FROM answers)",
        "RESET ROLE",
        "SET ROLE wowbot",
        "dies ist kein sql (((",
    ],
)
def test_dangerous_or_foreign_sql_is_rejected(sql):
    with pytest.raises(UnsafeSql):
        validate_sql(sql)


def test_descending_order_puts_nulls_last():
    assert "DESC NULLS LAST" in validate_sql("SELECT id FROM quests ORDER BY experience DESC")


def test_missing_limit_is_added():
    assert f"LIMIT {MAX_ROWS}" in validate_sql("SELECT name_en FROM quests")


def test_too_large_limit_is_capped():
    assert f"LIMIT {MAX_ROWS}" in validate_sql("SELECT name_en FROM quests LIMIT 100000")


def test_small_limit_is_kept():
    assert "LIMIT 1" in validate_sql("SELECT name_en FROM quests LIMIT 1")

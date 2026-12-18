"""Ruft jede erlaubte Funktion einmal über den echten SqlRunner mit Leserolle auf (pytest -m db)."""

import pytest
from conftest import database_url, run_async
from psycopg_pool import AsyncConnectionPool

from wowbot.sql_tools import ALLOWED_CUSTOM_FUNCTIONS, SqlRunner

pytestmark = pytest.mark.db

# Ein Beispielaufruf pro erlaubter Funktion. Fehlt einer, schlägt der Test unten fehl.
SAMPLES = {
    "similarity": "SELECT similarity(name_en, 'Gryan') AS value FROM npcs LIMIT 1",
    "name_key": "SELECT name_key(name_en) AS value FROM npcs WHERE id = 10200",
}


def test_every_allowed_function_has_a_sample():
    assert set(SAMPLES) == ALLOWED_CUSTOM_FUNCTIONS


async def _run(sql):
    async with AsyncConnectionPool(database_url(), open=False) as pool:
        return await SqlRunner(pool).run(sql)


@pytest.mark.parametrize("name", sorted(ALLOWED_CUSTOM_FUNCTIONS))
def test_allowed_function_runs_with_reader_role(name):
    _, rows = run_async(_run(SAMPLES[name]))
    assert rows and rows[0]["value"] is not None


def test_reader_role_cannot_read_base_tables():
    with pytest.raises(Exception, match="permission denied"):
        run_async(_run_raw("SELECT count(*) FROM public.entities"))


async def _run_raw(sql):
    # Am Validator vorbei, um die Rechte der Rolle selbst zu prüfen.
    async with AsyncConnectionPool(database_url(), open=False) as pool, pool.connection() as conn:
        async with conn.transaction():
            await conn.execute("SET LOCAL ROLE wowbot_reader")
            await conn.execute(sql)


@pytest.mark.gamedata
def test_object_spawns_view_counts_spawn_points_per_zone():
    # Die View aus schema.sql als temporäre View, die echte Datenbank bleibt unberührt.
    import re
    from importlib import resources

    import psycopg

    schema = resources.files("wowbot.db").joinpath("schema.sql").read_text(encoding="utf-8")
    body = re.search(r"CREATE OR REPLACE VIEW bot_read\.object_spawns AS\n(.*?);", schema, re.S).group(1)
    with psycopg.connect(database_url()) as conn:
        with conn.transaction(force_rollback=True):
            conn.execute(f"CREATE TEMP VIEW object_spawns AS {body}")
            rows = conn.execute("""SELECT zone, sum(spawn_points) FROM pg_temp.object_spawns
                                   WHERE name_en = 'Mithril Deposit' GROUP BY zone ORDER BY 2 DESC LIMIT 6""").fetchall()
    zones = dict(rows)
    assert rows[0][0] == "Arathi Highlands" and zones["The Hinterlands"] > 100


@pytest.mark.gamedata
def test_items_view_takes_the_lowest_quest_level_and_the_higher_item_level():
    # Wie oben als temporäre View aus schema.sql.
    import re
    from importlib import resources

    import psycopg

    schema = resources.files("wowbot.db").joinpath("schema.sql").read_text(encoding="utf-8")
    body = re.search(r"CREATE OR REPLACE VIEW bot_read\.items AS\n(.*?);", schema, re.S).group(1)
    with psycopg.connect(database_url()) as conn:
        with conn.transaction(force_rollback=True):
            conn.execute(f"CREATE TEMP VIEW items AS {body}")
            rows = conn.execute("""SELECT id, required_level, quest_required_level FROM pg_temp.items
                                   WHERE id IN (1490, 19024, 23206)""").fetchall()
    by_id = {row[0]: row[1:] for row in rows}
    # Guardian Talisman kommt aus zwei Quests ab Stufe 38 und 41, eine genügt.
    assert by_id[1490] == (0, 38)
    # Arena Grand Master: Questie und CMaNGOS 0, der Client 50.
    assert by_id[19024][0] == 50
    # Mal des Helden: selbst ohne Stufe, die Quest braucht 60.
    assert by_id[23206] == (0, 60)

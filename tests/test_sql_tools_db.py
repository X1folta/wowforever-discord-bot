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

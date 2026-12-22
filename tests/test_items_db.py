"""Deutsche Itemnamen in Fragen gegen die View bot_read.items, eigene Items in einer zurückgerollten Transaktion."""

import psycopg
import pytest

from conftest import OneConnection, database_url, run_async
from wowbot.items import ItemLookup

pytestmark = pytest.mark.db

ITEMS = [(990101, "Springhelm of Silence", "Quellhelm der Stille"),
         (990102, "Greater Springhelm of Silence", "Großquellhelm der Stille"),
         (990103, "Sameword", "Sameword"), (990104, "Short", "Kurz")]


def translations(text):
    async def go():
        conn = await psycopg.AsyncConnection.connect(database_url())
        try:
            async with conn.transaction(force_rollback=True):
                async with conn.cursor() as cur:
                    await cur.executemany(
                        "INSERT INTO entities (kind, id, name_en, name_de, data, mixed_de, content_hash, source_commit) "
                        "VALUES ('item', %s, %s, %s, '{}', false, 'test', 'test')", ITEMS)
                return await ItemLookup(OneConnection(conn)).translations(text)
        finally:
            await conn.close()

    return run_async(go())


def test_db_german_item_names_come_with_their_english_names():
    assert translations("Welche Werte hat der quellhelm der Stille?") == [("Quellhelm der Stille", "Springhelm of Silence")]


def test_db_names_count_only_as_whole_words_and_the_longest_comes_first():
    found = translations("Großquellhelm der Stille oder Quellhelm der Stille, Sameword, kurz")
    assert found == [("Großquellhelm der Stille", "Greater Springhelm of Silence"),
                     ("Quellhelm der Stille", "Springhelm of Silence")]

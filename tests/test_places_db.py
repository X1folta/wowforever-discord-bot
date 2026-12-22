"""Ortsauflösung gegen die echte Datenbank, mit eigenen Zonen und Gebieten in einer zurückgerollten Transaktion."""

import psycopg
import pytest

from conftest import database_url, run_async
from wowbot.places import PlaceResolver, choose_prefix

pytestmark = pytest.mark.db

# IDs weit über den echten Gebieten, Namen ohne Vorbild im Spiel.
ZONES = [(990001, "Quellmark"), (990002, "Nebelhain")]
AREAS = [(990001, "Quellmark", None, 0), (990002, "Nebelhain", None, 0),
         (990011, "Quellwind Refuge", "Quellwindzuflucht", 990001), (990012, "Quellwing Hold", None, 990001),
         (990013, "Zwielicht Nord", None, 990001), (990014, "Zwielicht Sued", None, 990002)]


class OneConnection:
    def __init__(self, conn):
        self.conn = conn

    def connection(self):
        conn = self.conn

        class Context:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *exc):
                return False

        return Context()


def resolve(*places):
    async def go():
        conn = await psycopg.AsyncConnection.connect(database_url())
        try:
            async with conn.transaction(force_rollback=True):
                async with conn.cursor() as cur:
                    await cur.executemany("INSERT INTO zones (id, name) VALUES (%s, %s)", ZONES)
                    await cur.executemany("INSERT INTO areas (id, name_en, name_de, parent_id) VALUES (%s, %s, %s, %s)",
                                          AREAS)
                resolver = PlaceResolver(OneConnection(conn))
                return [await resolver.resolve(place) for place in places]
        finally:
            await conn.close()

    return run_async(go())


def test_db_partial_area_name_finds_its_zone():
    english, german = resolve("Quellwind", "Quellwindzuflucht")
    assert (english.zone, english.is_part, english.corrected_to) == ("Quellmark", True, "Quellwind Refuge")
    # Der volle Name trifft wie bisher direkt.
    assert (german.zone, german.is_part, german.corrected_to) == ("Quellmark", True, None)


def test_db_partial_name_in_two_zones_stays_open():
    match, = resolve("Zwielicht")
    assert match.zone is None


def test_prefix_needs_one_zone_and_names_one_area_only():
    assert choose_prefix("x", []) is None
    assert choose_prefix("x", [("A", "x Nord", True), ("B", "x Sued", True)]) is None
    both = choose_prefix("x", [("A", "x Nord", True), ("A", "x Sued", True)])
    assert (both.zone, both.is_part, both.corrected_to) == ("A", True, None)

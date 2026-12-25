"""Ortsauflösung gegen die echte Datenbank, mit eigenen Zonen und Gebieten in einer zurückgerollten Transaktion."""

from importlib import resources

import psycopg
import pytest

from conftest import OneConnection, database_url, run_async
from wowbot.places import PlaceResolver, choose_prefix

pytestmark = pytest.mark.db

# IDs weit über den echten Gebieten, Namen ohne Vorbild im Spiel.
ZONES = [(990001, "Quellmark"), (990002, "Nebelhain"), (990003, "Quellmark Unterstadt"), (990004, "Quellmark Hafen"),
         (990005, "Nebelhain Forever")]
AREAS = [(990001, "Quellmark", None, 0), (990002, "Nebelhain", None, 0),
         (990011, "Quellwind Refuge", "Quellwindzuflucht", 990001), (990012, "Quellwing Hold", None, 990001),
         (990013, "Zwielicht Nord", None, 990001), (990014, "Zwielicht Sued", None, 990002),
         (990004, "Quellmark Hafen", None, 0)]


def family_view() -> str:
    # Die View aus schema.sql, damit der Test auch auf einer Datenbank mit älterem Schema läuft.
    schema = resources.files("wowbot.db").joinpath("schema.sql").read_text(encoding="utf-8")
    start = schema.index("CREATE OR REPLACE VIEW bot_read.zone_family")
    return schema[start:schema.index(";", start) + 1]


def resolve(*places):
    async def go():
        conn = await psycopg.AsyncConnection.connect(database_url())
        try:
            async with conn.transaction(force_rollback=True):
                await conn.execute(family_view())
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


def test_db_questie_subzones_belong_to_their_zone():
    # Unterstadt fehlt im Client und gehört zu Quellmark. Hafen ist dort eine eigene Zone.
    match, = resolve("Quellmark")
    assert match.family == ("Quellmark", "Quellmark Unterstadt")
    hafen, = resolve("Quellmark Hafen")
    assert hafen.zones == ("Quellmark Hafen",)


def test_db_instance_alias_names_the_zone():
    async def go():
        conn = await psycopg.AsyncConnection.connect(database_url())
        try:
            async with conn.transaction(force_rollback=True):
                await conn.execute(family_view())
                if not await (await conn.execute("SELECT FROM zones WHERE name = 'Blackrock Depths'")).fetchone():
                    await conn.execute("INSERT INTO zones (id, name) VALUES (990010, 'Blackrock Depths')")
                resolver = PlaceResolver(OneConnection(conn))
                return await resolver.resolve("brd"), await resolver.resolve("DM")
        finally:
            await conn.close()

    brd, dm = run_async(go())
    assert (brd.zone, brd.corrected_to) == ("Blackrock Depths", "Blackrock Depths")
    assert "Blackrock Depths" in brd.zones
    # DM ist mehrdeutig und bleibt ohne Kürzel.
    assert dm.corrected_to != "Dire Maul" and dm.corrected_to != "The Deadmines"


def test_db_partial_name_in_two_zones_stays_open():
    match, = resolve("Zwielicht")
    assert match.zone is None


def test_prefix_needs_one_zone_and_names_one_area_only():
    assert choose_prefix("x", []) is None
    assert choose_prefix("x", [("A", "x Nord", True), ("B", "x Sued", True)]) is None
    both = choose_prefix("x", [("A", "x Nord", True), ("A", "x Sued", True)])
    assert (both.zone, both.is_part, both.corrected_to) == ("A", True, None)

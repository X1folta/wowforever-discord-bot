"""Muster instance_gear gegen echtes Postgres, eigene Zonen, NPCs und Items in einer zurückgerollten Transaktion."""

import json
from importlib import resources

import psycopg
import pytest

from conftest import OneConnection, database_url, run_async
from wowbot.item_cards import ItemCardBuilder
from wowbot.kg_queries import READER_ROLE, SQL, check_query, execute
from wowbot.llm import GraphQuery

pytestmark = pytest.mark.db

# IDs weit über den echten Daten. Unterstadt fehlt im Client und gehört zu Quellmark.
ZONES = [(990001, "Quellmark"), (990003, "Quellmark Unterstadt")]
AREAS = [(990001, "Quellmark", None, 0)]
NPCS = [(990201, "Quellfürst", 990003, 3), (990202, "Quellwache", 990001, 1)]
ARMOR = [("warrior", "cloth", 1), ("warrior", "mail", 1), ("warrior", "plate", 40)]
# id, Name, Item-Klasse, Subklasse, Inventartyp, Qualität, Mindeststufe, nur für Klassen
ITEMS = [
    (990301, "Quellbrust", 4, 4, 5, 3, 30, None),
    (990302, "Quellgurt", 4, 3, 6, 3, 30, None),
    (990303, "Quellmantel", 4, 1, 16, 2, 30, None),
    (990304, "Hohe Quellbeine", 4, 4, 7, 3, 58, None),
    (990305, "Seltene Quellschienen", 4, 4, 9, 3, 30, None),
    (990306, "Paladinquellhelm", 4, 4, 1, 3, 30, "paladin"),
    (990307, "Questquelle", 4, 4, 10, 3, 30, None),
    (990308, "Graue Quellstiefel", 4, 4, 8, 1, 30, None),
]
# Item, NPC, Chance, nur mit Quest
DROPS = [(990301, 990201, 20.0, False), (990301, 990202, 5.0, False), (990302, 990201, 15.0, False),
         (990303, 990202, 10.0, False), (990304, 990201, 20.0, False), (990305, 990202, 0.5, False),
         (990306, 990201, 20.0, False), (990307, 990201, 50.0, True), (990308, 990201, 30.0, False)]


def statement(schema: str, start_text: str) -> str:
    start = schema.index(start_text)
    return schema[start:schema.index(";", start) + 1]


def seeded(work):
    """Legt Zonen, NPCs, Items und Drops an, ruft work(conn) und rollt alles zurück."""
    async def go():
        names = {npc[0]: npc[1] for npc in NPCS}
        schema = resources.files("wowbot.db").joinpath("schema.sql").read_text(encoding="utf-8")
        conn = await psycopg.AsyncConnection.connect(database_url())
        try:
            async with conn.transaction(force_rollback=True):
                # Neue Tabelle und Views aus schema.sql, damit der Test auch auf älterem Schema läuft.
                for start in ("CREATE TABLE IF NOT EXISTS cm_class_armor",
                              "CREATE OR REPLACE VIEW bot_read.class_armor",
                              "CREATE OR REPLACE VIEW bot_read.zone_family"):
                    await conn.execute(statement(schema, start))
                await conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA bot_read TO {READER_ROLE}")
                await conn.execute("DELETE FROM cm_class_armor")
                async with conn.cursor() as cur:
                    await cur.executemany("INSERT INTO zones (id, name) VALUES (%s, %s)", ZONES)
                    await cur.executemany("INSERT INTO areas (id, name_en, name_de, parent_id) VALUES (%s, %s, %s, %s)",
                                          AREAS)
                    await cur.executemany("INSERT INTO cm_class_armor VALUES (%s, %s, %s)", ARMOR)
                    await cur.executemany(
                        "INSERT INTO entities (kind, id, name_en, data, mixed_de, content_hash, source_commit) "
                        "VALUES ('npc', %s, %s, %s, false, 'test', 'test')",
                        [(id_, name, json.dumps({"zoneID": zone, "rank": rank})) for id_, name, zone, rank in NPCS])
                    await cur.executemany(
                        "INSERT INTO entities (kind, id, name_en, data, mixed_de, content_hash, source_commit) "
                        "VALUES ('item', %s, %s, %s, false, 'test', 'test')",
                        [(item[0], item[1], json.dumps({"class": item[2], "subClass": item[3], "itemLevel": 55,
                                                        "requiredLevel": item[6]})) for item in ITEMS])
                    await cur.executemany(
                        "INSERT INTO cm_items (item_id, item_class, quality, item_level, inventory_type, bonding, "
                        "sell_price, armor, strength, agility, stamina, intellect, spirit, dmg_min, dmg_max, speed_s, "
                        "fire_res, nature_res, frost_res, shadow_res, arcane_res, classes, disenchantable, buy_price) "
                        "VALUES (%s, %s, %s, 55, %s, 1, 0, 100, 10, 0, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, %s, true, 0)",
                        [(item[0], item[2], item[5], item[4], item[7]) for item in ITEMS])
                    await cur.executemany(
                        "INSERT INTO drop_chances (item_id, item_name, source_kind, source_id, source_name, chance, "
                        "quest_only, conditional, min_count, max_count) "
                        "VALUES (%s, 'x', 'npc', %s, %s, %s, %s, false, 1, 1)",
                        [(item, npc, names[npc], chance, quest) for item, npc, chance, quest in DROPS])
                return await work(conn)
        finally:
            await conn.close()

    return run_async(go())


def fetch_as(conn):
    async def fetch(name, params):
        cursor = await conn.execute(SQL[name], params)
        columns = [column.name for column in cursor.description]
        return [dict(zip(columns, row)) for row in await cursor.fetchall()]

    return fetch


def gear(**query):
    async def work(conn):
        await conn.execute(f"SET LOCAL ROLE {READER_ROLE}")
        await conn.execute("SET LOCAL search_path = bot_read, public")
        return await execute(check_query(GraphQuery(pattern="instance_gear", **query), ["Quellmark"]), fetch_as(conn))

    return seeded(work)


def items(result):
    return {group["group"]: [item["name_en"] for item in group["items"]] for group in result.data["groups"]}


def test_db_instance_gear_covers_subzones_and_filters_items():
    result = gear(player_class="warrior", player_level=55)
    # Höhere Mindeststufe, fremde Klasse, Questdrop und graue Qualität fallen weg.
    assert items(result) == {"plate": ["Quellbrust"], "mail": ["Quellgurt"], "accessories": ["Quellmantel"]}
    plate, mail, cloak = (group["items"][0] for group in result.data["groups"])
    # Beste Chance pro Item, hier der Boss in der Teilzone.
    assert plate["dropped_by"]["name_en"] == "Quellfürst" and plate["chance_percent"] == 20.0
    assert plate["dropped_by"]["rank"] == "boss" and plate["slot"] == "chest"
    assert mail["deviates_from"] == "plate" and cloak["deviates_from"] is None
    assert result.data["below_min_chance"] == 1


def test_db_instance_gear_before_plate_level():
    result = gear(player_class="warrior", player_level=39)
    assert result.data["main_type"] == "mail" and result.data["wearable_armor"] == ["mail", "cloth"]
    assert list(items(result)) == ["mail", "accessories"]


def test_db_item_cards_read_values_in_the_requested_order():
    async def work(conn):
        await conn.execute("SET LOCAL search_path = bot_read, public")
        result = await execute(check_query(GraphQuery(pattern="instance_gear", player_class="warrior"),
                                           ["Quellmark"]), fetch_as(conn))
        entries = {int(item["id"].split(":")[1]): item for group in result.data["groups"] for item in group["items"]}
        return await ItemCardBuilder(OneConnection(conn)).build([990302, 990301, 990399], "de", entries)

    gurt, brust = seeded(work)
    # Unbekannte IDs fehlen, die Werte kommen aus cm_items, Chance und Abweichung aus dem Graph-Ergebnis.
    assert (gurt.name, gurt.armor_type, gurt.slot, gurt.quality) == ("Quellgurt", "mail", "waist", "rare")
    assert gurt.stats == {"armor": 100, "strength": 10, "stamina": 5} and gurt.stats_source == "cmangos"
    assert gurt.deviates_from == "plate" and gurt.drop.npc == "Quellfürst" and gurt.drop.chance_percent == 15.0
    assert brust.deviates_from is None and brust.required_level == 30

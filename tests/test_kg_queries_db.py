"""Prüft das SQL der Graph-Muster gegen echtes Postgres (pytest -m db). Ohne Datenbank übersprungen.

Temporäre Tabellen verdecken kg_nodes und kg_edges, am Ende wird alles zurückgerollt.
"""

import json

import psycopg
import pytest
from conftest import database_url, run_async as _run

from wowbot.kg_queries import SQL, check_query, execute
from wowbot.llm import GraphQuery


pytestmark = pytest.mark.db


async def _with_graph(nodes, edges, query, zones=()):
    conn = await psycopg.AsyncConnection.connect(database_url())
    try:
        async with conn.transaction(force_rollback=True):
            await conn.execute("CREATE TEMP TABLE kg_nodes (LIKE public.kg_nodes INCLUDING DEFAULTS) ON COMMIT DROP")
            await conn.execute("CREATE TEMP TABLE kg_edges (LIKE public.kg_edges INCLUDING DEFAULTS) ON COMMIT DROP")
            for node_id, name, props in nodes:
                await conn.execute(
                    "INSERT INTO kg_nodes (id, type, name_en, props, source, trust) VALUES (%s, %s, %s, %s, 'questie', 'game_data')",
                    (node_id, node_id.split(":")[0], name, json.dumps(props)))
            for src, rel, dst, props, source in edges:
                await conn.execute(
                    "INSERT INTO kg_edges (src, rel, dst, props, source, trust) VALUES (%s, %s, %s, %s, %s, 'game_data')",
                    (src, rel, dst, json.dumps(props), source))
            await conn.execute("SET LOCAL search_path = bot_read, public")
            await conn.execute("SET LOCAL statement_timeout = '2s'")

            async def fetch(name, params):
                cursor = await conn.execute(SQL[name], params)
                columns = [column.name for column in cursor.description]
                return [dict(zip(columns, row)) for row in await cursor.fetchall()]

            return await execute(check_query(query, list(zones)), fetch)
    finally:
        await conn.close()


def quest(number, level=10):
    return (f"quest:{number}", f"Quest {number}", {"level": level, "zone_id": 331})


def test_db_quest_chain_order_and_depth_limit():
    # Kette 0 <- 1 <- ... <- 19 über requires_quest, Start bei 19.
    nodes = [quest(n) for n in range(20)]
    edges = [(f"quest:{n}", "requires_quest", f"quest:{n - 1}", {"mode": "any"}, "questie") for n in range(1, 20)]
    result = _run(_with_graph(nodes, edges, GraphQuery(pattern="quest_chain", entity="Quest 19")))
    assert [q["id"] for q in result.data["before"]] == [f"quest:{n}" for n in range(4, 19)]
    assert result.data["truncated"] is True and result.data["cycle_in_data"] is False


def test_db_quest_chain_uses_next_quest_backwards():
    nodes = [quest(1), quest(2), quest(3)]
    edges = [("quest:1", "next_quest", "quest:2", {}, "questie"),
             ("quest:3", "requires_quest", "quest:2", {"mode": "all"}, "questie")]
    result = _run(_with_graph(nodes, edges, GraphQuery(pattern="quest_chain", entity="Quest 3")))
    assert [q["id"] for q in result.data["before"]] == ["quest:1", "quest:2"]
    assert result.data["truncated"] is False


def test_db_quest_chain_handles_cycle():
    nodes = [quest(1), quest(2), quest(3)]
    edges = [("quest:3", "requires_quest", "quest:2", {}, "questie"),
             ("quest:2", "requires_quest", "quest:1", {}, "questie"),
             ("quest:1", "requires_quest", "quest:3", {}, "questie")]
    result = _run(_with_graph(nodes, edges, GraphQuery(pattern="quest_chain", entity="Quest 3")))
    assert result.data["cycle_in_data"] is True
    assert [q["id"] for q in result.data["before"]] == ["quest:1", "quest:2"]


def test_db_zone_quests_filters_level_and_reward():
    nodes = [("zone:331", "Ashenvale", {}), quest(1, 18), quest(2, 22), quest(3, 24), quest(4, 40),
             ("item:9", "Sword", {})]
    edges = [("quest:3", "rewards_item", "item:9", {}, "questie")]
    query = GraphQuery(pattern="zone_quests", level_min=20, level_max=25, reward="item")
    result = _run(_with_graph(nodes, edges, query, ["Ashenvale"]))
    assert [q["id"] for q in result.data["quests"]] == ["quest:3"]
    query = GraphQuery(pattern="zone_quests", level_min=20, level_max=25)
    result = _run(_with_graph(nodes, edges, query, ["Ashenvale"]))
    assert [q["id"] for q in result.data["quests"]] == ["quest:2", "quest:3"]


def test_db_material_sources_rank_zones_per_100_kills():
    nodes = [("spell:5", "Bandage", {}), ("item:1", "Bandage Item", {}), ("item:2589", "Linen Cloth", {}),
             ("zone:1", "Many Weak", {}), ("zone:2", "Few Strong", {}), ("zone:3", "Boss Room", {}),
             ("zone:4", "Too Small", {}),
             ("npc:10", "Common Mob", {}), ("npc:11", "Strong Mob", {"min_level": 30, "max_level": 32}),
             ("npc:12", "Named Boss", {}), ("npc:13", "Rare Dropper", {}), ("npc:14", "Vendor", {}),
             ("npc:15", "Lonely Dropper", {}), ("npc:16", "Weak Neighbour", {})]

    def chance(percent, high=1):
        return {"chances": [{"via": "npc", "chance_percent": percent, "min_count": 1, "max_count": high}]}

    edges = [("spell:5", "creates", "item:1", {"count": 1}, "client"),
             ("item:2589", "reagent_of", "spell:5", {"count": 2}, "client"),
             # zone:1: 40 Spawns mit 5 % = 5 pro 100 Kills. zone:2: 25 Spawns mit 20 % x 1,5 Stück = 30,
             # der schwache Nachbar zählt nicht mehr, 20 Spawns sind schon erreicht. zone:4 hat zu wenig Spawns.
             ("npc:10", "drops", "item:2589", chance(5.0), "cmangos"),
             ("npc:10", "spawns_in", "zone:1", {"count": 40}, "questie"),
             ("npc:11", "drops", "item:2589", chance(20.0, high=2), "cmangos"),
             ("npc:11", "spawns_in", "zone:2", {"count": 25}, "questie"),
             ("npc:16", "drops", "item:2589", chance(2.0), "cmangos"),
             ("npc:16", "spawns_in", "zone:2", {"count": 30}, "questie"),
             ("npc:15", "drops", "item:2589", chance(90.0), "cmangos"),
             ("npc:15", "spawns_in", "zone:4", {"count": 10}, "questie"),
             ("npc:12", "drops", "item:2589", chance(100.0), "cmangos"),
             ("npc:12", "spawns_in", "zone:3", {"count": 1}, "questie"),
             ("npc:13", "drops", "item:2589", chance(10.0), "cmangos"),
             ("npc:13", "spawns_in", "zone:3", {"count": 1}, "questie"),
             ("item:2589", "sold_by", "npc:14", {}, "questie")]
    result = _run(_with_graph(nodes, edges, GraphQuery(pattern="material_sources", entity="Bandage Item")))
    reagent = result.data["recipes"][0]["reagents"][0]
    zones = reagent["farm_zones"]
    assert [(z["zone_id"], z["per_100_kills"], z["spawns"]) for z in zones] == [("zone:2", 30.0, 25), ("zone:1", 5.0, 40)]
    assert [m["id"] for m in zones[0]["mobs"]] == ["npc:11"] and zones[0]["mobs"][0]["per_kill"] == 0.3
    assert zones[0]["mob_levels"] == {"min": 30, "max": 32} and zones[1]["mob_levels"] == {"min": None, "max": None}
    # Unter 25 % zählt ein Einzel-NPC nicht als Farmtipp.
    assert [n["id"] for n in reagent["single_npcs"]] == ["npc:12"]
    assert [o["id"] for o in reagent["obtain"]] == ["npc:14"]


def _faction_graph():
    def by(value, source="client"):
        return {"attackable_by": {"value": value, "source": source}}

    nodes = [("spell:5", "Bandage", {}), ("item:1", "Bandage Item", {}), ("item:2589", "Linen Cloth", {}),
             ("zone:3", "Dun Morogh", {}), ("zone:4", "Barrens", {}),
             ("npc:1245", "Kogan Forgestone", by("horde")), ("npc:21", "Banner", by("none", "cmangos")),
             ("npc:22", "Boss", by("both")), ("npc:23", "Forever Boss", {}),
             ("npc:30", "Theramore Marine", by("horde")), ("npc:31", "Kolkar", by("both")),
             ("npc:32", "Bluffwatcher", by("alliance"))]
    edges = [("spell:5", "creates", "item:1", {"count": 1}, "client"),
             ("item:2589", "reagent_of", "spell:5", {"count": 2}, "client")]
    for npc, chance, zone, spawns in ((1245, 90.0, 3, 1), (21, 80.0, 3, 1), (22, 70.0, 3, 1), (23, 60.0, 3, 1),
                                      (30, 50.0, 4, 10), (31, 10.0, 4, 10), (32, 50.0, 4, 10)):
        edges += [(f"npc:{npc}", "drops", "item:2589",
                   {"chances": [{"via": "npc", "chance_percent": chance, "min_count": 1, "max_count": 1}]}, "cmangos"),
                  (f"npc:{npc}", "spawns_in", f"zone:{zone}", {"count": spawns}, "questie")]
    return nodes, edges


def _farm(faction):
    return _farm_with(*_faction_graph(), faction)


def _farm_with(nodes, edges, faction):
    query = GraphQuery(pattern="material_sources", entity="Bandage Item", faction=faction)
    reagent = _run(_with_graph(nodes, edges, query)).data["recipes"][0]["reagents"][0]
    singles = [(n["id"], n["attackable_by"]) for n in reagent["single_npcs"]]
    mobs = [(m["id"], m["attackable_by"]) for z in reagent["farm_zones"] for m in z["mobs"]]
    return singles, mobs, reagent["farm_zones"]


def test_db_farm_spots_filter_by_faction():
    singles, mobs, _ = _farm("horde")
    assert singles == [("npc:1245", "horde"), ("npc:22", "both"), ("npc:23", None)]
    assert mobs == [("npc:30", "horde"), ("npc:31", "both")]
    singles, mobs, zones = _farm("alliance")
    assert singles == [("npc:22", "both"), ("npc:23", None)]
    assert mobs == [("npc:32", "alliance"), ("npc:31", "both")]
    # Zone ohne Marines: 10 x 50 % Bluffwatcher plus 10 x 10 % Kolkar, 20 Spawns.
    assert zones[0]["per_100_kills"] == 30.0


def test_db_farm_spots_without_faction_mark_both_sides():
    singles, mobs, _ = _farm("any")
    # Nie angreifbare NPCs fehlen immer, alle anderen kommen mit Kennzeichnung.
    assert singles == [("npc:1245", "horde"), ("npc:22", "both"), ("npc:23", None)]
    # Marines und Bluffwatcher erreichen zusammen 20 Spawns, die schwächeren Kolkar zählen nicht mehr.
    assert sorted(mobs) == [("npc:30", "horde"), ("npc:32", "alliance")]


def test_db_farm_spots_leave_out_invisible_npcs():
    nodes, edges = _faction_graph()
    nodes = [(nid, name, {**props, "invisible": True}) if nid in ("npc:30", "npc:22") else (nid, name, props)
             for nid, name, props in nodes]
    singles, mobs, _ = _farm_with(nodes, edges, "any")
    assert "npc:22" not in [nid for nid, _ in singles] and "npc:30" not in [nid for nid, _ in mobs]
    assert "npc:1245" in [nid for nid, _ in singles]


def test_db_item_sources_farm_the_item_itself():
    nodes, edges = _faction_graph()
    edges.append(("item:2589", "sold_by", "npc:32", {}, "questie"))

    def sources(entity, faction):
        return _run(_with_graph(nodes, edges, GraphQuery(pattern="item_sources", entity=entity, faction=faction))).data

    data = sources("Linen Cloth", "horde")
    assert [(n["id"], n["attackable_by"]) for n in data["single_npcs"]] == [
        ("npc:1245", "horde"), ("npc:22", "both"), ("npc:23", None)]
    assert [m["id"] for z in data["farm_zones"] for m in z["mobs"]] == ["npc:30", "npc:31"]
    # Das Rezept verbraucht Leinenstoff, es ist keine Quelle dafür.
    assert [(o["way"], o["id"]) for o in data["obtain"]] == [("vendor", "npc:32")]
    data = sources("Linen Cloth", "alliance")
    assert [n["id"] for n in data["single_npcs"]] == ["npc:22", "npc:23"]
    assert [(o["way"], o["id"]) for o in sources("Bandage Item", "any")["obtain"]] == [("craft", "spell:5")]


def test_db_resolve_ignores_apostrophes():
    nodes = [("npc:10200", "Rak'shiri", {"min_level": 57, "pet_stats": {
        "attack_speed_s": 1.5, "damage_min": 347, "damage_max": 447, "armor": 3380, "health": 3758}}),
             ("family:2", "Cat", {})]
    edges = [("npc:10200", "pet_family", "family:2", {"tameable": True}, "cmangos")]
    result = _run(_with_graph(nodes, edges, GraphQuery(pattern="compare_to_family", entity="Rakshiri")))
    assert result.data["pet"]["id"] == "npc:10200" and result.data["family"]["name_en"] == "Cat"


def test_db_item_sources_sum_spawn_points_of_nodes():
    def drop(chance):
        return {"chances": [{"via": "object", "chance_percent": chance, "min_count": 1, "max_count": 1}]}

    nodes = [("item:3858", "Mithril Ore", {}), ("zone:1", "Arathi", {}), ("zone:2", "Feralas", {}),
             ("zone:3", "Chest Land", {}), ("object:1", "Mithril Deposit", {}),
             ("object:2", "Ooze Covered Mithril Deposit", {}), ("object:3", "Solid Chest", {})]
    edges = [("object:1", "drops", "item:3858", drop(100.0), "cmangos"),
             ("object:1", "drops", "item:3858", {}, "questie"),
             ("object:1", "spawns_in", "zone:1", {"count": 30}, "questie"),
             ("object:1", "spawns_in", "zone:2", {"count": 5}, "questie"),
             ("object:2", "drops", "item:3858", drop(100.0), "cmangos"),
             ("object:2", "spawns_in", "zone:2", {"count": 40}, "questie"),
             # Truhen mit kleiner Chance sind keine Vorkommen.
             ("object:3", "drops", "item:3858", drop(4.0), "cmangos"),
             ("object:3", "spawns_in", "zone:3", {"count": 50}, "questie")]
    data = _run(_with_graph(nodes, edges, GraphQuery(pattern="item_sources", entity="Mithril Ore"))).data
    assert data["found"] and data["farm_zones"] == []
    assert [(z["zone_id"], z["spawn_points"]) for z in data["gather_zones"]] == [("zone:2", 45), ("zone:1", 30)]
    assert [(o["id"], o["spawn_points"]) for o in data["gather_zones"][0]["objects"]] == [
        ("object:2", 40), ("object:1", 5)]


def test_db_gather_zones_need_twenty_spawn_points():
    # Wie bei Farmzonen zählt eine Zone erst ab 20 Spawnpunkten zusammen, einzelne Behälter fallen weg.
    def drop(chance):
        return {"chances": [{"via": "object", "chance_percent": chance, "min_count": 1, "max_count": 1}]}

    nodes = [("item:4339", "Bolt of Mageweave", {}), ("zone:1", "Chest Land", {}), ("zone:2", "Cache Land", {}),
             ("zone:3", "Box Land", {}), ("object:1", "Battered Chest", {}), ("object:2", "Knot's Cache", {}),
             ("object:3", "Small Box", {})]
    edges = [("object:1", "drops", "item:4339", drop(12.0), "cmangos"),
             ("object:1", "spawns_in", "zone:1", {"count": 12}, "questie"),
             ("object:2", "drops", "item:4339", drop(14.8), "cmangos"),
             ("object:2", "spawns_in", "zone:2", {"count": 1}, "questie"),
             ("object:3", "drops", "item:4339", drop(50.0), "cmangos"),
             ("object:3", "spawns_in", "zone:1", {"count": 8}, "questie"),
             ("object:3", "spawns_in", "zone:3", {"count": 5}, "questie")]
    data = _run(_with_graph(nodes, edges, GraphQuery(pattern="item_sources", entity="Bolt of Mageweave"))).data
    # Chest Land 12 + 8 erreicht 20, Cache Land mit 1 und Box Land mit 5 Spawnpunkten nicht.
    assert [(z["zone_id"], z["spawn_points"]) for z in data["gather_zones"]] == [("zone:1", 20)]

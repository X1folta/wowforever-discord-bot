"""Prüft das SQL der Graph-Muster gegen echtes Postgres. Ohne erreichbare Datenbank werden die Tests übersprungen.

Temporäre Tabellen verdecken kg_nodes und kg_edges, am Ende wird alles zurückgerollt.
"""

import asyncio
import json

import psycopg
import pytest

from wowbot.kg_queries import SQL, check_query, execute
from wowbot.llm import GraphQuery


def _database_url() -> str | None:
    try:
        from wowbot.config import Settings
        url = Settings().database_url
        with psycopg.connect(url, connect_timeout=2):
            return url
    except Exception:
        return None


URL = _database_url()
pytestmark = pytest.mark.skipif(URL is None, reason="keine Datenbank erreichbar")


def _run(coro):
    # psycopg async braucht unter Windows die Selector-Eventloop.
    loop = asyncio.SelectorEventLoop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


async def _with_graph(nodes, edges, query, zones=()):
    conn = await psycopg.AsyncConnection.connect(URL)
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


def test_db_material_sources_rank_drops_by_chance():
    nodes = [("spell:5", "Bandage", {}), ("item:1", "Bandage Item", {}), ("item:2589", "Linen Cloth", {}),
             ("zone:40", "Westfall", {})]
    nodes += [(f"npc:{n}", f"Npc {n}", {}) for n in range(10)]
    edges = [("spell:5", "creates", "item:1", {"count": 1}, "client"),
             ("item:2589", "reagent_of", "spell:5", {"count": 2}, "client"),
             ("npc:0", "spawns_in", "zone:40", {"count": 3}, "questie")]
    edges += [(f"npc:{n}", "drops", "item:2589", {"chances": [{"via": "npc", "chance_percent": float(n)}]}, "cmangos")
              for n in range(10)]
    result = _run(_with_graph(nodes, edges, GraphQuery(pattern="material_sources", entity="Bandage Item")))
    obtain = result.data["recipes"][0]["reagents"][0]["obtain"]
    assert [entry["id"] for entry in obtain] == ["npc:9", "npc:8", "npc:7", "npc:6", "npc:5"]
    assert obtain[0]["chance_percent"] == 9.0


def test_db_resolve_ignores_apostrophes():
    nodes = [("npc:10200", "Rak'shiri", {"min_level": 57, "pet_stats": {
        "attack_speed_s": 1.5, "damage_min": 347, "damage_max": 447, "armor": 3380, "health": 3758}}),
             ("family:2", "Cat", {})]
    edges = [("npc:10200", "pet_family", "family:2", {"tameable": True}, "cmangos")]
    result = _run(_with_graph(nodes, edges, GraphQuery(pattern="compare_to_family", entity="Rakshiri")))
    assert result.data["pet"]["id"] == "npc:10200" and result.data["family"]["name_en"] == "Cat"

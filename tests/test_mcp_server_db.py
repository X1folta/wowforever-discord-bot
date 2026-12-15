"""MCP-Speicher gegen echtes Postgres (pytest -m db). Ohne Datenbank übersprungen."""

import json
from contextlib import asynccontextmanager

import psycopg
import pytest

pytest.importorskip("mcp", reason='MCP-SDK nicht installiert, siehe pip install -e ".[mcp]"')

from conftest import database_url, run_async  # noqa: E402
from mcp import Client  # noqa: E402
from psycopg_pool import AsyncConnectionPool  # noqa: E402

from wowbot.kg_queries import read_only  # noqa: E402
from wowbot.mcp_server import PgGraphStore, build_server  # noqa: E402

pytestmark = pytest.mark.db


def test_mcp_uses_read_only_role():
    async def attempt():
        async with AsyncConnectionPool(database_url(), open=False) as pool:
            async with read_only(pool) as conn:
                user = (await (await conn.execute("SELECT current_user")).fetchone())[0]
            with pytest.raises(psycopg.Error) as failed:
                async with read_only(pool) as conn:
                    # Trifft keine Zeile, scheitert aber schon an READ ONLY und der Rolle.
                    await conn.execute("UPDATE kg_nodes SET name_en = name_en WHERE false")
            return user, failed.value

    user, error = run_async(attempt())
    assert user == "wowbot_reader"
    assert isinstance(error, (psycopg.errors.ReadOnlySqlTransaction, psycopg.errors.InsufficientPrivilege))


async def _with_store(nodes, edges, action):
    conn = await psycopg.AsyncConnection.connect(database_url())
    try:
        async with conn.transaction(force_rollback=True):
            for table in ("kg_nodes", "kg_edges"):
                await conn.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING DEFAULTS) ON COMMIT DROP")
            for node_id, name in nodes:
                await conn.execute("INSERT INTO kg_nodes (id, type, name_en, props, source, trust, source_version) "
                                   "VALUES (%s, %s, %s, '{}', 'questie', 'game_data', 'c1')",
                                   (node_id, node_id.split(":")[0], name))
            for src, rel, dst in edges:
                source = "questie" if rel in ("requires_quest", "next_quest") else "cmangos"
                await conn.execute("INSERT INTO kg_edges (src, rel, dst, props, source, trust) "
                                   "VALUES (%s, %s, %s, %s, %s, 'game_data')", (src, rel, dst, json.dumps({}), source))
            await conn.execute("SET LOCAL search_path = bot_read, public")

            @asynccontextmanager
            async def session():
                yield conn

            return await action(PgGraphStore(session))
    finally:
        await conn.close()


NODES = [("npc:10200", "Rak'shiri"), ("npc:1", "Rakshiri Cub"), ("zone:618", "Winterspring"), ("item:1", "Fang")]
EDGES = [("npc:10200", "spawns_in", "zone:618"), ("npc:10200", "drops", "item:1"), ("npc:1", "drops", "item:1")]


def test_db_store_search_and_nodes():
    async def action(store):
        return await store.search("rakshiri", None, 5), await store.search("rakshiri", "zone", 5)

    found, none = run_async(_with_store(NODES, EDGES, action))
    assert [n["id"] for n in found] == ["npc:10200", "npc:1"]
    assert found[0]["source_version"] == "c1" and found[0]["updated_at"] is not None and none == []


def test_db_store_edges_directions_and_counts():
    async def action(store):
        return (await store.edges(["item:1"], None, "in", 50), await store.edges(["npc:10200"], "drops", "out", 50),
                await store.edges(["npc:10200", "item:1"], None, "both", 2), await store.edge_counts("npc:10200"))

    incoming, drops, limited, counts = run_async(_with_store(NODES, EDGES, action))
    assert [e["src"] for e in incoming] == ["npc:1", "npc:10200"]
    assert [(e["rel"], e["dst"], e["source"]) for e in drops] == [("drops", "item:1", "cmangos")]
    assert len(limited) == 2
    assert {(c["rel"], c["direction"], c["count"]) for c in counts} == {("spawns_in", "out", 1), ("drops", "out", 1)}


# Defias-Reihe wie im Graphen: requires_quest zeigt auf die Vorquest, next_quest auf die Folgequest.
DEFIAS = [65, 132, 135, 141, 142, 155, 166]
DEFIAS_EDGES = ([(f"quest:{b}", "requires_quest", f"quest:{a}") for a, b in zip(DEFIAS, DEFIAS[1:])]
                + [(f"quest:{a}", "next_quest", f"quest:{b}") for a, b in zip(DEFIAS, DEFIAS[1:-1])]
                + [("quest:214", "requires_quest", "quest:155")])


def test_db_quest_chain_defias_both_directions():
    nodes = [(f"quest:{q}", "The Defias Brotherhood") for q in DEFIAS] + [("quest:214", "Red Silk Bandanas")]

    async def action(store):
        async with Client(build_server(store), raise_exceptions=True) as client:
            both = await client.call_tool("quest_chain", {"quest_id": "quest:141"})
            prev = await client.call_tool("quest_chain", {"quest_id": "quest:141", "direction": "prev"})
            following = await client.call_tool("quest_chain", {"quest_id": "quest:141", "direction": "next"})
            return both.structured_content, prev.structured_content, following.structured_content

    both, prev, following = run_async(_with_store(nodes, DEFIAS_EDGES, action))
    assert [q["id"] for q in both["before"]] == ["quest:65", "quest:132", "quest:135"]
    assert [q["id"] for q in both["after"]] == ["quest:142", "quest:155", "quest:166", "quest:214"]
    assert prev["before"] == both["before"] and prev["after"] == []
    assert following["after"] == both["after"] and following["before"] == []
    assert {(e["src"], e["rel"], e["dst"]) for e in following["edges"]} >= {
        ("quest:142", "requires_quest", "quest:141"), ("quest:141", "next_quest", "quest:142"),
        ("quest:214", "requires_quest", "quest:155")}
    assert all(e["source"] == "questie" for e in both["edges"])

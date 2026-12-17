"""MCP-Server im selben Prozess, mit Fake-Speicher statt Datenbank."""

from datetime import datetime, timezone

import pytest

pytest.importorskip("mcp", reason='MCP-SDK nicht installiert, siehe pip install -e ".[mcp]"')

from conftest import run_async  # noqa: E402
from mcp import Client  # noqa: E402

from wowbot.mcp_server import MAX_RESULTS, TOOLS, build_server  # noqa: E402
from wowbot.names import name_key  # noqa: E402

STAMP = datetime(2026, 12, 1, tzinfo=timezone.utc)


def node(node_id, name, source="questie", trust="game_data", **props):
    return {"id": node_id, "type": node_id.split(":")[0], "name_en": name, "name_de": None, "props": props,
            "source": source, "source_ref": None, "source_version": "c1" if source == "questie" else None,
            "updated_at": STAMP, "trust": trust}


def edge(src, rel, dst, source="questie", **props):
    return {"src": src, "rel": rel, "dst": dst, "props": props, "source": source,
            "source_version": "c1" if source == "questie" else None, "updated_at": STAMP,
            "trust": "game_data"}


class FakeStore:
    def __init__(self, nodes, edges):
        self.by_id = {n["id"]: n for n in nodes}
        self.all_edges = edges
        self.calls = []

    async def search(self, key, type_, limit):
        found = [n for n in self.by_id.values() if key in name_key(n["name_en"]) and type_ in (None, n["type"])]
        return sorted(found, key=lambda n: (name_key(n["name_en"]) != key, n["id"]))[:limit]

    async def nodes(self, ids):
        return [self.by_id[i] for i in ids if i in self.by_id]

    async def edges(self, ids, rel, direction, limit):
        self.calls.append(("edges", tuple(ids)))
        found = [e for e in self.all_edges if rel in (None, e["rel"])
                 and ((direction in ("out", "both") and e["src"] in ids)
                      or (direction in ("in", "both") and e["dst"] in ids))]
        return sorted(found, key=lambda e: (e["rel"], e["src"], e["dst"], e["source"]))[:limit]

    async def edge_counts(self, node_id):
        counts = {}
        for e in self.all_edges:
            for direction, end in (("out", e["src"]), ("in", e["dst"])):
                if end == node_id:
                    counts[(e["rel"], direction)] = counts.get((e["rel"], direction), 0) + 1
        return [{"rel": rel, "direction": d, "count": c} for (rel, d), c in sorted(counts.items())]

    async def chain(self, quest_id, depth, direction):
        # Nur requires_quest, reicht für die Form der Antwort. Die echte Rekursion prüft test_mcp_server_db.
        rows, current, level = [], quest_id, 0
        here, there = ("src", "dst") if direction == "prev" else ("dst", "src")
        while level <= depth:
            step = next((e for e in self.all_edges if e["rel"] == "requires_quest" and e[here] == current), None)
            if not step:
                break
            level += 1
            current = step[there]
            rows.append({**step, "quest": current, "depth": level, "is_cycle": False,
                         "name_en": self.by_id[current]["name_en"], "name_de": None, "level": 10})
        return rows


def line(count):
    """Pfad quest:0 - quest:1 - ... über requires_quest."""
    nodes = [node(f"quest:{n}", f"Quest {n}") for n in range(count + 1)]
    edges = [edge(f"quest:{n}", "requires_quest", f"quest:{n - 1}") for n in range(1, count + 1)]
    return nodes, edges


def sample_store():
    nodes, edges = line(3)
    nodes += [node("npc:10200", "Rak'shiri", source="questie"), node("zone:618", "Winterspring", source="client"),
              node("item:4580", "Sabertooth Fang"), node("fact:5", "Confirmed fact #5", source="confirmed",
                                                         trust="confirmed", owner="Tank Toni")]
    edges += [edge("npc:10200", "spawns_in", "zone:618", count=1),
              edge("npc:10200", "drops", "item:4580", source="cmangos", chances=[{"via": "npc"}]),
              edge("npc:10200", "starts_quest", "quest:3"),
              edge("fact:5", "describes", "npc:10200", source="confirmed")]
    return FakeStore(nodes, edges)


async def _call(store, tool, args):
    async with Client(build_server(store), raise_exceptions=True) as client:
        return await client.call_tool(tool, args)


def call(store, tool, args):
    return run_async(_call(store, tool, args))


def test_mcp_tools_listed():
    async def tools():
        async with Client(build_server(sample_store())) as client:
            return (await client.list_tools()).tools

    listed = run_async(tools())
    assert sorted(t.name for t in listed) == sorted(TOOLS) == sorted(
        ["search_entities", "get_entity", "neighbors", "find_path", "quest_chain"])
    assert all(t.annotations.read_only_hint and not t.annotations.destructive_hint for t in listed)


def _elements(value):
    """Alle Knoten und Kanten in einem Ergebnis, egal wie tief verschachtelt."""
    if isinstance(value, dict):
        if "id" in value and "type" in value or "rel" in value and "src" in value:
            yield value
        for inner in value.values():
            yield from _elements(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _elements(inner)


def test_mcp_result_carries_provenance():
    store = sample_store()
    calls = [("search_entities", {"text": "rakshiri"}), ("get_entity", {"id": "npc:10200"}),
             ("neighbors", {"id": "npc:10200"}), ("find_path", {"from_id": "fact:5", "to_id": "quest:2"}),
             ("quest_chain", {"quest_id": "quest:3"})]
    for tool, args in calls:
        result = call(store, tool, args)
        assert not result.is_error, (tool, result.content)
        elements = list(_elements(result.structured_content))
        assert elements, tool
        for element in elements:
            assert {"source", "updated_at", "trust", "source_version", "owner"} <= element.keys(), (tool, element)
            assert element["source"] and element["trust"] and element["updated_at"].startswith("2026-12-01")


def test_mcp_search_ignores_apostrophes():
    result = call(sample_store(), "search_entities", {"text": "Rakshiri", "type": "npc"})
    assert [n["id"] for n in result.structured_content["nodes"]] == ["npc:10200"]


def test_mcp_find_path_max_hops():
    nodes, edges = line(5)
    store = FakeStore(nodes, edges)
    assert call(store, "find_path", {"from_id": "quest:0", "to_id": "quest:5", "max_hops": 5}).is_error
    missing = call(store, "find_path", {"from_id": "quest:0", "to_id": "quest:5", "max_hops": 4}).structured_content
    assert missing["found"] is False and missing["nodes"] == []
    found = call(store, "find_path", {"from_id": "quest:1", "to_id": "quest:5", "max_hops": 4}).structured_content
    assert found["found"] is True and found["hops"] == 4
    assert [n["id"] for n in found["nodes"]] == [f"quest:{n}" for n in range(1, 6)]
    assert [(e["src"], e["dst"]) for e in found["edges"]] == [(f"quest:{n}", f"quest:{n - 1}") for n in range(2, 6)]


def test_mcp_find_path_prefers_shortest():
    nodes, edges = line(4)
    edges.append(edge("quest:4", "next_quest", "quest:0"))
    found = call(FakeStore(nodes, edges), "find_path", {"from_id": "quest:0", "to_id": "quest:4"}).structured_content
    assert found["hops"] == 1 and found["edges"][0]["rel"] == "next_quest"


def test_mcp_result_limit():
    nodes = [node("zone:1", "Hub")] + [node(f"npc:{n}", f"Mob {n}") for n in range(80)]
    edges = [edge(f"npc:{n}", "spawns_in", "zone:1", count=1) for n in range(80)]
    store = FakeStore(nodes, edges)
    result = call(store, "neighbors", {"id": "zone:1"}).structured_content
    assert len(result["edges"]) == MAX_RESULTS and result["truncated"] is True
    assert len(result["nodes"]) == MAX_RESULTS
    assert call(store, "neighbors", {"id": "zone:1", "limit": MAX_RESULTS + 1}).is_error
    search = call(store, "search_entities", {"text": "mob"}).structured_content
    assert len(search["nodes"]) <= MAX_RESULTS and search["truncated"] is True


def test_mcp_neighbors_filters_relation_and_direction():
    result = call(sample_store(), "neighbors", {"id": "npc:10200", "rel": "drops", "direction": "out"})
    content = result.structured_content
    assert [(e["rel"], e["dst"]) for e in content["edges"]] == [("drops", "item:4580")]
    assert [n["id"] for n in content["nodes"]] == ["item:4580"]


def test_mcp_get_entity_counts_relations():
    content = call(sample_store(), "get_entity", {"id": "npc:10200"}).structured_content
    assert content["node"]["props"] == {} and content["node"]["source_version"] == "c1"
    assert {(c["rel"], c["direction"], c["count"]) for c in content["relations"]} == {
        ("spawns_in", "out", 1), ("drops", "out", 1), ("starts_quest", "out", 1), ("describes", "in", 1)}


def test_mcp_rejects_bad_ids():
    store = sample_store()
    assert call(store, "get_entity", {"id": "npc:999"}).is_error
    assert call(store, "get_entity", {"id": "drop table"}).is_error
    assert call(store, "neighbors", {"id": "npc:10200", "rel": "unknown"}).is_error
    assert call(store, "quest_chain", {"quest_id": "npc:10200"}).is_error


def test_mcp_quest_chain_lists_steps_with_edges():
    content = call(sample_store(), "quest_chain", {"quest_id": "quest:3", "direction": "prev"}).structured_content
    assert [q["id"] for q in content["before"]] == ["quest:0", "quest:1", "quest:2"] and content["after"] == []
    assert [(e["src"], e["dst"]) for e in content["edges"]] == [
        ("quest:3", "quest:2"), ("quest:2", "quest:1"), ("quest:1", "quest:0")]
    assert content["truncated"] is False and content["cycle_in_data"] is False


def test_mcp_quest_chain_directions():
    store = sample_store()
    after = call(store, "quest_chain", {"quest_id": "quest:1", "direction": "next"}).structured_content
    assert after["before"] == [] and [q["id"] for q in after["after"]] == ["quest:2", "quest:3"]
    both = call(store, "quest_chain", {"quest_id": "quest:1"}).structured_content
    assert [q["id"] for q in both["before"]] == ["quest:0"]
    assert [q["id"] for q in both["after"]] == ["quest:2", "quest:3"]
    assert call(store, "quest_chain", {"quest_id": "quest:1", "direction": "sideways"}).is_error


def test_mcp_fact_names_its_owner():
    fact = call(sample_store(), "get_entity", {"id": "fact:5"}).structured_content
    assert fact["node"]["owner"] == "Tank Toni" and fact["node"]["trust"] == "confirmed"
    npc = call(sample_store(), "get_entity", {"id": "npc:10200"}).structured_content
    assert npc["node"]["owner"] is None

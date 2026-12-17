"""Knowledge-MCP-Server: liest den Wissensgraphen über die Leserolle, startbar per stdio.

Aufruf: python -m wowbot.mcp_server. Braucht nur DATABASE_URL.
"""

import asyncio
import logging
import sys
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from typing import Annotated, Any, Literal, Protocol

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, Field, model_validator

from wowbot.config import Settings
from wowbot.kg import NodeType, Relation, parse_id
from wowbot.kg_queries import MAX_CHAIN_DEPTH, MAX_RESULTS, SQL, order_chain, read_only
from wowbot.names import name_key

MAX_HOPS = 4
# Kanten pro Suchschritt in find_path. Darüber bricht die Suche ab und meldet truncated.
MAX_EXPANSION = 5000
MAX_TEXT = 80
TOOLS = ("search_entities", "get_entity", "neighbors", "find_path", "quest_chain")

TypeName = Literal[tuple(t.value for t in NodeType)]  # type: ignore[valid-type]
RelationName = Literal[tuple(r.value for r in Relation)]  # type: ignore[valid-type]
Direction = Literal["out", "in", "both"]
ChainDirection = Literal["prev", "next", "both"]
Limit = Annotated[int, Field(ge=1, le=MAX_RESULTS, description=f"Höchstens {MAX_RESULTS}")]

INSTRUCTIONS = """Wissensgraph zu World of Warcraft: Forever (Quests, NPCs, Items, Objekte, Zonen, Zauber).
IDs haben die Form typ:spiel-id, etwa npc:10200. Jeder Knoten und jede Kante trägt source, source_version,
updated_at und trust. trust: confirmed (von Admins bestätigt) vor game_data vor wiki vor derived.
Quellen nach Vorrang: confirmed, client (Forever-Client), questie, cmangos, wiki. CMaNGOS-Werte stammen
aus Classic, Forever kann abweichen. Dieselbe Kante kann aus mehreren Quellen vorkommen."""


def _with_owner(data: Any) -> Any:
    if isinstance(data, dict) and "owner" not in data:
        return {**data, "owner": (data.get("props") or {}).get("owner")}
    return data


class NodeOut(BaseModel):
    id: str
    type: str
    name_en: str
    name_de: str | None
    props: dict[str, Any]
    source: str
    source_ref: str | None
    source_version: str | None
    updated_at: datetime
    trust: str
    # Bei bestätigten Fakten der Anzeigename des Admins, sonst leer.
    owner: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _owner(cls, data: Any) -> Any:
        return _with_owner(data)


class EdgeOut(BaseModel):
    src: str
    rel: str
    dst: str
    props: dict[str, Any]
    source: str
    source_version: str | None
    updated_at: datetime
    trust: str
    owner: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _owner(cls, data: Any) -> Any:
        return _with_owner(data)


class RelationCount(BaseModel):
    rel: str
    direction: Literal["out", "in"]
    count: int


class SearchResult(BaseModel):
    nodes: list[NodeOut]
    truncated: bool


class EntityResult(BaseModel):
    node: NodeOut
    relations: list[RelationCount]


class NeighborsResult(BaseModel):
    node: NodeOut
    edges: list[EdgeOut]
    nodes: list[NodeOut]
    truncated: bool


class PathResult(BaseModel):
    found: bool
    hops: int | None
    nodes: list[NodeOut]
    edges: list[EdgeOut]
    truncated: bool = Field(description="Suche wegen zu vieler Kanten abgebrochen, ein Pfad kann trotzdem existieren")


class ChainQuest(NodeOut):
    depth: int


class ChainResult(BaseModel):
    quest: NodeOut
    before: list[ChainQuest] = Field(description="Vorquests, früheste zuerst")
    after: list[ChainQuest] = Field(description="Folgequests, nächste zuerst")
    edges: list[EdgeOut]
    truncated: bool
    cycle_in_data: bool
    max_depth: int


class GraphStore(Protocol):
    async def search(self, key: str, type_: str | None, limit: int) -> list[dict]: ...
    async def nodes(self, ids: list[str]) -> list[dict]: ...
    async def edges(self, ids: list[str], rel: str | None, direction: str, limit: int) -> list[dict]: ...
    async def edge_counts(self, node_id: str) -> list[dict]: ...
    async def chain(self, quest_id: str, depth: int, direction: str) -> list[dict]: ...


NODE_COLUMNS = "id, type, name_en, name_de, props, source, source_ref, source_version, updated_at, trust"
EDGE_COLUMNS = "src, rel, dst, props, source, source_version, updated_at, trust"
STORE_SQL = {
    # Exakte Treffer zuerst, dann Ähnlichkeit. LIKE findet Teilnamen, die für % zu kurz sind.
    "search": f"""
        SELECT {NODE_COLUMNS},
               coalesce(bot_read.name_key(name_en) = %(key)s, false)
               OR coalesce(bot_read.name_key(name_de) = %(key)s, false) AS exact,
               GREATEST(similarity(bot_read.name_key(name_en), %(key)s),
                        similarity(coalesce(bot_read.name_key(name_de), ''), %(key)s)) AS score
        FROM kg_nodes
        WHERE (bot_read.name_key(name_en) %% %(key)s OR bot_read.name_key(name_de) %% %(key)s
               OR bot_read.name_key(name_en) LIKE %(like)s OR bot_read.name_key(name_de) LIKE %(like)s)
          AND (%(type)s::text IS NULL OR type = %(type)s)
        ORDER BY exact DESC, score DESC, id
        LIMIT %(limit)s
    """,
    "nodes": f"SELECT {NODE_COLUMNS} FROM kg_nodes WHERE id = ANY(%(ids)s)",
    # UNION statt UNION ALL: eine Kante zwischen zwei gesuchten Knoten nur einmal.
    "edges": f"""
        SELECT * FROM (
            SELECT {EDGE_COLUMNS} FROM kg_edges
            WHERE %(out)s AND src = ANY(%(ids)s) AND (%(rel)s::text IS NULL OR rel = %(rel)s)
            UNION
            SELECT {EDGE_COLUMNS} FROM kg_edges
            WHERE %(in)s AND dst = ANY(%(ids)s) AND (%(rel)s::text IS NULL OR rel = %(rel)s)
        ) e
        ORDER BY rel, src, dst, source
        LIMIT %(limit)s
    """,
    # Gegenstück zu kg_queries.SQL["chain"]: Folgequests über requires_quest rückwärts und next_quest vorwärts.
    "chain_next": """
        WITH RECURSIVE chain(quest, depth, src, rel, dst, source, trust, props, updated_at, source_version) AS (
            SELECT %(start)s::text, 0, NULL::text, NULL::text, NULL::text, NULL::text, NULL::text, NULL::jsonb,
                   NULL::timestamptz, NULL::text
            UNION ALL
            SELECT CASE WHEN e.rel = 'requires_quest' THEN e.src ELSE e.dst END, c.depth + 1,
                   e.src, e.rel, e.dst, e.source, e.trust, e.props, e.updated_at, e.source_version
            FROM chain c
            JOIN kg_edges e ON (e.rel = 'requires_quest' AND e.dst = c.quest)
                            OR (e.rel = 'next_quest' AND e.src = c.quest)
            WHERE c.depth <= %(depth)s
        ) CYCLE quest SET is_cycle USING path
        SELECT c.quest, c.depth, c.src, c.rel, c.dst, c.source, c.trust, c.props, c.updated_at, c.source_version,
               c.is_cycle,
               n.name_en, n.name_de, (n.props->>'level')::int AS level
        FROM chain c LEFT JOIN kg_nodes n ON n.id = c.quest
        WHERE c.depth > 0
    """,
    "edge_counts": """
        SELECT rel, 'out' AS direction, count(*)::int AS count FROM kg_edges WHERE src = %(id)s GROUP BY rel
        UNION ALL
        SELECT rel, 'in', count(*)::int FROM kg_edges WHERE dst = %(id)s GROUP BY rel
        ORDER BY 1, 2
    """,
}


def _like(key: str) -> str:
    return "%" + key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class PgGraphStore:
    """Jede Abfrage in eigener lesender Sitzung, siehe kg_queries.read_only."""

    def __init__(self, session: Callable[[], AbstractAsyncContextManager[AsyncConnection]]):
        self.session = session

    async def _fetch(self, sql: str, params: dict) -> list[dict]:
        async with self.session() as conn:
            cursor = await conn.execute(sql, params)
            columns = [column.name for column in cursor.description]
            return [dict(zip(columns, row)) for row in await cursor.fetchall()]

    async def search(self, key: str, type_: str | None, limit: int) -> list[dict]:
        return await self._fetch(STORE_SQL["search"], {"key": key, "like": _like(key), "type": type_, "limit": limit})

    async def nodes(self, ids: list[str]) -> list[dict]:
        return await self._fetch(STORE_SQL["nodes"], {"ids": ids})

    async def edges(self, ids: list[str], rel: str | None, direction: str, limit: int) -> list[dict]:
        return await self._fetch(STORE_SQL["edges"], {
            "ids": ids, "rel": rel, "limit": limit,
            "out": direction in ("out", "both"), "in": direction in ("in", "both")})

    async def edge_counts(self, node_id: str) -> list[dict]:
        return await self._fetch(STORE_SQL["edge_counts"], {"id": node_id})

    async def chain(self, quest_id: str, depth: int, direction: str) -> list[dict]:
        sql = SQL["chain"] if direction == "prev" else STORE_SQL["chain_next"]
        return await self._fetch(sql, {"start": quest_id, "depth": depth})


def _checked_id(value: str, expected: NodeType | None = None) -> str:
    try:
        kind, _ = parse_id(value.strip().lower())
    except ValueError:
        raise ToolError(f"Ungültige ID {value!r}, erwartet etwa npc:10200") from None
    if expected and kind is not expected:
        raise ToolError(f"{value} ist kein Knoten vom Typ {expected.value}")
    return value.strip().lower()


async def _node(store: GraphStore, node_id: str) -> NodeOut:
    found = await store.nodes([node_id])
    if not found:
        raise ToolError(f"Unbekannte ID {node_id}")
    return NodeOut(**found[0])


async def _nodes_in_order(store: GraphStore, ids: list[str]) -> list[NodeOut]:
    by_id = {row["id"]: NodeOut(**row) for row in await store.nodes(ids)} if ids else {}
    return [by_id[i] for i in ids if i in by_id]


async def shortest_path(store: GraphStore, start: str, goal: str, max_hops: int) -> PathResult:
    """Bidirektionale Breitensuche, Richtung der Kanten egal. Gezeigt werden sie wie gespeichert."""
    if start == goal:
        return PathResult(found=True, hops=0, nodes=await _nodes_in_order(store, [start]), edges=[], truncated=False)
    # Pro Seite: Knoten -> (Vorgänger, Kante, Tiefe).
    sides: list[dict[str, tuple[str | None, dict | None, int]]] = [{start: (None, None, 0)}, {goal: (None, None, 0)}]
    frontiers = [{start}, {goal}]
    depths, truncated = [0, 0], False
    while sum(depths) < max_hops and all(frontiers):
        side = 0 if len(frontiers[0]) <= len(frontiers[1]) else 1
        seen, other = sides[side], sides[1 - side]
        edges = await store.edges(sorted(frontiers[side]), None, "both", MAX_EXPANSION + 1)
        if len(edges) > MAX_EXPANSION:
            truncated, edges = True, edges[:MAX_EXPANSION]
        depths[side] += 1
        found = set()
        for edge in edges:
            for here, there in ((edge["src"], edge["dst"]), (edge["dst"], edge["src"])):
                if here in frontiers[side] and there not in seen:
                    seen[there] = (here, edge, depths[side])
                    found.add(there)
        frontiers[side] = found
        meets = sorted((seen[n][2] + other[n][2], n) for n in found if n in other)
        if meets:
            hops, meet = meets[0]
            return await _path_result(store, sides, meet, hops, truncated)
    return PathResult(found=False, hops=None, nodes=[], edges=[], truncated=truncated)


async def _path_result(store: GraphStore, sides: list[dict], meet: str, hops: int, truncated: bool) -> PathResult:
    def walk(side: dict) -> tuple[list[str], list[dict]]:
        ids, edges, current = [], [], meet
        while side[current][0] is not None:
            previous, edge, _ = side[current]
            ids.append(previous)
            edges.append(edge)
            current = previous
        return ids, edges

    back_ids, back_edges = walk(sides[0])
    forward_ids, forward_edges = walk(sides[1])
    ids = list(reversed(back_ids)) + [meet] + forward_ids
    edges = list(reversed(back_edges)) + forward_edges
    return PathResult(found=True, hops=hops, nodes=await _nodes_in_order(store, ids),
                      edges=[EdgeOut(**e) for e in edges], truncated=truncated)


def build_server(store: GraphStore) -> MCPServer:
    server = MCPServer("wowbot-knowledge", instructions=INSTRUCTIONS)
    read = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

    @server.tool(annotations=read)
    async def search_entities(text: Annotated[str, Field(min_length=2, max_length=MAX_TEXT)],
                              type: TypeName | None = None, limit: Limit = 20) -> SearchResult:
        """Sucht Knoten nach englischem oder deutschem Namen, Apostrophe egal. Exakte Treffer zuerst."""
        key = name_key(text.strip())
        if len(key) < 2:
            raise ToolError("Suchtext zu kurz")
        rows = await store.search(key, type, limit + 1)
        return SearchResult(nodes=[NodeOut(**row) for row in rows[:limit]], truncated=len(rows) > limit)

    @server.tool(annotations=read)
    async def get_entity(id: str) -> EntityResult:
        """Ein Knoten mit allen Eigenschaften und der Zahl seiner Kanten pro Beziehung und Richtung."""
        node_id = _checked_id(id)
        node = await _node(store, node_id)
        return EntityResult(node=node, relations=[RelationCount(**row) for row in await store.edge_counts(node_id)])

    @server.tool(annotations=read)
    async def neighbors(id: str, rel: RelationName | None = None, direction: Direction = "both",
                        limit: Limit = MAX_RESULTS) -> NeighborsResult:
        """Kanten eines Knotens mit den Knoten am anderen Ende. out: Knoten ist src, in: Knoten ist dst."""
        node_id = _checked_id(id)
        node = await _node(store, node_id)
        rows = await store.edges([node_id], rel, direction, limit + 1)
        edges = [EdgeOut(**row) for row in rows[:limit]]
        others = list(dict.fromkeys(e.dst if e.src == node_id else e.src for e in edges))
        return NeighborsResult(node=node, edges=edges, nodes=await _nodes_in_order(store, others),
                               truncated=len(rows) > limit)

    @server.tool(annotations=read)
    async def find_path(from_id: str, to_id: str,
                        max_hops: Annotated[int, Field(ge=1, le=MAX_HOPS)] = MAX_HOPS) -> PathResult:
        """Kürzester Weg zwischen zwei Knoten über beliebige Kanten, höchstens 4 Schritte."""
        start, goal = _checked_id(from_id), _checked_id(to_id)
        for node_id in (start, goal):
            await _node(store, node_id)
        return await shortest_path(store, start, goal, max_hops)

    @server.tool(annotations=read)
    async def quest_chain(quest_id: str, direction: ChainDirection = "both",
                          max_depth: Annotated[int, Field(ge=1, le=MAX_CHAIN_DEPTH)] = MAX_CHAIN_DEPTH) -> ChainResult:
        """Questreihe über requires_quest und next_quest: prev Vorquests, next Folgequests, both beides."""
        node_id = _checked_id(quest_id, NodeType.QUEST)
        quest = await _node(store, node_id)
        parts, steps, truncated, cycle = {}, [], False, False
        for part in ("prev", "next"):
            if direction not in (part, "both"):
                parts[part] = []
                continue
            chain = order_chain(await store.chain(node_id, max_depth, part), max_depth)
            quests = chain["quests"] if part == "prev" else sorted(
                chain["quests"], key=lambda q: (q["depth"], q["level"] or 0, q["id"]))
            nodes = {n.id: n for n in await _nodes_in_order(store, [q["id"] for q in quests])}
            parts[part] = [ChainQuest(**nodes[q["id"]].model_dump(), depth=q["depth"]) for q in quests
                           if q["id"] in nodes]
            steps += chain["steps"]
            truncated, cycle = truncated or chain["truncated"], cycle or chain["cycle"]
        steps.sort(key=lambda s: (s["depth"], s["src"], s["rel"], s["dst"], s["source"]))
        edges = list({(s["src"], s["rel"], s["dst"], s["source"]): EdgeOut(**s) for s in steps}.values())
        return ChainResult(quest=quest, before=parts["prev"], after=parts["next"], edges=edges[:MAX_RESULTS],
                           truncated=truncated or len(edges) > MAX_RESULTS, cycle_in_data=cycle,
                           max_depth=max_depth)

    return server


async def serve() -> None:
    settings = Settings()
    async with AsyncConnectionPool(settings.database_url, min_size=1, max_size=4, open=False) as pool:
        await build_server(PgGraphStore(lambda: read_only(pool))).run_stdio_async()


def main() -> None:
    # stdout gehört dem Protokoll, Logs nur nach stderr.
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    if sys.platform == "win32":
        # psycopg async läuft nicht auf der Proactor-Loop, die Windows sonst nimmt.
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(serve())


if __name__ == "__main__":
    main()

"""Feste, geprüfte Abfragemuster im Wissensgraphen. Das Modell wählt nur Muster und Werte, nie das SQL."""

import json
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from statistics import mean
from typing import Any

from psycopg import AsyncConnection, sql
from psycopg_pool import AsyncConnectionPool

from wowbot.kg import parse_id
from wowbot.llm import GraphQuery

MAX_CHAIN_DEPTH = 15
MAX_RESULTS = 50
MAX_LEVEL = 60
STATEMENT_TIMEOUT = "2s"
READER_ROLE = "wowbot_reader"
# Ähnlichkeit, ab der ein Name ohne exakten Treffer als gemeint gilt.
MIN_NAME_SCORE = 0.6
SOURCES_PER_REAGENT = 5
# Farmorte: Zonen nach erwartetem Ertrag, Einzel-NPCs (ein Spawn) nur mit hoher Chance.
FARM_ZONES = 3
MOBS_PER_ZONE = 3
SINGLE_NPCS = 3
# Farmzone: die ergiebigsten Mobs, bis sie zusammen so oft stehen. Darunter lohnt die Zone nicht.
MIN_FARM_SPAWNS = 20
# Zonen, die so nah an der letzten gezeigten liegen, kommen mit.
FARM_TIE_SHARE = 0.05
# Vorkommen wie Erzadern und Kräuter. Truhen liefern seltener und zählen nicht,
# eine Zone braucht wie bei Farmzonen MIN_FARM_SPAWNS Spawnpunkte.
GATHER_ZONES = 5
GATHER_MIN_CHANCE = 10.0
SINGLE_MIN_CHANCE = 25.0
NEIGHBORS_PER_RELATION = 10
# Vergleich der Kampfwerte nur mit Tieren ähnlicher Stufe, sonst sagt der Durchschnitt nichts.
FAMILY_LEVEL_WINDOW = 3
# Questie-Rang als Wort wie in der View npcs, die Zahl soll nie in einer Antwort stehen.
RANKS = {0: "normal", 1: "elite", 2: "rare_elite", 3: "boss", 4: "rare"}
TYPES = {
    "entity_details": None, "quest_chain": ["quest"], "material_sources": ["item", "spell"],
    "item_sources": ["item"], "compare_to_family": ["npc"],
}
# Muster ohne Namen, sie brauchen genau eine geprüfte Zone.
ZONE_PATTERNS = ("zone_quests", "instance_gear")
# Ausrüstung: Rüstungstypen vom schwersten zum leichtesten, der schwerste tragbare ist der Haupttyp.
ARMOR_ORDER = ("plate", "mail", "leather", "cloth")
# Ohne Rüstungstyp oder für alle gleich. Waffen fehlen, ihre Fertigkeiten stehen nicht in den Daten.
ACCESSORY_SLOTS = ("back", "neck", "finger", "trinket")
GEAR_QUALITIES = ["uncommon", "rare", "epic", "legendary"]
# Seltenere Drops, meist Weltdrops, zählt das Ergebnis nur.
MIN_GEAR_CHANCE = 1.0
MAIN_TYPE_ITEMS = 10
OTHER_TYPE_ITEMS = 5
ALL_TYPES = ["npc", "quest", "item", "object", "zone", "family", "spell"]

SQL = {
    # Exakte Treffer zuerst, dann Ähnlichkeit. name_key gleicht Apostroph-Varianten aus.
    "resolve": """
        SELECT id, type, name_en, name_de,
               -- coalesce, sonst wäre exact ohne deutschen Namen NULL und stünde bei DESC vorn.
               coalesce(bot_read.name_key(name_en) = k, false) OR coalesce(bot_read.name_key(name_de) = k, false) AS exact,
               GREATEST(similarity(bot_read.name_key(name_en), k),
                        similarity(coalesce(bot_read.name_key(name_de), ''), k)) AS score
        FROM kg_nodes, bot_read.name_key(%(name)s) AS k
        WHERE (bot_read.name_key(name_en) %% k OR bot_read.name_key(name_de) %% k) AND type = ANY(%(types)s)
        ORDER BY exact DESC, score DESC, id
        LIMIT 5
    """,
    "node": "SELECT id, type, name_en, name_de, props, source, updated_at, trust FROM kg_nodes WHERE id = %(id)s",
    # Pro Richtung und Beziehung die wichtigsten Nachbarn, Drops nach bester Chance.
    "neighbors": """
        SELECT * FROM (
            SELECT x.*, row_number() OVER (PARTITION BY dir, rel ORDER BY chance DESC NULLS LAST, other) AS pos,
                   count(*) OVER (PARTITION BY dir, rel) AS total
            FROM (
                SELECT 'out' AS dir, e.rel, e.dst AS other, n.type, n.name_en, n.name_de, e.props, e.source,
                       e.trust, e.updated_at,
                       (SELECT max((c->>'chance_percent')::real) FROM jsonb_array_elements(
                           CASE WHEN jsonb_typeof(e.props->'chances') = 'array' THEN e.props->'chances' ELSE '[]' END
                       ) c) AS chance
                FROM kg_edges e JOIN kg_nodes n ON n.id = e.dst WHERE e.src = %(id)s
                UNION ALL
                SELECT 'in', e.rel, e.src, n.type, n.name_en, n.name_de, e.props, e.source, e.trust, e.updated_at,
                       NULL
                FROM kg_edges e JOIN kg_nodes n ON n.id = e.src WHERE e.dst = %(id)s
            ) x
        ) ranked
        WHERE pos <= %(per_relation)s
        ORDER BY dir, rel, pos
    """,
    # Vorquests rückwärts: requires_quest zeigt auf die Vorquest, next_quest kommt von ihr.
    # Eine Stufe über dem Limit, damit sich ein abgeschnittener Rest erkennen lässt. CYCLE stoppt Zyklen.
    "chain": """
        WITH RECURSIVE chain(quest, depth, src, rel, dst, source, trust, props, updated_at, source_version) AS (
            SELECT %(start)s::text, 0, NULL::text, NULL::text, NULL::text, NULL::text, NULL::text, NULL::jsonb,
                   NULL::timestamptz, NULL::text
            UNION ALL
            SELECT CASE WHEN e.rel = 'requires_quest' THEN e.dst ELSE e.src END, c.depth + 1,
                   e.src, e.rel, e.dst, e.source, e.trust, e.props, e.updated_at, e.source_version
            FROM chain c
            JOIN kg_edges e ON (e.rel = 'requires_quest' AND e.src = c.quest)
                            OR (e.rel = 'next_quest' AND e.dst = c.quest)
            WHERE c.depth <= %(depth)s
        ) CYCLE quest SET is_cycle USING path
        SELECT c.quest, c.depth, c.src, c.rel, c.dst, c.source, c.trust, c.props, c.updated_at, c.source_version,
               c.is_cycle,
               n.name_en, n.name_de, (n.props->>'level')::int AS level
        FROM chain c LEFT JOIN kg_nodes n ON n.id = c.quest
        WHERE c.depth > 0
    """,
    "recipes_for": """
        SELECT e.src AS spell, n.name_en, n.name_de, e.props, e.source, e.trust
        FROM kg_edges e JOIN kg_nodes n ON n.id = e.src
        WHERE e.rel = 'creates' AND e.dst = %(item)s
        ORDER BY e.src LIMIT 5
    """,
    "reagents": """
        SELECT e.dst AS spell, e.src AS item, n.name_en, n.name_de, (e.props->>'count')::int AS count,
               e.source, e.trust
        FROM kg_edges e JOIN kg_nodes n ON n.id = e.src
        WHERE e.rel = 'reagent_of' AND e.dst = ANY(%(spells)s)
        ORDER BY e.dst, e.src
    """,
    # Händler und Herstellung. Drops stehen in farm_spots, gewichtet nach Ertrag.
    "material_sources": """
        WITH ranked AS (
            SELECT * FROM (
                SELECT x.*, row_number() OVER (PARTITION BY reagent, way ORDER BY source_id) AS pos
                FROM (
                    SELECT e.src AS reagent, 'vendor' AS way, e.dst AS source_id, e.source, e.trust,
                           NULL::real AS chance
                    FROM kg_edges e WHERE e.rel = 'sold_by' AND e.src = ANY(%(items)s)
                    UNION ALL
                    SELECT e.dst, 'craft', e.src, e.source, e.trust, NULL
                    FROM kg_edges e WHERE e.rel = 'creates' AND e.dst = ANY(%(items)s)
                ) x
            ) y WHERE pos <= %(per_reagent)s
        )
        SELECT r.reagent, r.way, r.source_id, n.name_en, n.name_de, r.source, r.trust, r.chance,
               z.name_en AS zone_en, z.name_de AS zone_de
        FROM ranked r
        JOIN kg_nodes n ON n.id = r.source_id
        LEFT JOIN LATERAL (
            SELECT zn.name_en, zn.name_de FROM kg_edges s JOIN kg_nodes zn ON zn.id = s.dst
            WHERE s.src = r.source_id AND s.rel = 'spawns_in'
            ORDER BY (s.props->>'count')::int DESC NULLS LAST, s.dst LIMIT 1
        ) z ON true
        ORDER BY r.reagent, r.way, r.pos
    """,
    # Erwartete Stück pro Kill: Chance mal mittlere Menge über den ergiebigsten Weg, etwa Beute oder Kürschnern.
    # Pro Zone zählen die ergiebigsten Mobs, bis sie zusammen min_spawns erreichen. Die Reihenfolge der Zonen
    # macht rank_zones. NPCs mit nur einem Spawn laufen separat.
    # Nie angreifbare NPCs fehlen, mit Fraktion nur die für sie angreifbaren. Unbekannt bleibt drin.
    "farm_spots": """
        WITH drops AS (
            SELECT e.dst AS reagent, e.src AS npc, e.source, e.trust, best.chance, best.per_kill, best.via,
                   n.props->'attackable_by'->>'value' AS attackable_by,
                   (n.props->>'min_level')::int AS min_level, (n.props->>'max_level')::int AS max_level
            FROM kg_edges e
            JOIN kg_nodes n ON n.id = e.src
            CROSS JOIN LATERAL (
                SELECT (c->>'chance_percent')::float8 AS chance, c->>'via' AS via,
                       (c->>'chance_percent')::float8 / 100
                       * (coalesce((c->>'min_count')::float8, 1) + coalesce((c->>'max_count')::float8, 1)) / 2 AS per_kill
                FROM jsonb_array_elements(
                    CASE WHEN jsonb_typeof(e.props->'chances') = 'array' THEN e.props->'chances' ELSE '[]' END) c
                ORDER BY per_kill DESC LIMIT 1
            ) best
            WHERE e.rel = 'drops' AND e.dst = ANY(%(items)s) AND e.src LIKE 'npc:%%'
              AND coalesce(n.props->'attackable_by'->>'value', '') <> 'none'
              -- Unsichtbare NPCs wie die Lordaeron Citizens sieht man ohne Hilfsmittel nicht.
              AND NOT coalesce((n.props->>'invisible')::boolean, false)
              AND (%(faction)s = 'any'
                   OR coalesce(n.props->'attackable_by'->>'value', 'both') IN (%(faction)s, 'both'))
        ), placed AS (
            SELECT d.*, s.dst AS zone, (s.props->>'count')::int AS spawns, s.source AS spawn_source,
                   sum((s.props->>'count')::int) OVER (PARTITION BY d.reagent, d.npc) AS npc_spawns
            FROM drops d JOIN kg_edges s ON s.src = d.npc AND s.rel = 'spawns_in'
        ), ranked AS (
            SELECT p.*, sum(p.spawns) OVER (PARTITION BY p.reagent, p.zone ORDER BY p.per_kill DESC, p.npc
                                            ROWS UNBOUNDED PRECEDING) - p.spawns AS spawns_before
            FROM placed p WHERE p.npc_spawns > 1
        ), best AS (
            SELECT * FROM ranked WHERE spawns_before < %(min_spawns)s
        ), zones AS (
            SELECT reagent, zone, round((100 * sum(per_kill * spawns) / sum(spawns))::numeric, 1)::float8 AS per_100,
                   sum(spawns)::int AS set_spawns, min(min_level) AS level_min, max(max_level) AS level_max
            FROM best GROUP BY reagent, zone HAVING sum(spawns) >= %(min_spawns)s
        ), mobs AS (
            SELECT b.*, z.per_100, z.set_spawns, z.level_min, z.level_max
            FROM best b JOIN zones z ON z.reagent = b.reagent AND z.zone = b.zone
        ), singles AS (
            SELECT p.*, row_number() OVER (PARTITION BY p.reagent ORDER BY p.chance DESC, p.npc) AS single_pos
            FROM placed p
            WHERE p.npc_spawns <= 1 AND p.chance >= %(single_min_chance)s
        )
        SELECT 'zone' AS kind, m.reagent, m.zone, z.name_en AS zone_en, z.name_de AS zone_de, m.per_100,
               m.set_spawns, m.level_min, m.level_max, m.spawns_before AS pos, m.npc, n.name_en, n.name_de, m.chance,
               round(m.per_kill::numeric, 3)::float8 AS per_kill, m.via, m.spawns, m.source, m.trust, m.spawn_source,
               m.attackable_by
        FROM mobs m JOIN kg_nodes n ON n.id = m.npc JOIN kg_nodes z ON z.id = m.zone
        UNION ALL
        SELECT 'single', s.reagent, s.zone, z.name_en, z.name_de, NULL, NULL, NULL, NULL, s.single_pos, s.npc,
               n.name_en, n.name_de, s.chance, round(s.per_kill::numeric, 3)::float8, s.via, s.spawns, s.source,
               s.trust, s.spawn_source, s.attackable_by
        FROM singles s JOIN kg_nodes n ON n.id = s.npc JOIN kg_nodes z ON z.id = s.zone
        WHERE s.single_pos <= %(singles)s
        ORDER BY 1 DESC, 2, 3, 10
    """,
    # Spawnpunkte von Objekten pro Zone, summiert über alle Objekte, die das Item mit min_chance liefern.
# Alle Zonen in Rangfolge, die Auswahl trifft with_close_zones.
    # Questie zählt mögliche Spawnpunkte, nicht gleichzeitig aktive Vorkommen.
    "gather_spots": """
        WITH nodes AS (
            SELECT e.dst AS reagent, e.src AS object, e.source, best.chance
            FROM kg_edges e
            CROSS JOIN LATERAL (
                SELECT max((c->>'chance_percent')::float8) AS chance
                FROM jsonb_array_elements(
                    CASE WHEN jsonb_typeof(e.props->'chances') = 'array' THEN e.props->'chances' ELSE '[]' END) c
            ) best
            WHERE e.rel = 'drops' AND e.dst = ANY(%(items)s) AND e.src LIKE 'object:%%'
              AND best.chance >= %(min_chance)s
        ), placed AS (
            SELECT n.*, s.dst AS zone, (s.props->>'count')::int AS spawns, s.source AS spawn_source
            FROM nodes n JOIN kg_edges s ON s.src = n.object AND s.rel = 'spawns_in'
        ), zones AS (
            SELECT reagent, zone, sum(spawns)::int AS spawn_points,
                   row_number() OVER (PARTITION BY reagent ORDER BY sum(spawns) DESC, zone) AS zone_pos
            FROM placed GROUP BY reagent, zone HAVING sum(spawns) >= %(min_spawns)s
        )
        SELECT p.reagent, p.zone, z.name_en AS zone_en, z.name_de AS zone_de, zs.spawn_points, p.object,
               o.name_en, o.name_de, p.chance, p.spawns, p.source, p.spawn_source
        FROM placed p
        JOIN zones zs ON zs.reagent = p.reagent AND zs.zone = p.zone
        JOIN kg_nodes z ON z.id = p.zone JOIN kg_nodes o ON o.id = p.object
        ORDER BY p.reagent, zs.zone_pos, p.spawns DESC, p.object
    """,
    "zone_ids": """
        SELECT id FROM kg_nodes
        WHERE type = 'zone' AND (name_en = ANY(%(zones)s) OR props->'other_names'->'questie'->>'en' = ANY(%(zones)s))
    """,
    "zone_quests": """
        SELECT n.id, n.name_en, n.name_de, (n.props->>'level')::int AS level,
               (n.props->>'required_level')::int AS required_level, n.source, n.trust,
               coalesce(jsonb_agg(jsonb_build_object('id', i.id, 'name_en', i.name_en, 'name_de', i.name_de,
                                                     'source', r.source))
                        FILTER (WHERE i.id IS NOT NULL), '[]') AS rewards
        FROM kg_nodes n
        LEFT JOIN kg_edges r ON r.src = n.id AND r.rel = 'rewards_item'
        LEFT JOIN kg_nodes i ON i.id = r.dst
        WHERE n.type = 'quest' AND (n.props->>'zone_id')::bigint = ANY(%(zone_ids)s)
          AND (n.props->>'level')::int BETWEEN %(level_min)s AND %(level_max)s
        GROUP BY n.id, n.name_en, n.name_de, n.props, n.source, n.trust
        HAVING NOT %(with_item)s OR count(i.id) > 0
        ORDER BY level, n.id
        LIMIT %(limit)s
    """,
    "class_armor": "SELECT armor_type, from_level FROM class_armor WHERE class = %(class)s",
    # Pro Item der NPC mit der besten Chance in Zone und Teilzonen, ohne Questitems, Klassenitems nur für ihre Klasse.
    # Erst die NPCs der Zone, sonst baut Postgres drop_chances ganz auf, und item_stats nur einmal statt pro Zeile.
    "instance_gear": """
        WITH zone_npcs AS (
            SELECT id, rank FROM npcs WHERE zone IN (SELECT member FROM zone_family WHERE zone = %(zone)s)
        ), best AS (
            SELECT DISTINCT ON (d.item_id) d.item_id, d.source_id, d.source_name_en, d.source_name_de,
                   d.chance_percent, d.conditional, n.rank
            FROM drop_chances d JOIN zone_npcs n ON n.id = d.source_id
            WHERE d.source_kind = 'npc' AND NOT d.quest_only
            ORDER BY d.item_id, d.chance_percent DESC, d.source_id
        ), stats AS MATERIALIZED (
            SELECT item_id, only_for_classes, set_name_en, set_name_de FROM item_stats
            WHERE item_id IN (SELECT item_id FROM best)
        )
        SELECT b.item_id, i.name_en, i.name_de, i.slot, i.armor_type, i.quality, i.item_level, i.required_level,
               b.source_id, b.source_name_en, b.source_name_de, b.rank, b.chance_percent, b.conditional,
               s.set_name_en, s.set_name_de
        FROM best b
        JOIN items i ON i.id = b.item_id
        LEFT JOIN stats s ON s.item_id = b.item_id
        WHERE i.quality = ANY(%(qualities)s) AND coalesce(i.required_level, 0) <= %(level)s
          AND (s.only_for_classes IS NULL OR %(class)s = ANY(string_to_array(s.only_for_classes, ',')))
          AND (%(slot)s = 'any' OR i.slot = %(slot)s)
          AND (i.armor_type = ANY(%(armor_types)s) OR (i.armor_type IS NULL AND i.slot = ANY(%(accessories)s)))
        ORDER BY i.item_level DESC NULLS LAST, i.required_level DESC NULLS LAST, b.chance_percent DESC, b.item_id
    """,
    "pet": """
        SELECT n.id, n.name_en, n.name_de, n.props, n.source, n.trust, f.dst AS family, fn.name_en AS family_en,
               fn.name_de AS family_de, f.source AS family_source, f.trust AS family_trust
        FROM kg_nodes n
        JOIN kg_edges f ON f.src = n.id AND f.rel = 'pet_family'
        JOIN kg_nodes fn ON fn.id = f.dst
        WHERE n.id = %(id)s
    """,
    "family_members": """
        SELECT n.id, (n.props->>'min_level')::int AS level, n.props->'pet_stats' AS stats
        FROM kg_edges f JOIN kg_nodes n ON n.id = f.src
        WHERE f.rel = 'pet_family' AND f.dst = %(family)s AND n.props ? 'pet_stats'
        LIMIT 1000
    """,
}

Fetch = Callable[[str, dict], Awaitable[list[dict[str, Any]]]]


class InvalidGraphQuery(ValueError):
    pass


@dataclass
class GraphResult:
    pattern: str
    data: dict
    # Herkunft der benutzten Kanten, Quelle -> Anzahl.
    edge_sources: Counter = field(default_factory=Counter)
    notes: set[str] = field(default_factory=set)

    @property
    def empty(self) -> bool:
        return not self.data.get("found", True)

    @classmethod
    def from_stored(cls, value: dict) -> "GraphResult":
        return cls(value["pattern"], value["data"], Counter(value.get("edge_sources") or {}),
                   set(value.get("notes") or []))


# Gemessen bis rund 12,5 KB (zone_quests mit 50 Quests), grössere speichert die Antwort nicht.
MAX_STORED_BYTES = 32_000


def stored_result(result: GraphResult | None) -> dict | None:
    """Ergebnis als JSON für answers.graph_result, damit Nachfragen ohne neue Abfrage auskommen."""
    if result is None:
        return None
    # default=str wie im Antwortkontext, das Modell sieht bei der Nachfrage dieselben Werte.
    text = json.dumps({"pattern": result.pattern, "data": result.data, "edge_sources": dict(result.edge_sources),
                       "notes": sorted(result.notes)}, ensure_ascii=False, default=str)
    return json.loads(text) if len(text.encode()) <= MAX_STORED_BYTES else None


@dataclass(frozen=True)
class CheckedQuery:
    pattern: str
    entity: str
    types: list[str]
    depth: int
    level_min: int
    level_max: int
    with_item: bool
    zones: list[str]
    faction: str = "any"
    player_class: str = "any"
    player_level: int = MAX_LEVEL
    slot: str = "any"


def check_query(query: GraphQuery, zones: list[str]) -> CheckedQuery:
    """Prüft alle Werte vor der Ausführung. Zonen kommen nur aus der Ortsprüfung, nie vom Modell."""
    entity = " ".join(query.entity.split())
    if query.pattern not in ZONE_PATTERNS and not entity:
        raise InvalidGraphQuery("Kein Name angegeben")
    if len(entity) > 100:
        raise InvalidGraphQuery("Name zu lang")
    if not 1 <= query.max_depth <= MAX_CHAIN_DEPTH:
        raise InvalidGraphQuery(f"Tiefe {query.max_depth} ausserhalb von 1 bis {MAX_CHAIN_DEPTH}")
    level_min = 1 if query.level_min is None else query.level_min
    level_max = MAX_LEVEL if query.level_max is None else query.level_max
    if not 1 <= level_min <= level_max <= MAX_LEVEL:
        raise InvalidGraphQuery(f"Stufen {level_min} bis {level_max} ungültig")
    if query.pattern in ZONE_PATTERNS and len(zones) != 1:
        raise InvalidGraphQuery(f"{query.pattern} braucht genau eine geprüfte Zone")
    player_level = MAX_LEVEL if query.player_level is None else query.player_level
    if not 1 <= player_level <= MAX_LEVEL:
        raise InvalidGraphQuery(f"Stufe {player_level} ungültig")
    types = TYPES.get(query.pattern)
    if types is None:
        types = ALL_TYPES if query.entity_type == "any" else [query.entity_type]
    return CheckedQuery(query.pattern, entity, types, query.max_depth, level_min, level_max,
                        query.reward == "item", list(zones), query.faction, query.player_class, player_level,
                        query.slot)


async def resolve(fetch: Fetch, name: str, types: list[str]) -> list[dict]:
    rows = await fetch("resolve", {"name": name, "types": types})
    exact = [row for row in rows if row["exact"]]
    if exact:
        return exact
    best = sorted((row for row in rows if row["score"] >= MIN_NAME_SCORE), key=lambda row: -row["score"])
    if not best:
        raise InvalidGraphQuery(f"Unbekannte Entität: {name}")
    return best[:1]


def _node(row: dict) -> dict:
    return {"id": row["id"], "name_en": row["name_en"], "name_de": row["name_de"]}


def _edge(row: dict, **extra) -> dict:
    return {"source": row["source"], "trust": row["trust"], **extra}


async def entity_details(fetch: Fetch, query: CheckedQuery) -> GraphResult:
    found = (await resolve(fetch, query.entity, query.types))[0]
    node = (await fetch("node", {"id": found["id"]}))[0]
    rows = await fetch("neighbors", {"id": found["id"], "per_relation": NEIGHBORS_PER_RELATION})
    result = GraphResult("entity_details", {})
    groups: dict[str, dict] = {}
    for row in rows:
        group = groups.setdefault(f"{row['dir']}:{row['rel']}", {"total": row["total"], "items": []})
        group["items"].append({"id": row["other"], "type": row["type"], "name_en": row["name_en"],
                               "name_de": row["name_de"], "props": row["props"], **_edge(row)})
        result.edge_sources[row["source"]] += 1
    result.data = {"node": {**_node(node), "type": node["type"], "props": node["props"],
                            "source": node["source"], "trust": node["trust"]},
                   "relations": groups}
    if node["props"].get("pet_stats"):
        result.notes.add("classic")
    return result


def order_chain(rows: list[dict], depth: int) -> dict:
    """Früheste Vorquest zuerst. Zeilen über dem Limit zeigen nur, dass die Kette weitergeht."""
    quests: dict[str, dict] = {}
    steps, truncated, cycle = [], False, False
    for row in rows:
        if row["is_cycle"]:
            cycle = True
            continue
        if row["depth"] > depth:
            truncated = True
            continue
        entry = quests.setdefault(row["quest"], {"id": row["quest"], "name_en": row["name_en"],
                                                 "name_de": row["name_de"], "level": row["level"], "depth": 0})
        entry["depth"] = max(entry["depth"], row["depth"])
        steps.append(row)
    ordered = sorted(quests.values(), key=lambda q: (-q["depth"], q["level"] or 0, q["id"]))
    return {"quests": ordered[:MAX_RESULTS], "truncated": truncated or len(ordered) > MAX_RESULTS,
            "cycle": cycle, "steps": steps}


async def quest_chain(fetch: Fetch, query: CheckedQuery) -> GraphResult:
    candidates = await resolve(fetch, query.entity, query.types)
    best: tuple[dict, dict] | None = None
    # Gleichnamige Teile einer Reihe: die Quest mit der längsten Vorgeschichte ist die gemeinte.
    for candidate in candidates:
        chain = order_chain(await fetch("chain", {"start": candidate["id"], "depth": query.depth}), query.depth)
        if best is None or len(chain["quests"]) > len(best[1]["quests"]):
            best = (candidate, chain)
    candidate, chain = best
    result = GraphResult("quest_chain", {
        "quest": _node(candidate), "before": chain["quests"], "truncated": chain["truncated"],
        "cycle_in_data": chain["cycle"], "max_depth": query.depth,
    })
    for step in chain["steps"]:
        result.edge_sources[step["source"]] += 1
    return result


async def material_sources(fetch: Fetch, query: CheckedQuery) -> GraphResult:
    target = (await resolve(fetch, query.entity, query.types))[0]
    if parse_id(target["id"])[0] == "spell":
        recipes = [{"spell": target["id"], "name_en": target["name_en"], "name_de": target["name_de"]}]
    else:
        recipes = await fetch("recipes_for", {"item": target["id"]})
    result = GraphResult("material_sources", {"target": _node(target), "recipes": [], "found": bool(recipes)})
    if not recipes:
        return result
    for recipe in recipes:
        if "source" in recipe:
            result.edge_sources[recipe["source"]] += 1
    reagents = await fetch("reagents", {"spells": [r["spell"] for r in recipes]})
    for row in reagents:
        result.edge_sources[row["source"]] += 1
    by_item = await _sources(fetch, sorted({row["item"] for row in reagents}), query.faction, result)
    for recipe in recipes:
        result.data["recipes"].append({
            **_node({"id": recipe["spell"], **recipe}),
            "reagents": [{**_node({"id": r["item"], **r}), "count": r["count"], "source": r["source"],
                          **by_item[r["item"]]}
                         for r in reagents if r["spell"] == recipe["spell"]],
        })
    return result


async def item_sources(fetch: Fetch, query: CheckedQuery) -> GraphResult:
    """Woher man einen Gegenstand selbst bekommt, etwa einen Rohstoff ohne Rezept."""
    target = (await resolve(fetch, query.entity, query.types))[0]
    result = GraphResult("item_sources", {"item": _node(target)})
    sources = (await _sources(fetch, [target["id"]], query.faction, result))[target["id"]]
    result.data.update(sources, found=any(sources.values()))
    return result


async def _sources(fetch: Fetch, items: list[str], faction: str, result: GraphResult) -> dict[str, dict]:
    """Händler, Herstellung und Farmorte pro Item. Zählt die benutzten Kantenquellen in result mit."""
    if not items:
        return {}
    obtain = await fetch("material_sources", {"items": items, "per_reagent": SOURCES_PER_REAGENT})
    farm = await fetch("farm_spots", {"items": items, "min_spawns": MIN_FARM_SPAWNS, "singles": SINGLE_NPCS,
                                      "single_min_chance": SINGLE_MIN_CHANCE, "faction": faction})
    gather = await fetch("gather_spots", {"items": items, "min_chance": GATHER_MIN_CHANCE,
                                          "min_spawns": MIN_FARM_SPAWNS})
    by_item: dict[str, dict] = {item: {"obtain": [], "farm_zones": [], "single_npcs": [], "gather_zones": []}
                                for item in items}
    for row in obtain:
        by_item[row["reagent"]]["obtain"].append({
            "way": row["way"], "id": row["source_id"], "name_en": row["name_en"], "name_de": row["name_de"],
            "zone_en": row["zone_en"], "zone_de": row["zone_de"], "source": row["source"], "trust": row["trust"]})
        result.edge_sources[row["source"]] += 1
    zones_by_item: dict[str, dict[str, dict]] = {item: {} for item in items}
    for row in farm:
        sources = [row["source"], row["spawn_source"]]
        if row["kind"] == "zone":
            zone = zones_by_item[row["reagent"]].setdefault(row["zone"], {
                "zone_id": row["zone"], "zone_en": row["zone_en"], "zone_de": row["zone_de"],
                "per_100_kills": row["per_100"], "spawns": row["set_spawns"],
                "mob_levels": {"min": row["level_min"], "max": row["level_max"]}, "mobs": []})
            zone["mobs"].append({"id": row["npc"], "name_en": row["name_en"], "name_de": row["name_de"],
                                 "chance_percent": row["chance"], "per_kill": row["per_kill"], "via": row["via"],
                                 "spawns": row["spawns"], "attackable_by": row["attackable_by"], "sources": sources})
        else:
            by_item[row["reagent"]]["single_npcs"].append({
                "id": row["npc"], "name_en": row["name_en"], "name_de": row["name_de"], "chance_percent": row["chance"],
                "via": row["via"], "zone_en": row["zone_en"], "zone_de": row["zone_de"],
                "attackable_by": row["attackable_by"], "sources": sources})
            _count_sources(result, sources)
    for item, zones in zones_by_item.items():
        ranked = with_close_zones(rank_zones(list(zones.values())), FARM_ZONES, "per_100_kills")
        for rank, zone in enumerate(ranked, start=1):
            # Platz zum Ablesen, beim Abzählen der Liste verzählte sich das Modell.
            zone["rank"] = rank
            zone["mobs"] = zone["mobs"][:MOBS_PER_ZONE]
            for mob in zone["mobs"]:
                _count_sources(result, mob["sources"])
            by_item[item]["farm_zones"].append(zone)
    gathered: dict[str, list[dict]] = {item: [] for item in items}
    for row in gather:
        zones = gathered[row["reagent"]]
        if not zones or zones[-1]["zone_id"] != row["zone"]:
            zones.append({"zone_id": row["zone"], "zone_en": row["zone_en"], "zone_de": row["zone_de"],
                          "spawn_points": row["spawn_points"], "objects": [], "rows": []})
        zones[-1]["objects"].append({"id": row["object"], "name_en": row["name_en"], "name_de": row["name_de"],
                                     "chance_percent": row["chance"], "spawn_points": row["spawns"]})
        zones[-1]["rows"].append(row)
    for item, zones in gathered.items():
        for zone in with_close_zones(zones, GATHER_ZONES, "spawn_points"):
            for row in zone.pop("rows"):
                _count_sources(result, [row["source"], row["spawn_source"]])
            by_item[item]["gather_zones"].append(zone)
    return by_item


def _count_sources(result: GraphResult, sources: list[str]) -> None:
    for source in sources:
        result.edge_sources[source] += 1
    if sources[0] == "cmangos":
        result.notes.add("classic")


def rank_zones(zones: list[dict]) -> list[dict]:
    """Streng nach Stück pro 100 Kills, die Spawns entscheiden nur bei gleichem Wert (ADR-028)."""
    return sorted(zones, key=lambda z: (-z["per_100_kills"], -z["spawns"], z["zone_id"]))


def with_close_zones(zones: list[dict], limit: int, key: str) -> list[dict]:
    """Die ersten limit Zonen und jede weitere, die weniger als FARM_TIE_SHARE von der letzten gezeigten abweicht."""
    if len(zones) <= limit:
        return zones
    last = zones[limit - 1][key]
    return zones[:limit] + [zone for zone in zones[limit:] if abs(zone[key] - last) < last * FARM_TIE_SHARE]


async def zone_quests(fetch: Fetch, query: CheckedQuery) -> GraphResult:
    zone_ids = [parse_id(row["id"])[1] for row in await fetch("zone_ids", {"zones": query.zones})]
    if not zone_ids:
        raise InvalidGraphQuery(f"Zone nicht im Graphen: {query.zones[0]}")
    rows = await fetch("zone_quests", {"zone_ids": zone_ids, "level_min": query.level_min,
                                       "level_max": query.level_max, "with_item": query.with_item,
                                       "limit": MAX_RESULTS + 1})
    result = GraphResult("zone_quests", {
        "zone": query.zones[0], "level_min": query.level_min, "level_max": query.level_max,
        "only_with_item_reward": query.with_item, "quests": rows[:MAX_RESULTS],
        "truncated": len(rows) > MAX_RESULTS, "found": bool(rows),
    })
    for row in rows[:MAX_RESULTS]:
        for reward in row["rewards"]:
            result.edge_sources[reward["source"]] += 1
    return result


def _gear_item(row: dict, main_type: str | None) -> dict:
    # Ohne Itemwerte: Die Classic-Werte aus CMaNGOS weichen in Forever meist ab.
    deviates = (main_type is not None and row["armor_type"] in ARMOR_ORDER and row["armor_type"] != main_type
                and row["slot"] != "back")
    return {
        "id": f"item:{row['item_id']}", "name_en": row["name_en"], "name_de": row["name_de"], "slot": row["slot"],
        "armor_type": row["armor_type"], "quality": row["quality"], "item_level": row["item_level"],
        "required_level": row["required_level"],
        "set_en": row["set_name_en"], "set_de": row["set_name_de"],
        "dropped_by": {"id": f"npc:{row['source_id']}", "name_en": row["source_name_en"],
                       "name_de": row["source_name_de"], "rank": row["rank"]},
        "chance_percent": row["chance_percent"], "conditional": row["conditional"],
        "deviates_from": main_type if deviates else None,
    }


def gear_group(row: dict) -> str:
    """Umhang und Schmuck für alle Klassen gleich, Schilde eigene Gruppe, sonst der Rüstungstyp."""
    return "accessories" if row["slot"] in ACCESSORY_SLOTS else row["armor_type"]


async def instance_gear(fetch: Fetch, query: CheckedQuery) -> GraphResult:
    level = query.player_level
    if query.player_class == "any":
        # Ohne Klasse alle Typen nebeneinander, ohne Haupttyp und ohne Klassenitems.
        wearable, main_type = [*ARMOR_ORDER, "shield"], None
    else:
        wearable = [row["armor_type"] for row in await fetch("class_armor", {"class": query.player_class})
                    if row["from_level"] <= level]
        if not wearable:
            raise InvalidGraphQuery(f"Keine Rüstungsdaten für {query.player_class}")
        main_type = next(armor for armor in ARMOR_ORDER if armor in wearable)
    rows = await fetch("instance_gear", {"zone": query.zones[0], "class": query.player_class, "level": level,
                                         "slot": query.slot, "qualities": GEAR_QUALITIES,
                                         "armor_types": wearable, "accessories": list(ACCESSORY_SLOTS)})
    shown = [row for row in rows if row["chance_percent"] >= MIN_GEAR_CHANCE]
    order = sorted((armor for armor in ARMOR_ORDER if armor in wearable), key=lambda armor: armor != main_type)
    order += ["shield", "accessories"]
    groups = []
    for name in order:
        members = [row for row in shown if gear_group(row) == name]
        if not members:
            continue
        limit = MAIN_TYPE_ITEMS if name == main_type else OTHER_TYPE_ITEMS
        groups.append({"group": name, "main_type": name == main_type, "total": len(members),
                       "items": [_gear_item(row, main_type) for row in members[:limit]]})
    result = GraphResult("instance_gear", {
        "zone": query.zones[0], "class": query.player_class, "level": level, "slot": query.slot,
        "wearable_armor": [armor for armor in order if armor in wearable], "main_type": main_type,
        "groups": groups, "below_min_chance": len(rows) - len(shown), "min_chance_percent": MIN_GEAR_CHANCE,
        "not_covered": "weapons, off-hand items and relics", "found": bool(groups),
    })
    count = sum(len(group["items"]) for group in groups)
    if count:
        # Drops und Werte aus CMaNGOS, die Zone des NPCs aus Questie.
        result.edge_sources.update(cmangos=count, questie=count)
        result.notes.add("classic")
    return result


def _stat_summary(values: list[float]) -> dict | None:
    if not values:
        return None
    return {"average": round(mean(values), 2), "min": min(values), "max": max(values), "count": len(values)}


async def compare_to_family(fetch: Fetch, query: CheckedQuery) -> GraphResult:
    found = await resolve(fetch, query.entity, query.types)
    pets = [row for candidate in found for row in await fetch("pet", {"id": candidate["id"]})]
    pet = next((row for row in pets if row["props"].get("pet_stats")), None)
    if pet is None:
        return GraphResult("compare_to_family", {"entity": _node(found[0]), "found": False})
    stats, level = pet["props"]["pet_stats"], pet["props"].get("min_level")
    members = [m for m in await fetch("family_members", {"family": pet["family"]}) if m["id"] != pet["id"]]
    near = [m for m in members if level is not None and m["level"] is not None
            and abs(m["level"] - level) <= FAMILY_LEVEL_WINDOW]
    comparison = {
        # Angriffstempo hängt in Classic nicht von der Stufe ab, deshalb gegen die ganze Familie.
        "attack_speed_s": {"pet": stats["attack_speed_s"],
                           "family": _stat_summary([m["stats"]["attack_speed_s"] for m in members]),
                           "faster_than_share": round(sum(m["stats"]["attack_speed_s"] > stats["attack_speed_s"]
                                                          for m in members) / len(members), 2) if members else None},
    }
    for key in ("damage_min", "damage_max", "armor", "health"):
        comparison[key] = {"pet": stats[key], "family_similar_level": _stat_summary([m["stats"][key] for m in near])}
    result = GraphResult("compare_to_family", {
        "pet": {**_node(pet), "level": level, "rank": RANKS.get(pet["props"].get("rank")), "stats": stats},
        "family": {"id": pet["family"], "name_en": pet["family_en"], "name_de": pet["family_de"],
                   "source": pet["family_source"], "trust": pet["family_trust"]},
        "level_window": FAMILY_LEVEL_WINDOW, "comparison": comparison,
        "compared_with": "wild animals of the same family, not tamed pets",
    })
    result.edge_sources[pet["family_source"]] += 1 + len(members)
    result.notes |= {"classic", "wild_family"}
    return result


PATTERNS = {"entity_details": entity_details, "quest_chain": quest_chain, "material_sources": material_sources,
            "item_sources": item_sources, "zone_quests": zone_quests, "compare_to_family": compare_to_family,
            "instance_gear": instance_gear}


async def execute(query: CheckedQuery, fetch: Fetch) -> GraphResult:
    return await PATTERNS[query.pattern](fetch, query)


# public nur für die pg_trgm-Funktionen, die Leserolle sieht dort keine Tabellen.
READ_PATH = ("bot_read", "public")
# Schattengraph eines Graph-Updates vor bot_read, für das Goldset vor der Freigabe (ADR-032).
SHADOW_PATH = ("bot_next", "bot_read", "public")


@asynccontextmanager
async def read_only(pool: AsyncConnectionPool, role: str | None = READER_ROLE,
                    search_path: tuple[str, ...] = READ_PATH) -> AsyncIterator[AsyncConnection]:
    """Lesende Transaktion mit Leserolle und Zeitlimit wie beim Text-to-SQL."""
    async with pool.connection() as conn, conn.transaction():
        await conn.execute("SET TRANSACTION READ ONLY")
        if role:
            await conn.execute(f"SET LOCAL ROLE {role}")
        await conn.execute(sql.SQL("SET LOCAL search_path = {}").format(
            sql.SQL(", ").join(sql.Identifier(schema) for schema in search_path)))
        await conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
        yield conn


class GraphRunner:
    """Führt geprüfte Muster lesend aus."""

    def __init__(self, pool: AsyncConnectionPool, role: str | None = READER_ROLE,
                 search_path: tuple[str, ...] = READ_PATH):
        self.pool = pool
        self.role = role
        self.search_path = search_path

    async def run(self, query: GraphQuery, zones: list[str]) -> GraphResult:
        checked = check_query(query, zones)
        async with read_only(self.pool, self.role, self.search_path) as conn:

            async def fetch(name: str, params: dict) -> list[dict]:
                cursor = await conn.execute(SQL[name], params)
                columns = [column.name for column in cursor.description]
                return [dict(zip(columns, row)) for row in await cursor.fetchall()]

            return await execute(checked, fetch)

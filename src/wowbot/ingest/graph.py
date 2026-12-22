"""Leitet den Wissensgraphen aus den bestehenden Tabellen ab und schreibt nur kg_nodes und kg_edges.

Idempotent: geschrieben wird nur der Unterschied zum gespeicherten Graphen, updated_at ändert sich nur dann.
"""

import gzip
import json
import logging
import time
from datetime import datetime, timezone
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from psycopg.types.json import Jsonb

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.cmangos_loot import COMMIT as CMANGOS_COMMIT, DUMP_NAME, as_dicts, read_dump
from wowbot.ingest.documents import INTERNAL_NAME
from wowbot.factions import NOT_ATTACKABLE_FLAGS, Faction, Template, attackable_by
from wowbot.kg import SOURCE_PRIORITY, Edge, Node, NodeType, Relation, Source, node_id

log = logging.getLogger(__name__)

PET_NOTE = "Classic-Daten, Forever kann abweichen"
# Gleicher Export wie in local_update.sh, daraus kommen die namenlosen Platzhalter.
QUESTIE_EXPORT = Path("data/questiedb/forever")
# SPELL_AURA_MOD_INVISIBILITY: Ein NPC mit dieser Aura in creature_template_addon ist ohne Hilfsmittel unsichtbar.
AURA_INVISIBILITY = 18
# Quelle einer Dropchance -> Knotentyp der Quelle.
DROP_SOURCE_TYPE = {"npc": NodeType.NPC, "pickpocket": NodeType.NPC, "skinning": NodeType.NPC,
                    "object": NodeType.OBJECT, "container": NodeType.ITEM, "disenchant": NodeType.ITEM,
                    "fishing": NodeType.ZONE}


@dataclass(frozen=True)
class SourceData:
    entities: list[tuple]        # kind, id, name_en, name_de, data, source_commit
    quest_rewards: list[tuple]   # quest_id, item_id
    client_items: list[tuple]    # id, name_en, name_de, quality, item_level, required_level
    zones: list[tuple]           # id, name
    areas: list[tuple]           # id, name_en, name_de, parent_id
    families: list[tuple]        # id, name_en, name_de
    spell_names: dict[int, tuple]
    cm_npcs: list[tuple]         # npc_id, family_id, tameable
    creatures: dict[int, dict]   # creature_template aus dem CMaNGOS-Dump
    drop_chances: list[tuple]    # item_id, source_kind, source_id, chance, quest_only, min, max
    reagents: list[tuple]        # spell_id, item_id, count
    recipes: list[tuple]         # spell_id, creates_item, count
    trainer_spells: list[tuple]  # npc_id, spell_id, spell_name, cost, req_level
    item_teaches: list[tuple]    # item_id, spell_id
    unit_flags: dict[int, int] = field(default_factory=dict)  # npc_id -> creature_template.UnitFlags
    invisible: frozenset[int] = frozenset()  # NPCs mit Unsichtbarkeitsaura aus CMaNGOS
    nameless: frozenset[str] = frozenset()  # Knoten-IDs, die QuestieDB nur ohne Namen kennt
    faction_templates: dict[int, Template] = field(default_factory=dict)  # Forever-Client
    factions: dict[int, Faction] = field(default_factory=dict)
    cmangos_version: str | None = None  # Commit des classic-db-Dumps


@dataclass(frozen=True)
class Skipped:
    key: tuple[str, str, str, str]
    reason: str
    missing: tuple[str, ...]


@dataclass
class Graph:
    nodes: list[Node]
    edges: list[Edge]
    skipped: list[Skipped] = field(default_factory=list)

    def skipped_by_reason(self) -> dict[str, int]:
        return dict(Counter(entry.reason for entry in self.skipped))

    def skipped_by_relation(self) -> dict[str, int]:
        return dict(Counter(f"{entry.key[1]}/{entry.key[3]}" for entry in self.skipped))

    def unversioned(self) -> dict[str, dict[str, int]]:
        return {"nodes": dict(Counter(n.source.value for n in self.nodes if n.source_version is None)),
                "edges": dict(Counter(e.source.value for e in self.edges if e.source_version is None))}


class _Builder:
    def __init__(self):
        # Pro Knoten die Angaben aller Quellen, die Priorität entscheidet erst am Schluss.
        self.candidates: dict[str, dict[Source, tuple]] = defaultdict(dict)
        self.props: dict[str, dict] = defaultdict(dict)
        self.edges: dict[tuple, Edge] = {}

    def node(self, kind: NodeType, game_id: int, name_en: str | None, name_de: str | None, source: Source,
             source_ref: str | None = None, *, source_version: str | None = None, **props) -> None:
        if not name_en:
            return
        nid = node_id(kind, game_id)
        self.candidates[nid][source] = (name_en, name_de or None, source_ref, source_version)
        self.props[nid].update({key: value for key, value in props.items() if value is not None})

    def edge(self, src: str, rel: Relation, dst: str, source: Source, *, source_version: str | None = None,
             **props) -> None:
        edge = Edge(src, rel, dst, source, props, source_version)
        self.edges.setdefault(edge.key, edge)

    def finish(self, nameless: frozenset[str] = frozenset()) -> Graph:
        nodes = []
        for nid, by_source in self.candidates.items():
            ordered = sorted(by_source, key=SOURCE_PRIORITY.index)
            name_en, name_de, ref, version = by_source[ordered[0]]
            props = dict(self.props[nid])
            other = {src.value: {"en": en, "de": de} for src in ordered[1:]
                     for en, de, *_ in [by_source[src]] if (en, de) != (name_en, name_de)}
            if other:
                props["other_names"] = other
            nodes.append(Node(nid, name_en, name_de, ordered[0], ref, props, version))
        ids = {node.id for node in nodes}
        edges, skipped = [], []
        for edge in self.edges.values():
            missing = tuple(end for end in (edge.src, edge.dst) if end not in ids)
            if missing:
                # Platzhalter ohne Namen sind keine Lücke in unseren Daten, sondern in QuestieDB.
                reason = "nameless_node" if all(end in nameless for end in missing) else "missing_node"
                skipped.append(Skipped(edge.key, reason, missing))
            else:
                edges.append(edge)
        return Graph(sorted(nodes, key=lambda n: n.id), sorted(edges, key=lambda e: e.key),
                     sorted(skipped, key=lambda entry: entry.key))


def _ids(value) -> list[int]:
    """QuestieDB-Listen sind oft null oder verschachtelt, nur ganze Zahlen zählen."""
    if isinstance(value, int) and not isinstance(value, bool):
        return [value]
    if isinstance(value, list):
        return [number for entry in value for number in _ids(entry)]
    return []


def _first_ids(entries) -> list[int]:
    # Questziele: pro Eintrag [id, Text] oder [id], nur die ID gilt.
    if not isinstance(entries, list):
        return []
    return [entry[0] for entry in entries if isinstance(entry, list) and entry and isinstance(entry[0], int)]


def _pet_stats(creature: dict) -> dict:
    return {"attack_speed_s": creature["MeleeBaseAttackTime"] / 1000, "damage_min": creature["MinMeleeDmg"],
            "damage_max": creature["MaxMeleeDmg"], "armor": creature["Armor"],
            "health": creature["MinLevelHealth"], "source": Source.CMANGOS.value, "note": PET_NOTE}


def _attackable_by(data: SourceData, npc: int, template: int | None) -> dict | None:
    # Sperrflags stammen aus CMaNGOS, alles andere aus den Fraktionen des Clients. Unbekannt bleibt leer.
    flags = data.unit_flags.get(npc)
    value = attackable_by(template, data.faction_templates, data.factions, flags)
    if value is None:
        return None
    blocked = flags is not None and flags & NOT_ATTACKABLE_FLAGS
    return {"value": value, "source": (Source.CMANGOS if blocked else Source.CLIENT).value}


def _add_entities(b: _Builder, data: SourceData) -> None:
    Q = Source.QUESTIE
    for kind, game_id, name_en, name_de, d, commit in data.entities:
        if kind == "npc":
            b.node(NodeType.NPC, game_id, name_en, name_de, Q, commit, source_version=commit,
                   min_level=d.get("minLevel"), max_level=d.get("maxLevel"), rank=d.get("rank"), zone_id=d.get("zoneID"),
                   health=d.get("minLevelHealth"), faction_template=d.get("factionID"),
                   attackable_by=_attackable_by(data, game_id, d.get("factionID")),
                   invisible=True if game_id in data.invisible else None)
        elif kind == "quest":
            b.node(NodeType.QUEST, game_id, name_en, name_de, Q, commit, source_version=commit,
                   level=d.get("questLevel"), required_level=d.get("requiredLevel"), zone_id=d.get("zoneOrSort"))
        elif kind == "item":
            b.node(NodeType.ITEM, game_id, name_en, name_de, Q, commit, source_version=commit,
                   item_level=d.get("itemLevel"), required_level=d.get("requiredLevel"))
        elif kind == "object":
            b.node(NodeType.OBJECT, game_id, name_en, name_de, Q, commit, source_version=commit,
                   zone_id=d.get("zoneID"))
        else:
            continue
        me = node_id(kind, game_id)

        if kind in ("npc", "object"):
            spawns = d.get("spawns") if isinstance(d.get("spawns"), dict) else {}
            for zone, points in spawns.items():
                b.edge(me, Relation.SPAWNS_IN, node_id(NodeType.ZONE, int(zone)), Q, source_version=commit,
                       count=len(points or []))

        if kind == "quest":
            started = d.get("startedBy") or []
            for position, kind_of in enumerate((NodeType.NPC, NodeType.OBJECT, NodeType.ITEM)):
                for giver in _ids(started[position] if position < len(started) else None):
                    b.edge(node_id(kind_of, giver), Relation.STARTS_QUEST, me, Q, source_version=commit)
            finished = d.get("finishedBy") or []
            for position, kind_of in enumerate((NodeType.NPC, NodeType.OBJECT)):
                for taker in _ids(finished[position] if position < len(finished) else None):
                    b.edge(node_id(kind_of, taker), Relation.ENDS_QUEST, me, Q, source_version=commit)
            # preQuestSingle: eine davon reicht, preQuestGroup: alle nötig.
            for pre in _ids(d.get("preQuestSingle")):
                b.edge(me, Relation.REQUIRES_QUEST, node_id(NodeType.QUEST, pre), Q, source_version=commit, mode="any")
            # Negative Einträge sind laut Questie ebenfalls Pflicht, nur ohne exclusiveTo-Prüfung.
            for pre in _ids(d.get("preQuestGroup")):
                extra = {"exclusive_check": False} if pre < 0 else {}
                b.edge(me, Relation.REQUIRES_QUEST, node_id(NodeType.QUEST, abs(pre)), Q, source_version=commit, mode="all", **extra)
            following = d.get("nextQuestInChain")
            if isinstance(following, int) and following > 0:
                b.edge(me, Relation.NEXT_QUEST, node_id(NodeType.QUEST, following), Q, source_version=commit)
            objectives = d.get("objectives") or []
            for position, kind_of in enumerate((NodeType.NPC, NodeType.OBJECT, NodeType.ITEM)):
                for target in _first_ids(objectives[position] if position < len(objectives) else None):
                    b.edge(node_id(kind_of, target), Relation.OBJECTIVE_OF, me, Q, source_version=commit)
            # Kill-Credit: [[NPC-IDs], Basis-NPC, Text, ...]
            for credit in (objectives[4] if len(objectives) > 4 and isinstance(objectives[4], list) else []):
                if isinstance(credit, list) and credit:
                    for target in _ids(credit[0]):
                        b.edge(node_id(NodeType.NPC, target), Relation.OBJECTIVE_OF, me, Q, source_version=commit)

        if kind == "item":
            for npc in _ids(d.get("npcDrops")):
                b.edge(node_id(NodeType.NPC, npc), Relation.DROPS, me, Q, source_version=commit)
            for obj in _ids(d.get("objectDrops")):
                b.edge(node_id(NodeType.OBJECT, obj), Relation.DROPS, me, Q, source_version=commit)
            for container in _ids(d.get("itemDrops")):
                b.edge(node_id(NodeType.ITEM, container), Relation.DROPS, me, Q, source_version=commit)
            for npc in _ids(d.get("vendors")):
                b.edge(me, Relation.SOLD_BY, node_id(NodeType.NPC, npc), Q, source_version=commit)


def build(data: SourceData) -> Graph:
    b = _Builder()
    _add_entities(b, data)
    C, CM = Source.CLIENT, Source.CMANGOS
    cm = data.cmangos_version

    # Belohnungen stammen aus entities.facts, dort ist kein Commit gespeichert. Ebenso bei zones.
    for quest, item in data.quest_rewards:
        b.edge(node_id(NodeType.QUEST, quest), Relation.REWARDS_ITEM, node_id(NodeType.ITEM, item), Source.QUESTIE)
    for game_id, name_en, name_de, quality, item_level, required_level in data.client_items:
        b.node(NodeType.ITEM, game_id, name_en, name_de, C, "client_items", quality=quality,
               item_level=item_level, required_level=required_level)
    for game_id, name in data.zones:
        b.node(NodeType.ZONE, game_id, name, None, Source.QUESTIE, "zones")
    for game_id, name_en, name_de, parent in data.areas:
        b.node(NodeType.ZONE, game_id, name_en, name_de, C, "areas")
        if parent:
            b.edge(node_id(NodeType.ZONE, game_id), Relation.PART_OF_ZONE, node_id(NodeType.ZONE, parent), C)
    for game_id, name_en, name_de in data.families:
        b.node(NodeType.FAMILY, game_id, name_en, name_de, C, "CreatureFamily")

    for npc, family, tameable in data.cm_npcs:
        b.edge(node_id(NodeType.NPC, npc), Relation.PET_FAMILY, node_id(NodeType.FAMILY, family), CM, source_version=cm,
               tameable=tameable)
        if tameable and npc in data.creatures:
            b.props[node_id(NodeType.NPC, npc)]["pet_stats"] = _pet_stats(data.creatures[npc])

    chances: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for item, kind, source_id, chance, quest_only, low, high in data.drop_chances:
        src = node_id(DROP_SOURCE_TYPE[kind], source_id)
        chances[(src, node_id(NodeType.ITEM, item))].append(
            {"via": kind, "chance_percent": round(float(chance), 4), "min_count": low, "max_count": high,
             "quest_only": quest_only})
    for (src, dst), ways in chances.items():
        ways.sort(key=lambda w: (w["via"], -w["chance_percent"], w["min_count"], w["max_count"], w["quest_only"]))
        b.edge(src, Relation.DROPS, dst, CM, source_version=cm, chances=ways)

    spells_used = {spell for spell, *_ in data.reagents} | {spell for spell, *_ in data.recipes}
    for spell, item, count in data.reagents:
        b.edge(node_id(NodeType.ITEM, item), Relation.REAGENT_OF, node_id(NodeType.SPELL, spell), C, count=count)
    for spell, item, count in data.recipes:
        if item:
            b.edge(node_id(NodeType.SPELL, spell), Relation.CREATES, node_id(NodeType.ITEM, item), C, count=count)
    for npc, spell, name, cost, level in data.trainer_spells:
        spells_used.add(spell)
        b.node(NodeType.SPELL, spell, name, None, CM, "npc_trainer", source_version=cm)
        b.edge(node_id(NodeType.NPC, npc), Relation.TEACHES, node_id(NodeType.SPELL, spell), CM, source_version=cm,
               cost_copper=cost, required_level=level)
    for item, spell in data.item_teaches:
        spells_used.add(spell)
        b.edge(node_id(NodeType.ITEM, item), Relation.TEACHES, node_id(NodeType.SPELL, spell), CM, source_version=cm)
    for spell in spells_used:
        if spell in data.spell_names:
            name_en, name_de = data.spell_names[spell]
            b.node(NodeType.SPELL, spell, name_en, name_de, C, "SpellName")

    # Faktknoten entstehen auf dem Server aus dessen confirmed_facts, siehe ADR-032.
    return b.finish(data.nameless)


# Gespeicherte Form: Knoten id -> Werte, Kanten Schlüssel -> Werte. JSON sortiert, damit Vergleiche stabil sind.
def _json(value: dict) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def rows_of(graph: Graph) -> tuple[dict[str, tuple], dict[tuple, tuple], dict[tuple, tuple]]:
    nodes = {n.id: (n.type.value, n.name_en, n.name_de, _json(n.props), n.source.value, n.source_ref, n.trust.value,
                    n.source_version) for n in graph.nodes}
    edges = {e.key: (_json(e.props), e.trust.value, e.source_version) for e in graph.edges}
    skipped = {entry.key: (entry.reason, list(entry.missing)) for entry in graph.skipped}
    return nodes, edges, skipped


@dataclass
class Plan:
    node_inserts: list[tuple] = field(default_factory=list)
    node_updates: list[tuple] = field(default_factory=list)
    node_deletes: list[str] = field(default_factory=list)
    edge_inserts: list[tuple] = field(default_factory=list)
    edge_updates: list[tuple] = field(default_factory=list)
    edge_deletes: list[tuple] = field(default_factory=list)
    skipped_inserts: list[tuple] = field(default_factory=list)
    skipped_updates: list[tuple] = field(default_factory=list)
    skipped_deletes: list[tuple] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not any(vars(self).values())

    def summary(self) -> dict[str, int]:
        return {name: len(rows) for name, rows in vars(self).items()}


def _diff(old: dict, new: dict) -> tuple[list, list, list]:
    inserts, updates = [], []
    for key, values in new.items():
        row = (*key, *values) if isinstance(key, tuple) else (key, *values)
        if key not in old:
            inserts.append(row)
        elif old[key] != values:
            updates.append(row)
    return inserts, updates, sorted(set(old) - set(new))


def plan_changes(old_nodes: dict, old_edges: dict, graph: Graph, old_skipped: dict | None = None) -> Plan:
    new_nodes, new_edges, new_skipped = rows_of(graph)
    plan = Plan()
    plan.node_inserts, plan.node_updates, plan.node_deletes = _diff(old_nodes, new_nodes)
    plan.edge_inserts, plan.edge_updates, plan.edge_deletes = _diff(old_edges, new_edges)
    plan.skipped_inserts, plan.skipped_updates, plan.skipped_deletes = _diff(old_skipped or {}, new_skipped)
    return plan


READ_SQL = {
    "entities": "SELECT kind, id, name_en, name_de, data, source_commit FROM entities "
                "WHERE kind IN ('npc', 'quest', 'item', 'object')",
    "quest_rewards": "SELECT quest_id, item_id FROM bot_read.quest_rewards",
    "client_items": "SELECT id, name_en, name_de, quality, item_level, required_level FROM client_items",
    "zones": "SELECT id, name FROM zones",
    "faction_templates": "SELECT id, faction, faction_group, friend_group, enemy_group, enemies, friends "
                         "FROM client_faction_templates",
    "factions": "SELECT id, reputation_index, race_masks, class_masks, reputation_flags FROM client_factions",
    "areas": "SELECT id, name_en, name_de, parent_id FROM areas",
    "families": "SELECT id, name_en, name_de FROM client_names WHERE kind = 'family'",
    "spell_names": "SELECT id, name_en, name_de FROM client_names WHERE kind = 'spell'",
    "cm_npcs": "SELECT npc_id, family_id, tameable FROM cm_npcs",
    "drop_chances": "SELECT item_id, source_kind, source_id, chance, quest_only, min_count, max_count FROM drop_chances",
    "reagents": "SELECT spell_id, item_id, count FROM client_recipe_reagents",
    "recipes": "SELECT spell_id, creates_item, creates_count FROM client_recipes",
    "trainer_spells": "SELECT npc_id, spell_id, spell_name, cost_copper, req_level FROM cm_trainer_spells",
    "item_teaches": "SELECT item_id, teaches_spell FROM cm_items WHERE teaches_spell IS NOT NULL",
}
PET_FIELDS = ("Entry", "MinMeleeDmg", "MaxMeleeDmg", "Armor", "MeleeBaseAttackTime", "MinLevelHealth")


def invisible_npcs(addons: list[dict], spells: list[dict]) -> frozenset[int]:
    """NPCs, deren Grundauren eine Unsichtbarkeit enthalten, etwa Greater Invisibility (16380)."""
    hiding = {row["Id"] for row in spells
              if AURA_INVISIBILITY in (row["EffectApplyAuraName1"], row["EffectApplyAuraName2"], row["EffectApplyAuraName3"])}
    return frozenset(row["entry"] for row in addons
                     if any(int(aura) in hiding for aura in (row["auras"] or "").split() if aura.isdigit()))


def read_creatures(dump: Path) -> tuple[dict[int, dict], dict[int, int], frozenset[int]]:
    """Werte zähmbarer Tiere, UnitFlags und Unsichtbarkeit aller NPCs. Alles andere liegt schon in cm_npcs."""
    with gzip.open(dump, "rt", encoding="utf-8", errors="replace") as lines:
        columns, rows = read_dump(lines, {"creature_template", "creature_template_addon", "spell_template"})
    table = {name: list(as_dicts(columns[name], rows[name])) for name in columns}
    creatures = table["creature_template"]
    pets = {row["Entry"]: {key: row[key] for key in PET_FIELDS} for row in creatures if row["CreatureTypeFlags"] & 1}
    hidden = invisible_npcs(table["creature_template_addon"], table["spell_template"])
    return pets, {row["Entry"]: row["UnitFlags"] for row in creatures}, hidden


def read_nameless(directory: Path) -> frozenset[str]:
    """Zeilen des Questie-Exports, die documents.py verwirft: ohne Namen oder mit internem Platzhalter."""
    found = set()
    for kind, node_type in (("npc", NodeType.NPC), ("item", NodeType.ITEM), ("object", NodeType.OBJECT),
                            ("quest", NodeType.QUEST)):
        path = directory / f"forever_{kind}.jsonl"
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as file:
            for line in file:
                row = json.loads(line)
                if not row.get("name") or INTERNAL_NAME.search(row["name"]):
                    found.add(node_id(node_type, row["id"]))
    return frozenset(found)


def read_sources(conn, dump: Path, questie: Path = QUESTIE_EXPORT) -> SourceData:
    values = {name: conn.execute(sql).fetchall() for name, sql in READ_SQL.items()}
    values["spell_names"] = {row[0]: (row[1], row[2]) for row in values["spell_names"]}
    templates = {row[0]: Template(*row[1:5], tuple(row[5]), tuple(row[6])) for row in values.pop("faction_templates")}
    factions = {row[0]: Faction(row[1], *(tuple(column) for column in row[2:])) for row in values.pop("factions")}
    creatures, unit_flags, invisible = read_creatures(dump)
    # Der Dump kommt aus diesem festen Commit, siehe cmangos_loot.download.
    return SourceData(**values, creatures=creatures, unit_flags=unit_flags, invisible=invisible,
                      nameless=read_nameless(questie), faction_templates=templates, factions=factions,
                      cmangos_version=CMANGOS_COMMIT)


def read_graph(conn) -> tuple[dict, dict, dict]:
    nodes = {row[0]: (row[1], row[2], row[3], _json(row[4]), row[5], row[6], row[7], row[8]) for row in conn.execute(
        "SELECT id, type, name_en, name_de, props, source, source_ref, trust, source_version FROM kg_nodes")}
    edges = {(row[0], row[1], row[2], row[3]): (_json(row[4]), row[5], row[6]) for row in conn.execute(
        "SELECT src, rel, dst, source, props, trust, source_version FROM kg_edges")}
    skipped = {(row[0], row[1], row[2], row[3]): (row[4], row[5]) for row in conn.execute(
        "SELECT src, rel, dst, source, reason, missing FROM kg_skipped")}
    return nodes, edges, skipped


NODE_UPSERT = """
    INSERT INTO kg_nodes (id, type, name_en, name_de, props, source, source_ref, trust, source_version, updated_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now())
    ON CONFLICT (id) DO UPDATE SET type = EXCLUDED.type, name_en = EXCLUDED.name_en, name_de = EXCLUDED.name_de,
        props = EXCLUDED.props, source = EXCLUDED.source, source_ref = EXCLUDED.source_ref,
        trust = EXCLUDED.trust, source_version = EXCLUDED.source_version, updated_at = now()
"""
SKIPPED_UPSERT = """
    INSERT INTO kg_skipped (src, rel, dst, source, reason, missing, ingest_run) VALUES (%s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (src, rel, dst, source) DO UPDATE SET reason = EXCLUDED.reason, missing = EXCLUDED.missing,
        ingest_run = EXCLUDED.ingest_run
"""
EDGE_UPSERT = """
    INSERT INTO kg_edges (src, rel, dst, source, props, trust, source_version, updated_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s, now())
    ON CONFLICT (src, rel, dst, source) DO UPDATE SET props = EXCLUDED.props, trust = EXCLUDED.trust,
        source_version = EXCLUDED.source_version, updated_at = now()
"""


def write_plan(conn, plan: Plan, run: datetime) -> None:
    def node_row(row):
        return (*row[:4], Jsonb(json.loads(row[4])), *row[5:])

    def edge_row(row):
        return (*row[:4], Jsonb(json.loads(row[4])), *row[5:])

    with conn.transaction(), conn.cursor() as cur:
        cur.executemany("DELETE FROM kg_edges WHERE src = %s AND rel = %s AND dst = %s AND source = %s",
                        plan.edge_deletes)
        cur.executemany("DELETE FROM kg_nodes WHERE id = %s", [(nid,) for nid in plan.node_deletes])
        cur.executemany(NODE_UPSERT, [node_row(row) for row in plan.node_inserts + plan.node_updates])
        cur.executemany(EDGE_UPSERT, [edge_row(row) for row in plan.edge_inserts + plan.edge_updates])
        # ingest_run nennt den Lauf, der die Zeile zuletzt geändert hat.
        cur.executemany("DELETE FROM kg_skipped WHERE src = %s AND rel = %s AND dst = %s AND source = %s",
                        plan.skipped_deletes)
        cur.executemany(SKIPPED_UPSERT, [(*row, run) for row in plan.skipped_inserts + plan.skipped_updates])


def sync(database_url: str, dump: Path) -> tuple[Plan, Graph]:
    with connect(database_url) as conn:
        graph = build(read_sources(conn, dump))
        nodes, edges, skipped = read_graph(conn)
        plan = plan_changes(nodes, edges, graph, skipped)
        write_plan(conn, plan, datetime.now(timezone.utc))
    return plan, graph


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    apply_schema(settings.database_url)
    started = time.monotonic()
    plan, graph = sync(settings.database_url, Path("data/cmangos") / DUMP_NAME)
    log.info("Graph: %d Knoten, %d Kanten, Änderungen %s, %.1f s", len(graph.nodes), len(graph.edges),
             plan.summary(), time.monotonic() - started)
    log.info("Übersprungen nach Grund %s, nach Beziehung %s", graph.skipped_by_reason(), graph.skipped_by_relation())
    log.info("Ohne Quellversion, weil die Quelle keine liefert: %s", graph.unversioned())


if __name__ == "__main__":
    main()

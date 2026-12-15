import re
from pathlib import Path

import pytest

from wowbot.kg import (
    SOURCE_PRIORITY, Edge, Node, NodeType, Relation, Source, Trust, UnknownRelation, node_id, parse_id,
    trust_of,
)

SCHEMA = Path(__file__).parents[1] / "src" / "wowbot" / "db" / "schema.sql"


def test_node_id_from_game_id():
    assert node_id(NodeType.NPC, 10200) == "npc:10200"
    assert node_id("family", 2) == "family:2"
    assert parse_id("quest:1234") == (NodeType.QUEST, 1234)


@pytest.mark.parametrize("bad", ["npc", "npc:", "npc:abc", "pet:1", "npc:-1", "npc:10200:x"])
def test_malformed_id_rejected(bad):
    with pytest.raises(ValueError):
        parse_id(bad)


def test_unknown_relation_rejected():
    with pytest.raises(UnknownRelation):
        Edge("npc:1", "likes", "item:2", Source.QUESTIE)


def test_edge_endpoints_are_checked():
    with pytest.raises(ValueError):
        Edge("npc:1", Relation.DROPS, "nonsense", Source.CMANGOS)


def test_confirmed_fact_has_trust_confirmed():
    assert trust_of(Source.CONFIRMED) is Trust.CONFIRMED
    assert Edge("npc:1", Relation.DROPS, "item:2", Source.CONFIRMED).trust is Trust.CONFIRMED
    assert Node("npc:1", "Name", None, Source.CONFIRMED).trust is Trust.CONFIRMED


@pytest.mark.parametrize("source, trust", [
    (Source.CLIENT, Trust.GAME_DATA), (Source.QUESTIE, Trust.GAME_DATA),
    (Source.CMANGOS, Trust.GAME_DATA), (Source.WIKI, Trust.WIKI), (Source.DERIVED, Trust.DERIVED),
])
def test_trust_follows_source(source, trust):
    assert trust_of(source) is trust


def test_source_priority_order():
    assert SOURCE_PRIORITY == (Source.CONFIRMED, Source.CLIENT, Source.QUESTIE, Source.CMANGOS, Source.WIKI,
                               Source.DERIVED)


def test_node_type_comes_from_id():
    assert Node("zone:618", "Winterspring", "Winterquell", Source.CLIENT).type is NodeType.ZONE


def _check_values(table: str, column: str) -> set[str]:
    # Prüfwerte stehen als ADD CONSTRAINT, damit bestehende Tabellen neue Werte bekommen.
    schema = SCHEMA.read_text(encoding="utf-8")
    pattern = rf"ALTER TABLE {table} ADD CONSTRAINT {table}_{column}_check CHECK \({column} IN \((.*?)\)\);"
    return set(re.findall(r"'(\w+)'", re.search(pattern, schema, re.S).group(1)))


@pytest.mark.parametrize("table, column, enum", [
    ("kg_nodes", "type", NodeType), ("kg_nodes", "trust", Trust), ("kg_nodes", "source", Source),
    ("kg_edges", "rel", Relation), ("kg_edges", "trust", Trust), ("kg_edges", "source", Source),
    ("kg_skipped", "source", Source),
])
def test_schema_checks_match_code(table, column, enum):
    assert _check_values(table, column) == {member.value for member in enum}


def test_confirmed_facts_can_point_to_an_entity():
    assert "ALTER TABLE confirmed_facts ADD COLUMN IF NOT EXISTS entity_id text" in SCHEMA.read_text(encoding="utf-8")


def test_fact_node_and_describes_relation():
    edge = Edge("fact:3", Relation.DESCRIBES, "npc:10200", Source.CONFIRMED)
    assert edge.trust is Trust.CONFIRMED and parse_id("fact:3") == (NodeType.FACT, 3)


@pytest.mark.parametrize("table", ["kg_nodes", "kg_edges"])
def test_source_version_column_and_view(table):
    schema = SCHEMA.read_text(encoding="utf-8")
    assert f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS source_version text" in schema
    view = re.search(rf"CREATE OR REPLACE VIEW bot_read.{table} AS\s+SELECT (.*?) FROM", schema, re.S).group(1)
    assert "source_version" in view


def test_source_version_not_part_of_edge_key():
    old = Edge("npc:1", Relation.DROPS, "item:2", Source.CMANGOS, source_version="a")
    new = Edge("npc:1", Relation.DROPS, "item:2", Source.CMANGOS, source_version="b")
    assert old.key == new.key and Node("npc:1", "A", None, Source.QUESTIE, source_version="c").source_version == "c"

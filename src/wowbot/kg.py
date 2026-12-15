"""Wissensgraph: feste Knotentypen und Beziehungen, stabile IDs aus den Spiel-IDs, Herkunft pro Eintrag."""

from dataclasses import dataclass, field
from enum import StrEnum


class NodeType(StrEnum):
    NPC = "npc"
    QUEST = "quest"
    ITEM = "item"
    OBJECT = "object"
    ZONE = "zone"
    FAMILY = "family"
    SPELL = "spell"
    FACT = "fact"


class Relation(StrEnum):
    # Richtung jeweils src -> dst, etwa npc starts_quest quest oder npc drops item.
    STARTS_QUEST = "starts_quest"
    ENDS_QUEST = "ends_quest"
    REQUIRES_QUEST = "requires_quest"
    NEXT_QUEST = "next_quest"
    OBJECTIVE_OF = "objective_of"
    REWARDS_ITEM = "rewards_item"
    DROPS = "drops"
    SOLD_BY = "sold_by"
    REAGENT_OF = "reagent_of"
    CREATES = "creates"
    TEACHES = "teaches"
    SPAWNS_IN = "spawns_in"
    PART_OF_ZONE = "part_of_zone"
    PET_FAMILY = "pet_family"
    # Bestätigter Fakt -> Entität, auf die er sich bezieht.
    DESCRIBES = "describes"


class Source(StrEnum):
    CONFIRMED = "confirmed"
    CLIENT = "client"
    QUESTIE = "questie"
    CMANGOS = "cmangos"
    WIKI = "wiki"
    DERIVED = "derived"


class Trust(StrEnum):
    CONFIRMED = "confirmed"
    GAME_DATA = "game_data"
    WIKI = "wiki"
    DERIVED = "derived"


# Vorrang bei widersprüchlichen Angaben zur selben Entität, siehe ADR-020.
SOURCE_PRIORITY = (Source.CONFIRMED, Source.CLIENT, Source.QUESTIE, Source.CMANGOS, Source.WIKI, Source.DERIVED)
_TRUST = {Source.CONFIRMED: Trust.CONFIRMED, Source.CLIENT: Trust.GAME_DATA, Source.QUESTIE: Trust.GAME_DATA,
          Source.CMANGOS: Trust.GAME_DATA, Source.WIKI: Trust.WIKI, Source.DERIVED: Trust.DERIVED}


class UnknownRelation(ValueError):
    pass


def trust_of(source: Source | str) -> Trust:
    return _TRUST[Source(source)]


def node_id(kind: NodeType | str, game_id: int) -> str:
    if game_id < 0:
        raise ValueError(f"Negative Spiel-ID: {game_id}")
    return f"{NodeType(kind)}:{game_id}"


def parse_id(value: str) -> tuple[NodeType, int]:
    kind, _, number = value.partition(":")
    if not number.isdigit():
        raise ValueError(f"Ungültige Knoten-ID: {value!r}")
    try:
        return NodeType(kind), int(number)
    except ValueError as error:
        raise ValueError(f"Unbekannter Knotentyp in {value!r}") from error


@dataclass(frozen=True)
class Node:
    id: str
    name_en: str
    name_de: str | None
    source: Source
    source_ref: str | None = None
    props: dict = field(default_factory=dict, hash=False)
    # Version der Quelle, etwa Commit-Hash. Leer, wenn die Quelle keine liefert.
    source_version: str | None = None

    def __post_init__(self):
        parse_id(self.id)
        object.__setattr__(self, "source", Source(self.source))

    @property
    def type(self) -> NodeType:
        return parse_id(self.id)[0]

    @property
    def trust(self) -> Trust:
        return trust_of(self.source)


@dataclass(frozen=True)
class Edge:
    src: str
    rel: Relation
    dst: str
    source: Source
    props: dict = field(default_factory=dict, hash=False)
    source_version: str | None = field(default=None, compare=False)

    def __post_init__(self):
        try:
            object.__setattr__(self, "rel", Relation(self.rel))
        except ValueError as error:
            raise UnknownRelation(f"Unbekannte Beziehung: {self.rel!r}") from error
        parse_id(self.src)
        parse_id(self.dst)
        object.__setattr__(self, "source", Source(self.source))

    @property
    def key(self) -> tuple[str, str, str, str]:
        return self.src, self.rel.value, self.dst, self.source.value

    @property
    def trust(self) -> Trust:
        return trust_of(self.source)

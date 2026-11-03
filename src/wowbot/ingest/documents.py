"""Rendert Entitäten als durchsuchbare Texte pro Sprache."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

KINDS = ("quest", "npc", "item", "object")
MAX_REFERENCES = 15
# Interne Platzhalter von Blizzard, im Spiel nicht sichtbar.
INTERNAL_NAME = re.compile(r"\(Only GM|\[DNT\]|\[PH\]|\bDND\b|^TEMP\b")

LABELS = {
    "en": {
        "quest": "Quest", "npc": "NPC", "item": "Item", "object": "Object",
        "level": "Level", "required_level": "Required level", "zone": "Zone",
        "started_by": "Started by", "finished_by": "Turned in at", "objectives": "Objectives",
        "kill": "Kill", "collect": "Collect", "interact": "Interact with",
        "pre_quest": "Previous quest", "next_quest": "Next quest",
        "title": "Title", "locations": "Locations", "starts": "Starts quests", "ends": "Ends quests",
        "item_level": "Item level", "dropped_by": "Dropped by", "contained_in": "Found in",
        "sold_by": "Sold by", "starts_quest": "Starts quest", "reward_of": "Reward of",
    },
    "de": {
        "quest": "Quest", "npc": "NPC", "item": "Gegenstand", "object": "Objekt",
        "level": "Stufe", "required_level": "Mindeststufe", "zone": "Zone",
        "started_by": "Questgeber", "finished_by": "Abgabe bei", "objectives": "Ziele",
        "kill": "Töten", "collect": "Sammeln", "interact": "Interagieren mit",
        "pre_quest": "Vorquest", "next_quest": "Folgequest",
        "title": "Titel", "locations": "Orte", "starts": "Startet Quests", "ends": "Beendet Quests",
        "item_level": "Gegenstandsstufe", "dropped_by": "Beute von", "contained_in": "Zu finden in",
        "sold_by": "Verkauft von", "starts_quest": "Startet Quest", "reward_of": "Belohnung von",
    },
}


@dataclass(frozen=True)
class Document:
    kind: str
    id: int
    name_en: str
    name_de: str | None
    text_en: str
    text_de: str
    mixed_de: bool
    data: dict


def zone_label(enum_name: str) -> str:
    return enum_name.replace("_", " ").title()


class Catalog:
    """Hält alle Entitäten für die Auflösung von Verweisen."""

    def __init__(self, rows: dict[str, dict[int, dict]], zones: dict[str, str]):
        self.rows = rows
        self.zones = zones
        # Nur Namen mit eigener deutscher Form verraten englischen Text im deutschen Satz.
        english = {
            row["name"]
            for row in rows["npc"].values()
            if " " in row.get("name", "")
            and row.get("deDE", {}).get("name") not in (None, row["name"])
        }
        ordered = sorted(english, key=len, reverse=True)
        self._english_names = re.compile("|".join(map(re.escape, ordered))) if ordered else None

    @classmethod
    def load(cls, directory: Path) -> "Catalog":
        rows = {}
        for kind in KINDS:
            with (directory / f"forever_{kind}.jsonl").open(encoding="utf-8") as file:
                parsed = (json.loads(line) for line in file)
                rows[kind] = {row["id"]: row for row in parsed}
        zones = json.loads((directory / "forever_zones.json").read_text(encoding="utf-8"))
        return cls(rows, zones)

    def has_english_name(self, text: str) -> bool:
        return bool(self._english_names and self._english_names.search(text))


class _Renderer:
    def __init__(self, catalog: Catalog, lang: str):
        self.catalog = catalog
        self.lang = lang
        self.labels = LABELS[lang]
        self.mixed = False

    def name(self, kind: str, entity_id: int) -> str | None:
        row = self.catalog.rows[kind].get(entity_id)
        if not row or not row.get("name"):
            return None
        if self.lang == "en":
            return row["name"]
        german = row.get("deDE", {}).get("name")
        if not german:
            self.mixed = True
        return german or row["name"]

    def names(self, kind: str, ids: list | None) -> str | None:
        resolved = [self.name(kind, i) for i in (ids or [])[:MAX_REFERENCES] if i]
        unique = list(dict.fromkeys(n for n in resolved if n))
        return ", ".join(unique) or None

    def zone(self, zone_id: int | None) -> str | None:
        enum_name = self.catalog.zones.get(str(zone_id)) if zone_id else None
        if not enum_name:
            return None
        # Zonen gibt es bisher nur auf Englisch.
        if self.lang == "de":
            self.mixed = True
        return zone_label(enum_name)

    def locations(self, spawns: dict | None) -> str | None:
        parts = []
        for zone_id, points in sorted((spawns or {}).items(), key=lambda kv: -len(kv[1]))[:5]:
            zone = self.zone(int(zone_id))
            if zone and points and points[0][0] >= 0:
                parts.append(f"{zone} ({points[0][0]:.1f}, {points[0][1]:.1f})")
        return "; ".join(parts) or None

    def text_field(self, row: dict, field: str) -> str | list | None:
        if self.lang == "de":
            german = row.get("deDE", {}).get(field)
            if german:
                return german
            if row.get(field):
                self.mixed = True
        return row.get(field)

    def lines(self, title: str, fields: list[tuple[str, object]]) -> str:
        rendered = [title] + [f"{self.labels[key]}: {value}" for key, value in fields if value]
        return "\n".join(rendered)


def _slot(values: list | None, index: int) -> list | None:
    return values[index] if values and len(values) > index else None


def _quest(r: _Renderer, row: dict) -> str:
    started, finished = row.get("startedBy"), row.get("finishedBy")
    objectives = row.get("objectives")
    goals = r.text_field(row, "objectivesText")
    goals = " ".join(g for g in goals if isinstance(g, str)) if isinstance(goals, list) else goals
    if r.lang == "de" and goals and r.catalog.has_english_name(goals):
        r.mixed = True

    def objective_names(kind: str, slot: int) -> str | None:
        return r.names(kind, [o[0] for o in (_slot(objectives, slot) or []) if o])

    givers = [
        r.names("npc", _slot(started, 0)),
        r.names("object", _slot(started, 1)),
        r.names("item", _slot(started, 2)),
    ]
    enders = [r.names("npc", _slot(finished, 0)), r.names("object", _slot(finished, 1))]
    zone = row.get("zoneOrSort")
    return r.lines(
        f"{r.labels['quest']}: {r.name('quest', row['id'])}",
        [
            ("level", row.get("questLevel")),
            ("required_level", row.get("requiredLevel")),
            ("zone", r.zone(zone) if zone and zone > 0 else None),
            ("started_by", ", ".join(g for g in givers if g)),
            ("finished_by", ", ".join(e for e in enders if e)),
            ("objectives", goals),
            ("kill", objective_names("npc", 0)),
            ("interact", objective_names("object", 1)),
            ("collect", objective_names("item", 2)),
            ("pre_quest", r.names("quest", row.get("preQuestSingle"))),
            ("next_quest", r.names("quest", [row.get("nextQuestInChain")])),
        ],
    )


def _level_range(row: dict) -> str | None:
    low, high = row.get("minLevel"), row.get("maxLevel")
    if not low:
        return None
    return str(low) if low == high or not high else f"{low}-{high}"


def _npc(r: _Renderer, row: dict) -> str:
    return r.lines(
        f"{r.labels['npc']}: {r.name('npc', row['id'])}",
        [
            ("title", r.text_field(row, "subName")),
            ("level", _level_range(row)),
            ("locations", r.locations(row.get("spawns"))),
            ("starts", r.names("quest", row.get("questStarts"))),
            ("ends", r.names("quest", row.get("questEnds"))),
        ],
    )


def _item(r: _Renderer, row: dict) -> str:
    return r.lines(
        f"{r.labels['item']}: {r.name('item', row['id'])}",
        [
            ("item_level", row.get("itemLevel")),
            ("required_level", row.get("requiredLevel")),
            ("dropped_by", r.names("npc", row.get("npcDrops"))),
            ("contained_in", r.names("object", row.get("objectDrops"))),
            ("sold_by", r.names("npc", row.get("vendors"))),
            ("starts_quest", r.names("quest", [row.get("startQuest")])),
            ("reward_of", r.names("quest", row.get("questRewards"))),
        ],
    )


def _object(r: _Renderer, row: dict) -> str:
    return r.lines(
        f"{r.labels['object']}: {r.name('object', row['id'])}",
        [
            ("locations", r.locations(row.get("spawns"))),
            ("starts", r.names("quest", row.get("questStarts"))),
            ("ends", r.names("quest", row.get("questEnds"))),
        ],
    )


RENDERERS = {"quest": _quest, "npc": _npc, "item": _item, "object": _object}


def build_document(catalog: Catalog, kind: str, row: dict) -> Document | None:
    name = row.get("name")
    if not name or INTERNAL_NAME.search(name):
        return None
    english, german = _Renderer(catalog, "en"), _Renderer(catalog, "de")
    text_en = RENDERERS[kind](english, row)
    text_de = RENDERERS[kind](german, row)
    return Document(
        kind=kind,
        id=row["id"],
        name_en=name,
        name_de=row.get("deDE", {}).get("name"),
        text_en=text_en,
        text_de=text_de,
        mixed_de=german.mixed,
        data=row,
    )

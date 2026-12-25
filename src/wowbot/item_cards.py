"""Itemkarten nur aus der Datenbank. Das Modell nennt IDs, Werte und Namen liest der Code."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from psycopg_pool import AsyncConnectionPool

from wowbot.kg import parse_id
from wowbot.retrieval import Hit

MAX_ITEM_CARDS = 10
STATS = ("armor", "strength", "agility", "stamina", "intellect", "spirit", "fire_res", "nature_res", "frost_res",
         "shadow_res", "arcane_res")
CARDS_SQL = f"""
    SELECT i.id, i.name_en, i.name_de, i.quality, i.slot, i.armor_type, i.weapon_type, i.item_level,
           i.required_level, s.item_id IS NOT NULL AS has_stats, s.dmg_min, s.dmg_max, s.speed_s, s.dps,
           {", ".join(f"s.{stat}" for stat in STATS)}, s.set_name_en, s.set_name_de, w.url
    FROM unnest(%(ids)s::bigint[]) WITH ORDINALITY AS t(id, pos)
    JOIN bot_read.items i ON i.id = t.id
    LEFT JOIN bot_read.item_stats s ON s.item_id = t.id
    LEFT JOIN wiki_links w ON w.kind = 'item' AND w.entity_id = t.id
    ORDER BY t.pos
"""


@dataclass(frozen=True)
class ItemDrop:
    """Wer das Item im Ergebnis droppt, aus dem Graph-Ergebnis, nicht vom Modell."""

    npc: str
    chance_percent: float


@dataclass(frozen=True)
class ItemCard:
    id: int
    name: str
    quality: str | None
    slot: str | None
    armor_type: str | None
    weapon_type: str | None
    item_level: int | None
    required_level: int | None
    stats: dict[str, int] = field(default_factory=dict)
    damage: tuple[float, float, float] | None = None
    dps: float | None = None
    set_name: str | None = None
    url: str | None = None
    # cmangos, wenn die Werte aus item_stats stammen, sonst stehen keine Werte in den Daten.
    stats_source: str | None = None
    drop: ItemDrop | None = None
    deviates_from: str | None = None


def _walk(value: Any) -> Iterable[dict]:
    if isinstance(value, dict):
        yield value
        for inner in value.values():
            yield from _walk(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _walk(inner)


def _item_number(value: Any) -> int | None:
    if not isinstance(value, str):
        return None
    try:
        kind, number = parse_id(value)
    except ValueError:
        return None
    return number if kind == "item" else None


def allowed_items(graph_data: dict | None, sql_rows: list[dict] | None, hits: list[Hit]) -> dict[int, dict]:
    """Items, die im benutzten Kontext stehen, mit ihrem Eintrag im Graph-Ergebnis."""
    allowed: dict[int, dict] = {}
    for entry in _walk(graph_data or {}):
        number = _item_number(entry.get("id"))
        if number is not None:
            allowed.setdefault(number, entry)
    for row in sql_rows or []:
        if isinstance(row.get("item_id"), int):
            allowed.setdefault(row["item_id"], {})
    for hit in hits:
        if hit.kind == "item":
            allowed.setdefault(hit.id, {})
    return allowed


def chosen_items(item_ids: list[str], allowed: dict[int, dict]) -> list[int]:
    """Die vom Modell genannten Items in seiner Reihenfolge, nur aus dem Kontext."""
    chosen = []
    for value in item_ids:
        number = _item_number(value)
        if number in allowed and number not in chosen:
            chosen.append(number)
    return chosen[:MAX_ITEM_CARDS]


def _drop(entry: dict, lang: str) -> ItemDrop | None:
    source, chance = entry.get("dropped_by"), entry.get("chance_percent")
    if not isinstance(source, dict) or chance is None:
        return None
    name = (source.get("name_de") if lang == "de" else None) or source.get("name_en")
    return ItemDrop(name, chance) if name else None


def card_from_row(row: dict, lang: str, entry: dict) -> ItemCard:
    has_stats = row["has_stats"]
    damage = (row["dmg_min"], row["dmg_max"], row["speed_s"]) if has_stats and row["speed_s"] else None
    return ItemCard(
        id=row["id"],
        name=(row["name_de"] if lang == "de" else None) or row["name_en"],
        quality=row["quality"], slot=row["slot"], armor_type=row["armor_type"], weapon_type=row["weapon_type"],
        item_level=row["item_level"], required_level=row["required_level"],
        stats={stat: row[stat] for stat in STATS if has_stats and row[stat]},
        damage=damage, dps=row["dps"] if damage else None,
        set_name=(row["set_name_de"] if lang == "de" else None) or row["set_name_en"],
        url=row["url"], stats_source="cmangos" if has_stats else None,
        drop=_drop(entry, lang), deviates_from=entry.get("deviates_from"),
    )


class ItemCardBuilder:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def build(self, ids: list[int], lang: str, entries: dict[int, dict]) -> list[ItemCard]:
        if not ids:
            return []
        async with self.pool.connection() as conn:
            cursor = await conn.execute(CARDS_SQL, {"ids": ids})
            columns = [column.name for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in await cursor.fetchall()]
        return [card_from_row(row, lang, entries.get(row["id"], {})) for row in rows]

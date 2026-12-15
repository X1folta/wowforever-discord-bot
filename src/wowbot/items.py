"""Erkennt [Itemnamen] im Chat und findet sie in den Daten des Forever-Clients."""

import re
from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

MAX_MENTIONS = 3
# Unter diesem Wert kommt kein "Meinst du", ein falscher Vorschlag wäre nur störend.
SUGGESTION_THRESHOLD = 0.45

CODE = re.compile(r"```.*?```|`[^`]*`", re.DOTALL)
# Ohne ( dahinter, sonst würden Links wie [Text](url) als Item gelten.
MENTION = re.compile(r"\[([^\[\]\n]{3,70})\](?!\()")

COLUMNS = """c.id, c.name_en, c.name_de, c.description, c.description_de, c.quality, c.item_level,
             c.required_level, c.inventory_type, c.delay_ms, c.sell_price, c.bonding, w.url"""
EXACT_SQL = f"""
    SELECT {COLUMNS}, bot_read.name_key(c.name_de) = bot_read.name_key(%(name)s) AND bot_read.name_key(c.name_en) <> bot_read.name_key(%(name)s)
    FROM client_items c
    LEFT JOIN wiki_links w ON w.kind = 'item' AND w.entity_id = c.id
    WHERE bot_read.name_key(c.name_en) = bot_read.name_key(%(name)s) OR bot_read.name_key(c.name_de) = bot_read.name_key(%(name)s)
    ORDER BY c.quality DESC, c.item_level DESC, c.id
    LIMIT 1
"""
SIMILAR_SQL = """
    SELECT name, score, is_german FROM (
        SELECT name_en AS name, similarity(bot_read.name_key(name_en), bot_read.name_key(%(name)s)) AS score, false AS is_german FROM client_items
        UNION ALL
        SELECT name_de, similarity(bot_read.name_key(name_de), bot_read.name_key(%(name)s)), true FROM client_items WHERE name_de IS NOT NULL
    ) AS candidates
    WHERE score >= %(threshold)s
    ORDER BY score DESC, length(name)
    LIMIT 1
"""


@dataclass(frozen=True)
class ClientItem:
    id: int
    name: str
    description: str | None
    quality: int
    item_level: int
    required_level: int
    inventory_type: int
    delay_ms: int
    sell_price: int
    bonding: int
    url: str | None
    lang: str


def find_mentions(text: str) -> list[str]:
    names = []
    for name in MENTION.findall(CODE.sub("", text)):
        name = name.strip()
        if name.casefold() not in {known.casefold() for known in names} and not name.isdigit():
            names.append(name)
    return names[:MAX_MENTIONS]


def without_mentions(text: str) -> str:
    return MENTION.sub("", text).strip()


class ItemLookup:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def exact(self, name: str) -> ClientItem | None:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(EXACT_SQL, {"name": name})).fetchone()
        if row is None:
            return None
        is_german = row[13]
        return ClientItem(
            id=row[0],
            name=row[2] if is_german else row[1],
            description=(row[4] or row[3]) if is_german else row[3],
            quality=row[5],
            item_level=row[6],
            required_level=row[7],
            inventory_type=row[8],
            delay_ms=row[9],
            sell_price=row[10],
            bonding=row[11],
            url=row[12],
            lang="de" if is_german else "en",
        )

    async def suggestion(self, name: str) -> str | None:
        async with self.pool.connection() as conn:
            row = await (
                await conn.execute(SIMILAR_SQL, {"name": name, "threshold": SUGGESTION_THRESHOLD})
            ).fetchone()
        return row[0] if row else None

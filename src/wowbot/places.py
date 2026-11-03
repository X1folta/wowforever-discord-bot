"""Löst Ortsnamen aus Fragen gegen die Daten auf, damit das Modell keine Zone raten muss."""

from dataclasses import dataclass, field

from psycopg_pool import AsyncConnectionPool

EXACT_ZONE_SQL = "SELECT name FROM zones WHERE lower(name) = lower(%s)"
# Klettert vom Teilgebiet bis zur Hauptzone, UNION stoppt auch bei einem Zyklus in den Daten.
AREA_SQL = """
    WITH RECURSIVE chain AS (
        SELECT id, parent_id, id AS start_id FROM areas
        WHERE lower(name_en) = lower(%(place)s) OR lower(name_de) = lower(%(place)s)
        UNION
        SELECT a.id, a.parent_id, c.start_id FROM areas a JOIN chain c ON a.id = c.parent_id
    )
    SELECT DISTINCT z.name, c.start_id <> c.id AS is_part
    FROM chain c JOIN zones z ON z.id = c.id
    WHERE c.parent_id = 0
"""
# Nur Zonen mit Quests, sonst macht etwa Stormwind Harbor Forever den Namen Stormwind mehrdeutig.
PREFIX_SQL = """
    SELECT z.name FROM zones z
    WHERE z.name ILIKE %s AND EXISTS (
        SELECT FROM entities e WHERE e.kind = 'quest' AND e.data->>'zoneOrSort' = z.id::text
    )
    ORDER BY z.name LIMIT 2
"""
SIMILAR_SQL = """
    SELECT name FROM (
        SELECT z.name, similarity(z.name, %(place)s) AS score FROM zones z
        WHERE EXISTS (
            SELECT FROM entities e WHERE e.kind = 'quest' AND e.data->>'zoneOrSort' = z.id::text
        )
        UNION
        SELECT name_de, similarity(name_de, %(place)s) FROM areas WHERE name_de IS NOT NULL
    ) candidates
    WHERE score > 0.3
    ORDER BY score DESC, name
    LIMIT 3
"""


@dataclass(frozen=True)
class PlaceMatch:
    mentioned: str
    zone: str | None = None
    is_part: bool = False
    suggestions: list[str] = field(default_factory=list)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class PlaceResolver:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def resolve(self, place: str) -> PlaceMatch:
        async with self.pool.connection() as conn:
            exact = await (await conn.execute(EXACT_ZONE_SQL, (place,))).fetchone()
            if exact:
                return PlaceMatch(place, exact[0])

            areas = await (await conn.execute(AREA_SQL, {"place": place})).fetchall()
            names = sorted({row[0] for row in areas})
            if len(names) == 1:
                return PlaceMatch(place, names[0], is_part=any(row[1] for row in areas))
            if names:
                return PlaceMatch(place, suggestions=names[:3])

            # Etwa Stormwind für Stormwind City. Mehrdeutig zählt nicht als Treffer.
            prefix = await (await conn.execute(PREFIX_SQL, (f"{_escape_like(place)} %",))).fetchall()
            if len(prefix) == 1:
                return PlaceMatch(place, prefix[0][0])

            similar = await (await conn.execute(SIMILAR_SQL, {"place": place})).fetchall()
        return PlaceMatch(place, suggestions=[row[0] for row in similar])

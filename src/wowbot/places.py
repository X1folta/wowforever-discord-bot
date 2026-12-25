"""Löst Ortsnamen aus Fragen gegen die Daten auf, damit das Modell keine Zone raten muss."""

from dataclasses import dataclass, field, replace

from psycopg_pool import AsyncConnectionPool

# Sicher genug für eine stille Korrektur: hoher Wert und klarer Abstand zur nächsten Zone.
# Gemessen an Tippfehlern und Fantasienamen, Winterfell (0.53) darf nicht zu Winterspring werden.
FUZZY_MIN_SCORE = 0.55
FUZZY_MIN_GAP = 0.20
SUGGEST_MIN_SCORE = 0.30

HAS_QUESTS = "EXISTS (SELECT FROM entities e WHERE e.kind = 'quest' AND e.data->>'zoneOrSort' = z.id::text)"

EXACT_ZONE_SQL = "SELECT name FROM zones WHERE bot_read.name_key(name) = bot_read.name_key(%s)"
# Klettert vom Teilgebiet bis zur Hauptzone, UNION stoppt auch bei einem Zyklus in den Daten.
AREA_SQL = """
    WITH RECURSIVE chain AS (
        SELECT id, parent_id, id AS start_id FROM areas
        WHERE bot_read.name_key(%(place)s) IN (bot_read.name_key(name_en), bot_read.name_key(name_de), bot_read.name_key(name_de_alt))
        UNION
        SELECT a.id, a.parent_id, c.start_id FROM areas a JOIN chain c ON a.id = c.parent_id
    )
    SELECT DISTINCT z.name, c.start_id <> c.id AS is_part
    FROM chain c JOIN zones z ON z.id = c.id
    WHERE c.parent_id = 0
"""
# Nur Zonen mit Quests, sonst macht etwa Stormwind Harbor Forever den Namen Stormwind mehrdeutig.
PREFIX_SQL = f"SELECT z.name FROM zones z WHERE bot_read.name_key(z.name) LIKE bot_read.name_key(%s) AND {HAS_QUESTS} ORDER BY z.name LIMIT 2"
# Teilname eines Gebiets, etwa Silverwind für Silverwind Refuge. Gilt nur, wenn alle Treffer in einer Zone liegen.
AREA_PREFIX_SQL = """
    WITH RECURSIVE chain AS (
        SELECT a.id, a.parent_id, a.id AS start_id, v.label FROM areas a
        CROSS JOIN LATERAL (VALUES (a.name_en), (a.name_de), (a.name_de_alt)) AS v(label)
        WHERE v.label IS NOT NULL AND bot_read.name_key(v.label) LIKE bot_read.name_key(%(pattern)s)
        UNION
        SELECT a.id, a.parent_id, c.start_id, c.label FROM areas a JOIN chain c ON a.id = c.parent_id
    )
    SELECT DISTINCT z.name, c.label, c.start_id <> c.id AS is_part
    FROM chain c JOIN zones z ON z.id = c.id
    WHERE c.parent_id = 0
"""
FUZZY_SQL = f"""
    WITH RECURSIVE labels AS (
        SELECT id, name AS label FROM zones
        UNION SELECT id, name_en FROM areas
        UNION SELECT id, name_de FROM areas WHERE name_de IS NOT NULL
        UNION SELECT id, name_de_alt FROM areas WHERE name_de_alt IS NOT NULL
    ), chain AS (
        SELECT l.id AS start_id, l.id, coalesce(a.parent_id, 0) AS parent_id, l.label
        FROM labels l LEFT JOIN areas a ON a.id = l.id
        WHERE similarity(bot_read.name_key(l.label), bot_read.name_key(%(place)s)) > 0.2
        UNION
        SELECT c.start_id, a.id, a.parent_id, c.label FROM chain c JOIN areas a ON a.id = c.parent_id
    )
    SELECT c.label, z.name, c.start_id <> c.id, similarity(bot_read.name_key(c.label), bot_read.name_key(%(place)s))
    FROM chain c JOIN zones z ON z.id = c.id
    WHERE c.parent_id = 0 AND {HAS_QUESTS}
"""
FAMILY_SQL = "SELECT member FROM bot_read.zone_family WHERE zone = %s ORDER BY member"
# Gängige Kürzel für Instanzen, Ziel ist der Zonenname aus Questie. DM bleibt offen: Todesminen oder Düsterbruch.
INSTANCE_ALIASES = {
    "RFC": "Ragefire Chasm", "WC": "Wailing Caverns", "VC": "The Deadmines", "SFK": "Shadowfang Keep",
    "BFD": "Blackfathom Deeps", "STOCKS": "The Stockade", "GNOMER": "Gnomeregan", "RFK": "Razorfen Kraul",
    "SM": "Scarlet Monastery", "RFD": "Razorfen Downs", "ULDA": "Uldaman", "ZF": "Zul Farrak",
    "MARA": "Maraudon", "ST": "The Temple of Atal Hakkar", "BRD": "Blackrock Depths", "LBRS": "Blackrock Spire",
    "UBRS": "Blackrock Spire", "BRS": "Blackrock Spire", "DME": "Dire Maul", "DMW": "Dire Maul",
    "DMN": "Dire Maul", "STRAT": "Stratholme", "SCHOLO": "Scholomance", "MC": "Molten Core",
    "ONY": "Onyxias Lair", "BWL": "Blackwing Lair", "ZG": "Zul Gurub", "AQ20": "Ruins of Ahn Qiraj",
    "AQ40": "Ahn Qiraj", "NAXX": "Naxxramas",
}
DESCRIBE_SQL = f"""
    SELECT z.id, a.name_de, a.name_de_alt, w.url,
           (SELECT count(*) FROM entities e WHERE e.kind = 'quest' AND e.data->>'zoneOrSort' = z.id::text)
    FROM zones z
    LEFT JOIN areas a ON a.id = z.id
    LEFT JOIN wiki_links w ON w.kind = 'zone' AND w.entity_id = z.id
    WHERE z.name = %s
"""


@dataclass(frozen=True)
class PlaceMatch:
    mentioned: str
    zone: str | None = None
    is_part: bool = False
    suggestions: list[str] = field(default_factory=list)
    corrected_to: str | None = None
    # Die Zone und ihre Questie-Teilzonen, siehe bot_read.zone_family.
    family: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        return self.corrected_to or self.mentioned

    @property
    def zones(self) -> tuple[str, ...]:
        return self.family or ((self.zone,) if self.zone else ())


@dataclass(frozen=True)
class ZoneInfo:
    zone: str
    german_names: list[str]
    quest_count: int
    url: str | None


def choose_fuzzy(place: str, rows: list[tuple[str, str, bool, float]]) -> PlaceMatch:
    """Korrigiert nur bei klarem Abstand zur nächsten Zone, sonst bleibt es bei Vorschlägen."""
    best: dict[str, tuple[str, str, bool, float]] = {}
    for row in sorted(rows, key=lambda r: (-r[3], r[0])):
        best.setdefault(row[1], row)
    ranked = list(best.values())
    if ranked:
        label, zone, is_part, score = ranked[0]
        runner_up = ranked[1][3] if len(ranked) > 1 else 0.0
        if score >= FUZZY_MIN_SCORE and score - runner_up >= FUZZY_MIN_GAP:
            return PlaceMatch(place, zone, is_part, corrected_to=label)
    return PlaceMatch(place, suggestions=[r[0] for r in ranked if r[3] >= SUGGEST_MIN_SCORE][:3])


def choose_prefix(place: str, rows: list[tuple[str, str, bool]]) -> PlaceMatch | None:
    """Eine Zone: Treffer, bei genau einem Gebietsnamen auch als Korrektur. Mehrere Zonen: kein Treffer."""
    zones = {row[0] for row in rows}
    if len(zones) != 1:
        return None
    labels = sorted({row[1] for row in rows})
    return PlaceMatch(place, zones.pop(), any(row[2] for row in rows),
                      corrected_to=labels[0] if len(labels) == 1 else None)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class PlaceResolver:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def resolve(self, place: str) -> PlaceMatch:
        async with self.pool.connection() as conn:
            match = await self._match(conn, place)
            if match.zone:
                rows = await (await conn.execute(FAMILY_SQL, (match.zone,))).fetchall()
                match = replace(match, family=tuple(row[0] for row in rows))
        return match

    async def _match(self, conn, place: str) -> PlaceMatch:
        alias = INSTANCE_ALIASES.get(place.strip().upper())
        if alias:
            found = await (await conn.execute(EXACT_ZONE_SQL, (alias,))).fetchone()
            if found:
                return PlaceMatch(place, found[0], corrected_to=found[0])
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

        parts = await (await conn.execute(AREA_PREFIX_SQL, {"pattern": f"{_escape_like(place)} %"})).fetchall()
        match = choose_prefix(place, parts)
        if match:
            return match

        rows = await (await conn.execute(FUZZY_SQL, {"place": place})).fetchall()
        return choose_fuzzy(place, rows)

    async def describe(self, zone: str) -> ZoneInfo:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(DESCRIBE_SQL, (zone,))).fetchone()
        if not row:
            return ZoneInfo(zone, [], 0, None)
        german = [name for name in (row[1], row[2]) if name and name != zone]
        return ZoneInfo(zone, list(dict.fromkeys(german)), row[4], row[3])

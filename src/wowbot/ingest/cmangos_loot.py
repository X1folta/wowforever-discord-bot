"""Dropchancen aus der CMaNGOS-Classic-Datenbank (GPL-3.0), ganz ohne Embedding.

Die Werte sind Classic-Schätzungen der Emulator-Community, Forever kann abweichen.
"""

import gzip
import logging
import re
import tempfile
import urllib.request
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.versions import record

log = logging.getLogger(__name__)

# Fester Commit des Voll-Dumps, damit jeder Ingest dieselben Zahlen liefert. Spätere Updates fehlen.
COMMIT = "28ef6259c782928b08a8dc9cacf6bc02e64f2b29"
DUMP_NAME = "ClassicDB_1_12_1_z2815.sql.gz"
SOURCE_URL = f"https://raw.githubusercontent.com/cmangos/classic-db/{COMMIT}/Full_DB/{DUMP_NAME}"
USER_AGENT = "wowforever-discord-bot"
LOOT_TABLES = {
    "creature_loot_template", "gameobject_loot_template", "item_loot_template",
    "pickpocketing_loot_template", "skinning_loot_template", "reference_loot_template",
    "disenchant_loot_template", "fishing_loot_template",
}
TABLES = LOOT_TABLES | {"creature_template", "gameobject_template", "item_template"}
# Truhen, Erzadern und Kräuter sind Typ 3, Fischschwärme Typ 25. data1 ist dort die Loot-ID.
LOOTABLE_OBJECT_TYPES = {3, 25}
MAX_REFERENCE_DEPTH = 5
# Weltdrops hängen an tausenden NPCs. Unter 0,01 % sagt eine Zeile pro NPC nichts mehr aus.
MIN_CHANCE = 0.0001
INSERT_PREFIX = re.compile(r"^INSERT INTO `(\w+)` VALUES ")
# Strings, sonstige Werte und Zeilenende. Öffnende Klammern und Kommas trennen nur.
TOKEN = re.compile(r"'((?:[^'\\]|\\.|'')*)'|([^,()';\s]+)|(\))")
ESCAPE = re.compile(r"\\(.)|''")

COPY_SQL = """
    COPY drop_chances (item_id, item_name, source_kind, source_id, source_name, chance,
                       quest_only, conditional, min_count, max_count) FROM STDIN
"""


@dataclass(frozen=True)
class LootRow:
    item: int
    chance: float
    group: int
    min_or_ref: int
    max_count: int
    condition: int


@dataclass(frozen=True)
class Drop:
    chance: float
    quest_only: bool
    conditional: bool
    min_count: int
    max_count: int


def _value(token: str):
    if token == "NULL":
        return None
    try:
        return int(token)
    except ValueError:
        return float(token)


def parse_values(text: str) -> Iterator[list]:
    """Zerlegt den VALUES-Teil eines MySQL-INSERT in Zeilen. Strings mit Escapes und Kommas inklusive."""
    row: list = []
    for match in TOKEN.finditer(text):
        string, plain, close = match.group(1, 2, 3)
        if string is not None:
            row.append(ESCAPE.sub(lambda m: m.group(1) or "'", string))
        elif plain is not None:
            row.append(_value(plain))
        elif close:
            yield row
            row = []


def read_dump(
    lines: Iterable[str], tables: set[str] = TABLES,
) -> tuple[dict[str, list[str]], dict[str, list[list]]]:
    """Liest Spaltennamen und Zeilen der benötigten Tabellen aus dem Dump."""
    columns: dict[str, list[str]] = {}
    rows: dict[str, list[list]] = defaultdict(list)
    current = None
    for line in lines:
        if line.startswith("CREATE TABLE `"):
            name = line.split("`")[1]
            current = name if name in tables else None
            if current:
                columns[current] = []
        elif current and line.startswith("  `"):
            columns[current].append(line.split("`")[1])
        elif line.startswith(")"):
            current = None
        elif line.startswith("INSERT INTO `"):
            match = INSERT_PREFIX.match(line)
            if match and match.group(1) in tables:
                rows[match.group(1)].extend(parse_values(line[match.end():]))
    return columns, rows


def as_dicts(columns: list[str], rows: list[list]) -> list[dict]:
    return [dict(zip(columns, row)) for row in rows]


def loot_index(columns: list[str], rows: list[list]) -> dict[int, list[LootRow]]:
    index: dict[int, list[LootRow]] = defaultdict(list)
    for row in as_dicts(columns, rows):
        index[row["entry"]].append(LootRow(
            row["item"], float(row["ChanceOrQuestChance"]), row["groupid"], row["mincountOrRef"],
            row["maxcount"], row["condition_id"],
        ))
    return index


def _merge(target: dict[int, Drop], item: int, drop: Drop) -> None:
    old = target.get(item)
    if old is None:
        target[item] = drop
        return
    # Mehrere Wege zum selben Item: Chance, dass mindestens einer greift.
    target[item] = Drop(
        1 - (1 - old.chance) * (1 - drop.chance),
        old.quest_only and drop.quest_only,
        old.conditional or drop.conditional,
        min(old.min_count, drop.min_count),
        max(old.max_count, drop.max_count),
    )


def _row_chances(rows: list[LootRow]) -> list[tuple[LootRow, float]]:
    """Wahrscheinlichkeit pro Zeile, dass sie gewählt wird. Gruppen liefern höchstens ein Item."""
    result = [(row, abs(row.chance) / 100) for row in rows if row.group == 0]
    groups: dict[int, list[LootRow]] = defaultdict(list)
    for row in rows:
        if row.group:
            groups[row.group].append(row)
    for members in groups.values():
        explicit = [row for row in members if row.chance != 0]
        equal = [row for row in members if row.chance == 0]
        result += [(row, abs(row.chance) / 100) for row in explicit]
        # Gleich verteilte Einträge teilen sich, was die expliziten übrig lassen.
        rest = max(0.0, 1 - sum(abs(row.chance) for row in explicit) / 100)
        result += [(row, rest / len(equal)) for row in equal]
    return result


def resolve(
    index: dict[int, list[LootRow]], references: dict[int, list[LootRow]], entry: int, depth: int = 0,
) -> dict[int, Drop]:
    """Chance pro Item für eine Loot-ID, mit aufgelösten Verweisen."""
    drops: dict[int, Drop] = {}
    if depth > MAX_REFERENCE_DEPTH:
        return drops
    for row, chance in _row_chances(index.get(entry, [])):
        if chance <= 0:
            continue
        if row.min_or_ref < 0:
            repeats = max(1, row.max_count)
            for item, inner in resolve(references, references, -row.min_or_ref, depth + 1).items():
                # Der Verweis wird maxcount-mal ausgewürfelt, das Item muss nur einmal kommen.
                once = 1 - (1 - inner.chance) ** repeats
                _merge(drops, item, Drop(chance * once, row.chance < 0 or inner.quest_only,
                                         bool(row.condition) or inner.conditional, inner.min_count, inner.max_count))
        else:
            _merge(drops, row.item, Drop(chance, row.chance < 0, bool(row.condition),
                                         max(1, row.min_or_ref), max(1, row.max_count, row.min_or_ref)))
    return drops


def build_rows(
    columns: dict[str, list[str]], rows: dict[str, list[list]], area_names: dict[int, str] | None = None,
) -> list[tuple]:
    references = loot_index(columns["reference_loot_template"], rows["reference_loot_template"])
    item_rows = as_dicts(columns["item_template"], rows["item_template"])
    items = {row["entry"]: row["name"] for row in item_rows}
    sources: list[tuple[str, int, str, str, int]] = []
    for row in as_dicts(columns["creature_template"], rows["creature_template"]):
        for kind, field, table in (("npc", "LootId", "creature_loot_template"),
                                   ("pickpocket", "PickpocketLootId", "pickpocketing_loot_template"),
                                   ("skinning", "SkinningLootId", "skinning_loot_template")):
            if row[field]:
                sources.append((kind, row["Entry"], row["Name"], table, row[field]))
    for row in as_dicts(columns["gameobject_template"], rows["gameobject_template"]):
        if row["type"] in LOOTABLE_OBJECT_TYPES and row["data1"] > 0:
            sources.append(("object", row["entry"], row["name"], "gameobject_loot_template", row["data1"]))
    containers = loot_index(columns["item_loot_template"], rows["item_loot_template"])
    sources += [("container", entry, items.get(entry, ""), "item_loot_template", entry) for entry in containers]
    # Viele Items teilen sich eine Entzauberungstabelle, die Quelle ist trotzdem jedes Item einzeln.
    sources += [("disenchant", row["entry"], row["name"], "disenchant_loot_template", row["DisenchantID"])
                for row in item_rows if row.get("DisenchantID")]
    # Angeltabellen hängen an Zonen oder Teilgebieten, die Namen kommen aus der Datenbank.
    fishing = loot_index(columns["fishing_loot_template"], rows["fishing_loot_template"])
    sources += [("fishing", area, (area_names or {}).get(area, ""), "fishing_loot_template", area)
                for area in fishing]

    indexes = {table: loot_index(columns[table], rows[table]) for table in LOOT_TABLES - {"reference_loot_template"}}
    cache: dict[tuple[str, int], dict[int, Drop]] = {}
    result = []
    for kind, source_id, source_name, table, loot_id in sources:
        key = (table, loot_id)
        if key not in cache:
            cache[key] = resolve(indexes[table], references, loot_id)
        for item, drop in cache[key].items():
            if drop.chance < MIN_CHANCE or item not in items:
                continue
            result.append((item, items[item], kind, source_id, source_name, round(drop.chance * 100, 4),
                           drop.quest_only, drop.conditional, drop.min_count, drop.max_count))
    return result


def download(target: Path) -> Path:
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=300) as response, target.open("wb") as out:
        out.write(response.read())
    return target


def read_drops(path: Path, area_names: dict[int, str] | None = None) -> list[tuple]:
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as lines:
        columns, rows = read_dump(lines)
    return build_rows(columns, rows, area_names)


def read_area_names(database_url: str) -> dict[int, str]:
    with connect(database_url) as conn:
        return dict(conn.execute("SELECT id, name_en FROM areas").fetchall())


def load_drops(database_url: str, dump: Path | None = None) -> int:
    areas = read_area_names(database_url)
    if dump is None:
        # Im Container ist nur /tmp beschreibbar, der Dump wird danach nicht mehr gebraucht.
        with tempfile.TemporaryDirectory() as folder:
            drops = read_drops(download(Path(folder) / DUMP_NAME), areas)
    else:
        drops = read_drops(dump, areas)
    with connect(database_url) as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("TRUNCATE drop_chances")
        with cur.copy(COPY_SQL) as copy:
            for row in drops:
                copy.write_row(row)
        record(conn, "cmangos", COMMIT, {"dump": DUMP_NAME})
    return len(drops)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    apply_schema(settings.database_url)
    local = Path("data/cmangos") / DUMP_NAME
    log.info("%d Dropchancen geschrieben", load_drops(settings.database_url, local if local.exists() else None))


if __name__ == "__main__":
    main()

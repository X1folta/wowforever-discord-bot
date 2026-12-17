"""Lädt Rezepte, Mounts und Namenslisten aus dem Forever-Client (wago.tools), ganz ohne Embedding.

Der Client enthält auch neue Forever-Inhalte, etwa neue Rezepte.
"""

import csv
import io
import logging
import urllib.parse
import urllib.request
from collections.abc import Callable
from functools import partial

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.versions import Digest, record_digest

log = logging.getLogger(__name__)

SOURCE_URL = "https://wago.tools/db2/{table}/csv"
BRANCH = "wowf"
USER_AGENT = "wowforever-discord-bot"
# Haupt- und Nebenberufe inklusive Gifte. Reiten und Volksfertigkeiten sind keine Rezepte.
PROFESSIONS = {40, 129, 164, 165, 171, 182, 185, 186, 197, 202, 333, 356, 393}
CREATE_ITEM = 24
INSTANCE_PARTY, INSTANCE_RAID = 1, 2
# Tabelle, Namensspalte und Art in client_names.
NAME_TABLES = (
    ("SpellName", "Name_lang", "spell"),
    ("SkillLine", "DisplayName_lang", "skill"),
    ("ItemSet", "Name_lang", "item_set"),
    ("Faction", "Name_lang", "faction"),
    ("CreatureFamily", "Name_lang", "family"),
    ("Map", "MapName_lang", "map"),
)

Rows = list[dict[str, str]]
Fetch = Callable[[str, str], Rows]


def download(table: str, locale: str) -> str:
    query = urllib.parse.urlencode({"locale": locale, "branch": BRANCH})
    request = urllib.request.Request(f"{SOURCE_URL.format(table=table)}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=180) as response:
        return response.read().decode("utf-8")


def fetch(table: str, locale: str = "enUS", digest: Digest | None = None) -> Rows:
    text = download(table, locale)
    if digest is not None:
        digest.add(f"{table} {locale}", text)
    return list(csv.DictReader(io.StringIO(text)))


def names(english: Rows, german: Rows, column: str, kind: str) -> list[tuple]:
    de = {row["ID"]: row[column] for row in german}
    return [(kind, int(row["ID"]), row[column], de.get(row["ID"]) or None)
            for row in english if row[column]]


def profession_of(skill_lines: Rows) -> dict[int, int]:
    """Ordnet jede Berufslinie ihrem Beruf zu. Forever hat Unterlinien wie 2937 unter Alchemie."""
    result = {}
    for row in skill_lines:
        skill, parent = int(row["ID"]), int(row["ParentSkillLineID"])
        if skill in PROFESSIONS:
            result[skill] = skill
        elif parent in PROFESSIONS:
            result[skill] = parent
    return result


def recipes(abilities: Rows, effects: Rows, reagents: Rows, professions: dict[int, int]) -> tuple[list, list]:
    """Rezepte sind Berufszauber mit Reagenzien. Verzauberungen erzeugen kein Item, zählen aber mit."""
    created = {}
    for row in effects:
        if int(row["Effect"]) == CREATE_ITEM and int(row["EffectItemType"]) > 0:
            created[int(row["SpellID"])] = (int(row["EffectItemType"]), max(1, int(float(row["EffectBasePointsF"]))))
    parts: dict[int, list[tuple]] = {}
    for row in reagents:
        spell = int(row["SpellID"])
        for slot in range(8):
            item, count = int(row[f"Reagent_{slot}"]), int(row[f"ReagentCount_{slot}"])
            if item > 0 and count > 0:
                parts.setdefault(spell, []).append((spell, item, count))
    recipe_rows, seen = [], set()
    for row in abilities:
        spell, skill = int(row["Spell"]), int(row["SkillLine"])
        if skill not in professions or spell not in parts or spell in seen:
            continue
        seen.add(spell)
        item, count = created.get(spell, (None, None))
        recipe_rows.append((spell, professions[skill], int(row["TrivialSkillLineRankLow"]),
                            int(row["TrivialSkillLineRankHigh"]), item, count))
    reagent_rows = [part for spell in seen for part in parts[spell]]
    return recipe_rows, reagent_rows


def mounts(english: Rows, german: Rows) -> list[tuple]:
    de = {row["ID"]: row for row in german}
    rows = {}
    for row in english:
        spell = int(row["SourceSpellID"])
        if spell <= 0 or not row["Name_lang"]:
            continue
        other = de.get(row["ID"], {})
        rows[spell] = (spell, row["Name_lang"], other.get("Name_lang") or None,
                       row["SourceText_lang"] or None, other.get("SourceText_lang") or None)
    return list(rows.values())


def maps(rows: Rows) -> list[tuple]:
    return [(int(row["ID"]), int(row["MaxPlayers"]), int(row["InstanceType"]) == INSTANCE_RAID)
            for row in rows if int(row["InstanceType"]) in (INSTANCE_PARTY, INSTANCE_RAID)]


def build(get: Fetch = fetch) -> dict[str, list[tuple]]:
    tables: dict[str, list[tuple]] = {"client_names": []}
    english: dict[str, Rows] = {}
    for table, column, kind in NAME_TABLES:
        english[table] = get(table, "enUS")
        tables["client_names"] += names(english[table], get(table, "deDE"), column, kind)
    tables["client_recipes"], tables["client_recipe_reagents"] = recipes(
        get("SkillLineAbility", "enUS"), get("SpellEffect", "enUS"), get("SpellReagents", "enUS"),
        profession_of(english["SkillLine"]),
    )
    tables["client_mounts"] = mounts(get("Mount", "enUS"), get("Mount", "deDE"))
    tables["client_maps"] = maps(english["Map"])
    return tables


def store(database_url: str, tables: dict[str, list[tuple]]) -> None:
    with connect(database_url) as conn, conn.transaction(), conn.cursor() as cur:
        for table, rows in tables.items():
            cur.execute(f"TRUNCATE {table}")
            if rows:
                with cur.copy(f"COPY {table} FROM STDIN") as copy:
                    for row in rows:
                        copy.write_row(row)
            log.info("%s: %d Zeilen", table, len(rows))


def store_versioned(database_url: str, build_tables: Callable[[Fetch], dict[str, list[tuple]]], source: str) -> None:
    """Lädt, schreibt und hält den Hash der CSVs in source_versions fest."""
    digest = Digest()
    store(database_url, build_tables(partial(fetch, digest=digest)))
    with connect(database_url) as conn:
        record_digest(conn, source, digest, branch=BRANCH)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    apply_schema(settings.database_url)
    store_versioned(settings.database_url, build, "wago:client_world")


if __name__ == "__main__":
    main()

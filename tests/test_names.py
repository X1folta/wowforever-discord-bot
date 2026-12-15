import re
from pathlib import Path

import pytest

from wowbot import items, places, retrieval
from wowbot.names import APOSTROPHES, name_key
from wowbot.sql_tools import validate_sql

SCHEMA = Path(__file__).parents[1] / "src" / "wowbot" / "db" / "schema.sql"


@pytest.mark.parametrize("variant", ["Rak'shiri", "Rak’shiri", "Rakshiri", "rak‘shiri", "RAKʼSHIRI"])
def test_name_with_apostrophe_found(variant):
    assert name_key(variant) == name_key("Rak'shiri") == "rakshiri"
    # Text-to-SQL vergleicht Namen danach ohne Apostroph und ohne Gross- und Kleinschreibung.
    sql = validate_sql(f"SELECT id FROM npcs WHERE name_en ILIKE '%{variant.replace(chr(39), chr(39) * 2)}%'")
    assert "NAME_KEY(name_en) LIKE NAME_KEY(" in sql


def test_sql_function_strips_the_same_characters():
    schema = SCHEMA.read_text(encoding="utf-8")
    quoted = APOSTROPHES.replace("'", "''")
    assert f"translate(lower(value), '{quoted}', '')" in schema


@pytest.mark.parametrize("sql", [retrieval.NAME_SQL, places.EXACT_ZONE_SQL, places.AREA_SQL, places.PREFIX_SQL,
                                 places.FUZZY_SQL, items.EXACT_SQL, items.SIMILAR_SQL])
def test_name_lookups_use_name_key(sql):
    assert "bot_read.name_key(" in sql


def test_other_columns_keep_ilike():
    sql = validate_sql("SELECT id FROM quests WHERE zone ILIKE 'Westfall'")
    assert "NAME_KEY" not in sql and "ILIKE" in sql


def test_rewrite_is_stable_when_validated_twice():
    once = validate_sql("SELECT id FROM npcs WHERE name_de ILIKE 'Rak''shiri'")
    assert validate_sql(once) == once


@pytest.mark.parametrize("sql, expected", [
    # Der ursprüngliche Vergleich bleibt, name_key kommt per OR dazu. Platzhalter bleiben erhalten.
    ("SELECT id FROM npcs WHERE name_en ILIKE '%shiri%'",
     "(name_en ILIKE '%shiri%' OR NAME_KEY(name_en) LIKE NAME_KEY('%shiri%'))"),
    ("SELECT id FROM npcs WHERE name_de ILIKE 'Rak_shiri'",
     "(name_de ILIKE 'Rak_shiri' OR NAME_KEY(name_de) LIKE NAME_KEY('Rak_shiri'))"),
    # Gross- und Kleinschreibung übernimmt name_key, deshalb reicht LIKE.
    ("SELECT id FROM npcs WHERE name_en LIKE 'RAK%'", "(name_en LIKE 'RAK%' OR NAME_KEY(name_en) LIKE NAME_KEY('RAK%'))"),
    # NOT gilt für beide Seiten, sonst kippt der Filter.
    ("SELECT id FROM npcs WHERE name_en NOT ILIKE '%shiri%'",
     "NOT (name_en ILIKE '%shiri%' OR NAME_KEY(name_en) LIKE NAME_KEY('%shiri%'))"),
    ("SELECT id FROM drop_chances WHERE source_name_de ILIKE '%Säbler%'",
     "(source_name_de ILIKE '%Säbler%' OR NAME_KEY(source_name_de) LIKE NAME_KEY('%Säbler%'))"),
    # ESCAPE bleibt unverändert, ebenso Text, der nur wie ein Vergleich aussieht.
    ("SELECT id FROM npcs WHERE name_en ILIKE 'a!_%' ESCAPE '!'", "WHERE name_en ILIKE 'a!_%' ESCAPE '!' LIMIT"),
    ("SELECT id FROM npcs WHERE title_en = 'name_en ILIKE x'", "WHERE title_en = 'name_en ILIKE x' LIMIT"),
    ("SELECT id FROM npcs WHERE name_en = 'a ILIKE b'", "WHERE name_en = 'a ILIKE b' LIMIT"),
])
def test_ilike_rewrite_cases(sql, expected):
    out = validate_sql(sql)
    assert expected in out
    assert validate_sql(out) == out


def _like(pattern: str, name: str) -> bool:
    regex = "".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in pattern)
    return re.fullmatch(regex, name, re.S) is not None


@pytest.mark.parametrize("pattern, name, matches", [
    ("%shiri%", "Rak'shiri", True), ("Rak_shiri", "Rak'shiri", True), ("rak_shiri", "Rakashiri", True),
    ("RAK%", "rak'shiri", True), ("%Shiri", "Rak’shiri", True), ("Rakshiri", "Rak’shiri", True),
    ("%shiri%", "Grizzle Snowpaw", False),
])
def test_rewritten_pattern_semantics(pattern, name, matches):
    # Nachbau beider OR-Seiten ohne Datenbank, die Prüfung gegen Postgres steht im Bericht.
    original = _like(pattern.lower(), name.lower())
    assert (original or _like(name_key(pattern), name_key(name))) is matches


@pytest.mark.parametrize("sql", [
    "SELECT id FROM npcs WHERE name_en ILIKE ANY (ARRAY['%a%'])",
    "SELECT id FROM npcs WHERE name_en ILIKE name_de",
    "SELECT id FROM npcs WHERE title_en ILIKE '%Wache%'",
])
def test_ilike_without_plain_name_pattern_is_kept(sql):
    out = validate_sql(sql)
    assert "NAME_KEY" not in out and "ILIKE" in out

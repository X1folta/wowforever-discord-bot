"""Prüft und führt vom Modell erzeugtes SQL aus. Das Modell gilt dabei als nicht vertrauenswürdig."""

from typing import Any

import sqlglot
from psycopg_pool import AsyncConnectionPool
from sqlglot import exp
from sqlglot.errors import SqlglotError

MAX_ROWS = 30
STATEMENT_TIMEOUT = "3s"
READER_ROLE = "wowbot_reader"
READ_SCHEMA = "bot_read"
ALLOWED_TABLES = {
    "quests", "npcs", "items", "objects", "quest_givers", "quest_rewards", "item_drops",
    "quest_classes", "quest_professions", "quest_reward_details", "drop_chances",
}
# Unbekannte Funktionen bleiben gesperrt, darunter pg_read_file, pg_sleep und set_config.
ALLOWED_CUSTOM_FUNCTIONS = {"similarity", "unaccent"}

SCHEMA_DESCRIPTION = """
quests(id, name_en, name_de, level, required_level, zone, not_in_era_base, experience, money_copper, reward_item_count, faction, required_quests, next_quest_id)
npcs(id, name_en, name_de, title_en, title_de, min_level, max_level, friendly_to, zone)
items(id, name_en, name_de, item_level, required_level, starts_quest_id, weapon_type)
objects(id, name_en, name_de, zone)
quest_givers(quest_id, npc_id)
quest_rewards(quest_id, item_id)
item_drops(item_id, npc_id)
quest_classes(quest_id, class, is_exclusive)
quest_professions(quest_id, profession, skill_level)
quest_reward_details(quest_id, quest_name_en, quest_name_de, level, zone, faction, item_id, item_name_en, item_name_de, item_level, weapon_type)
drop_chances(item_id, item_name_en, item_name_de, source_kind, source_id, source_name_en, source_name_de, chance_percent, quest_only, conditional, min_count, max_count)
"""


class UnsafeSql(ValueError):
    pass


def validate_sql(sql: str) -> str:
    """Lässt nur ein einzelnes SELECT auf freigegebene Views durch und erzwingt ein Limit."""
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except SqlglotError as error:
        raise UnsafeSql(f"SQL nicht lesbar: {error}") from error
    if len(statements) != 1 or statements[0] is None:
        raise UnsafeSql("Genau eine Anweisung erlaubt")
    statement = statements[0]
    if not isinstance(statement, exp.Query):
        raise UnsafeSql("Nur SELECT erlaubt")
    for forbidden in (exp.Into, exp.Lock, exp.Insert, exp.Update, exp.Delete, exp.Command):
        if statement.find(forbidden):
            raise UnsafeSql(f"Nicht erlaubt: {forbidden.__name__}")

    cte_names = {cte.alias.lower() for cte in statement.find_all(exp.CTE)}
    for table in statement.find_all(exp.Table):
        name = table.name.lower()
        if name in cte_names and not table.db:
            continue
        if name not in ALLOWED_TABLES or table.db.lower() not in ("", READ_SCHEMA):
            raise UnsafeSql(f"Tabelle nicht freigegeben: {table.sql()}")
    for function in statement.find_all(exp.Anonymous):
        if function.name.lower() not in ALLOWED_CUSTOM_FUNCTIONS:
            raise UnsafeSql(f"Funktion nicht freigegeben: {function.name}")

    # Postgres sortiert NULL bei DESC nach vorn, Rangfragen träfen sonst nur Einträge ohne Wert.
    for ordered in statement.find_all(exp.Ordered):
        if ordered.args.get("desc"):
            ordered.set("nulls_first", False)

    limit = statement.args.get("limit")
    limit_value = limit.expression if limit else None
    if not isinstance(limit_value, exp.Literal) or int(limit_value.this) > MAX_ROWS:
        statement = statement.limit(MAX_ROWS, copy=False)
    return statement.sql(dialect="postgres")


def uses_column(sql: str, name: str) -> bool:
    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError:
        return False
    return any(column.name.lower() == name for column in statement.find_all(exp.Column))


def uses_table(sql: str, name: str) -> bool:
    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError:
        return False
    return any(table.name.lower() == name for table in statement.find_all(exp.Table))


def check_zone_filters(sql: str, allowed: list[str]) -> None:
    """Zonen kommen aus der Ortsprüfung. Das Modell darf sie nicht selbst wählen oder übersetzen."""
    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError as error:
        raise UnsafeSql(f"SQL nicht lesbar: {error}") from error
    known = {zone.lower() for zone in allowed}
    for column in statement.find_all(exp.Column):
        if column.name.lower() != "zone":
            continue
        predicate = column.parent
        while isinstance(predicate, (exp.Lower, exp.Upper, exp.Trim, exp.Paren, exp.Cast)):
            predicate = predicate.parent
        if not isinstance(predicate, (exp.Binary, exp.In)):
            continue
        for literal in predicate.find_all(exp.Literal):
            value = literal.this.strip("% ").lower()
            if literal.is_string and value not in known:
                raise UnsafeSql(f"Zone nicht erlaubt: {literal.this}. Erlaubt: {allowed or 'keine'}")


class SqlRunner:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def run(self, sql: str) -> tuple[str, list[dict[str, Any]]]:
        safe_sql = validate_sql(sql)
        async with self.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("SET TRANSACTION READ ONLY")
                await conn.execute(f"SET LOCAL ROLE {READER_ROLE}")
                await conn.execute(f"SET LOCAL search_path = {READ_SCHEMA}")
                await conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
                # Leere Parameter erzwingen das Extended Protocol, das mehrere Anweisungen ablehnt.
                cursor = await conn.execute(safe_sql.replace("%", "%%"), ())
                columns = [column.name for column in cursor.description]
                rows = await cursor.fetchall()
        return safe_sql, [dict(zip(columns, row)) for row in rows]

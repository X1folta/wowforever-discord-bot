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
    "quests", "npcs", "items", "objects", "object_spawns", "quest_givers", "quest_rewards", "item_drops",
    "quest_classes", "quest_professions", "quest_reward_details", "drop_chances", "item_vendors",
    "npc_kill_reputation", "trainer_spells", "item_stats", "recipes", "recipe_reagents", "mounts", "instances",
}
# Unbekannte Funktionen bleiben gesperrt, darunter pg_read_file, pg_sleep und set_config.
# unaccent war erlaubt, die Erweiterung ist aber nicht installiert. Ein DB-Test ruft jede Funktion auf.
ALLOWED_CUSTOM_FUNCTIONS = {"similarity", "name_key"}

SCHEMA_DESCRIPTION = """
quests(id, name_en, name_de, level, required_level, zone, not_in_era_base, experience, money_copper, reward_item_count, faction, required_quests, next_quest_id)
npcs(id, name_en, name_de, title_en, title_de, min_level, max_level, friendly_to, zone, rank, is_vendor, is_trainer, is_flight_master, is_innkeeper, is_banker, is_repair, is_stable_master, is_auctioneer, map_x, map_y, family_en, family_de, tameable)
items(id, name_en, name_de, item_level, required_level, starts_quest_id, weapon_type, armor_type, slot, quality, bonding, sell_price_copper, quest_required_level)
objects(id, name_en, name_de, zone)
object_spawns(object_id, name_en, name_de, zone, spawn_points)
quest_givers(quest_id, npc_id)
quest_rewards(quest_id, item_id)
item_drops(item_id, npc_id)
item_vendors(item_id, npc_id)
quest_classes(quest_id, class, is_exclusive)
quest_professions(quest_id, profession, skill_level)
quest_reward_details(quest_id, quest_name_en, quest_name_de, level, zone, faction, item_id, item_name_en, item_name_de, item_level, weapon_type)
drop_chances(item_id, item_name_en, item_name_de, source_kind, source_id, source_name_en, source_name_de, chance_percent, quest_only, conditional, min_count, max_count)
npc_kill_reputation(npc_id, npc_name_en, npc_name_de, zone, faction_en, faction_de, reputation_per_kill, up_to_standing)
trainer_spells(npc_id, npc_name_en, npc_name_de, zone, map_x, map_y, spell_id, spell_name_en, spell_name_de, spell_rank, cost_copper, profession_en, profession_de, required_skill, required_level, trainer_class)
item_stats(item_id, name_en, name_de, armor, strength, agility, stamina, intellect, spirit, dmg_min, dmg_max, speed_s, dps, fire_res, nature_res, frost_res, shadow_res, arcane_res, only_for_classes, only_for_races, set_name_en, set_name_de, required_skill_en, required_skill_de, required_skill_rank, disenchantable, buy_price_copper)
recipes(spell_id, recipe_name_en, recipe_name_de, profession_en, profession_de, required_skill, skill_yellow, skill_grey, creates_item_id, creates_name_en, creates_name_de, creates_count, recipe_item_id, recipe_item_name_en, recipe_item_name_de)
recipe_reagents(spell_id, recipe_name_en, recipe_name_de, reagent_item_id, reagent_name_en, reagent_name_de, count)
mounts(spell_id, name_en, name_de, source_en, source_de, item_id, item_name_en, item_name_de, speed_percent, required_riding, buy_price_copper, only_for_races)
instances(name_en, name_de, min_level, max_level, max_players, is_raid)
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

    _compare_names_by_key(statement)

    # Postgres sortiert NULL bei DESC nach vorn, Rangfragen träfen sonst nur Einträge ohne Wert.
    for ordered in statement.find_all(exp.Ordered):
        if ordered.args.get("desc"):
            ordered.set("nulls_first", False)

    limit = statement.args.get("limit")
    limit_value = limit.expression if limit else None
    if not isinstance(limit_value, exp.Literal) or int(limit_value.this) > MAX_ROWS:
        statement = statement.limit(MAX_ROWS, copy=False)
    return statement.sql(dialect="postgres")


def _name_key(node: exp.Expression) -> exp.Expression:
    return exp.Anonymous(this="name_key", expressions=[node.copy()])


def _is_keyed(node: exp.Expression) -> bool:
    return isinstance(node, exp.Like) and isinstance(node.this, exp.Anonymous) and node.this.name.lower() == "name_key"


def _compare_names_by_key(statement: exp.Expression) -> None:
    """Rak'shiri, Rak’shiri und Rakshiri sollen gleich treffen, deshalb zusätzlich ein Vergleich über name_key.

    Der ursprüngliche Vergleich bleibt per OR erhalten, sonst träfe etwa 'Rak_shiri' nicht mehr.
    """
    for match in list(statement.find_all(exp.ILike, exp.Like)):
        column, pattern = match.this, match.expression
        if not (isinstance(column, exp.Column) and column.name.lower().endswith(("name_en", "name_de"))
                and isinstance(pattern, exp.Literal) and pattern.is_string):
            continue
        parent = match.parent
        # Schon umgeschrieben, oder mit ESCAPE: dann bleibt der Vergleich, wie er ist.
        if isinstance(parent, exp.Escape) or (
                isinstance(parent, exp.Or) and (_is_keyed(parent.this) or _is_keyed(parent.expression))):
            continue
        original = match.__class__(this=column.copy(), expression=pattern.copy())
        keyed = exp.Like(this=_name_key(column), expression=_name_key(pattern))
        combined: exp.Expression = exp.Paren(this=exp.Or(this=original, expression=keyed))
        match.replace(exp.Not(this=combined) if match.args.get("negate") else combined)


def uses_column(sql: str, name: str) -> bool:
    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError:
        return False
    return any(column.name.lower() == name for column in statement.find_all(exp.Column))


def filters_column(sql: str, name: str) -> bool:
    """Spalte in WHERE, GROUP BY, HAVING oder einer Join-Bedingung. Nur ausgewählt zählt nicht."""
    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError:
        return False
    clauses = [*statement.find_all(exp.Where, exp.Group, exp.Having)]
    clauses += [join.args["on"] for join in statement.find_all(exp.Join) if join.args.get("on")]
    return any(column.name.lower() == name for clause in clauses for column in clause.find_all(exp.Column))


def uses_table(sql: str, name: str) -> bool:
    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError:
        return False
    return any(table.name.lower() == name for table in statement.find_all(exp.Table))


def columns_hint(sql: str) -> str:
    """Spaltenlisten der Views, die ein fehlgeschlagenes SQL nutzt. Hilft beim Korrigieren von Spaltennamen."""
    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError:
        return ""
    used = {table.name.lower() for table in statement.find_all(exp.Table)}
    lines = [line for line in SCHEMA_DESCRIPTION.strip().splitlines() if line.split("(", 1)[0] in used]
    return "\n".join(lines)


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


# Gattungswörter stehen selten im Itemnamen, ein Filter darauf verliert Treffer wie Aquamarin.
# Einzahl und Mehrzahl, verglichen wird das ganze Muster ohne %.
CATEGORY_WORDS = frozenset({
    "gem", "gems", "edelstein", "edelsteine", "ore", "ores", "erz", "erze", "kraut", "kräuter", "herb", "herbs",
    "stoff", "stoffe", "cloth", "cloths",
})


def check_category_filters(sql: str) -> None:
    """Lehnt LIKE-Muster ab, die ohne % genau ein Gattungswort sind. Teilstrings bleiben erlaubt."""
    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError as error:
        raise UnsafeSql(f"SQL nicht lesbar: {error}") from error
    for like in statement.find_all(exp.Like, exp.ILike):
        for literal in like.expression.find_all(exp.Literal):
            if literal.is_string and literal.this.replace("%", "").strip().lower() in CATEGORY_WORDS:
                raise UnsafeSql(f"Filter auf das Gattungswort {literal.this} ist nicht erlaubt, Itemnamen "
                                "enthalten es meist nicht. Filtere nur nach der Quelle.")


class SqlRunner:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def run(self, sql: str) -> tuple[str, list[dict[str, Any]]]:
        safe_sql = validate_sql(sql)
        async with self.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("SET TRANSACTION READ ONLY")
                await conn.execute(f"SET LOCAL ROLE {READER_ROLE}")
                # public nur für pg_trgm (similarity). Tabellen dort sind gesperrt, Validator und Rolle verhindern Zugriff.
                await conn.execute(f"SET LOCAL search_path = {READ_SCHEMA}, public")
                await conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
                # Leere Parameter erzwingen das Extended Protocol, das mehrere Anweisungen ablehnt.
                cursor = await conn.execute(safe_sql.replace("%", "%%"), ())
                columns = [column.name for column in cursor.description]
                rows = await cursor.fetchall()
        return safe_sql, [dict(zip(columns, row)) for row in rows]

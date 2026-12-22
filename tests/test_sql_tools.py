import pytest

from wowbot.sql_tools import (
    ALLOWED_TABLES, MAX_ROWS, SCHEMA_DESCRIPTION, UnsafeSql, check_category_filters, check_zone_filters,
    uses_column, validate_sql,
)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM quests WHERE zone ILIKE 'Westfall'",
        "SELECT id AS quest_id, name_en FROM quests ORDER BY random() LIMIT 1",
        "SELECT q.name_en FROM quest_givers g JOIN quests q ON q.id = g.quest_id",
        "WITH t AS (SELECT zone, count(*) AS n FROM quests GROUP BY zone) SELECT * FROM t ORDER BY n DESC",
        "SELECT name_en FROM bot_read.npcs WHERE similarity(name_en, 'Gryan') > 0.3",
    ],
)
def test_safe_reads_pass(sql):
    assert "LIMIT" in validate_sql(sql).upper()


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE entities",
        "DELETE FROM quests",
        "UPDATE quests SET level = 1",
        "INSERT INTO quests (id) VALUES (1)",
        "SELECT 1; DROP TABLE entities",
        "SELECT * INTO copy FROM quests",
        "SELECT * FROM quests FOR UPDATE",
        "SELECT * FROM entities",
        "SELECT * FROM answers",
        "SELECT * FROM feedback",
        "SELECT * FROM pg_catalog.pg_user",
        "SELECT * FROM pg_user",
        "SELECT * FROM public.quests",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT pg_sleep(100)",
        "SELECT set_config('role', 'wowbot', true)",
        "WITH t AS (SELECT * FROM entities) SELECT * FROM t",
        "SELECT * FROM quests WHERE id IN (SELECT message_id FROM answers)",
        "RESET ROLE",
        "SET ROLE wowbot",
        "dies ist kein sql (((",
    ],
)
def test_dangerous_or_foreign_sql_is_rejected(sql):
    with pytest.raises(UnsafeSql):
        validate_sql(sql)


def test_descending_order_puts_nulls_last():
    assert "DESC NULLS LAST" in validate_sql("SELECT id FROM quests ORDER BY experience DESC")


def test_missing_limit_is_added():
    assert f"LIMIT {MAX_ROWS}" in validate_sql("SELECT name_en FROM quests")


def test_too_large_limit_is_capped():
    assert f"LIMIT {MAX_ROWS}" in validate_sql("SELECT name_en FROM quests LIMIT 100000")


def test_small_limit_is_kept():
    assert "LIMIT 1" in validate_sql("SELECT name_en FROM quests LIMIT 1")


@pytest.mark.parametrize("sql", [
    "SELECT count(*) FROM quests WHERE zone = 'Westfall'",
    "SELECT count(*) FROM quests WHERE zone ILIKE '%westfall%'",
    "SELECT count(*) FROM quests WHERE LOWER(zone) = 'westfall'",
    "SELECT zone, count(*) FROM quests WHERE level = 10 GROUP BY zone",
    "SELECT count(*) FROM quests WHERE zone IS NULL",
])
def test_zone_filter_accepts_resolved_zone(sql):
    check_zone_filters(sql, ["Westfall"])


@pytest.mark.parametrize("sql", [
    "SELECT count(*) FROM quests WHERE zone = 'Ashenvale'",
    "SELECT count(*) FROM quests WHERE zone ILIKE 'Westfall' OR zone ILIKE 'Hillsbrad Foothills'",
    "SELECT count(*) FROM quests WHERE zone IN ('Westfall', 'Ashenvale')",
    "SELECT count(*) FROM quests WHERE zone ILIKE ANY (ARRAY['Ashenvale'])",
    "SELECT count(*) FROM quests WHERE zone ILIKE '%west%'",
])
def test_zone_filter_rejects_other_zones(sql):
    with pytest.raises(UnsafeSql):
        check_zone_filters(sql, ["Westfall"])


@pytest.mark.parametrize("pattern", ["'%gem%'", "'%Edelstein%'", "'ORE'", "'%Edelsteine%'", "'%Erze%'", "'%gems%'",
                                     "'%ores%'", "'%Kräuter%'", "'%herbs%'", "'%Stoffe%'", "'%cloths%'"])
def test_category_word_alone_is_rejected(pattern):
    with pytest.raises(UnsafeSql, match="Gattungswort"):
        check_category_filters(
            f"SELECT item_name_en FROM drop_chances WHERE source_name_en ILIKE '%Iron Deposit%' "
            f"AND item_name_en ILIKE {pattern}")


@pytest.mark.parametrize("pattern", ["'%Linen Cloth%'", "'%Core%'", "'%Iron Deposit%'", "'%Erzader%'",
                                     "'%Edelsteinring%'"])
def test_names_containing_a_category_word_are_allowed(pattern):
    check_category_filters(f"SELECT item_name_en FROM drop_chances WHERE item_name_en ILIKE {pattern}")


def test_zone_filter_without_resolved_place_is_rejected():
    with pytest.raises(UnsafeSql):
        check_zone_filters("SELECT 1 FROM quests WHERE zone = 'Westfall'", [])


def test_uses_column():
    assert uses_column("SELECT count(*) FROM quests WHERE zone = 'x'", "zone")
    assert not uses_column("SELECT count(*) FROM quests", "zone")


@pytest.mark.parametrize("view", ["quest_classes", "quest_professions", "quest_reward_details"])
def test_new_views_are_allowed(view):
    assert view in validate_sql(f"SELECT * FROM {view}")


def test_drop_chances_view_is_allowed_and_detected():
    from wowbot.sql_tools import uses_table
    sql = validate_sql("SELECT chance_percent FROM drop_chances WHERE item_name_en ILIKE '%Lotus%'")
    assert uses_table(sql, "drop_chances")
    assert not uses_table("SELECT count(*) FROM quests", "drop_chances")


def test_vendor_view_and_npc_roles_are_allowed():
    sql = validate_sql(
        "SELECT n.name_en FROM item_vendors v JOIN npcs n ON n.id = v.npc_id "
        "WHERE n.is_flight_master AND n.rank IN ('rare', 'rare_elite')"
    )
    assert "item_vendors" in sql


@pytest.mark.parametrize("view", ["kg_nodes", "kg_edges"])
def test_graph_views_are_not_open_to_text_to_sql(view):
    with pytest.raises(UnsafeSql):
        validate_sql(f"SELECT * FROM {view}")


def test_items_view_describes_the_quest_level():
    assert "items(id, name_en, name_de, item_level, required_level, starts_quest_id, weapon_type, armor_type, slot, " \
           "quality, bonding, sell_price_copper, quest_required_level)" in SCHEMA_DESCRIPTION


def test_object_spawns_view_is_allowed_and_described():
    assert "object_spawns" in ALLOWED_TABLES
    assert "object_spawns(object_id, name_en, name_de, zone, spawn_points)" in SCHEMA_DESCRIPTION
    assert validate_sql("SELECT zone, SUM(spawn_points) AS n FROM object_spawns GROUP BY zone")

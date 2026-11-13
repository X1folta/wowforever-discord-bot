import pytest

from wowbot.ingest.cmangos_loot import LootRow, build_rows, parse_values, read_dump, resolve


def _row(item, chance, group=0, ref=1, count=1, condition=0):
    return LootRow(item, chance, group, ref, count, condition)


def test_values_with_escapes_commas_and_nulls():
    text = r"(1,'Kel\'Thuzad, Lich',0.5,NULL),(2,'It''s',-3,1e-05);"
    assert list(parse_values(text)) == [[1, "Kel'Thuzad, Lich", 0.5, None], [2, "It's", -3, 1e-05]]


def test_independent_and_quest_drops():
    drops = resolve({1: [_row(10, 40.0), _row(11, -80.0)]}, {}, 1)
    assert drops[10].chance == pytest.approx(0.4) and not drops[10].quest_only
    assert drops[11].chance == pytest.approx(0.8) and drops[11].quest_only


def test_group_shares_the_rest_equally():
    # Eine Gruppe liefert höchstens ein Item: 30 % fest, die übrigen 70 % teilen sich zwei.
    drops = resolve({1: [_row(10, 30.0, group=1), _row(11, 0, group=1), _row(12, 0, group=1)]}, {}, 1)
    assert drops[10].chance == pytest.approx(0.30)
    assert drops[11].chance == pytest.approx(0.35) == pytest.approx(drops[12].chance)


def test_reference_is_rolled_maxcount_times():
    references = {50: [_row(20, 0, group=1), _row(21, 0, group=1)]}
    drops = resolve({1: [_row(50, 100.0, ref=-50, count=3)]}, references, 1)
    # Dreimal je 50 %, mindestens einmal: 1 - 0.5^3.
    assert drops[20].chance == pytest.approx(0.875)


def test_two_ways_to_the_same_item_combine():
    drops = resolve({1: [_row(10, 50.0), _row(60, 50.0, ref=-60)]}, {60: [_row(10, 100.0)]}, 1)
    assert drops[10].chance == pytest.approx(0.75)


def test_reference_loops_stop():
    references = {5: [_row(5, 100.0, ref=-5)]}
    assert resolve({1: [_row(5, 100.0, ref=-5)]}, references, 1) == {}


DUMP = """CREATE TABLE `creature_template` (
  `Entry` mediumint,
  `Name` char(100),
  `LootId` mediumint,
  `PickpocketLootId` mediumint,
  `SkinningLootId` mediumint,
  PRIMARY KEY (`Entry`)
) ENGINE=MyISAM;
INSERT INTO `creature_template` VALUES (12057,'Garr',12057,0,0);
CREATE TABLE `gameobject_template` (
  `entry` mediumint,
  `type` tinyint,
  `name` varchar(100),
  `data1` int,
  PRIMARY KEY (`entry`)
) ENGINE=MyISAM;
INSERT INTO `gameobject_template` VALUES (1731,3,'Copper Vein',1502),(99,5,'Sign',7);
CREATE TABLE `item_template` (
  `entry` mediumint,
  `name` varchar(255),
  `DisenchantID` mediumint,
  PRIMARY KEY (`entry`)
) ENGINE=MyISAM;
INSERT INTO `item_template` VALUES (18564,'Bindings of the Windseeker',0),(2770,'Copper Ore',0),(6087,'Chausses of Westfall',41),(10940,'Strange Dust',0);
"""
LOOT_COLUMNS = """  `entry` mediumint,
  `item` mediumint,
  `ChanceOrQuestChance` float,
  `groupid` tinyint,
  `mincountOrRef` mediumint,
  `maxcount` tinyint,
  `condition_id` mediumint,
  `comments` varchar(300),
  PRIMARY KEY (`entry`,`item`)
) ENGINE=MyISAM;
"""


def _loot_table(name, values=""):
    insert = f"INSERT INTO `{name}` VALUES {values};\n" if values else ""
    return f"CREATE TABLE `{name}` (\n{LOOT_COLUMNS}{insert}"


def test_rows_from_a_small_dump():
    text = DUMP + _loot_table("creature_loot_template", "(12057,18564,4,0,1,1,0,'Bindings'),(12057,1,0.00001,0,1,1,0,'x')")
    text += _loot_table("gameobject_loot_template", "(1502,2770,100,0,1,3,0,'Copper Ore')")
    for name in ("item_loot_template", "pickpocketing_loot_template", "skinning_loot_template",
                 "reference_loot_template", "disenchant_loot_template", "fishing_loot_template"):
        text += _loot_table(name)
    columns, rows = read_dump(text.splitlines(keepends=True))
    result = sorted(build_rows(columns, rows))
    assert result == [
        (2770, "Copper Ore", "object", 1731, "Copper Vein", 100.0, False, False, 1, 3),
        (18564, "Bindings of the Windseeker", "npc", 12057, "Garr", 4.0, False, False, 1, 1),
    ]


def test_disenchant_and_fishing_sources():
    text = DUMP + _loot_table("disenchant_loot_template", "(41,10940,100,0,1,2,0,'Dust')")
    text += _loot_table("fishing_loot_template", "(12,2770,50,0,1,1,0,'x')")
    for name in ("creature_loot_template", "gameobject_loot_template", "item_loot_template",
                 "pickpocketing_loot_template", "skinning_loot_template", "reference_loot_template"):
        text += _loot_table(name)
    columns, rows = read_dump(text.splitlines(keepends=True))
    result = sorted(build_rows(columns, rows, {12: "Elwynn Forest"}))
    assert (2770, "Copper Ore", "fishing", 12, "Elwynn Forest", 50.0, False, False, 1, 1) in result
    assert (10940, "Strange Dust", "disenchant", 6087, "Chausses of Westfall", 100.0, False, False, 1, 2) in result

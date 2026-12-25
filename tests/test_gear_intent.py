import pytest

from wowbot.gear_intent import gear_query
from wowbot.kg_queries import GraphResult
from wowbot.llm import GraphQuery

LAST = GraphResult("instance_gear", {"zone": "Blackrock Depths", "class": "warrior", "level": 58, "slot": "chest",
                                     "groups": [], "found": True})


@pytest.mark.parametrize(("question", "places", "player_class", "level", "slot"), [
    ("Welches Gear bekommt ein Krieger in BRD?", ["BRD"], "warrior", None, "any"),
    ("Warri Gear BRD", ["BRD"], "warrior", None, "any"),
    ("Was droppt in Stratholme für einen Pala auf Stufe 58?", ["Stratholme"], "paladin", 58, "any"),
    ("Welche Brust gibt es für Hexer in Scholomance?", ["Scholomance"], "warlock", None, "chest"),
    ("Gear for a level 55 mage in BRD", ["BRD"], "mage", 55, "any"),
    ("Dudu Ausrüstung in LBRS", ["LBRS"], "druid", None, "any"),
    ("Schami Loot in ZG", ["ZG"], "shaman", None, "any"),
    ("Hunter gear in Maraudon", ["Maraudon"], "hunter", None, "any"),
    ("Rogue loot Scholo lvl 57", ["Scholo"], "rogue", 57, "any"),
    ("Priest gear in Strat", ["Strat"], "priest", None, "any"),
    ("Welche Plattenteile für Krieger in BRD?", ["BRD"], "warrior", None, "any"),
    ("Welches Schmuckstück für einen Jäger in BRD?", ["BRD"], "hunter", None, "trinket"),
])
def test_class_place_and_gear_word_pick_instance_gear(question, places, player_class, level, slot):
    query, zones = gear_query(question, places)
    assert query == GraphQuery(pattern="instance_gear", player_class=player_class, player_level=level, slot=slot)
    assert zones == places


@pytest.mark.parametrize(("question", "places"), [
    ("Welche Werte hat der Helm der Macht?", []),
    ("Zeig mir 5 Quests auf Stufe 30 in Ashenvale", ["Ashenvale"]),
    ("Gibt es ein seltenes Pet für den Jäger in Winterspring?", ["Winterspring"]),
    ("Was sind seine Stats wie Angriffsgeschwindigkeit", []),
    ("Was wäre ein gutes Trinket für einen lvl 55 Warrior?", []),
    ("Wo farme ich Stoff als Magier in Winterspring?", ["Winterspring"]),
    ("Gear für Krieger und Magier in BRD", ["BRD"]),
    ("Welches Gear gibt es in BRD?", ["BRD"]),
    ("Gear für Krieger in BRD oder Strat", ["BRD", "Strat"]),
])
def test_other_questions_are_no_gear_match(question, places):
    assert gear_query(question, places) is None


def test_class_only_followup_takes_zone_level_and_slot_from_the_last_gear_run():
    query, zones = gear_query("und für einen Magier?", [], LAST)
    assert query == GraphQuery(pattern="instance_gear", player_class="mage", player_level=58, slot="chest")
    assert zones == ["Blackrock Depths"]
    query, _ = gear_query("Und für einen Magier auf Stufe 50 die Hände?", [], LAST)
    assert (query.player_level, query.slot) == (50, "hands")


def test_followup_needs_a_gear_run_and_stays_short_without_gear_words():
    assert gear_query("und für einen Magier?", [], None) is None
    other = GraphResult("zone_quests", {"zone": "Ashenvale", "quests": [], "found": True})
    assert gear_query("und für einen Magier?", [], other) is None
    assert gear_query("Welche Quests gibt es für einen Magier dort?", [], LAST) is None

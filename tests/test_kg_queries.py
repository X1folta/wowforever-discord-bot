import asyncio

import pytest

from wowbot.kg_queries import (
    MAX_CHAIN_DEPTH, InvalidGraphQuery, check_query, execute, order_chain,
)
from wowbot.llm import GraphQuery


class FakeFetch:
    """Antwortet pro benannter Abfrage mit festen Zeilen und merkt sich jeden Aufruf."""

    def __init__(self, **answers):
        self.answers = answers
        self.calls = []

    async def __call__(self, name, params):
        self.calls.append((name, params))
        answer = self.answers.get(name, [])
        return answer(params) if callable(answer) else answer


def run(query: GraphQuery, fetch: FakeFetch, zones=()):
    return asyncio.run(execute(check_query(query, list(zones)), fetch))


def found(id_, name, exact=True, score=1.0, de=None):
    return {"id": id_, "type": id_.split(":")[0], "name_en": name, "name_de": de, "exact": exact, "score": score}


def chain_row(quest, depth, level=10, cycle=False, source="questie"):
    return {"quest": quest, "depth": depth, "src": "x", "rel": "requires_quest", "dst": quest, "source": source,
            "trust": "game_data", "props": {"mode": "any"}, "is_cycle": cycle, "name_en": quest, "name_de": None,
            "level": level}


@pytest.mark.parametrize("query, zones", [
    (GraphQuery(pattern="quest_chain", entity="X", max_depth=MAX_CHAIN_DEPTH + 1), []),
    (GraphQuery(pattern="quest_chain", entity="X", max_depth=0), []),
    (GraphQuery(pattern="quest_chain", entity="  "), []),
    (GraphQuery(pattern="zone_quests", level_min=30, level_max=20), ["Ashenvale"]),
    (GraphQuery(pattern="zone_quests", level_min=0), ["Ashenvale"]),
    (GraphQuery(pattern="zone_quests", level_max=61), ["Ashenvale"]),
    (GraphQuery(pattern="zone_quests"), []),
    (GraphQuery(pattern="zone_quests"), ["Ashenvale", "Westfall"]),
    (GraphQuery(pattern="entity_details", entity="x" * 101), []),
])
def test_invalid_graph_params_rejected(query, zones):
    fetch = FakeFetch()
    with pytest.raises(InvalidGraphQuery):
        run(query, fetch, zones)
    assert fetch.calls == []


def test_unknown_entity_rejected_before_any_pattern_query():
    fetch = FakeFetch(resolve=[found("npc:1", "Other", exact=False, score=0.3)])
    with pytest.raises(InvalidGraphQuery):
        run(GraphQuery(pattern="compare_to_family", entity="Nobody"), fetch)
    assert [name for name, _ in fetch.calls] == ["resolve"]


def test_resolve_limits_types_per_pattern():
    fetch = FakeFetch(resolve=[found("quest:1", "Q")])
    run(GraphQuery(pattern="quest_chain", entity="Q", entity_type="npc"), fetch)
    assert fetch.calls[0][1]["types"] == ["quest"]


def test_quest_chain_order_and_depth_limit():
    rows = [chain_row("quest:3", 1), chain_row("quest:2", 2), chain_row("quest:1", 3), chain_row("quest:0", 4)]
    chain = order_chain(rows, depth=3)
    assert [q["id"] for q in chain["quests"]] == ["quest:1", "quest:2", "quest:3"]
    assert chain["truncated"] is True and chain["cycle"] is False
    fetch = FakeFetch(resolve=[found("quest:4", "Q")], chain=rows)
    result = run(GraphQuery(pattern="quest_chain", entity="Q", max_depth=3), fetch)
    assert fetch.calls[1] == ("chain", {"start": "quest:4", "depth": 3})
    assert [q["id"] for q in result.data["before"]] == ["quest:1", "quest:2", "quest:3"]
    assert result.data["truncated"] is True


def test_quest_chain_handles_cycle():
    rows = [chain_row("quest:2", 1), chain_row("quest:1", 2), chain_row("quest:2", 3, cycle=True)]
    chain = order_chain(rows, depth=15)
    assert chain["cycle"] is True and [q["id"] for q in chain["quests"]] == ["quest:1", "quest:2"]


def test_quest_chain_picks_the_longest_of_same_named_quests():
    chains = {"quest:10": [chain_row("quest:9", 1)], "quest:11": [chain_row("quest:10", 1), chain_row("quest:9", 2)]}
    fetch = FakeFetch(resolve=[found("quest:10", "Same"), found("quest:11", "Same")],
                      chain=lambda params: chains[params["start"]])
    result = run(GraphQuery(pattern="quest_chain", entity="Same"), fetch)
    assert result.data["quest"]["id"] == "quest:11"


def farm_row(kind, zone, npc, chance, spawns, expected=None, pos=1, per_kill=None, via="npc", source="cmangos",
             attackable_by="both"):
    return {"attackable_by": attackable_by, "kind": kind, "reagent": "item:2589", "zone": zone, "zone_en": zone.title(), "zone_de": None,
            "zone_expected": expected, "zone_pos": pos, "npc": npc, "name_en": npc.title(), "name_de": None,
            "chance": chance, "per_kill": chance / 100 if per_kill is None else per_kill, "via": via,
            "spawns": spawns, "source": source, "trust": "game_data", "spawn_source": "questie"}


MATERIAL_BASE = dict(
    resolve=[found("item:1", "Heavy Linen Bandage")],
    recipes_for=[{"spell": "spell:5", "name_en": "Heavy Linen Bandage", "name_de": None, "props": {},
                  "source": "client", "trust": "game_data"}],
    reagents=[{"spell": "spell:5", "item": "item:2589", "name_en": "Linen Cloth", "name_de": "Leinenstoff",
               "count": 2, "source": "client", "trust": "game_data"}],
    material_sources=[{"reagent": "item:2589", "way": "vendor", "source_id": "npc:9", "name_en": "Vendor",
                       "name_de": None, "source": "questie", "trust": "game_data", "chance": None,
                       "zone_en": "Elwynn Forest", "zone_de": None}],
)


def test_material_sources_include_drop_chance():
    rows = [farm_row("zone", "zone:40", "npc:7", 31.5, 12, expected=3.78)]
    result = run(GraphQuery(pattern="material_sources", entity="Heavy Linen Bandage"),
                 FakeFetch(**MATERIAL_BASE, farm_spots=rows))
    reagent = result.data["recipes"][0]["reagents"][0]
    assert reagent["count"] == 2
    assert reagent["farm_zones"][0]["mobs"][0]["chance_percent"] == 31.5
    assert reagent["obtain"][0]["way"] == "vendor"
    assert result.edge_sources == {"client": 2, "questie": 2, "cmangos": 1}
    assert "classic" in result.notes


def test_farm_zones_ranked_by_expected_yield():
    rows = [
        farm_row("zone", "zone:40", "npc:7", 20.0, 10, expected=2.0, pos=1),
        farm_row("zone", "zone:40", "npc:8", 5.0, 4, expected=2.0, pos=1),
        farm_row("zone", "zone:12", "npc:3", 50.0, 3, expected=1.5, pos=2),
        farm_row("single", "zone:12", "npc:99", 100.0, 1),
    ]
    fetch = FakeFetch(**MATERIAL_BASE, farm_spots=rows)
    result = run(GraphQuery(pattern="material_sources", entity="Heavy Linen Bandage"), fetch)
    reagent = result.data["recipes"][0]["reagents"][0]
    zones = reagent["farm_zones"]
    assert [z["zone_id"] for z in zones] == ["zone:40", "zone:12"]
    assert zones[0]["expected_per_round"] == 2.0
    assert [m["id"] for m in zones[0]["mobs"]] == ["npc:7", "npc:8"]
    assert zones[0]["mobs"][0] == {"id": "npc:7", "name_en": "Npc:7", "name_de": None, "chance_percent": 20.0,
                                   "per_kill": 0.2, "via": "npc", "spawns": 10, "attackable_by": "both",
                                   "sources": ["cmangos", "questie"]}
    assert reagent["single_npcs"] == [{"id": "npc:99", "name_en": "Npc:99", "name_de": None, "chance_percent": 100.0,
                                       "via": "npc", "zone_en": "Zone:12", "zone_de": None, "attackable_by": "both",
                                       "sources": ["cmangos", "questie"]}]
    params = fetch.calls[-1][1]
    assert params["items"] == ["item:2589"] and params["single_min_chance"] == 25.0 and params["faction"] == "any"
    fetch = FakeFetch(**MATERIAL_BASE, farm_spots=rows)
    run(GraphQuery(pattern="material_sources", entity="Heavy Linen Bandage", faction="horde"), fetch)
    assert fetch.calls[-1][1]["faction"] == "horde"


def test_material_sources_without_recipe_is_empty():
    fetch = FakeFetch(resolve=[found("item:1", "Linen Cloth")], recipes_for=[])
    assert run(GraphQuery(pattern="material_sources", entity="Linen Cloth"), fetch).empty


LINEN_VENDOR = {"reagent": "item:2589", "way": "vendor", "source_id": "npc:9", "name_en": "Vendor", "name_de": None,
                "source": "questie", "trust": "game_data", "chance": None, "zone_en": "Elwynn Forest", "zone_de": None}


def test_item_sources_farm_the_item_itself():
    rows = [farm_row("zone", "zone:17", "npc:7", 38.5, 70, expected=591.4),
            farm_row("single", "zone:1", "npc:1245", 100.0, 1, attackable_by="horde")]
    fetch = FakeFetch(resolve=[found("item:2589", "Linen Cloth", de="Leinenstoff")],
                      material_sources=[LINEN_VENDOR], farm_spots=rows)
    result = run(GraphQuery(pattern="item_sources", entity="Leinenstoff", entity_type="npc", faction="horde"), fetch)
    # Kein Rezept nötig: Das Item selbst ist das Material.
    assert [name for name, _ in fetch.calls] == ["resolve", "material_sources", "farm_spots"]
    assert fetch.calls[0][1]["types"] == ["item"]
    assert fetch.calls[1][1]["items"] == ["item:2589"] and fetch.calls[2][1]["items"] == ["item:2589"]
    assert fetch.calls[2][1]["faction"] == "horde"
    data = result.data
    assert data["item"] == {"id": "item:2589", "name_en": "Linen Cloth", "name_de": "Leinenstoff"}
    assert data["farm_zones"][0]["expected_per_round"] == 591.4
    assert data["farm_zones"][0]["mobs"][0]["chance_percent"] == 38.5
    assert data["single_npcs"][0]["id"] == "npc:1245" and data["single_npcs"][0]["attackable_by"] == "horde"
    assert data["obtain"][0]["way"] == "vendor"
    assert not result.empty and "classic" in result.notes
    assert result.edge_sources == {"questie": 3, "cmangos": 2}


def test_item_sources_without_any_source_is_empty():
    fetch = FakeFetch(resolve=[found("item:9", "Quest Item")])
    result = run(GraphQuery(pattern="item_sources", entity="Quest Item"), fetch)
    assert result.empty and result.data["item"]["id"] == "item:9"


def test_zone_quests_filters_level_and_reward():
    rows = [{"id": "quest:1", "name_en": "A", "name_de": None, "level": 22, "required_level": 18, "source": "questie",
             "trust": "game_data", "rewards": [{"id": "item:9", "name_en": "Sword", "name_de": None, "source": "questie"}]}]
    fetch = FakeFetch(zone_ids=[{"id": "zone:331"}], zone_quests=rows)
    query = GraphQuery(pattern="zone_quests", level_min=20, level_max=25, reward="item")
    result = run(query, fetch, ["Ashenvale"])
    assert fetch.calls[0] == ("zone_ids", {"zones": ["Ashenvale"]})
    assert fetch.calls[1][1] == {"zone_ids": [331], "level_min": 20, "level_max": 25, "with_item": True, "limit": 51}
    assert result.data["quests"] == rows and result.edge_sources == {"questie": 1}
    # Ohne Angaben gilt der ganze Stufenbereich und jede Belohnung.
    run(GraphQuery(pattern="zone_quests"), fetch, ["Ashenvale"])
    assert fetch.calls[3][1]["level_min"] == 1 and fetch.calls[3][1]["level_max"] == 60
    assert fetch.calls[3][1]["with_item"] is False


def _stats(speed, damage, armor=3000, health=3000):
    return {"attack_speed_s": speed, "damage_min": damage, "damage_max": damage + 100, "armor": armor,
            "health": health, "source": "cmangos", "note": "Classic-Daten, Forever kann abweichen"}


def test_compare_to_family():
    pet = {"id": "npc:10200", "name_en": "Rak'shiri", "name_de": "Rak'shiri", "source": "questie",
           "trust": "game_data", "props": {"min_level": 57, "rank": 4, "pet_stats": _stats(1.5, 347)},
           "family": "family:2", "family_en": "Cat", "family_de": "Katze", "family_source": "cmangos",
           "family_trust": "game_data"}
    members = [{"id": "npc:10200", "level": 57, "stats": _stats(1.5, 347)},
               {"id": "npc:1", "level": 55, "stats": _stats(2.0, 300)},
               {"id": "npc:2", "level": 59, "stats": _stats(2.0, 320)},
               {"id": "npc:3", "level": 10, "stats": _stats(1.2, 20)}]
    fetch = FakeFetch(resolve=[found("npc:10200", "Rak'shiri")], pet=[pet], family_members=members)
    result = run(GraphQuery(pattern="compare_to_family", entity="Rakshiri"), fetch)
    comparison = result.data["comparison"]
    assert comparison["attack_speed_s"]["family"] == {"average": 1.73, "min": 1.2, "max": 2.0, "count": 3}
    assert comparison["attack_speed_s"]["faster_than_share"] == 0.67
    assert comparison["damage_min"]["family_similar_level"] == {"average": 310, "min": 300, "max": 320, "count": 2}
    assert result.data["family"]["name_de"] == "Katze"
    # Questie-Rang 4 ist selten, als Zahl wäre er für Spieler unverständlich.
    assert result.data["pet"]["rank"] == "rare"
    assert {"classic", "wild_family"} <= result.notes
    assert "wild" in result.data["compared_with"]


def test_compare_without_pet_stats_is_empty():
    fetch = FakeFetch(resolve=[found("npc:5", "Hogger")], pet=[])
    assert run(GraphQuery(pattern="compare_to_family", entity="Hogger"), fetch).empty


def test_entity_details_groups_neighbors_with_provenance():
    node = {"id": "npc:10200", "type": "npc", "name_en": "Rak'shiri", "name_de": "Rak'shiri",
            "props": {"pet_stats": _stats(1.5, 347)}, "source": "questie", "updated_at": None, "trust": "game_data"}
    neighbors = [{"dir": "out", "rel": "drops", "other": "item:12202", "type": "item", "name_en": "Tiger Meat",
                  "name_de": "Tigerfleisch", "props": {}, "source": "cmangos", "trust": "game_data",
                  "updated_at": None, "chance": 35.0, "pos": 1, "total": 270}]
    fetch = FakeFetch(resolve=[found("npc:10200", "Rak'shiri")], node=[node], neighbors=neighbors)
    result = run(GraphQuery(pattern="entity_details", entity="Rak'shiri"), fetch)
    assert result.data["relations"]["out:drops"]["total"] == 270
    assert result.data["relations"]["out:drops"]["items"][0]["source"] == "cmangos"
    assert result.edge_sources == {"cmangos": 1}


def test_resolve_prefers_highest_score_without_exact_match():
    fetch = FakeFetch(resolve=[found("npc:1", "Rakshir", exact=False, score=0.7),
                               found("npc:2", "Rakshiri Cub", exact=False, score=0.9)], pet=[])
    result = run(GraphQuery(pattern="compare_to_family", entity="Rakshiri"), fetch)
    assert result.data["entity"]["id"] == "npc:2"

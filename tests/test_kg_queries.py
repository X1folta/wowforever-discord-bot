import asyncio

import pytest

from wowbot.kg_queries import (
    MAIN_TYPE_ITEMS, MAX_CHAIN_DEPTH, OTHER_TYPE_ITEMS, InvalidGraphQuery, check_query, execute, order_chain,
    rank_zones,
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
    (GraphQuery(pattern="instance_gear", player_class="warrior"), []),
    (GraphQuery(pattern="instance_gear", player_class="warrior"), ["Blackrock Depths", "Westfall"]),
    (GraphQuery(pattern="instance_gear", player_class="warrior", player_level=61), ["Blackrock Depths"]),
    (GraphQuery(pattern="instance_gear", player_class="warrior", player_level=0), ["Blackrock Depths"]),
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


def farm_row(kind, zone, npc, chance, spawns, per_100=None, set_spawns=20, levels=(10, 12), per_kill=None, via="npc",
             source="cmangos", attackable_by="both"):
    return {"attackable_by": attackable_by, "kind": kind, "reagent": "item:2589", "zone": zone, "zone_en": zone.title(),
            "zone_de": None, "per_100": per_100, "set_spawns": set_spawns if kind == "zone" else None,
            "level_min": levels[0], "level_max": levels[1], "npc": npc, "name_en": npc.title(), "name_de": None,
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
    rows = [farm_row("zone", "zone:40", "npc:7", 31.5, 20, per_100=31.5)]
    result = run(GraphQuery(pattern="material_sources", entity="Heavy Linen Bandage"),
                 FakeFetch(**MATERIAL_BASE, farm_spots=rows))
    reagent = result.data["recipes"][0]["reagents"][0]
    assert reagent["count"] == 2
    assert reagent["farm_zones"][0]["mobs"][0]["chance_percent"] == 31.5
    assert reagent["obtain"][0]["way"] == "vendor"
    assert result.edge_sources == {"client": 2, "questie": 2, "cmangos": 1}
    assert "classic" in result.notes


def test_farm_zones_ranked_per_100_kills():
    rows = [
        farm_row("zone", "zone:12", "npc:3", 50.0, 20, per_100=50.0),
        farm_row("zone", "zone:40", "npc:7", 20.0, 16, per_100=17.0, levels=(8, 11)),
        farm_row("zone", "zone:40", "npc:8", 5.0, 4, per_100=17.0, levels=(8, 11)),
        farm_row("single", "zone:12", "npc:99", 100.0, 1),
    ]
    fetch = FakeFetch(**MATERIAL_BASE, farm_spots=rows)
    result = run(GraphQuery(pattern="material_sources", entity="Heavy Linen Bandage"), fetch)
    reagent = result.data["recipes"][0]["reagents"][0]
    zones = reagent["farm_zones"]
    assert [z["zone_id"] for z in zones] == ["zone:12", "zone:40"]
    assert [z["rank"] for z in zones] == [1, 2]
    assert (zones[1]["per_100_kills"], zones[1]["spawns"], zones[1]["mob_levels"]) == (17.0, 20, {"min": 8, "max": 11})
    assert "expected_per_round" not in zones[1]
    assert [m["id"] for m in zones[1]["mobs"]] == ["npc:7", "npc:8"]
    assert zones[1]["mobs"][0] == {"id": "npc:7", "name_en": "Npc:7", "name_de": None, "chance_percent": 20.0,
                                   "per_kill": 0.2, "via": "npc", "spawns": 16, "attackable_by": "both",
                                   "sources": ["cmangos", "questie"]}
    assert reagent["single_npcs"] == [{"id": "npc:99", "name_en": "Npc:99", "name_de": None, "chance_percent": 100.0,
                                       "via": "npc", "zone_en": "Zone:12", "zone_de": None, "attackable_by": "both",
                                       "sources": ["cmangos", "questie"]}]
    params = dict(fetch.calls)["farm_spots"]
    assert params["items"] == ["item:2589"] and params["single_min_chance"] == 25.0 and params["faction"] == "any"
    assert params["min_spawns"] == 20
    fetch = FakeFetch(**MATERIAL_BASE, farm_spots=rows)
    run(GraphQuery(pattern="material_sources", entity="Heavy Linen Bandage", faction="horde"), fetch)
    assert dict(fetch.calls)["farm_spots"]["faction"] == "horde"


def test_close_zones_keep_the_yield_order():
    # Mageweave: Hinterland 73,1 mit 27 Spawns stand hinter Teufelswald 70,5 mit 34.
    rows = [farm_row("zone", "zone:361", "npc:1", 70.5, 34, per_100=70.5, set_spawns=34),
            farm_row("zone", "zone:47", "npc:2", 73.1, 27, per_100=73.1, set_spawns=27),
            farm_row("zone", "zone:12", "npc:3", 60.0, 90, per_100=60.0, set_spawns=90)]
    zones = rank_zones(_zones(rows))
    assert [z["zone_id"] for z in zones] == ["zone:47", "zone:361", "zone:12"]


def test_spawns_decide_only_an_exact_tie():
    rows = [farm_row("zone", "zone:17", "npc:1", 79.0, 22, per_100=79.0, set_spawns=22),
            farm_row("zone", "zone:38", "npc:2", 79.0, 60, per_100=79.0, set_spawns=60)]
    assert [z["zone_id"] for z in rank_zones(_zones(rows))] == ["zone:38", "zone:17"]


def test_gap_of_five_percent_keeps_the_yield_order():
    rows = [farm_row("zone", "zone:40", "npc:1", 110.0, 24, per_100=110.0, set_spawns=24),
            farm_row("zone", "zone:17", "npc:2", 78.6, 200, per_100=78.6, set_spawns=200)]
    assert [z["zone_id"] for z in rank_zones(_zones(rows))] == ["zone:40", "zone:17"]


def test_more_spawns_never_lift_a_weaker_zone():
    rows = [farm_row("zone", "zone:1", "npc:1", 100.0, 20, per_100=100.0, set_spawns=20),
            farm_row("zone", "zone:2", "npc:2", 96.0, 30, per_100=96.0, set_spawns=30),
            farm_row("zone", "zone:3", "npc:3", 92.0, 40, per_100=92.0, set_spawns=40)]
    assert [z["zone_id"] for z in rank_zones(_zones(rows))] == ["zone:1", "zone:2", "zone:3"]


def test_only_top_zones_and_mobs_count_as_sources():
    # Weit auseinander, damit keine Zone wegen der Nähe zur dritten mitkommt.
    rows = [farm_row("zone", f"zone:{n}", f"npc:{n}{m}", 50.0 - 10 * n, 20, per_100=50.0 - 10 * n, source="cmangos")
            for n in range(5) for m in range(4)]
    result = run(GraphQuery(pattern="item_sources", entity="Linen Cloth"),
                 FakeFetch(resolve=[found("item:2589", "Linen Cloth")], material_sources=[], farm_spots=rows))
    zones = result.data["farm_zones"]
    assert len(zones) == 3 and all(len(z["mobs"]) == 3 for z in zones)
    assert result.edge_sources == {"cmangos": 9, "questie": 9}


def test_zones_close_to_the_last_shown_come_along():
    # 77 liegt weniger als 5 % unter 80, der dritten Zone, und kommt mit. 70 nicht.
    rows = [farm_row("zone", f"zone:{n}", f"npc:{n}", value, 20, per_100=value)
            for n, value in enumerate((100.0, 90.0, 80.0, 77.0, 70.0))]
    result = run(GraphQuery(pattern="item_sources", entity="Linen Cloth"),
                 FakeFetch(resolve=[found("item:2589", "Linen Cloth")], farm_spots=rows))
    assert [z["zone_id"] for z in result.data["farm_zones"]] == ["zone:0", "zone:1", "zone:2", "zone:3"]
    assert [z["rank"] for z in result.data["farm_zones"]] == [1, 2, 3, 4]


def _zones(rows):
    return [{"zone_id": r["zone"], "per_100_kills": r["per_100"], "spawns": r["set_spawns"]} for r in rows]


def test_material_sources_without_recipe_is_empty():
    fetch = FakeFetch(resolve=[found("item:1", "Linen Cloth")], recipes_for=[])
    assert run(GraphQuery(pattern="material_sources", entity="Linen Cloth"), fetch).empty


LINEN_VENDOR = {"reagent": "item:2589", "way": "vendor", "source_id": "npc:9", "name_en": "Vendor", "name_de": None,
                "source": "questie", "trust": "game_data", "chance": None, "zone_en": "Elwynn Forest", "zone_de": None}


def test_item_sources_farm_the_item_itself():
    rows = [farm_row("zone", "zone:17", "npc:7", 38.5, 70, per_100=38.5, set_spawns=70),
            farm_row("single", "zone:1", "npc:1245", 100.0, 1, attackable_by="horde")]
    fetch = FakeFetch(resolve=[found("item:2589", "Linen Cloth", de="Leinenstoff")],
                      material_sources=[LINEN_VENDOR], farm_spots=rows)
    result = run(GraphQuery(pattern="item_sources", entity="Leinenstoff", entity_type="npc", faction="horde"), fetch)
    # Kein Rezept nötig: Das Item selbst ist das Material.
    assert [name for name, _ in fetch.calls] == ["resolve", "material_sources", "farm_spots", "gather_spots"]
    assert fetch.calls[0][1]["types"] == ["item"]
    assert fetch.calls[1][1]["items"] == ["item:2589"] and fetch.calls[2][1]["items"] == ["item:2589"]
    assert fetch.calls[2][1]["faction"] == "horde"
    data = result.data
    assert data["item"] == {"id": "item:2589", "name_en": "Linen Cloth", "name_de": "Leinenstoff"}
    assert data["farm_zones"][0]["per_100_kills"] == 38.5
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


def gather_row(zone, obj, spawns, zone_points, chance=100.0, name="Mithril Deposit"):
    return {"reagent": "item:3858", "zone": zone, "zone_en": zone.title(), "zone_de": None,
            "spawn_points": zone_points, "object": obj, "name_en": name, "name_de": None, "chance": chance,
            "spawns": spawns, "source": "cmangos", "spawn_source": "questie"}


def test_item_sources_count_spawn_points_of_nodes():
    rows = [gather_row("zone:45", "object:2040", 331, 331),
            gather_row("zone:47", "object:2040", 117, 117),
            gather_row("zone:357", "object:123310", 14, 34, name="Ooze Covered Mithril Deposit"),
            gather_row("zone:357", "object:2040", 20, 34)]
    fetch = FakeFetch(resolve=[found("item:3858", "Mithril Ore", de="Mithrilerz")], gather_spots=rows)
    result = run(GraphQuery(pattern="item_sources", entity="Mithril"), fetch)
    data = result.data
    assert data["found"] and data["farm_zones"] == []
    assert [(z["zone_id"], z["spawn_points"]) for z in data["gather_zones"]] == [
        ("zone:45", 331), ("zone:47", 117), ("zone:357", 34)]
    assert data["gather_zones"][2]["objects"] == [
        {"id": "object:123310", "name_en": "Ooze Covered Mithril Deposit", "name_de": None,
         "chance_percent": 100.0, "spawn_points": 14},
        {"id": "object:2040", "name_en": "Mithril Deposit", "name_de": None, "chance_percent": 100.0,
         "spawn_points": 20}]
    params = dict(fetch.calls)["gather_spots"]
    assert params == {"items": ["item:3858"], "min_chance": 10.0, "min_spawns": 20}
    assert result.edge_sources == {"cmangos": 4, "questie": 4}


def test_spawn_point_zones_close_to_the_last_shown_come_along():
    # Hinterland 117 liegt neben den Verwüsteten Landen 118 auf Platz 5, 90 ist zu weit weg.
    points = (331, 246, 179, 155, 118, 117, 90)
    rows = [gather_row(f"zone:{n}", "object:2040", value, value) for n, value in enumerate(points)]
    fetch = FakeFetch(resolve=[found("item:3858", "Mithril Ore")], gather_spots=rows)
    result = run(GraphQuery(pattern="item_sources", entity="Mithril"), fetch)
    assert [z["spawn_points"] for z in result.data["gather_zones"]] == [331, 246, 179, 155, 118, 117]
    assert "rows" not in result.data["gather_zones"][0]
    assert result.edge_sources == {"cmangos": 6, "questie": 6}


def test_material_sources_reagents_get_spawn_points_too():
    rows = [dict(gather_row("zone:45", "object:2040", 331, 331), reagent="item:2589")]
    result = run(GraphQuery(pattern="material_sources", entity="Heavy Linen Bandage"),
                 FakeFetch(**MATERIAL_BASE, gather_spots=rows))
    assert result.data["recipes"][0]["reagents"][0]["gather_zones"][0]["spawn_points"] == 331


class RecordingPool:
    """Merkt sich die Befehle einer read_only-Sitzung."""

    def __init__(self):
        self.statements = []

    def connection(self):
        pool = self

        class Conn:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            def transaction(self):
                return self

            async def execute(self, statement, params=None):
                pool.statements.append(statement.as_string(None) if hasattr(statement, "as_string") else statement)

        return Conn()


def test_read_only_can_read_the_shadow_graph_first():
    from wowbot.kg_queries import read_only

    async def session(**kwargs):
        pool = RecordingPool()
        async with read_only(pool, **kwargs):
            pass
        return [s for s in pool.statements if "search_path" in s]

    assert asyncio.run(session()) == ['SET LOCAL search_path = "bot_read", "public"']
    shadow = asyncio.run(session(search_path=("bot_next", "bot_read", "public")))
    assert shadow == ['SET LOCAL search_path = "bot_next", "bot_read", "public"']


WARRIOR = [{"armor_type": "cloth", "from_level": 1}, {"armor_type": "mail", "from_level": 1},
           {"armor_type": "shield", "from_level": 1}, {"armor_type": "plate", "from_level": 40}]


def gear_row(item_id, armor_type, slot, chance=20.0, **stats):
    return {"item_id": item_id, "name_en": f"Item {item_id}", "name_de": None, "slot": slot,
            "armor_type": armor_type, "quality": "rare", "item_level": 55, "required_level": 50,
            "source_id": 9, "source_name_en": "Boss", "source_name_de": None, "rank": "boss",
            "chance_percent": chance, "conditional": False, "set_name_en": None, "set_name_de": None,
            **{key: stats.get(key, 0) for key in ("armor", "strength", "agility", "stamina", "intellect", "spirit",
                                                   "fire_res", "nature_res", "frost_res", "shadow_res",
                                                   "arcane_res")}}


def gear(rows, **query):
    fetch = FakeFetch(class_armor=WARRIOR, instance_gear=rows)
    return run(GraphQuery(pattern="instance_gear", **query), fetch, ["Blackrock Depths"]), fetch


def test_instance_gear_main_type_first_and_marks_other_types():
    rows = [gear_row(1, "cloth", "back"), gear_row(2, "mail", "chest"), gear_row(3, "plate", "chest", armor=500),
            gear_row(4, "shield", "shield"), gear_row(5, None, "finger"), gear_row(6, "cloth", "chest"),
            gear_row(7, "plate", "wrist", chance=0.5)]
    result, fetch = gear(rows, player_class="warrior")
    groups = result.data["groups"]
    assert [group["group"] for group in groups] == ["plate", "mail", "cloth", "shield", "accessories"]
    deviations = {item["id"]: item["deviates_from"] for group in groups for item in group["items"]}
    # Umhang, Schild und Schmuck weichen nie ab.
    assert deviations == {"item:3": None, "item:2": "plate", "item:6": "plate", "item:4": None, "item:1": None,
                          "item:5": None}
    assert groups[0]["items"][0]["stats"] == {"armor": 500}
    assert result.data["below_min_chance"] == 1 and result.data["level"] == 60
    params = dict(fetch.calls)["instance_gear"]
    assert params["zone"] == "Blackrock Depths" and params["armor_types"] == ["cloth", "mail", "shield", "plate"]
    assert result.notes == {"classic"} and result.edge_sources == {"cmangos": 6, "questie": 6}


def test_instance_gear_limits_items_per_group_and_keeps_total():
    rows = [gear_row(n, "plate", "chest") for n in range(12)] + [gear_row(100 + n, "mail", "legs") for n in range(7)]
    groups = gear(rows, player_class="warrior")[0].data["groups"]
    assert [(len(group["items"]), group["total"]) for group in groups] == [(MAIN_TYPE_ITEMS, 12),
                                                                           (OTHER_TYPE_ITEMS, 7)]


def test_instance_gear_before_plate_level_uses_mail():
    result, fetch = gear([gear_row(2, "mail", "chest")], player_class="warrior", player_level=39)
    assert result.data["main_type"] == "mail" and "plate" not in dict(fetch.calls)["instance_gear"]["armor_types"]
    assert result.data["groups"][0]["items"][0]["deviates_from"] is None


def test_instance_gear_without_class_has_no_main_type():
    result, fetch = gear([gear_row(2, "mail", "chest"), gear_row(3, "plate", "chest")])
    assert [name for name, _ in fetch.calls] == ["instance_gear"]
    assert result.data["main_type"] is None
    assert [group["group"] for group in result.data["groups"]] == ["plate", "mail"]
    assert all(item["deviates_from"] is None for group in result.data["groups"] for item in group["items"])


def test_instance_gear_without_drops_is_empty():
    result, _ = gear([gear_row(7, "plate", "wrist", chance=0.5)], player_class="warrior")
    assert result.empty and result.edge_sources == {} and result.data["below_min_chance"] == 1


def test_instance_gear_without_armor_data_is_rejected():
    fetch = FakeFetch(class_armor=[])
    with pytest.raises(InvalidGraphQuery):
        run(GraphQuery(pattern="instance_gear", player_class="warrior"), fetch, ["Blackrock Depths"])

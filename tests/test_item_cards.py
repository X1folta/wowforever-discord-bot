from test_graph import hit

from wowbot.item_cards import MAX_ITEM_CARDS, ItemDrop, allowed_items, card_from_row, chosen_items

ENTRY = {"id": "item:22205", "chance_percent": 1.83, "deviates_from": "plate",
         "dropped_by": {"id": "npc:9476", "name_en": "Watchman Doomgrip", "name_de": "Wächter Untergangsgriff"}}


def row(**values):
    base = {"id": 22205, "name_en": "Black Steel Bindings", "name_de": "Schwarzstahlbindungen", "quality": "rare",
            "slot": "wrist", "armor_type": "plate", "weapon_type": None, "item_level": 57, "required_level": 52,
            "has_stats": True, "dmg_min": 0, "dmg_max": 0, "speed_s": 0, "dps": None, "armor": 261, "strength": 10,
            "agility": 7, "stamina": 10, "intellect": 0, "spirit": 0, "fire_res": 0, "nature_res": 0,
            "frost_res": 0, "shadow_res": 0, "arcane_res": 0, "set_name_en": None, "set_name_de": None, "url": None}
    return base | values


def test_allowed_items_come_from_graph_sql_and_cited_hits():
    graph = {"groups": [{"items": [ENTRY]}], "zone": "Blackrock Depths", "dropped_by": {"id": "npc:1"}}
    allowed = allowed_items(graph, [{"item_id": 11, "name_en": "x"}, {"npc_id": 12}],
                            [hit(kind="item"), hit(kind="quest")])
    assert allowed == {22205: ENTRY, 11: {}, 2: {}}


def test_chosen_items_keep_order_and_drop_unknown_ids():
    allowed = {1: {}, 2: {}, 3: {}}
    assert chosen_items(["item:3", "item:9", "npc:1", "item:1", "item:3", "kaputt", "item:x"], allowed) == [3, 1]
    many = {n: {} for n in range(20)}
    assert len(chosen_items([f"item:{n}" for n in range(20)], many)) == MAX_ITEM_CARDS


def test_card_values_come_from_the_row_and_the_graph_entry():
    card = card_from_row(row(), "de", ENTRY)
    assert card.name == "Schwarzstahlbindungen" and card.item_level == 57 and card.required_level == 52
    assert card.stats == {"armor": 261, "strength": 10, "agility": 7, "stamina": 10}
    assert card.stats_source == "cmangos" and card.damage is None
    assert card.drop == ItemDrop("Wächter Untergangsgriff", 1.83) and card.deviates_from == "plate"
    english = card_from_row(row(), "en", ENTRY)
    assert english.name == "Black Steel Bindings" and english.drop.npc == "Watchman Doomgrip"


def test_card_without_cmangos_values_has_no_stats_or_drop():
    card = card_from_row(row(has_stats=False, armor=None, strength=None), "de", {})
    assert card.stats == {} and card.stats_source is None and card.drop is None and card.deviates_from is None


def test_weapon_card_has_damage_and_dps():
    card = card_from_row(row(slot="two_hand", armor_type=None, weapon_type="sword_2h", armor=0, dmg_min=100,
                             dmg_max=150, speed_s=3.5, dps=35.7), "en", {})
    assert card.damage == (100, 150, 3.5) and card.dps == 35.7

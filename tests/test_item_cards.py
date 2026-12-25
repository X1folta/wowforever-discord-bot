from test_graph import hit

from wowbot.item_cards import MAX_ITEM_CARDS, ItemDrop, allowed_items, card_from_row, chosen_items

ENTRY = {"id": "item:22205", "chance_percent": 1.83, "deviates_from": "plate",
         "dropped_by": {"id": "npc:9476", "name_en": "Watchman Doomgrip", "name_de": "Wächter Untergangsgriff"}}


def row(**values):
    base = {"id": 22205, "name_en": "Black Steel Bindings", "name_de": "Schwarzstahlbindungen", "quality": "rare",
            "slot": "wrist", "armor_type": "plate", "weapon_type": None, "item_level": 57, "required_level": 52,
            "url": None}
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


def test_items_named_in_the_answer_come_first_when_ids_exceed_the_cards():
    allowed = {n: {"name_de": f"Teil {n:02}", "name_en": f"Piece {n:02}"} for n in range(20)}
    chosen = chosen_items([f"item:{n}" for n in range(20)], allowed, "**Teil 15** und **Piece 03**")
    assert 3 in chosen and 15 in chosen and len(chosen) == MAX_ITEM_CARDS and chosen == sorted(chosen)


def test_every_armor_type_keeps_a_card_when_ids_exceed_the_cards():
    allowed = {n: {"armor_type": "plate"} for n in range(12)} | {20: {"armor_type": "mail"}, 21: {}}
    chosen = chosen_items([f"item:{n}" for n in [*range(12), 20, 21]], allowed)
    assert 20 in chosen and 21 in chosen and len(chosen) == MAX_ITEM_CARDS and chosen[:8] == list(range(8))


def test_card_facts_come_from_the_row_and_the_graph_entry():
    card = card_from_row(row(), "de", ENTRY)
    assert card.name == "Schwarzstahlbindungen" and card.item_level == 57 and card.required_level == 52
    # Werte bleiben leer, bis eine Quelle Forever-Werte liefert.
    assert card.stats == {} and card.stats_source is None and card.damage is None and card.dps is None
    assert card.drop == ItemDrop("Wächter Untergangsgriff", 1.83) and card.deviates_from == "plate"
    english = card_from_row(row(), "en", ENTRY)
    assert english.name == "Black Steel Bindings" and english.drop.npc == "Watchman Doomgrip"


def test_card_without_graph_entry_has_no_drop():
    card = card_from_row(row(), "de", {})
    assert card.drop is None and card.deviates_from is None


def test_weapon_card_has_type_but_no_damage():
    card = card_from_row(row(slot="two_hand", armor_type=None, weapon_type="sword_2h"), "en", {})
    assert card.weapon_type == "sword_2h" and card.damage is None and card.dps is None

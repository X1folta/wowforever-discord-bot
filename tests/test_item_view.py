import asyncio
from collections import Counter
from unittest.mock import AsyncMock

import discord
from discord import ui

from wowbot.bot.item_view import MAX_COMPONENTS, MAX_TEXT, QUALITY_COLORS, card_text, card_views
from wowbot.bot.main import rare_world_drops, send_item_cards
from wowbot.item_cards import ItemCard, ItemDrop
from wowbot.kg_queries import GraphResult


def card(**values):
    base = {"id": 11726, "name": "Wilde Gladiatorenkette", "quality": "epic", "slot": "chest", "armor_type": "mail",
            "weapon_type": None, "item_level": 57, "required_level": 52,
            "url": "https://warcraft.wiki.gg/wiki/Savage_Gladiator_Chain",
            "drop": ItemDrop("Gorosh der Derwisch", 15.0), "deviates_from": "plate"}
    return ItemCard(**(base | values))


def test_card_text_shows_facts_deviation_drop_and_values_line():
    lines = card_text(card(), "de").splitlines()
    assert lines == [
        "**[Wilde Gladiatorenkette](<https://warcraft.wiki.gg/wiki/Savage_Gladiator_Chain>)**",
        "Episch, Brust, Kette",
        "Kette, nicht Platte: tragbar, Wahl nur wegen der Werte",
        "Droppt bei Gorosh der Derwisch: 15 %, Dropchance aus Classic (CMaNGOS)",
        "-# Werte: Forever-Werte folgen, Classic-Daten weichen ab",
    ]
    english = card_text(card(drop=ItemDrop("Gorosh the Dervish", 1.83)), "en").splitlines()
    assert english[2] == "Mail, not plate: wearable, pick it only for its stats"
    assert english[3] == "Drops from Gorosh the Dervish: 1.83 %, drop chance from Classic (CMaNGOS)"


def test_card_text_never_shows_values_even_if_the_model_had_some():
    # Selbst vorbereitete Werte im Modell erscheinen nicht, bis eine Forever-Quelle sie liefert.
    text = card_text(card(stats={"strength": 99}, stats_source="cmangos", drop=None, deviates_from=None), "de")
    assert "99" not in text and "Stärke" not in text and "Droppt" not in text and "nicht Platte" not in text
    assert card_text(card(drop=ItemDrop("X", 0.5)), "de").splitlines()[3] == (
        "Droppt bei X: 0,5 %, Dropchance aus Classic (CMaNGOS)")


def test_shield_shows_its_type_once_and_markdown_is_escaped():
    text = card_text(card(name="Schild *Test*", quality="rare", slot="shield", armor_type="shield",
                          deviates_from=None, drop=None, url=None), "de")
    assert text.splitlines()[:2] == [r"**Schild \*Test\***", "Rar, Schild"]


def test_card_views_use_quality_colour():
    container = card_views([card()], "de")[0].children[0]
    assert isinstance(container, ui.Container) and container.accent_colour == QUALITY_COLORS["epic"]
    assert isinstance(container.children[0], ui.TextDisplay)
    assert card_views([card(quality=None)], "de")[0].children[0].accent_colour is None


def test_card_views_split_at_discord_limits_and_end_with_rare_drops():
    assert len(card_views([card(id=n) for n in range(10)], "de", rare_drops=239)) == 1
    views = card_views([card(id=n, name="x" * 800) for n in range(10)], "de", rare_drops=239)
    assert len(views) > 1
    for view in views:
        assert view.total_children_count <= MAX_COMPONENTS and view.content_length() <= MAX_TEXT
    assert views[-1].children[-1].content == "-# Dazu 239 Weltdrops unter 1 %"
    long_name = card(name="x" * 1500)
    assert all(view.content_length() <= MAX_TEXT for view in card_views([long_name] * 3, "de"))
    assert card_views([], "de", rare_drops=5) == []


GEAR = GraphResult("instance_gear", {"below_min_chance": 239, "groups": []}, Counter())


def test_rare_world_drops_only_for_gear_cards_with_drops():
    assert rare_world_drops({"graph_result": GEAR, "item_cards": [card()]}) == 239
    assert rare_world_drops({"graph_result": GEAR, "item_cards": [card(drop=None)]}) == 0
    assert rare_world_drops({"graph_result": GraphResult("zone_quests", {}, Counter()), "item_cards": [card()]}) == 0
    assert rare_world_drops({"graph_result": None, "item_cards": [card()]}) == 0


def test_send_item_cards_sends_views_only_and_survives_http_errors():
    send = AsyncMock()
    asyncio.run(send_item_cards(send, {"item_cards": [card()], "language": "de", "graph_result": GEAR}))
    (args, kwargs), = send.call_args_list
    assert args == () and list(kwargs) == ["view"] and isinstance(kwargs["view"], ui.LayoutView)
    failing = AsyncMock(side_effect=discord.HTTPException(AsyncMock(status=400, reason="x"), "kaputt"))
    asyncio.run(send_item_cards(failing, {"item_cards": [card()], "language": "en"}))
    quiet = AsyncMock()
    asyncio.run(send_item_cards(quiet, {"language": "de"}))
    assert quiet.call_count == 0

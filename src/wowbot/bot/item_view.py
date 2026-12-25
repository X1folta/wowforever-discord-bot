"""Itemkarten als Components V2. Gezeigt wird nur, was aus der Datenbank kommt, keine Itemwerte."""

import discord
from discord import ui

from wowbot.item_cards import ItemCard

# Grenzen von Discord pro Nachricht mit Components V2.
MAX_COMPONENTS = 40
MAX_TEXT = 4000

QUALITY_COLORS = {"poor": 0x9D9D9D, "common": 0xFFFFFF, "uncommon": 0x1EFF00, "rare": 0x0070DD,
                  "epic": 0xA335EE, "legendary": 0xFF8000, "artifact": 0xE6CC80}
QUALITIES = {"poor": ("Schlecht", "Poor"), "common": ("Verbreitet", "Common"), "uncommon": ("Selten", "Uncommon"),
             "rare": ("Rar", "Rare"), "epic": ("Episch", "Epic"), "legendary": ("Legendär", "Legendary"),
             "artifact": ("Artefakt", "Artifact")}
SLOTS = {
    "head": ("Kopf", "Head"), "neck": ("Hals", "Neck"), "shoulder": ("Schulter", "Shoulder"),
    "back": ("Rücken", "Back"), "chest": ("Brust", "Chest"), "shirt": ("Hemd", "Shirt"),
    "tabard": ("Wappenrock", "Tabard"), "wrist": ("Handgelenke", "Wrist"), "hands": ("Hände", "Hands"),
    "waist": ("Taille", "Waist"), "legs": ("Beine", "Legs"), "feet": ("Füsse", "Feet"),
    "finger": ("Finger", "Finger"), "trinket": ("Schmuck", "Trinket"), "shield": ("Schildhand", "Off Hand"),
    "held_in_off_hand": ("In Schildhand", "Held In Off-hand"), "one_hand": ("Einhändig", "One-Hand"),
    "two_hand": ("Zweihändig", "Two-Hand"), "main_hand": ("Waffenhand", "Main Hand"),
    "off_hand": ("Schildhand", "Off Hand"), "ranged": ("Distanz", "Ranged"), "thrown": ("Wurfwaffe", "Thrown"),
    "relic": ("Relikt", "Relic"), "ammo": ("Munition", "Ammo"), "bag": ("Tasche", "Bag"),
}
ARMOR = {"cloth": ("Stoff", "Cloth"), "leather": ("Leder", "Leather"), "mail": ("Kette", "Mail"),
         "plate": ("Platte", "Plate"), "shield": ("Schild", "Shield")}
TEXTS = {
    "de": {"deviates": "{armor}, nicht {main}: tragbar, Wahl nur wegen der Werte",
           "drop": "Droppt bei {npc}: {chance} %, Dropchance aus Classic (CMaNGOS)",
           "values": "-# Werte: Forever-Werte folgen, Classic-Daten weichen ab",
           "rare": "-# Dazu {count} Weltdrops unter 1 %"},
    "en": {"deviates": "{armor}, not {main}: wearable, pick it only for its stats",
           "drop": "Drops from {npc}: {chance} %, drop chance from Classic (CMaNGOS)",
           "values": "-# Stats: Forever stats to follow, Classic data differs",
           "rare": "-# Plus {count} world drops below 1 %"},
}


def _label(table: dict[str, tuple[str, str]], key: str | None, lang: str) -> str | None:
    pair = table.get(key or "")
    return pair[0 if lang == "de" else 1] if pair else None


def _chance(value: float, lang: str) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") if lang == "de" else text


def card_text(card: ItemCard, lang: str) -> str:
    texts = TEXTS[lang]
    armor = _label(ARMOR, card.armor_type, lang)
    # Bei Schilden sagt der Typ schon, wohin das Teil gehört.
    slot = None if card.armor_type == "shield" else _label(SLOTS, card.slot, lang)
    facts = [part for part in (_label(QUALITIES, card.quality, lang), slot, armor) if part]
    name = discord.utils.escape_markdown(card.name)
    lines = [f"**[{name}](<{card.url}>)**" if card.url else f"**{name}**"]
    if facts:
        lines.append(", ".join(facts))
    main = _label(ARMOR, card.deviates_from, lang)
    if main and armor:
        lines.append(texts["deviates"].format(armor=armor, main=main if lang == "de" else main.lower()))
    if card.drop:
        lines.append(texts["drop"].format(npc=discord.utils.escape_markdown(card.drop.npc),
                                          chance=_chance(card.drop.chance_percent, lang)))
    lines.append(texts["values"])
    return "\n".join(lines)


def card_container(card: ItemCard, lang: str) -> ui.Container:
    # Name als Link statt Knopf: zwei Komponenten pro Karte, zehn Karten passen in eine Nachricht.
    return ui.Container(ui.TextDisplay(card_text(card, lang)), accent_colour=QUALITY_COLORS.get(card.quality or ""))


def _size(item: ui.Item) -> tuple[int, int]:
    children = [item, *item.walk_children()] if hasattr(item, "walk_children") else [item]
    return len(children), sum(len(child.content) for child in children if isinstance(child, ui.TextDisplay))


def card_views(cards: list[ItemCard], lang: str, rare_drops: int = 0) -> list[ui.LayoutView]:
    """Verteilt die Karten auf so wenige Nachrichten wie möglich, die Grenzen von Discord gelten je Nachricht."""
    items: list[ui.Item] = [card_container(card, lang) for card in cards]
    if items and rare_drops > 0:
        items.append(ui.TextDisplay(TEXTS[lang]["rare"].format(count=rare_drops)))
    views: list[ui.LayoutView] = []
    count = text = 0
    for item in items:
        size, length = _size(item)
        if not views or count + size > MAX_COMPONENTS or text + length > MAX_TEXT:
            views.append(ui.LayoutView(timeout=None))
            count = text = 0
        views[-1].add_item(item)
        count, text = count + size, text + length
    return views

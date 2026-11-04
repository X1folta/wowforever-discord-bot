"""Findus im laufenden Chat: meist nur ein Emoji und mit langen Pausen, damit er nicht nervt."""

import random
import re

import discord

from wowbot.items import ClientItem
from wowbot.cards import format_money

# Hier soll er nur auf ausdrückliche Ansprache reagieren.
QUIET_CHANNELS = {"das-verlies", "ratssaal", "anschlagbrett", "stadtausrufer", "klassenlehrer"}
REACTION_CHANCE = 0.5
REACTION_PAUSE = 10 * 60
LINE_PAUSE = 60 * 60
POKE_WINDOW = 2 * 60
POKES_UNTIL_ANNOYED = 3

REACTIONS = (
    (re.compile(r"\bwipe[sd]?\b", re.IGNORECASE), "🪦"),
    (re.compile(r"\b(ding|gz|grats)\b", re.IGNORECASE), "🎉"),
    (re.compile(r"\bleeroy\b", re.IGNORECASE), "🍗"),
    (re.compile(r"\bmurlocs?\b", re.IGNORECASE), "🐟"),
    (re.compile(r"\bninja", re.IGNORECASE), "🥷"),
    (re.compile(r"\bnerf", re.IGNORECASE), "😭"),
    (re.compile(r"\b(gold\b|repkosten|reparatur)", re.IGNORECASE), "💰"),
)
LINES = (
    (re.compile(r"\bding\s*60\b", re.IGNORECASE), "Stufe 60! Jetzt fängt die Arbeit erst an, Meister."),
    (re.compile(r"\b(mehr|more)\s+gold\b", re.IGNORECASE), "Dafür fehlt uns das Gold, Meister."),
    (re.compile(r"\b(arbeit,?\s+arbeit|work,?\s+work)\b", re.IGNORECASE), "Arbeit, Arbeit."),
)
POKE_LINES = ("Ja, Meister?", "Zu Befehl?", "Was gibt es zu tun?", "Bereit zur Arbeit.")
ANNOYED_LINES = (
    "Hör auf, mich zu stupsen!",
    "Ich hab auch noch Holz zu hacken.",
    "Hast du nichts Besseres zu tun, Meister?",
    "Noch einmal, und ich gehe zur Horde.",
)

QUALITY_COLORS = {
    0: 0x9D9D9D, 1: 0xFFFFFF, 2: 0x1EFF00, 3: 0x0070DD, 4: 0xA335EE, 5: 0xFF8000, 6: 0xE6CC80, 7: 0x00CCFF,
}
SLOTS = {
    1: ("Kopf", "Head"), 2: ("Hals", "Neck"), 3: ("Schulter", "Shoulder"), 4: ("Hemd", "Shirt"),
    5: ("Brust", "Chest"), 6: ("Taille", "Waist"), 7: ("Beine", "Legs"), 8: ("Füsse", "Feet"),
    9: ("Handgelenke", "Wrist"), 10: ("Hände", "Hands"), 11: ("Finger", "Finger"), 12: ("Schmuck", "Trinket"),
    13: ("Einhändig", "One-Hand"), 14: ("Schildhand", "Off Hand"), 15: ("Distanz", "Ranged"), 16: ("Rücken", "Back"),
    17: ("Zweihändig", "Two-Hand"), 18: ("Tasche", "Bag"), 19: ("Wappenrock", "Tabard"), 20: ("Brust", "Chest"),
    21: ("Waffenhand", "Main Hand"), 22: ("Schildhand", "Off Hand"), 23: ("In Schildhand", "Held In Off-hand"),
    24: ("Munition", "Ammo"), 25: ("Wurfwaffe", "Thrown"), 26: ("Distanz", "Ranged"), 28: ("Relikt", "Relic"),
}
BONDING = {1: ("Beim Aufheben gebunden", "Binds when picked up"), 2: ("Beim Anlegen gebunden", "Binds when equipped"),
           3: ("Bei Benutzung gebunden", "Binds when used"), 4: ("Questgegenstand", "Quest item")}
LABELS = {
    "de": {"level": "Gegenstandsstufe", "required": "Benötigt Stufe", "slot": "Platz", "speed": "Tempo",
           "sell": "Verkaufspreis", "bound": "Bindung", "footer": "Aus dem Forever-Client (wago.tools)"},
    "en": {"level": "Item Level", "required": "Requires Level", "slot": "Slot", "speed": "Speed",
           "sell": "Sell Price", "bound": "Binding", "footer": "From the Forever client (wago.tools)"},
}


def item_embed(item: ClientItem) -> discord.Embed:
    labels, index = LABELS[item.lang], 0 if item.lang == "de" else 1
    embed = discord.Embed(
        title=f"[{item.name}]"[:256],
        url=item.url,
        description=f"*{item.description}*" if item.description else None,
        color=QUALITY_COLORS.get(item.quality),
    )
    fields = [(labels["level"], item.item_level or None), (labels["required"], item.required_level or None)]
    if item.inventory_type in SLOTS:
        fields.append((labels["slot"], SLOTS[item.inventory_type][index]))
    if item.delay_ms:
        fields.append((labels["speed"], f"{item.delay_ms / 1000:.2f}"))
    if item.sell_price:
        fields.append((labels["sell"], format_money(item.sell_price, item.lang)))
    if item.bonding in BONDING:
        fields.append((labels["bound"], BONDING[item.bonding][index]))
    for label, value in fields:
        if value:
            embed.add_field(name=label, value=str(value), inline=True)
    embed.set_footer(text=labels["footer"])
    return embed


class ChatReactor:
    """Merkt sich nur im Speicher, wann er zuletzt etwas gesagt hat. Ein Neustart setzt das zurück."""

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.last_reaction: dict[int, float] = {}
        self.last_line: dict[int, float] = {}
        self.pokes: dict[int, list[float]] = {}

    def line(self, channel_id: int, channel_name: str, text: str, now: float) -> str | None:
        if channel_name in QUIET_CHANNELS or now - self.last_line.get(channel_id, -LINE_PAUSE) < LINE_PAUSE:
            return None
        for pattern, line in LINES:
            if pattern.search(text):
                self.last_line[channel_id] = now
                return line
        return None

    def reaction(self, channel_id: int, channel_name: str, text: str, now: float) -> str | None:
        if channel_name in QUIET_CHANNELS or now - self.last_reaction.get(channel_id, -REACTION_PAUSE) < REACTION_PAUSE:
            return None
        for pattern, emoji in REACTIONS:
            if pattern.search(text):
                if self.rng.random() >= REACTION_CHANCE:
                    return None
                self.last_reaction[channel_id] = now
                return emoji
        return None

    def poke(self, user_id: int, now: float) -> str:
        # Wie in Warcraft 3: Wer zu oft klickt, bekommt die genervten Sprüche.
        recent = [moment for moment in self.pokes.get(user_id, []) if now - moment < POKE_WINDOW] + [now]
        self.pokes[user_id] = recent
        return self.rng.choice(ANNOYED_LINES if len(recent) >= POKES_UNTIL_ANNOYED else POKE_LINES)

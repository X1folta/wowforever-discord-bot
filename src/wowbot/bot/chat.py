"""Findus im laufenden Chat: meist nur ein Emoji und mit langen Pausen, damit er nicht nervt."""

import random
import re
import zlib

import discord

from wowbot.items import ClientItem
from wowbot.cards import format_money

# Hier soll er nur auf ausdrückliche Ansprache reagieren.
QUIET_CHANNELS = {"hinterzimmer", "ratssaal", "anschlagbrett", "stadtausrufer", "klassenlehrer", "findus-handbuch"}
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
    (re.compile(r"\b(arbeit,?\s+arbeit|work,?\s+work)\b", re.IGNORECASE), "More work?"),
    (re.compile(r"\bzug,?\s+zug\b", re.IGNORECASE), "Zug zug."),
)
# Sprüche der Allianz aus Warcraft 3, die berühmten Originale bleiben englisch. Von der Horde nur "Zug zug".
POKE_LINES = (
    "Ja, Meister?",
    "Yes, milord?",
    "What is it?",
    "More work?",
    "Orders?",
    "Say the word.",
    "Sire?",
    "Is my aid required?",
    "Help me help you.",
    "Zug zug.",
)
ANNOYED_LINES = (
    "Hör auf, mich zu stupsen!",
    "Ich hab auch noch Holz zu hacken.",
    "You're the king? Well, I didn't vote for you.",
    "Help! Help! I'm being repressed!",
    "A horse kicked me once. It hurt.",
    "It's only a flesh wound.",
    "Dost thou speak unto me?",
    "By the gods you're annoying!",
    'I never say "Ni"!',
    "Where's me drink?",
    "Scalpel, sponge, magic wand!",
    "Click me baby, one more time.",
    "Maybe you should get a strategy guide.",
    "You don't get out much, do you?",
    "Why don't you bother someone else with your incessant clicking.",
)
# Welche Einheit einen Spruch sagt, zeigt Findus mit ihrem Icon. Eigene Sätze spricht der Bauer.
LINE_UNITS = {
    "Orders?": "footman",
    "Say the word.": "footman",
    "It's only a flesh wound.": "footman",
    "Sire?": "knight",
    "Dost thou speak unto me?": "knight",
    "By the gods you're annoying!": "knight",
    'I never say "Ni"!': "knight",
    "Where's me drink?": "rifleman",
    "Is my aid required?": "priest",
    "Scalpel, sponge, magic wand!": "priest",
    "I am your servant.": "priest",
    "I have been chosen by the big metal hand in the sky!": "priest",
    "Die eiserne Hand im Himmel hat mich auserwählt.": "priest",
    "Help me help you.": "sorceress",
    "Click me baby, one more time.": "sorceress",
    "Maybe you should get a strategy guide.": "sorceress",
    "You don't get out much, do you?": "sorceress",
    "Why don't you bother someone else with your incessant clicking.": "worker",
    "Probability of success: Zero.": "worker",
    "Erfolgswahrscheinlichkeit: null.": "worker",
    "Zug zug.": "grunt",
}
DEFAULT_UNIT = "peasant"
# Passt ein Warcraft-Icon, ersetzt es das normale Emoji. Fehlt es, bleibt das normale.
ICON_REACTIONS = {"💰": "goldmine", "🍗": "chicken", "🪦": "ankh", "🐟": "murloc"}
CONFIRM_EMOJI = "✅"


# Kleine Szenen im Gasthaus, jede mit der Einheit, die darin vorkommt.
WELCOMES = (
    ("peasant", "{name} stolpert durch die Tür des Lion's Pride Inn und fragt als Erstes nach Arbeit. *Ready to work.*"),
    ("peasant", "Gastwirt Farley zapft ein Bier für {name}. Das erste geht aufs Haus, die Reparaturkosten nicht."),
    ("peasant", "{name} ist da. Der Bauer an der Tür nickt nur: *More work?*"),
    ("footman", "Die Wache von Goldhain meldet: {name} ist eingetroffen. *Ready for action.*"),
    ("footman", "Auf dem Anschlagbrett hängt ein neues Plakat, und {name} steht davor. *Uncle Lothar wants you.*"),
    ("knight", "Ein Ritter hält vor dem Gasthaus und kündigt {name} an. *I await your command.*"),
    ("knight", "{name} grüsst den Ritter am Kamin. Der schaut nicht einmal auf: *Dost thou speak unto me?*"),
    ("rifleman", "{name} setzt sich neben den Zwerg an der Theke. Der stellt nur eine Frage: *Where's me drink?*"),
    ("priest", "{name} kommt mit ein paar Kratzern in Goldhain an. Der Priester sieht kurz hin: *What ails you?*"),
    ("sorceress", "Die Zauberin in der Ecke mustert {name} von oben bis unten. *This better be good.*"),
    ("worker", "Ein Blutelf rechnet gerade etwas aus, als {name} hereinkommt. *You're interrupting my calculations!*"),
    ("grunt", "Ein Grunt hat {name} bis nach Goldhain verfolgt und musste leider draussen warten. *Zug zug.*"),
)
WELCOME_HINTS = (
    "Der {teacher} wartet schon und will wissen, was dein Main ist. Was Findus kann, steht im {handbook}.",
    "Erster Auftrag: Main beim {teacher} wählen. Zweiter Auftrag: kurz ins {handbook} schauen. Belohnung: 0 Kupfer und Ehre.",
    "Lauf beim {teacher} vorbei und wähl deinen Main. Findus' Bedienungsanleitung liegt im {handbook}.",
    "Sag dem {teacher}, was du spielst, dann färbt sich dein Name. Alles über Findus steht im {handbook}.",
)


class WelcomeWriter:
    """Merkt sich die letzte Szene, damit zwei Neue hintereinander nicht dieselbe bekommen."""

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.last: tuple[str, str] | None = None

    def write(self, name: str, teacher: str, handbook: str, emojis: dict[str, str]) -> str:
        unit, scene = self.rng.choice([welcome for welcome in WELCOMES if welcome != self.last])
        self.last = (unit, scene)
        icon = emojis.get(unit)
        text = scene.format(name=name)
        hint = self.rng.choice(WELCOME_HINTS).format(teacher=teacher, handbook=handbook)
        return f"{icon} {text}\n{hint}" if icon else f"{text}\n{hint}"


MURLOC_SOUNDS = ("Mrgl", "Mrglgl", "Glrgl", "Mmrrgl", "Aaugh", "Rglgl", "Blrgl", "Mrrgh", "Gurgl", "Mglrmgl")
MESSAGE_LIMIT = 2000
LETTER = re.compile(r"[^\W\d_]", re.UNICODE)


def _murloc_word(token: str) -> str:
    # Vom Wort abhängig statt zufällig, so klingt dasselbe Wort immer gleich.
    if token.startswith("http") or not LETTER.search(token):
        return token if not token.startswith("http") else MURLOC_SOUNDS[0]
    sound = MURLOC_SOUNDS[zlib.crc32(token.casefold().encode("utf-8")) % len(MURLOC_SOUNDS)]
    ending = re.search(r"[.,!?:;]+$", token)
    return sound + (ending.group(0) if ending else "")


def murlocify(text: str) -> str:
    # Erwähnungen und eigene Emojis fallen weg, sonst pingt der Murloc im Namen des Nutzers.
    cleaned = re.sub(r"<[@#:a][^>]*>", "", text)
    lines = [" ".join(_murloc_word(token) for token in line.split()) for line in cleaned.splitlines()]
    return "\n".join(lines).strip()[:MESSAGE_LIMIT] or MURLOC_SOUNDS[0] + "!"


def with_speaker(line: str, emojis: dict[str, str]) -> str:
    icon = emojis.get(LINE_UNITS.get(line, DEFAULT_UNIT))
    return f"{icon} {line}" if icon else line


def reaction_icon(emoji: str, emojis: dict[str, str]) -> str:
    return emojis.get(ICON_REACTIONS.get(emoji, ""), emoji)
SUGGESTION = re.compile(r"^Meinst du \*\*\[(.+?)\]\*\*\?")


def suggestion_text(name: str) -> str:
    return f"Meinst du **[{name}]**? {CONFIRM_EMOJI} zeigt die Karte."


def suggested_item(content: str) -> str | None:
    match = SUGGESTION.match(content)
    return match.group(1) if match else None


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

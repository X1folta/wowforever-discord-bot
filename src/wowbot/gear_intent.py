"""Erkennt Gearfragen im Code statt im Analyse-Prompt: Klasse, genau ein Ort und ein Gear- oder Rüstungswort."""
import re

from wowbot.kg_queries import GraphResult
from wowbot.llm import GraphQuery

# Kurzformen und Mehrzahl aus dem Chat, Deutsch und Englisch.
CLASS_WORDS = {
    "warrior": r"krieger|warri|warris|warr|warrior|warriors",
    "paladin": r"paladin|paladine|paladins|pala|palas|pally",
    "hunter": r"jäger|jägerin|hunter|hunters|hunti",
    "rogue": r"schurke|schurken|schurkin|rogue|rogues|schurk",
    "priest": r"priester|priesterin|priest|priests",
    "shaman": r"schamane|schamanen|schamanin|schami|schamis|shaman|shamans|shamy",
    "mage": r"magier|magierin|mage|mages|magi",
    "warlock": r"hexenmeister|hexenmeisterin|hexer|hexi|warlock|warlocks",
    "druid": r"druide|druiden|druidin|dudu|dudus|druid|druids",
}
CLASS_PATTERNS = {name: re.compile(rf"\b(?:{words})\b", re.IGNORECASE) for name, words in CLASS_WORDS.items()}

# Stoff und Leder fehlen mit Absicht, die sind meist Farmfragen.
GEAR_WORDS = re.compile(
    r"\b(?:gear|ausrüstung\w*|rüstung\w*|rüssi|equip\w*|armou?r|loot\w*|beute|drops?|droppt|droppen|items?|"
    r"gegenstände|platte\w*|plate|kette|ketten|kettenrüstung\w*|mail)\b", re.IGNORECASE)

SLOT_WORDS = {
    "head": r"kopf|kopfteil\w*|helm|helme|head|helmet",
    "neck": r"hals|halskette\w*|amulett\w*|neck|necklace|amulet",
    "shoulder": r"schulter\w*|shoulders?",
    "back": r"umhang|umhänge|rücken|cloaks?|back|cape",
    "chest": r"brust|brustteil\w*|chest",
    "wrist": r"handgelenk\w*|armschiene\w*|wrists?|bracers?",
    "hands": r"hände|handschuhe|hands|gloves",
    "waist": r"taille|gürtel|waist|belts?",
    "legs": r"beine|hose|hosen|legs|pants",
    "feet": r"füße|füsse|stiefel|schuhe|feet|boots",
    "finger": r"ringe?|finger|rings?",
    "trinket": r"schmuck|schmuckstück\w*|trinkets?",
    "shield": r"schilde?|shields?",
}
SLOT_PATTERNS = {slot: re.compile(rf"\b(?:{words})\b", re.IGNORECASE) for slot, words in SLOT_WORDS.items()}
# Längere Nachfragen ohne Gearwort meinen meist etwas anderes, etwa Quests für die neue Klasse.
FOLLOWUP_WORDS = 5
LEVEL = re.compile(r"\b(?:stufe|level|lvl|lv)\.?\s*(\d{1,2})\b|\b(\d{1,2})\s*(?:er\b|lvl\b)", re.IGNORECASE)


def _classes(text: str) -> list[str]:
    return [name for name, pattern in CLASS_PATTERNS.items() if pattern.search(text)]


def _slots(text: str) -> list[str]:
    return [slot for slot, pattern in SLOT_PATTERNS.items() if pattern.search(text)]


def _level(text: str) -> int | None:
    match = LEVEL.search(text)
    level = int(match.group(1) or match.group(2)) if match else None
    return level if level and 1 <= level <= 60 else None


def gear_query(question: str, places: list[str],
               last: GraphResult | None = None) -> tuple[GraphQuery, list[str]] | None:
    """instance_gear mit den Orten dafür, oder None. last ist das Graph-Ergebnis der letzten Antwort im Thread."""
    classes = _classes(question)
    if len(classes) != 1:
        return None
    slots = _slots(question)
    slot = slots[0] if len(slots) == 1 else "any"
    if len(places) == 1 and (GEAR_WORDS.search(question) or slots):
        return GraphQuery(pattern="instance_gear", player_class=classes[0], player_level=_level(question),
                          slot=slot), places
    # Nachfrage wie „und für einen Magier?“: Ort, Stufe und Slot aus dem letzten Gear-Lauf.
    short = len(question.split()) <= FOLLOWUP_WORDS
    if (not places and last is not None and last.pattern == "instance_gear" and last.data.get("zone")
            and (short or GEAR_WORDS.search(question) or slots)):
        data = last.data
        return GraphQuery(pattern="instance_gear", player_class=classes[0],
                          player_level=_level(question) or data.get("level"),
                          slot=slot if slots else data.get("slot") or "any"), [data["zone"]]
    return None

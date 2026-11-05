"""Lädt Figurenseiten aus dem Warcraft Wiki, gekürzt auf den Stand bis Classic, und bettet sie per GPU ein."""

import argparse
import json
import logging
import re
from pathlib import Path

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.wiki_text import _api, build_rows, embed_and_store, fetch_all

log = logging.getLogger(__name__)

VERSION = "lore"
# Lange Seiten stehen für bekannte Figuren, kurze sind meist einfache NPCs.
MIN_PAGE_LENGTH = 15000
LENGTH_BATCH = 50
# Vorgeschichte, die kaum als NPC in den Spieldaten auftaucht.
EXTRA_TITLES = (
    "Llane Wrynn", "Anduin Lothar", "Barathen Wrynn", "Medivh", "Arthas Menethil", "Terenas Menethil II",
    "Uther the Lightbringer", "Illidan Stormrage", "Kel'Thuzad", "Gul'dan", "Durotan", "Grom Hellscream",
    "Orgrim Doomhammer", "Blackhand", "Sargeras", "Malfurion Stormrage", "Antonidas", "Daelin Proudmoore",
    "Alexstrasza", "Deathwing", "Tiffin Ellerian Wrynn", "Hogger", "Rexxar", "Hamuul Runetotem",
    "Razorgore the Untamed", "Vaelastrasz the Corrupt", "Ossirian the Unscarred", "High Priestess Arlokk",
)
# Völker, Tiere und Themen, die nur über NPC-Links in die Auswahl kämen.
NOT_CHARACTERS = {
    "Abomination", "Bear", "Centaur", "Cloud serpent", "Dark Iron dwarf", "Death knight", "Dragonspawn",
    "Earth elemental", "Fire elemental", "Furbolg", "Horse", "Ice troll", "Kodo", "Leper gnome",
    "List of aristocracy", "Murloc", "Nathrezim", "Necromancer", "Ogre", "Priest", "Raptor", "Ravenholdt",
    "Sayaad", "Skeleton", "Slavery", "Spider", "Stormwind City Guard", "Wildkin", "Wolf", "Yeti",
}

# Ab dieser Überschrift beschreibt die Biografie eine spätere Zeit.
LATER_HEADING = re.compile(
    r"\b(burning crusade|outland|wrath of the lich king|northrend|lich king|cataclysm|shattering|mists of pandaria"
    r"|pandaria|warlords of draenor|draenor|(?<!burning )legion|broken shore|battle for azeroth|lordaeron battle"
    r"|shadowlands|dragonflight|war within|midnight|tides of war|wolfheart|stormrage|war crimes|before the storm"
    r"|blood of our fathers|the comic|gladiator|abduction|revelations|return as king|corruption ends|theramore"
    r"|war of the ancients)\b",
    re.IGNORECASE,
)
# Nur diese Hauptabschnitte erzählen die Figur, der Rest sind Listen zum aktuellen Spiel.
STORY_HEADING = re.compile(
    r"^(biography|history|background|lore|early life|origins?|world of warcraft|in world of warcraft)$", re.IGNORECASE
)
# Einzelne Sätze der Einleitung, die den heutigen Stand beschreiben.
LATER_SENTENCE = re.compile(
    LATER_HEADING.pattern + r"|\b(currently|current|now|following the death|after the death|high king|former|"
    r"late|deceased|was killed|slain|retired|abdicat\w*|blood elves|deathwing|n'zoth|hour of twilight"
    r"|lo'gosh|crimson ring|earthquakes?|sylvanas|garrosh|successor)\b",
    re.IGNORECASE,
)
HEADING = re.compile(r"^(=+)\s*(.*?)\s*=+$")
BIOGRAPHY = re.compile(r"^==\s*(biography|background)\s*==\s*$", re.IGNORECASE | re.MULTILINE)


def _clean_intro(lines: list[str]) -> list[str]:
    # Nur der erste Absatz, die weiteren fassen meist die spätere Geschichte zusammen.
    first = next((line.strip() for line in lines if line.strip()), "")
    sentences = re.split(r"(?<=[.!?])\s+", first)
    text = " ".join(sentence for sentence in sentences if not LATER_SENTENCE.search(sentence))
    return [text] if text else []


def cut_to_classic(text: str) -> str:
    """Behält die bereinigte Einleitung und die Geschichte bis zur ersten späteren Überschrift."""
    intro, story, heading_seen, in_story, stopped = [], [], False, False, False
    for line in text.splitlines():
        match = HEADING.match(line.strip())
        if not match:
            if not heading_seen:
                intro.append(line)
            elif in_story and not stopped:
                story.append(line)
            continue
        heading_seen = True
        level, title = len(match.group(1)), match.group(2)
        if level == 2:
            # Pro Hauptabschnitt neu entscheiden, die Zeit läuft nur innerhalb der Biografie.
            in_story, stopped = bool(STORY_HEADING.match(title)), False
        if not in_story or stopped:
            continue
        if LATER_HEADING.search(title):
            stopped = True
            continue
        story.append(line)
    parts = _clean_intro(intro) + story
    return "\n".join(parts).strip()


def _npc_titles(database_url: str) -> list[str]:
    with connect(database_url) as conn:
        rows = conn.execute(
            "SELECT DISTINCT title FROM wiki_links WHERE kind = 'npc' AND url IS NOT NULL AND title IS NOT NULL"
        ).fetchall()
    return sorted(row[0] for row in rows)


def _boss_titles(database_url: str) -> set[str]:
    # Bosse sind wichtig, auch wenn ihre Seite kurz ist.
    with connect(database_url) as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT w.title FROM entities e
            JOIN wiki_links w ON w.kind = 'npc' AND w.entity_id = e.id
            WHERE e.kind = 'npc' AND (e.data->>'rank')::int = 3 AND w.url IS NOT NULL AND w.title IS NOT NULL
            """
        ).fetchall()
    return {row[0] for row in rows}


def _known_titles(database_url: str) -> set[str]:
    # Vorhandene Seiten bleiben, sonst würde eine Forever-Fassung durch die gekürzte ersetzt.
    with connect(database_url) as conn:
        return {row[0] for row in conn.execute("SELECT DISTINCT name_en FROM entities WHERE kind = 'wiki'")}


def _page_lengths(titles: list[str]) -> dict[str, int]:
    lengths = {}
    for start in range(0, len(titles), LENGTH_BATCH):
        batch = titles[start : start + LENGTH_BATCH]
        data = _api({"action": "query", "titles": "|".join(batch), "prop": "info"})
        for page in data.get("query", {}).get("pages", {}).values():
            if "length" in page:
                lengths[page["title"]] = page["length"]
    return lengths


def select_titles(npc_titles: list[str], bosses: set[str], lengths: dict[str, int]) -> list[str]:
    long_pages = {title for title in npc_titles if lengths.get(title, 0) >= MIN_PAGE_LENGTH}
    return sorted((long_pages | bosses | set(EXTRA_TITLES)) - NOT_CHARACTERS)


def prepare(page: dict) -> dict | None:
    # Lange Seiten ohne Biografie sind meist Völker oder Listen, die feste Liste ist geprüft.
    is_fixed = page["requested"] in EXTRA_TITLES if "requested" in page else False
    if len(page["text"]) >= MIN_PAGE_LENGTH and not BIOGRAPHY.search(page["text"]) and not is_fixed:
        return None
    text = cut_to_classic(page["text"])
    return {**page, "text": text, "version": VERSION} if text else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("data/wiki_text/lore_pages.jsonl"))
    parser.add_argument("--titles", type=Path, default=Path("data/wiki_text/lore_titles.json"))
    parser.add_argument("--fetch-only", action="store_true", help="Nur laden und zählen, ohne GPU")
    # Gerät 0 ist hier die 7900 XTX, Gerät 1 die viel langsamere Grafik im Prozessor.
    parser.add_argument("--device-id", type=int, default=0)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    # Auch die Meldungen aus wiki_text sollen sichtbar sein.
    logging.getLogger("wowbot.ingest").setLevel(logging.INFO)

    settings = Settings()
    apply_schema(settings.database_url)
    if args.titles.exists():
        titles = json.loads(args.titles.read_text(encoding="utf-8"))
    else:
        npc_titles = _npc_titles(settings.database_url)
        titles = select_titles(npc_titles, _boss_titles(settings.database_url), _page_lengths(npc_titles))
        args.titles.parent.mkdir(parents=True, exist_ok=True)
        args.titles.write_text(json.dumps(titles, ensure_ascii=False, indent=0), encoding="utf-8")
    log.info("%d Figuren ausgewählt", len(titles))
    known = _known_titles(settings.database_url)
    # Der Cache kann Seiten früherer Auswahlen enthalten.
    selected = set(titles)
    pages = [
        prepared
        for page in fetch_all(titles, args.cache)
        if page["requested"] in selected and page["title"] not in known and (prepared := prepare(page))
    ]
    sections = sum(len(build_rows(page)) for page in pages)
    log.info("%d Seiten mit %d Abschnitten nach dem Kürzen", len(pages), sections)
    if not args.fetch_only:
        embed_and_store(settings.database_url, pages, args.device_id)


if __name__ == "__main__":
    main()

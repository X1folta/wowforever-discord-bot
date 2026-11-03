"""Prüft per MediaWiki-API, welche Entitäten eine Wiki-Seite haben, und liest Quest-Fakten."""

import argparse
import json
import logging
import re
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

from psycopg.types.json import Jsonb

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.documents import INTERNAL_NAME, KINDS, Catalog, zone_label

log = logging.getLogger(__name__)
API_URL = "https://warcraft.wiki.gg/api.php"
USER_AGENT = "wowforever-discord-bot/0.1 (Portfolio-Projekt, privater Discord-Bot)"
BATCH_SIZE = 50
REQUEST_PAUSE_SECONDS = 1.0
SAVE_EVERY = 2000
RESOLVER_VERSION = 2
SUFFIXES = {"npc": "NPC", "item": "item", "object": "object"}
# Forever baut auf Vanilla auf, die neutrale Seite beschreibt oft eine spätere Version.
VERSIONED_KINDS = {"quest", "npc", "zone"}
VERSION_SUFFIXES = ("Forever", "Classic")

UPSERT = """
    INSERT INTO wiki_links (kind, entity_id, name_en, name_de, url, title, resolver_version)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (kind, entity_id) DO UPDATE SET
        name_en = EXCLUDED.name_en, name_de = EXCLUDED.name_de, url = EXCLUDED.url,
        title = EXCLUDED.title, resolver_version = EXCLUDED.resolver_version, checked_at = now()
"""


def candidate_titles(kind: str, name: str, ambiguous: bool) -> list[str]:
    versioned = (
        [f"{name} ({suffix})" for suffix in VERSION_SUFFIXES] if kind in VERSIONED_KINDS else []
    )
    if kind == "zone":
        return versioned + [name]
    # Gleiche Namen über Typen hinweg zeigen sonst auf die falsche Seite, z.B. Quest und Item.
    if kind == "quest":
        return versioned + [f"Quest:{name}", f"{name} (quest)"] + ([] if ambiguous else [name])
    return versioned + ([f"{name} ({SUFFIXES[kind]})"] if ambiguous else [name])


def _api(params: dict) -> dict:
    query = urllib.parse.urlencode({"format": "json", **params})
    request = urllib.request.Request(f"{API_URL}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)["query"]


def fetch_pages(titles: list[str]) -> dict[str, tuple[str, str]]:
    return map_titles(titles, _api({
        "action": "query", "redirects": 1, "prop": "info|pageprops", "inprop": "url",
        "ppprop": "disambiguation", "titles": "|".join(titles),
    }))


def map_titles(titles: list[str], data: dict) -> dict[str, tuple[str, str]]:
    """Liefert angefragter Titel -> (Seitentitel, URL), ohne fehlende und Begriffsklärungen."""
    urls = {
        page["title"]: page["fullurl"]
        for page in data.get("pages", {}).values()
        if "missing" not in page and "invalid" not in page
        and "disambiguation" not in page.get("pageprops", {})
    }
    # Normalisierung und Weiterleitungen können verkettet sein.
    moves = {m["from"]: m["to"] for m in data.get("normalized", []) + data.get("redirects", [])}
    result = {}
    for title in titles:
        current, seen = title, set()
        while current in moves and current not in seen:
            seen.add(current)
            current = moves[current]
        if current in urls:
            result[title] = (current, urls[current])
    return result


def parse_questbox(wikitext: str) -> dict:
    match = re.search(r"\{\{Questbox(.*?)\n\s*\}\}", wikitext, re.DOTALL)
    if not match:
        return {}
    fields = {
        key.lower(): value.strip()
        for key, value in re.findall(r"^\s*\|\s*(\w+)\s*=\s*(.*)$", match.group(1), re.MULTILINE)
    }
    parsed: dict = {}
    if fields.get("id", "").isdigit():
        parsed["id"] = int(fields["id"])
    experience = re.fullmatch(r"[\d,]+", fields.get("experience", ""))
    if experience:
        parsed["experience"] = int(experience.group().replace(",", ""))
    reputation = re.findall(
        r"([+-]?\d[\d,]*)\s*\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", fields.get("reputation", "")
    )
    if reputation:
        parsed["reputation"] = [
            {"faction": name, "value": int(value.replace(",", "").replace("+", ""))}
            for value, name in reputation
        ]
    money = re.search(r"\{\{cost\|(\d*)\|(\d*)\|(\d*)\}\}", fields.get("money", ""))
    if money:
        gold, silver, copper = (int(part or 0) for part in money.groups())
        parsed["money_copper"] = gold * 10000 + silver * 100 + copper
    return parsed


def is_classic_page(title: str, wikitext: str) -> bool:
    # Werte neutraler Seiten gelten oft für Retail und passen nicht zu Forever.
    return title.endswith((" (Classic)", " (Forever)")) or wikitext.lstrip().startswith("{{Classic")


def load_targets(catalog: Catalog) -> list[tuple[str, int, str, str | None, bool]]:
    rows = [
        (kind, row["id"], row["name"], row.get("deDE", {}).get("name"))
        for kind in KINDS
        for row in catalog.rows[kind].values()
        if row.get("name") and not INTERNAL_NAME.search(row["name"])
    ]
    names = Counter(name for _, name in {(kind, name) for kind, _, name, _ in rows})
    targets = [(kind, i, name, de, names[name] > 1) for kind, i, name, de in rows]
    targets += [
        ("zone", int(zone_id), zone_label(enum_name), None, False)
        for zone_id, enum_name in catalog.zones.items()
    ]
    return targets


def resolve(targets: list[tuple], pause: float = REQUEST_PAUSE_SECONDS) -> dict[tuple[str, int], tuple[str, str]]:
    found: dict[tuple[str, int], tuple[str, str]] = {}
    pending = [(t, candidate_titles(t[0], t[2], t[4])) for t in targets]
    while pending:
        titles = list(dict.fromkeys(candidates[0] for _, candidates in pending))
        pages: dict[str, tuple[str, str]] = {}
        for start in range(0, len(titles), BATCH_SIZE):
            pages.update(fetch_pages(titles[start:start + BATCH_SIZE]))
            time.sleep(pause)
        remaining = []
        for target, candidates in pending:
            if candidates[0] in pages:
                found[(target[0], target[1])] = pages[candidates[0]]
            elif len(candidates) > 1:
                remaining.append((target, candidates[1:]))
        pending = remaining
    return found


def fetch_wikitext(titles: list[str]) -> dict[str, str]:
    data = _api({
        "action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
        "titles": "|".join(titles),
    })
    return {
        page["title"]: page["revisions"][0]["slots"]["main"]["*"]
        for page in data.get("pages", {}).values()
        if page.get("revisions")
    }


def enrich_quests(conn, pause: float = REQUEST_PAUSE_SECONDS) -> None:
    rows = conn.execute(
        """
        SELECT w.entity_id, w.title FROM wiki_links w
        JOIN entities e ON e.kind = 'quest' AND e.id = w.entity_id
        WHERE w.kind = 'quest' AND w.title IS NOT NULL AND NOT e.facts ? 'wiki_checked'
        """
    ).fetchall()
    conn.commit()
    log.info("Lese Questboxen von %d Quest-Seiten", len(rows))
    rejected = enriched = 0
    for start in range(0, len(rows), BATCH_SIZE):
        batch = rows[start:start + BATCH_SIZE]
        texts = fetch_wikitext(list({title for _, title in batch}))
        time.sleep(pause)
        with conn.transaction(), conn.cursor() as cur:
            for quest_id, title in batch:
                text = texts.get(title)
                if text is None:
                    continue
                box = parse_questbox(text)
                # Eine Seite mit anderer Quest-ID beschreibt eine andere Quest.
                if box.get("id") not in (None, quest_id):
                    rejected += 1
                    cur.execute(
                        "UPDATE wiki_links SET url = NULL, title = NULL WHERE kind = 'quest' AND entity_id = %s",
                        (quest_id,),
                    )
                    box = {}
                facts: dict = {"wiki_checked": True}
                box.pop("id", None)
                if box and is_classic_page(title, text):
                    facts["wiki"] = box
                    enriched += 1
                cur.execute(
                    "UPDATE entities SET facts = facts || %s WHERE kind = 'quest' AND id = %s",
                    (Jsonb(facts), quest_id),
                )
    log.info("%d Quests mit Wiki-Werten, %d Links wegen anderer Quest-ID verworfen", enriched, rejected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--limit", type=int, help="nur so viele Einträge pro Typ, für Stichproben")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)

    settings = Settings()
    apply_schema(settings.database_url)
    targets = load_targets(Catalog.load(args.directory))
    with connect(settings.database_url) as conn:
        current = conn.execute(
            "SELECT kind, entity_id FROM wiki_links WHERE resolver_version = %s", (RESOLVER_VERSION,)
        ).fetchall()
        conn.commit()
        done = {tuple(row) for row in current}
        targets = [t for t in targets if (t[0], t[1]) not in done]
        if args.limit:
            per_kind: Counter = Counter()
            limited = []
            for target in targets:
                per_kind[target[0]] += 1
                if per_kind[target[0]] <= args.limit:
                    limited.append(target)
            targets = limited

        log.info("Prüfe %d Einträge", len(targets))
        # Häppchenweise speichern, damit ein Abbruch keinen Fortschritt verliert.
        for start in range(0, len(targets), SAVE_EVERY):
            part = targets[start:start + SAVE_EVERY]
            found = resolve(part)
            with conn.transaction(), conn.cursor() as cur:
                cur.executemany(
                    UPSERT,
                    [
                        (k, i, en, de, *reversed(found.get((k, i), (None, None))), RESOLVER_VERSION)
                        for k, i, en, de, _ in part
                    ],
                )
            log.info("%d von %d geprüft", min(start + SAVE_EVERY, len(targets)), len(targets))

        enrich_quests(conn)
        rows = conn.execute(
            "SELECT kind, count(*), count(url) FROM wiki_links GROUP BY 1 ORDER BY 1"
        ).fetchall()
    for kind, total, linked in rows:
        log.info("%s: %d von %d mit Wiki-Seite", kind, linked, total)


if __name__ == "__main__":
    main()

"""Lädt Fliesstext aus dem Warcraft Wiki, zerlegt ihn in Abschnitte und bettet sie per GPU ein."""

import argparse
import hashlib
import json
import logging
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from psycopg.types.json import Jsonb

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.wiki_links import API_URL, USER_AGENT

log = logging.getLogger(__name__)

KIND = "wiki"
MODEL = "BAAI/bge-m3"
ROOT_CATEGORY = "Category:Forever"
# Enthalten Bildwünsche und Personen, aber kein Spielwissen.
SKIP_CATEGORIES = {"Category:Forever image requests", "Category:Forever beta testers"}
MENTION_SEARCH = '"World of Warcraft: Forever"'
# Allgemeines Wissen, nur diese Ebene ohne Unterkategorien. Lore-Seiten sind lang und oft Retail.
EXTRA_CATEGORIES = [
    "Category:Classic zones", "Category:Zones", "Category:Instances", "Category:Raids",
    "Category:Classes", "Category:WoW classes", "Category:Primary professions", "Category:Professions",
    "Category:Lore characters", "Category:World of Warcraft legendary items",
    "Category:Obtainable legendary weapons",
]
MAX_SECTIONS_OTHER_VERSIONS = 12
WIKI_BASE_URL = "https://warcraft.wiki.gg/wiki/"
SKIP_SECTIONS = {
    "references", "external links", "see also", "gallery", "videos", "notes", "patch changes",
    "bibliography", "images", "media", "footnotes",
}
MAX_CHARS = 1400
MIN_CHARS = 40
MAX_SECTIONS = 999
EMBED_BATCH = 32
WRITE_EVERY = 256
REQUEST_PAUSE_SECONDS = 0.3
# Seltene zähmbare Tiere, damit Fragen nach Pets die Wiki-Seite des Tiers finden.
RARE_PETS_SQL = """
    SELECT DISTINCT w.title
    FROM entities e
    JOIN cm_npcs c ON c.npc_id = e.id AND c.tameable
    JOIN wiki_links w ON w.kind = 'npc' AND w.entity_id = e.id
    WHERE e.kind = 'npc' AND (e.data->>'rank')::int IN (2, 4) AND w.url IS NOT NULL
    ORDER BY w.title
"""
VERSION_LABELS = {
    "forever": "Forever", "classic": "Classic", "general": "keine bestimmte Version",
    "lore": "Hintergrund, Stand bis Classic",
}


def page_version(title: str, categories: list[str]) -> str:
    if title.endswith("(Forever)") or any(c.startswith("Category:Forever") for c in categories):
        return "forever"
    if title.endswith("(Classic)") or any(c.startswith("Category:Classic") for c in categories):
        return "classic"
    return "general"


def _split_long(body: str) -> list[str]:
    parts, current = [], ""
    for paragraph in re.split(r"\n+", body):
        # Ein einzelner Absatz kann selbst länger als das Limit sein.
        while len(paragraph) > MAX_CHARS:
            cut = paragraph.rfind(". ", 0, MAX_CHARS) + 1 or MAX_CHARS
            if current:
                parts.append(current)
                current = ""
            parts.append(paragraph[:cut].strip())
            paragraph = paragraph[cut:].strip()
        if current and len(current) + len(paragraph) + 1 > MAX_CHARS:
            parts.append(current)
            current = ""
        current = f"{current}\n{paragraph}".strip()
    if current:
        parts.append(current)
    return parts


def split_page(text: str) -> list[tuple[str, str]]:
    """Liefert (Abschnitt, Text). Unterabschnitte bleiben beim Hauptabschnitt, Zeug wie Quellen fällt weg."""
    sections, heading, lines = [], "Intro", []

    def flush() -> None:
        body = "\n".join(lines).strip()
        if heading.lower() not in SKIP_SECTIONS and len(body) >= MIN_CHARS:
            sections.extend((heading, part) for part in _split_long(body))

    for line in text.splitlines():
        match = re.fullmatch(r"==\s*([^=].*?)\s*==", line.strip())
        if match:
            flush()
            heading, lines = match.group(1), []
        else:
            lines.append(re.sub(r"^=+\s*(.*?)\s*=+$", r"\1:", line.strip()))
    flush()
    return sections[:MAX_SECTIONS]


def chunk_text(title: str, version: str, section: str, body: str) -> str:
    return f"Warcraft Wiki: {title}\nVersion: {VERSION_LABELS[version]}\nAbschnitt: {section}\n{body}"


def _api(params: dict) -> dict:
    query = urllib.parse.urlencode({"format": "json", **params})
    request = urllib.request.Request(f"{API_URL}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.load(response)
    time.sleep(REQUEST_PAUSE_SECONDS)
    return result


def _paged(params: dict, list_key: str):
    params = dict(params)
    while True:
        data = _api(params)
        yield from data.get("query", {}).get(list_key, [])
        if "continue" not in data:
            return
        params.update(data["continue"])


def _members(category: str) -> list[dict]:
    return list(_paged({
        "action": "query", "list": "categorymembers", "cmtitle": category,
        "cmtype": "page|subcat", "cmlimit": 500,
    }, "categorymembers"))


def collect_titles() -> tuple[list[str], dict[str, list[str]]]:
    titles, seen, queue = [], set(), [ROOT_CATEGORY]
    categories: dict[str, list[str]] = {}
    while queue:
        category = queue.pop()
        if category in seen or category in SKIP_CATEGORIES:
            continue
        seen.add(category)
        members = _members(category)
        pages = [member["title"] for member in members if member["ns"] == 0]
        queue += [member["title"] for member in members if member["ns"] == 14]
        titles += pages
        categories[category] = pages
    for category in EXTRA_CATEGORIES:
        titles += [member["title"] for member in _members(category) if member["ns"] == 0]
    # Auch Seiten ausserhalb der Kategorien, etwa Zonen mit Forever-Abschnitt.
    mentions = _paged({
        "action": "query", "list": "search", "srsearch": MENTION_SEARCH, "srlimit": 500, "srprop": "",
        "srnamespace": 0,
    }, "search")
    titles += [hit["title"] for hit in mentions]
    return list(dict.fromkeys(titles)), categories


def category_pages(categories: dict[str, list[str]]) -> list[dict]:
    """Macht Kategorien suchbar. Der Seitentext enthält keine Listen, Fragen wie "welche Zonen" bräuchten sie aber."""
    pages = []
    for category, members in categories.items():
        if not members:
            continue
        name = category.removeprefix("Category:")
        text = f"Pages in the wiki category {name}:\n" + "\n".join(sorted(members))
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        pages.append({
            "requested": category, "page_id": int(digest[:10], 16), "title": f"List: {name}",
            "url": WIKI_BASE_URL + category.replace(" ", "_"), "revision": digest[:16], "text": text,
            "version": "forever",
        })
    return pages


def fetch_page(title: str) -> dict | None:
    data = _api({
        "action": "query", "redirects": 1, "titles": title, "prop": "extracts|info|categories",
        "explaintext": 1, "exsectionformat": "wiki", "inprop": "url", "cllimit": "max",
    })
    page = next(iter(data["query"].get("pages", {}).values()), None)
    if not page or "missing" in page or not page.get("extract"):
        return None
    categories = [category["title"] for category in page.get("categories", [])]
    return {
        "requested": title, "page_id": page["pageid"], "title": page["title"], "url": page["fullurl"],
        "revision": page["lastrevid"], "text": page["extract"],
        "version": page_version(page["title"], categories),
    }


def load_cache(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as file:
        pages = [json.loads(line) for line in file]
    return {page["requested"]: page for page in pages}


def fetch_all(titles: list[str], cache_path: Path) -> list[dict]:
    pages = load_cache(cache_path)
    missing = [title for title in titles if title not in pages]
    log.info("%d Titel, %d schon im Cache", len(titles), len(titles) - len(missing))
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("a", encoding="utf-8") as file:
        for index, title in enumerate(missing, 1):
            page = fetch_page(title) or {"requested": title, "page_id": None}
            pages[title] = page
            file.write(json.dumps(page, ensure_ascii=False) + "\n")
            file.flush()
            if index % 100 == 0:
                log.info("%d von %d geladen", index, len(missing))
    unique = {page["page_id"]: page for page in pages.values() if page.get("page_id")}
    return list(unique.values())


def only_requested(pages: list[dict], titles: list[str]) -> list[dict]:
    """fetch_all liefert den ganzen Cache, hier zählen nur die angefragten Titel."""
    wanted = set(titles)
    return [page for page in pages if page["requested"] in wanted]


def build_rows(page: dict) -> list[dict]:
    rows = []
    sections = split_page(page["text"])
    # Figurenseiten sind schon auf die passende Zeit gekürzt.
    if page["version"] not in ("forever", "lore"):
        sections = sections[:MAX_SECTIONS_OTHER_VERSIONS]
    for index, (section, body) in enumerate(sections):
        content = chunk_text(page["title"], page["version"], section, body)
        rows.append({
            "id": page["page_id"] * 1000 + index,
            "title": page["title"],
            "content": content,
            "hash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "revision": str(page["revision"]),
            "url": page["url"],
            "data": {
                "name": page["title"], "section": section, "url": page["url"], "page_id": page["page_id"],
                "version": page["version"], "is_new": False,
            },
        })
    return rows


class GpuEncoder:
    """Direkt über ONNX Runtime, optimum-onnx verträgt sich nicht mit sentence-transformers 6."""

    def __init__(self, device_id: int):
        import onnxruntime
        from huggingface_hub import snapshot_download
        from transformers import AutoTokenizer

        folder = Path(snapshot_download(MODEL, allow_patterns=["onnx/*", "*.json", "*.model", "*.txt"]))
        self.tokenizer = AutoTokenizer.from_pretrained(folder)
        self.session = onnxruntime.InferenceSession(
            str(folder / "onnx" / "model.onnx"),
            providers=[("DmlExecutionProvider", {"device_id": device_id}), "CPUExecutionProvider"],
        )
        active = self.session.get_providers()[0]
        if active != "DmlExecutionProvider":
            raise SystemExit(f"GPU nicht aktiv, Provider: {active}")
        self.inputs = {item.name for item in self.session.get_inputs()}

    def encode(self, texts: list[str]) -> np.ndarray:
        # Nach Länge sortiert, sonst bläst ein langer Text den ganzen Batch auf.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        vectors = np.zeros((len(texts), 1024), dtype=np.float32)
        for start in range(0, len(order), EMBED_BATCH):
            positions = order[start : start + EMBED_BATCH]
            batch = self.tokenizer(
                [texts[i] for i in positions], padding=True, truncation=True, max_length=8192, return_tensors="np"
            )
            feed = {name: value.astype(np.int64) for name, value in batch.items() if name in self.inputs}
            output = self.session.run(None, feed)[0]
            vectors[positions] = output[:, 0]
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def write_pages(conn, pages: list[list[dict]], vectors: np.ndarray) -> None:
    flat = [row for rows in pages for row in rows]
    with conn.transaction(), conn.cursor() as cur:
        for rows in pages:
            page_id = str(rows[0]["data"]["page_id"])
            cur.execute("DELETE FROM wiki_links WHERE kind = %s AND entity_id IN "
                        "(SELECT id FROM entities WHERE kind = %s AND data->>'page_id' = %s)", (KIND, KIND, page_id))
            cur.execute("DELETE FROM entities WHERE kind = %s AND data->>'page_id' = %s", (KIND, page_id))
        cur.executemany(
            """
            INSERT INTO entities (kind, id, name_en, name_de, data, mixed_de, content_hash, source_commit)
            VALUES (%s, %s, %s, NULL, %s, false, %s, %s)
            """,
            [(KIND, r["id"], r["title"], Jsonb(r["data"]), r["hash"], r["revision"]) for r in flat],
        )
        cur.executemany(
            "INSERT INTO chunks (kind, entity_id, lang, content, embedding) VALUES (%s, %s, 'en', %s, %s)",
            [(KIND, r["id"], r["content"], vector) for r, vector in zip(flat, vectors)],
        )
        cur.executemany(
            """
            INSERT INTO wiki_links (kind, entity_id, name_en, url, title) VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (kind, entity_id) DO UPDATE SET url = EXCLUDED.url, title = EXCLUDED.title
            """,
            [(KIND, r["id"], r["title"], r["url"], r["title"]) for r in flat],
        )


def embed_and_store(database_url: str, pages: list[dict], device_id: int) -> None:
    with connect(database_url) as conn:
        rows = conn.execute(
            "SELECT DISTINCT data->>'page_id', source_commit FROM entities WHERE kind = %s", (KIND,)
        ).fetchall()
        known = {(int(row[0]), row[1]) for row in rows}
        conn.commit()
        todo = [page for page in pages if (page["page_id"], str(page["revision"])) not in known]
        log.info("%d Seiten, %d neu oder geändert", len(pages), len(todo))
        if not todo:
            return

        encoder = GpuEncoder(device_id)
        pending: list[list[dict]] = []
        count, total, started = 0, 0, time.monotonic()

        def flush() -> None:
            nonlocal count, total
            texts = [row["content"] for rows_ in pending for row in rows_]
            encode_started = time.monotonic()
            vectors = encoder.encode(texts)
            write_started = time.monotonic()
            write_pages(conn, pending, vectors)
            total += len(texts)
            log.info(
                "%d Abschnitte, GPU %.1fs, Schreiben %.1fs, gesamt %.1f pro Sekunde", total,
                write_started - encode_started, time.monotonic() - write_started,
                total / (time.monotonic() - started),
            )
            pending.clear()
            count = 0

        for page in todo:
            page_rows = build_rows(page)
            if not page_rows:
                continue
            pending.append(page_rows)
            count += len(page_rows)
            if count >= WRITE_EVERY:
                flush()
        if pending:
            flush()
        log.info("Fertig: %d Abschnitte aus %d Seiten", total, len(todo))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("data/wiki_text/pages.jsonl"))
    parser.add_argument("--titles", type=Path, default=Path("data/wiki_text/titles.json"))
    parser.add_argument("--categories", type=Path, default=Path("data/wiki_text/categories.json"))
    parser.add_argument("--refresh-titles", action="store_true")
    parser.add_argument("--fetch-only", action="store_true")
    parser.add_argument("--rare-pets", action="store_true", help="Nur Seiten seltener zähmbarer Tiere")
    # Gerät 0 ist hier die 7900 XTX, Gerät 1 die viel langsamere Grafik im Prozessor.
    parser.add_argument("--device-id", type=int, default=0)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)

    settings = Settings()
    apply_schema(settings.database_url)
    if args.rare_pets:
        with connect(settings.database_url) as conn:
            titles = [row[0] for row in conn.execute(RARE_PETS_SQL)]
        pages = only_requested(fetch_all(titles, args.cache), titles)
        log.info("%d Titel seltener Tiere, %d Seiten mit Text", len(titles), len(pages))
        if not args.fetch_only:
            embed_and_store(settings.database_url, pages, args.device_id)
        return
    if args.titles.exists() and args.categories.exists() and not args.refresh_titles:
        titles = json.loads(args.titles.read_text(encoding="utf-8"))
        categories = json.loads(args.categories.read_text(encoding="utf-8"))
    else:
        titles, categories = collect_titles()
        args.titles.parent.mkdir(parents=True, exist_ok=True)
        args.titles.write_text(json.dumps(titles, ensure_ascii=False), encoding="utf-8")
        args.categories.write_text(json.dumps(categories, ensure_ascii=False), encoding="utf-8")
    pages = fetch_all(titles, args.cache) + category_pages(categories)
    log.info("%d Seiten mit Text", len(pages))
    if not args.fetch_only:
        embed_and_store(settings.database_url, pages, args.device_id)


if __name__ == "__main__":
    main()

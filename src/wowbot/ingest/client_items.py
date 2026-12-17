"""Lädt Items aus dem Forever-Client (wago.tools, ItemSparse), ganz ohne Embedding."""

import csv
import io
import logging
import urllib.parse
import urllib.request

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.versions import Digest, record_digest

log = logging.getLogger(__name__)

SOURCE_URL = "https://wago.tools/db2/ItemSparse/csv"
BRANCH = "wowf"
USER_AGENT = "wowforever-discord-bot"
UPSERT = """
    INSERT INTO client_items (id, name_en, name_de, description, description_de, quality, item_level,
                              required_level, inventory_type, delay_ms, sell_price, bonding)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (id) DO UPDATE SET
        name_en = EXCLUDED.name_en, name_de = EXCLUDED.name_de, description = EXCLUDED.description,
        description_de = EXCLUDED.description_de, quality = EXCLUDED.quality, item_level = EXCLUDED.item_level,
        required_level = EXCLUDED.required_level, inventory_type = EXCLUDED.inventory_type,
        delay_ms = EXCLUDED.delay_ms, sell_price = EXCLUDED.sell_price, bonding = EXCLUDED.bonding
"""


def parse_items(english_csv: str, german_csv: str) -> list[tuple]:
    german = {row["ID"]: row for row in csv.DictReader(io.StringIO(german_csv))}
    rows = []
    for row in csv.DictReader(io.StringIO(english_csv)):
        if not row["Display_lang"]:
            continue
        de = german.get(row["ID"], {})
        rows.append((
            int(row["ID"]),
            row["Display_lang"],
            de.get("Display_lang") or None,
            row["Description_lang"] or None,
            de.get("Description_lang") or None,
            int(row["OverallQualityID"]),
            int(row["ItemLevel"]),
            int(row["RequiredLevel"]),
            int(row["InventoryType"]),
            int(row["ItemDelay"]),
            int(row["SellPrice"]),
            int(row["Bonding"]),
        ))
    return rows


def _download(locale: str) -> str:
    query = urllib.parse.urlencode({"locale": locale, "branch": BRANCH})
    request = urllib.request.Request(f"{SOURCE_URL}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read().decode("utf-8")


def _fetch(locale: str, digest: Digest | None) -> str:
    text = _download(locale)
    if digest is not None:
        digest.add(f"ItemSparse {locale}", text)
    return text


def load_items(database_url: str, digest: Digest | None = None) -> int:
    items = parse_items(_fetch("enUS", digest), _fetch("deDE", digest))
    with connect(database_url) as conn, conn.transaction(), conn.cursor() as cur:
        cur.executemany(UPSERT, items)
    return len(items)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    apply_schema(settings.database_url)
    # Nur der lokale Aufruf hält die Version fest, der Bot lädt beim Start ohne.
    digest = Digest()
    log.info("%d Items geschrieben", load_items(settings.database_url, digest))
    with connect(settings.database_url) as conn:
        record_digest(conn, "wago:client_items", digest, branch=BRANCH)


if __name__ == "__main__":
    main()

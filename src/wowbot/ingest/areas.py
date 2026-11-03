"""Lädt Gebietsnamen aus der AreaTable des Spielclients, ganz ohne Embedding."""

import argparse
import csv
import io
import logging
import urllib.parse
import urllib.request

from wowbot.config import Settings
from wowbot.db import apply_schema, connect

log = logging.getLogger(__name__)

SOURCE_URL = "https://wago.tools/db2/AreaTable/csv"
USER_AGENT = "wowforever-discord-bot"


def _names(table_csv: str) -> dict[str, str]:
    return {row["ID"]: row["AreaName_lang"] for row in csv.DictReader(io.StringIO(table_csv))}


def parse_areas(
    english_csv: str, german_csv: str, newer_german_csv: str
) -> list[tuple[int, str, str | None, str | None, int]]:
    german, newer = _names(german_csv), _names(newer_german_csv)
    return [
        (
            int(row["ID"]),
            row["AreaName_lang"],
            german.get(row["ID"]) or None,
            newer.get(row["ID"]) or None,
            int(row["ParentAreaID"]),
        )
        for row in csv.DictReader(io.StringIO(english_csv))
        if row["AreaName_lang"]
    ]


def _download(locale: str, branch: str) -> str:
    query = urllib.parse.urlencode({"locale": locale, "branch": branch})
    request = urllib.request.Request(f"{SOURCE_URL}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", default="wow_classic_era")
    parser.add_argument("--newer-branch", default="wow_classic")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)

    settings = Settings()
    apply_schema(settings.database_url)
    areas = parse_areas(
        _download("enUS", args.branch), _download("deDE", args.branch), _download("deDE", args.newer_branch)
    )
    with connect(settings.database_url) as conn, conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO areas (id, name_en, name_de, name_de_alt, parent_id) VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET name_en = EXCLUDED.name_en, name_de = EXCLUDED.name_de,
                                           name_de_alt = EXCLUDED.name_de_alt, parent_id = EXCLUDED.parent_id
            """,
            areas,
        )
    log.info("%d Gebiete aus %s geschrieben", len(areas), args.branch)


if __name__ == "__main__":
    main()

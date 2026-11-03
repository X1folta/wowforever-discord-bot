"""Schreibt Quest-Fakten aus dem Export in die Datenbank, ganz ohne Embedding."""

import argparse
import json
import logging
from pathlib import Path

from psycopg.types.json import Jsonb

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.documents import zone_label

log = logging.getLogger(__name__)


def build_quest_facts(quests: list[dict], items: list[dict], support: dict) -> dict[int, dict]:
    rewards: dict[int, list[int]] = {}
    for item in items:
        for quest_id in item.get("questRewards") or []:
            rewards.setdefault(quest_id, []).append(item["id"])

    facts = {}
    for quest in quests:
        quest_id = quest["id"]
        entry: dict = {}
        xp = support["quest_xp"].get(str(quest_id))
        if xp:
            entry["experience"] = xp
        reputation = [
            {"faction": _faction(support, faction), "value": value}
            for faction, value in quest.get("reputationReward") or []
        ]
        if reputation:
            entry["reputation"] = reputation
        if quest_id in rewards:
            entry["reward_items"] = rewards[quest_id]
        facts[quest_id] = entry
    return facts


def _faction(support: dict, faction_id: int) -> str:
    name = support["factions"].get(str(faction_id))
    return zone_label(name) if name else f"#{faction_id}"


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)

    settings = Settings()
    apply_schema(settings.database_url)
    support = json.loads((args.directory / "forever_support.json").read_text(encoding="utf-8"))
    facts = build_quest_facts(
        _read_jsonl(args.directory / "forever_quest.jsonl"),
        _read_jsonl(args.directory / "forever_item.jsonl"),
        support,
    )
    zones = json.loads((args.directory / "forever_zones.json").read_text(encoding="utf-8"))
    with connect(settings.database_url) as conn, conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO zones (id, name) VALUES (%s, %s) ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name",
            [(int(zone_id), zone_label(name)) for zone_id, name in zones.items()],
        )
        # Merge, damit bereits gelesene Wiki-Werte erhalten bleiben.
        cur.executemany(
            "UPDATE entities SET facts = facts || %s WHERE kind = 'quest' AND id = %s",
            [(Jsonb(entry), quest_id) for quest_id, entry in facts.items()],
        )
    log.info("Fakten für %d Quests geschrieben", len(facts))


if __name__ == "__main__":
    main()

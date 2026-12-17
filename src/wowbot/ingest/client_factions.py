"""Lädt FactionTemplate und Faction aus dem Forever-Client (wago.tools). Schreibt nur diese zwei Tabellen.

Grundlage für die Angreifbarkeit von NPCs im Graphen, siehe wowbot.factions.
"""

import logging

from wowbot.config import Settings
from wowbot.db import apply_schema
from wowbot.ingest.client_world import Fetch, fetch, store_versioned

log = logging.getLogger(__name__)

SLOTS_TEMPLATE = 8
SLOTS_FACTION = 4


def _int(row: dict, key: str) -> int:
    return int(row[key] or 0)


def _low_mask(row: dict, slot: int) -> int:
    # 64-Bit-Maske in zwei vorzeichenbehafteten Hälften. Alle Classic-Rassen liegen in der unteren.
    value = _int(row, f"ReputationRaceMasks{slot}_0")
    return value if value in (-1, 0) else value & 0xFFFFFFFF


def build(get: Fetch = fetch) -> dict[str, list[tuple]]:
    templates = [
        (_int(r, "ID"), _int(r, "Faction"), _int(r, "FactionGroup"), _int(r, "FriendGroup"), _int(r, "EnemyGroup"),
         [_int(r, f"Enemies_{k}") for k in range(SLOTS_TEMPLATE)], [_int(r, f"Friend_{k}") for k in range(SLOTS_TEMPLATE)])
        for r in get("FactionTemplate", "enUS")
    ]
    factions = [
        (_int(r, "ID"), _int(r, "ReputationIndex"), [_low_mask(r, k) for k in range(SLOTS_FACTION)],
         [_int(r, f"ReputationClassMask_{k}") for k in range(SLOTS_FACTION)],
         [_int(r, f"ReputationFlags_{k}") for k in range(SLOTS_FACTION)])
        for r in get("Faction", "enUS")
    ]
    return {"client_faction_templates": templates, "client_factions": factions}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    apply_schema(settings.database_url)
    store_versioned(settings.database_url, build, "wago:client_factions")


if __name__ == "__main__":
    main()

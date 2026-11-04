"""Legt vorgeschlagene Grundfakten als offene Meldungen an. Gültig werden sie erst per /bestaetigen."""

import asyncio
import sys

from psycopg_pool import AsyncConnectionPool

from wowbot.config import Settings
from wowbot.corrections import CorrectionStore
from wowbot.db import apply_schema, configure_async

SYSTEM_USER = 0
PROPOSALS = [
    "Forever hat die neun Vanilla-Klassen: Krieger, Paladin, Jäger, Schurke, Priester, Schamane, Magier, "
    "Hexenmeister und Druide. Todesritter, Dämonenjäger, Mönche und Rufer gibt es dort nicht.",
    "Die Zwillingsklingen von Azzinoth und die Kriegsgleven von Azzinoth sind in Forever nicht erhältlich, "
    "sie wurden erst mit The Burning Crusade im Schwarzen Tempel eingeführt.",
]


async def main() -> None:
    settings = Settings()
    apply_schema(settings.database_url)
    pool = AsyncConnectionPool(settings.database_url, min_size=1, max_size=1, open=False, configure=configure_async)
    await pool.open(wait=True)
    store = CorrectionStore(pool, settings.embedding_model)
    for text in PROPOSALS:
        result = await store.report(text, SYSTEM_USER, None)
        print(f"Meldung #{result.report_id}: {'neu' if result.is_new else 'schon vorhanden'}")
    await pool.close()


if __name__ == "__main__":
    # psycopg kann unter Windows nicht mit der Standard-Eventloop arbeiten.
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())

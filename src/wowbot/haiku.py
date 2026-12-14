"""Ein WoW-Haiku pro Tag. Gespeichert, damit ein Neustart keins doppelt postet oder neu erzeugt."""

import logging
from datetime import date, datetime, time, timezone

from psycopg_pool import AsyncConnectionPool

from wowbot.agent_runs import RunStore, run_system
from wowbot.llm import Haiku, LLM

log = logging.getLogger(__name__)

LAUNCH = date(2026, 11, 4)
# 9 Uhr im Winter und 10 Uhr im Sommer in der Schweiz, ohne zusätzliches Zeitzonen-Paket.
POST_TIME = time(8, 0, tzinfo=timezone.utc)
RECENT_DAYS = 7
WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")

SYSTEM = """Du schreibst für eine Schweizer WoW-Gilde das Haiku des Tages auf Deutsch.

Thema ist World of Warcraft: Forever, gerne mit trockenem Humor: Wipes, Loot, Murlocs, Questen,
Reparaturkosten, das Lagerfeuer, Gasthäuser. Nimm Bezug auf den heutigen Tag, zum Beispiel
Wochentag oder Jahreszeit. Halte das Muster 5-7-5 Silben ein, drei Zeilen, keine Überschrift.
Wiederhole weder Motiv noch Pointe der letzten Tage."""


def day_context(day: date) -> str:
    since = (day - LAUNCH).days
    launch = f"Tag {since} seit dem Launch von Forever" if since >= 0 else "Forever startet bald"
    return f"Heute ist {WEEKDAYS[day.weekday()]}, der {day:%d.%m.%Y}. {launch}."


def format_haiku(text: str) -> str:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return "**Haiku des Tages**\n" + "\n".join(f"*{line.strip('*_ ')}*" for line in lines)


def is_due(now: datetime, posted: bool) -> bool:
    return not posted and now.astimezone(timezone.utc).time() >= POST_TIME.replace(tzinfo=None)


class HaikuStore:
    def __init__(self, pool: AsyncConnectionPool, llm: LLM, runs: RunStore):
        self.pool = pool
        self.llm = llm
        self.runs = runs

    async def today(self, day: date) -> str:
        async with self.pool.connection() as conn:
            row = await (await conn.execute("SELECT text FROM daily_haikus WHERE day = %s", (day,))).fetchone()
            if row:
                return row[0]
            recent = await (
                await conn.execute(
                    "SELECT text FROM daily_haikus WHERE day < %s ORDER BY day DESC LIMIT %s", (day, RECENT_DAYS)
                )
            ).fetchall()
        history = "\n\n".join(text for (text,) in recent) or "(noch keine)"

        async def write() -> str:
            result = await self.llm.complete(SYSTEM, f"{day_context(day)}\n\nLetzte Haikus:\n{history}", Haiku)
            return result.parsed.text.strip()

        # Auch über /haiku ausgelöst eine Hintergrundaufgabe, das Haiku gehört allen.
        text = await run_system(self.runs, "haiku", write)
        async with self.pool.connection() as conn:
            # Bei zwei gleichzeitigen Aufrufen gewinnt der erste, beide zeigen denselben Text.
            row = await (
                await conn.execute(
                    """
                    INSERT INTO daily_haikus (day, text) VALUES (%s, %s)
                    ON CONFLICT (day) DO UPDATE SET day = EXCLUDED.day
                    RETURNING text
                    """,
                    (day, text),
                )
            ).fetchone()
        return row[0]

    async def is_posted(self, day: date) -> bool:
        async with self.pool.connection() as conn:
            row = await (
                await conn.execute("SELECT posted_at IS NOT NULL FROM daily_haikus WHERE day = %s", (day,))
            ).fetchone()
        return bool(row and row[0])

    async def mark_posted(self, day: date) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("UPDATE daily_haikus SET posted_at = now() WHERE day = %s", (day,))

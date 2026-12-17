"""Meldungen und bestätigte Fakten. Text von Nutzern erreicht das Modell erst nach Admin-Freigabe."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

from wowbot.embeddings import embed
from wowbot.retrieval import Hit

# Ähnlich genug, um als dieselbe Meldung zu zählen. Von Hand gesetzt, noch nicht kalibriert.
GROUP_MIN_COSINE = 0.80
MAX_FACTS_IN_CONTEXT = 15
FACT_NAME = "Bestätigte Angabe"

NEAREST_OPEN_SQL = """
    SELECT id, 1 - (embedding <=> %(vector)s::vector) AS cosine
    FROM reports WHERE status = 'open'
    ORDER BY embedding <=> %(vector)s::vector
    LIMIT 1
"""
INSERT_REPORT_SQL = """
    INSERT INTO reports (text, embedding, channel_id, message_id)
    VALUES (%s, %s::vector, %s, %s) RETURNING id
"""
VOTE_SQL = "INSERT INTO report_votes (report_id, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING"
COUNT_VOTES_SQL = "SELECT count(*) FROM report_votes WHERE report_id = %s"
OPEN_REPORTS_SQL = """
    SELECT r.id, r.text, count(v.user_id) AS votes, a.question
    FROM reports r
    LEFT JOIN report_votes v ON v.report_id = r.id
    LEFT JOIN answers a ON a.message_id = r.message_id
    WHERE r.status = 'open'
    GROUP BY r.id, a.question
    ORDER BY votes DESC, r.id
"""
DISLIKED_SQL = """
    SELECT a.question, a.channel_id, a.message_id
    FROM answers a
    JOIN feedback f ON f.message_id = a.message_id AND f.value = -1
    WHERE NOT EXISTS (SELECT 1 FROM reports r WHERE r.message_id = a.message_id)
    GROUP BY a.message_id
    ORDER BY a.created_at DESC
    LIMIT %s
"""
LATEST_ANSWER_SQL = "SELECT message_id FROM answers WHERE channel_id = %s ORDER BY created_at DESC LIMIT 1"
DECIDE_SQL = """
    UPDATE reports SET status = %s, decided_by = %s, decided_at = now()
    WHERE id = %s AND status = 'open' RETURNING text, embedding
"""
INSERT_FACT_SQL = """
    INSERT INTO confirmed_facts (statement, embedding, author_id, report_id, entity_id, author_name)
    VALUES (%s, %s::vector, %s, %s, %s, %s) RETURNING id
"""
NO_OWNER_SQL = "SELECT id, author_id FROM confirmed_facts WHERE author_name IS NULL ORDER BY id"
SET_OWNER_SQL = "UPDATE confirmed_facts SET author_name = %s WHERE id = %s AND author_name IS NULL"
NODE_EXISTS_SQL = "SELECT 1 FROM kg_nodes WHERE id = %s"
LIST_FACTS_SQL = "SELECT id, statement FROM confirmed_facts WHERE active ORDER BY id"
REMOVE_FACT_SQL = "UPDATE confirmed_facts SET active = false WHERE id = %s AND active RETURNING id"
# Prüfaufgaben aus kg_drift, nur aus Läufen, die zur Freigabe stehen oder angewendet sind. Pro Fakt der neueste.
OPEN_DRIFT_SQL = """
    SELECT DISTINCT ON (d.fact_id) d.fact_id, d.entity_id, d.kind, f.statement
    FROM kg_drift d
    JOIN confirmed_facts f ON f.id = d.fact_id
    JOIN ingest_runs r ON r.id = d.run_id
    WHERE d.decision IS NULL AND d.kind <> 'unchanged' AND f.active AND r.status IN ('held', 'applied')
    ORDER BY d.fact_id, d.run_id DESC
"""
DECIDE_DRIFT_SQL = """
    UPDATE kg_drift SET decision = %(decision)s, decided_by = %(admin)s, decided_at = now()
    WHERE fact_id = %(fact)s AND decision IS NULL AND kind <> 'unchanged'
"""
# Ein zurückgenommener Fakt verschwindet sofort aus dem Graphen, nicht erst beim nächsten Update.
DROP_FACT_NODE_SQL = (
    "DELETE FROM kg_edges WHERE src = %(node)s",
    "DELETE FROM kg_skipped WHERE src = %(node)s",
    "DELETE FROM kg_nodes WHERE id = %(node)s",
)
# MATERIALIZED, damit Postgres alle Fakten bewertet und keine durch einen Index verliert.
RELEVANT_FACTS_SQL = """
    WITH active AS MATERIALIZED (SELECT id, statement, embedding FROM confirmed_facts WHERE active)
    SELECT id, statement FROM active
    ORDER BY embedding <=> %(vector)s::vector
    LIMIT %(limit)s
"""


@dataclass(frozen=True)
class ReportResult:
    report_id: int
    votes: int
    is_new: bool


@dataclass(frozen=True)
class OpenReport:
    report_id: int
    text: str
    votes: int
    question: str | None


class CorrectionStore:
    def __init__(self, pool: AsyncConnectionPool, model_name: str):
        self.pool = pool
        self.model_name = model_name

    async def _vector(self, text: str) -> list[float]:
        vectors = await asyncio.to_thread(embed, [text], self.model_name)
        return vectors[0].tolist()

    async def report(self, text: str, user_id: int, channel_id: int | None) -> ReportResult:
        vector = await self._vector(text)
        async with self.pool.connection() as conn, conn.transaction():
            nearest = await (await conn.execute(NEAREST_OPEN_SQL, {"vector": vector})).fetchone()
            is_new = not nearest or nearest[1] < GROUP_MIN_COSINE
            if is_new:
                latest = None
                if channel_id:
                    latest = await (await conn.execute(LATEST_ANSWER_SQL, (channel_id,))).fetchone()
                created = await conn.execute(
                    INSERT_REPORT_SQL, (text, vector, channel_id, latest[0] if latest else None)
                )
                report_id = (await created.fetchone())[0]
            else:
                report_id = nearest[0]
            await conn.execute(VOTE_SQL, (report_id, user_id))
            votes = (await (await conn.execute(COUNT_VOTES_SQL, (report_id,))).fetchone())[0]
        return ReportResult(report_id, votes, is_new)

    async def open_reports(self) -> list[OpenReport]:
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(OPEN_REPORTS_SQL)).fetchall()
        return [OpenReport(*row) for row in rows]

    async def disliked_answers(self, limit: int = 5) -> list[tuple[str, int, int]]:
        async with self.pool.connection() as conn:
            return await (await conn.execute(DISLIKED_SQL, (limit,))).fetchall()

    async def confirm(self, report_id: int, admin_id: int, statement: str | None,
                      entity_id: str | None = None, admin_name: str | None = None) -> int | None:
        """Liefert die ID des neuen Fakts oder None, wenn die Meldung nicht mehr offen ist."""
        async with self.pool.connection() as conn, conn.transaction():
            row = await (await conn.execute(DECIDE_SQL, ("confirmed", admin_id, report_id))).fetchone()
            if not row:
                return None
            # Eine umformulierte Aussage braucht einen eigenen Vektor.
            vector = await self._vector(statement) if statement else row[1]
            created = await conn.execute(
                INSERT_FACT_SQL, (statement or row[0], vector, admin_id, report_id, entity_id, admin_name))
            return (await created.fetchone())[0]

    async def reject(self, report_id: int, admin_id: int) -> bool:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(DECIDE_SQL, ("rejected", admin_id, report_id))).fetchone()
        return bool(row)

    async def add_fact(self, statement: str, admin_id: int, entity_id: str | None = None,
                       admin_name: str | None = None) -> int:
        vector = await self._vector(statement)
        async with self.pool.connection() as conn:
            created = await conn.execute(INSERT_FACT_SQL, (statement, vector, admin_id, None, entity_id, admin_name))
            return (await created.fetchone())[0]

    async def node_exists(self, entity_id: str) -> bool:
        async with self.pool.connection() as conn:
            return bool(await (await conn.execute(NODE_EXISTS_SQL, (entity_id,))).fetchone())

    async def list_facts(self) -> list[tuple[int, str]]:
        async with self.pool.connection() as conn:
            return await (await conn.execute(LIST_FACTS_SQL)).fetchall()

    async def facts_without_owner(self) -> list[tuple[int, int]]:
        async with self.pool.connection() as conn:
            return await (await conn.execute(NO_OWNER_SQL)).fetchall()

    async def set_owner(self, fact_id: int, name: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(SET_OWNER_SQL, (name, fact_id))

    async def remove_fact(self, fact_id: int, admin_id: int) -> bool:
        # Nur deaktiviert, damit sich nachvollziehen lässt, was einmal galt.
        async with self.pool.connection() as conn, conn.transaction():
            if not await (await conn.execute(REMOVE_FACT_SQL, (fact_id,))).fetchone():
                return False
            await conn.execute(DECIDE_DRIFT_SQL, {"decision": "withdraw", "admin": admin_id, "fact": fact_id})
            for statement in DROP_FACT_NODE_SQL:
                await conn.execute(statement, {"node": f"fact:{fact_id}"})
        return True

    async def open_drift(self) -> list[tuple[int, str, str, str]]:
        async with self.pool.connection() as conn:
            return await (await conn.execute(OPEN_DRIFT_SQL)).fetchall()

    async def keep_fact(self, fact_id: int, admin_id: int) -> int:
        """Schliesst die offenen Prüfaufgaben eines Fakts, der Fakt bleibt gültig."""
        async with self.pool.connection() as conn:
            done = await conn.execute(DECIDE_DRIFT_SQL, {"decision": "keep", "admin": admin_id, "fact": fact_id})
            return done.rowcount

    async def relevant(self, queries: list[str], lang: str) -> list[Hit]:
        async with self.pool.connection() as conn:
            has_facts = await (await conn.execute("SELECT 1 FROM confirmed_facts WHERE active LIMIT 1")).fetchone()
        if not has_facts:
            return []
        vector = await self._vector(" ".join(queries))
        async with self.pool.connection() as conn:
            rows = await (
                await conn.execute(RELEVANT_FACTS_SQL, {"vector": vector, "limit": MAX_FACTS_IN_CONTEXT})
            ).fetchall()
        return [Hit("fact", row[0], FACT_NAME, None, False, "manual", lang, row[1], 1.0) for row in rows]


async def backfill_owners(store, name_of: Callable[[int], Awaitable[str | None]]) -> tuple[int, int]:
    """Trägt den Anzeigenamen älterer Fakten nach. Liefert (nachgetragen, ohne Namen geblieben)."""
    done = missing = 0
    for fact_id, author_id in await store.facts_without_owner():
        name = await name_of(author_id)
        if name:
            await store.set_owner(fact_id, name)
            done += 1
        else:
            missing += 1
    return done, missing

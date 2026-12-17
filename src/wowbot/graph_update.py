"""Graph-Updates: lokal gebauter Dump, auf dem Server geprüft und von einem Admin freigegeben (ADR-032).

Alles läuft als SQL in der Datenbank, der Graph wird nie als Ganzes in Python geladen.
"""

from enum import StrEnum

import psycopg
from psycopg.types.json import Jsonb

# Ab hier stehen in schema.sql die Objekte für Graph-Updates, die DB-Tests führen nur diesen Teil aus.
SCHEMA_MARKER = "-- Graph-Updates (ADR-032)"


class Status(StrEnum):
    RUNNING = "running"
    HELD = "held"
    APPROVED = "approved"
    APPLIED = "applied"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"
    FAILED = "failed"


# Gleiche Liste wie der Trigger ingest_runs_check_status in schema.sql.
TRANSITIONS: dict[Status, set[Status]] = {
    Status.RUNNING: {Status.HELD, Status.FAILED},
    Status.HELD: {Status.APPROVED, Status.REJECTED},
    Status.APPROVED: {Status.APPLIED, Status.FAILED},
    Status.APPLIED: {Status.ROLLED_BACK},
}
FINISHED = {Status.APPLIED, Status.REJECTED, Status.FAILED}


class TransitionError(RuntimeError):
    pass


class RunInProgress(RuntimeError):
    pass


def allowed(old: Status, new: Status) -> bool:
    return new in TRANSITIONS.get(old, set())


START_SQL = """
    INSERT INTO ingest_runs (dump, versions_before, versions_after)
    VALUES (%s, coalesce((SELECT versions_after FROM ingest_runs WHERE status = 'applied'
                          ORDER BY finished_at DESC LIMIT 1), '{}'), %s)
    RETURNING id
"""
TRANSITION_SQL = """
    UPDATE ingest_runs SET status = %(new)s,
        decided_by = coalesce(%(decided_by)s, decided_by),
        decided_at = CASE WHEN %(decided_by)s::bigint IS NULL THEN decided_at ELSE now() END,
        detail = coalesce(%(detail)s, detail),
        finished_at = CASE WHEN %(finished)s THEN now() ELSE finished_at END
    WHERE id = %(id)s AND status = ANY(%(from)s)
    RETURNING id
"""


def start_run(conn: psycopg.Connection, dump: str, versions: dict) -> int:
    """Legt einen Lauf an. Ist schon einer offen, scheitert das am eindeutigen Index ingest_runs_one_open."""
    try:
        with conn.transaction():
            return conn.execute(START_SQL, (dump, Jsonb(versions))).fetchone()[0]
    except psycopg.errors.UniqueViolation:
        raise RunInProgress("Es läuft schon ein Graph-Update, zuerst freigeben, ablehnen oder abbrechen") from None


def transition(conn: psycopg.Connection, run_id: int, new: Status, *, decided_by: int | None = None,
               detail: str | None = None) -> None:
    sources = [old.value for old, targets in TRANSITIONS.items() if new in targets]
    row = conn.execute(TRANSITION_SQL, {
        "new": new.value, "decided_by": decided_by, "detail": detail, "finished": new in FINISHED,
        "id": run_id, "from": sources}).fetchone()
    if row is None:
        raise TransitionError(f"Lauf {run_id} lässt sich nicht auf {new.value} setzen")

"""Umzug der Budget-Absagen auf over_budget, gegen eine temporäre agent_runs mit dem alten CHECK."""

from importlib import resources

import psycopg
import pytest

from conftest import database_url

pytestmark = pytest.mark.db

OLD = """CREATE TEMP TABLE agent_runs (
    id serial PRIMARY KEY, kind text NOT NULL, status text NOT NULL CONSTRAINT agent_runs_status_check
    CHECK (status IN ('proposed', 'approved', 'rejected', 'expired', 'executed', 'failed', 'undone'))
) ON COMMIT DROP"""


def migration() -> str:
    schema = resources.files("wowbot.db").joinpath("schema.sql").read_text(encoding="utf-8")
    start = schema.index("-- Budget-Absagen als eigener Status")
    return schema[start:schema.index("$$;", start) + 3]


def test_db_budget_refusals_move_to_over_budget_once():
    with psycopg.connect(database_url()) as conn, conn.transaction(force_rollback=True):
        conn.execute(OLD)
        conn.execute("INSERT INTO agent_runs (kind, status) VALUES ('question', 'rejected'), ('steward', 'rejected'),"
                     " ('question', 'executed')")
        conn.execute(migration())
        conn.execute("INSERT INTO agent_runs (kind, status) VALUES ('question', 'over_budget')")
        # Ein zweiter Lauf ändert nichts mehr, auch keine spätere Ablehnung eines Admins.
        conn.execute("INSERT INTO agent_runs (kind, status) VALUES ('steward', 'rejected')")
        conn.execute(migration())
        rows = conn.execute("SELECT kind, status FROM agent_runs ORDER BY id").fetchall()
        assert rows == [("question", "over_budget"), ("steward", "rejected"), ("question", "executed"),
                        ("question", "over_budget"), ("steward", "rejected")]
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("INSERT INTO agent_runs (kind, status) VALUES ('question', 'unbekannt')")

"""Graph-Updates gegen echtes Postgres (pytest -m db). Ohne Datenbank übersprungen.

Der Abschnitt für Graph-Updates aus schema.sql läuft in einer Transaktion, die am Ende zurückgerollt wird.
"""

from importlib import resources

import psycopg
import pytest
from conftest import database_url

from wowbot.graph_update import SCHEMA_MARKER, RunInProgress, Status, TransitionError, start_run, transition
from wowbot.ingest.versions import Digest, record, record_digest

pytestmark = pytest.mark.db


def update_schema() -> str:
    schema = resources.files("wowbot.db").joinpath("schema.sql").read_text(encoding="utf-8")
    return schema[schema.index(SCHEMA_MARKER):]


@pytest.fixture
def conn():
    with psycopg.connect(database_url()) as connection:
        with connection.transaction(force_rollback=True):
            connection.execute(update_schema())
            yield connection


def status(conn, run_id):
    return conn.execute("SELECT status FROM ingest_runs WHERE id = %s", (run_id,)).fetchone()[0]


def test_db_run_starts_running_with_versions_of_the_last_applied_run(conn):
    first = start_run(conn, "graph-1.dump", {"questiedb": {"version": "a"}})
    transition(conn, first, Status.HELD)
    transition(conn, first, Status.APPROVED, decided_by=7)
    transition(conn, first, Status.APPLIED)
    second = start_run(conn, "graph-2.dump", {"questiedb": {"version": "b"}})
    row = conn.execute("SELECT status, versions_before, versions_after, finished_at FROM ingest_runs WHERE id = %s",
                       (second,)).fetchone()
    assert row == ("running", {"questiedb": {"version": "a"}}, {"questiedb": {"version": "b"}}, None)
    decided = conn.execute("SELECT decided_by, finished_at IS NOT NULL FROM ingest_runs WHERE id = %s",
                           (first,)).fetchone()
    assert decided == (7, True)


def test_db_forbidden_change_is_refused_by_code_and_trigger(conn):
    run = start_run(conn, "graph.dump", {})
    with pytest.raises(TransitionError):
        transition(conn, run, Status.APPLIED)
    assert status(conn, run) == "running"
    with pytest.raises(psycopg.errors.RaiseException):
        with conn.transaction():
            conn.execute("UPDATE ingest_runs SET status = 'applied' WHERE id = %s", (run,))
    with pytest.raises(psycopg.errors.RaiseException):
        with conn.transaction():
            conn.execute("INSERT INTO ingest_runs (status) VALUES ('held')")


def test_db_second_decision_on_the_same_run_fails(conn):
    run = start_run(conn, "graph.dump", {})
    transition(conn, run, Status.HELD)
    transition(conn, run, Status.REJECTED, decided_by=1)
    with pytest.raises(TransitionError):
        transition(conn, run, Status.APPROVED, decided_by=2)
    assert status(conn, run) == "rejected"


def test_db_only_one_open_run_at_a_time(conn):
    run = start_run(conn, "graph-1.dump", {})
    transition(conn, run, Status.HELD)
    with pytest.raises(RunInProgress):
        start_run(conn, "graph-2.dump", {})
    transition(conn, run, Status.REJECTED, decided_by=1)
    assert status(conn, start_run(conn, "graph-2.dump", {})) == "running"


def test_db_confirmed_fact_keeps_the_display_name(conn):
    conn.execute("INSERT INTO confirmed_facts (statement, embedding, author_id, author_name) "
                 "VALUES ('Aussage', array_fill(0, ARRAY[1024])::vector, 7, 'Tank Toni')")
    assert conn.execute("SELECT author_name FROM confirmed_facts WHERE author_id = 7").fetchone() == ("Tank Toni",)


def test_db_source_versions_end_up_in_the_dump_manifest(conn):
    record(conn, "questiedb", "31cc4af")
    record(conn, "questiedb", "4f2e9b1", {"locale": "deDE"})
    digest = Digest()
    digest.add("Faction enUS", "ID\n1\n")
    record_digest(conn, "wago:client_factions", digest, branch="wowf")
    manifest = conn.execute("SELECT dump_manifest('wowbot-graph-1.dump', 'abc')").fetchone()[0]
    assert (manifest["dump"], manifest["sha256"]) == ("wowbot-graph-1.dump", "abc")
    assert manifest["sources"]["questiedb"]["version"] == "4f2e9b1"
    assert manifest["sources"]["questiedb"]["detail"] == {"locale": "deDE"}
    wago = manifest["sources"]["wago:client_factions"]
    assert wago["version"] == digest.version and wago["detail"]["branch"] == "wowf" and wago["fetched_at"]

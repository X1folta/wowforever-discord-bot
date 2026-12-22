"""Graph-Updates gegen echtes Postgres (pytest -m db). Ohne Datenbank übersprungen.

Der Abschnitt für Graph-Updates aus schema.sql läuft in einer Transaktion, die am Ende zurückgerollt wird.
"""

from importlib import resources

import psycopg
import pytest
from conftest import database_url

from wowbot.graph_update import (
    CLIENT_TABLES,
    GRAPH_TABLES,
    SCHEMA_MARKER,
    RunInProgress,
    Schemas,
    Status,
    TransitionError,
    apply_run,
    check_run,
    data_status,
    fact_graph_statements,
    month_cost,
    prepare,
    record_goldset,
    reject_run,
    rollback_run,
    start_run,
    transition,
)
from wowbot.corrections import DECIDE_DRIFT_SQL, OPEN_DRIFT_SQL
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


# Eigene Schemas statt public, damit die Tests den echten Graphen nicht anfassen.
TEST = Schemas(live="t_live", next="t_next", prev="t_prev", view="t_view")
NODE = ("INSERT INTO {}.kg_nodes (id, type, name_en, props, source, trust) "
        "VALUES (%s, %s, %s, %s::jsonb, %s, %s)")
EDGE = "INSERT INTO {}.kg_edges (src, rel, dst, source, trust) VALUES (%s, %s, %s, %s, %s)"


def fill(conn, schema, nodes, edges=()):
    for node_id, source in nodes:
        conn.execute(NODE.format(schema), (node_id, node_id.split(":")[0], node_id, "{}", source,
                                           "confirmed" if source == "confirmed" else "game_data"))
    for src, rel, dst in edges:
        conn.execute(EDGE.format(schema), (src, rel, dst, "cmangos", "game_data"))


# Eine Zeile pro Client- und Fraktionstabelle, item_ids legt die Zeilen in client_items fest.
CLIENT_ROWS = {
    "client_names": "INSERT INTO {}.client_names (kind, id, name_en) VALUES ('spell', 1, 'Spell')",
    "client_recipes": "INSERT INTO {}.client_recipes (spell_id, skill_id, skill_yellow, skill_grey) VALUES (1, 2, 3, 4)",
    "client_recipe_reagents": "INSERT INTO {}.client_recipe_reagents (spell_id, item_id, count) VALUES (1, 3, 2)",
    "client_mounts": "INSERT INTO {}.client_mounts (spell_id, name_en) VALUES (5, 'Mount')",
    "client_maps": "INSERT INTO {}.client_maps (id, max_players, is_raid) VALUES (0, 40, false)",
    "client_faction_templates": "INSERT INTO {}.client_faction_templates VALUES (1, 2, 3, 4, 5, '{{}}', '{{}}')",
    "client_factions": "INSERT INTO {}.client_factions VALUES (2, 0, '{{}}', '{{}}', '{{}}')",
}
ITEM = ("INSERT INTO {}.client_items (id, name_en, quality, item_level, required_level, inventory_type, delay_ms, "
        "sell_price, bonding) VALUES (%s, %s, 1, 1, 0, 0, 0, 0, 0)")


def fill_client(conn, schema, item_ids=(3,), skip=()):
    for table, text in CLIENT_ROWS.items():
        if table not in skip:
            conn.execute(text.format(schema))
    if "client_items" not in skip:
        for item_id in item_ids:
            conn.execute(ITEM.format(schema), (item_id, f"Item {item_id}"))


@pytest.fixture
def graph(conn):
    conn.execute("CREATE SCHEMA t_live")
    for table in GRAPH_TABLES:
        conn.execute(f"CREATE TABLE t_live.{table} (LIKE public.{table} INCLUDING ALL)")
    fill(conn, "t_live", [("npc:1", "questie"), ("npc:2", "questie"), ("item:3", "client"), ("fact:77", "confirmed")],
         [("npc:1", "drops", "item:3")])
    fill_client(conn, "t_live")
    return conn


def rows(conn, schema, table="kg_nodes", key="id"):
    return {row[0] for row in conn.execute(f"SELECT {key} FROM {schema}.{table}")}


def held_run(conn, next_nodes, next_edges=(), item_ids=(3,), skip=()):
    run = start_run(conn, "wowbot-graph-1.dump", {"questiedb": {"version": "b"}})
    prepare(conn, TEST)
    fill(conn, "t_next", next_nodes, next_edges)
    fill_client(conn, "t_next", item_ids, skip)
    return run, check_run(conn, run, TEST)


def add_fact(conn, entity, owner=None, active=True):
    return conn.execute(
        "INSERT INTO confirmed_facts (statement, embedding, author_id, author_name, entity_id, active) "
        "VALUES ('Aussage', array_fill(0, ARRAY[1024])::vector, 7, %s, %s, %s) RETURNING id",
        (owner, entity, active)).fetchone()[0]


def test_db_prepare_creates_empty_shadow_tables_with_reader_views(graph):
    prepare(graph, TEST)
    for table in GRAPH_TABLES:
        assert graph.execute(f"SELECT count(*) FROM t_next.{table}").fetchone() == (0,)
    indexes = "SELECT count(*) FROM pg_indexes WHERE schemaname = %s AND tablename = 'kg_nodes'"
    assert graph.execute(indexes, ("t_next",)).fetchone() == graph.execute(indexes, ("public",)).fetchone()
    columns = ("SELECT array_agg(column_name::text ORDER BY ordinal_position) FROM information_schema.columns "
               "WHERE table_schema = %s AND table_name = %s")
    for view in ("kg_nodes", "kg_edges"):
        assert graph.execute(columns, ("t_view", view)).fetchone() == graph.execute(columns, ("bot_read", view)).fetchone()
    graph.execute("SET LOCAL ROLE wowbot_reader")
    assert graph.execute("SELECT count(*) FROM t_view.kg_nodes").fetchone() == (0,)
    graph.execute("RESET ROLE")


def test_db_fact_nodes_come_from_the_server_facts_with_owner(graph):
    known = add_fact(graph, "npc:1", owner="Tank Toni")
    missing = add_fact(graph, "npc:999")
    inactive = add_fact(graph, "npc:2", active=False)
    general = add_fact(graph, None)
    run, counts = held_run(graph, [("npc:1", "questie"), ("npc:2", "questie")])
    nodes = {row[0]: row[1:] for row in graph.execute(
        "SELECT id, props, source, trust, name_de FROM t_next.kg_nodes WHERE type = 'fact'")}
    assert nodes[f"fact:{known}"] == ({"statement": "Aussage", "owner": "Tank Toni"}, "confirmed", "confirmed",
                                      f"Bestätigte Angabe #{known}")
    # Wie zuvor im Graph-Ingest: Knoten auch ohne Ziel, nur die Kante fehlt und steht in kg_skipped.
    assert nodes[f"fact:{missing}"][0] == {"statement": "Aussage"}
    assert f"fact:{inactive}" not in nodes and f"fact:{general}" not in nodes
    edges = graph.execute("SELECT src, dst, props FROM t_next.kg_edges WHERE rel = 'describes'").fetchall()
    assert (f"fact:{known}", "npc:1", {"owner": "Tank Toni"}) in edges
    assert not [edge for edge in edges if edge[0] == f"fact:{missing}"]
    skipped = graph.execute("SELECT missing FROM t_next.kg_skipped WHERE src = %s", (f"fact:{missing}",)).fetchone()
    assert skipped == (["npc:999"],)
    assert counts["facts"]["edges"] >= 1 and counts["facts"]["without_owner"] >= 1 and status(graph, run) == "held"
    # Der Fakt ohne entity_id bekommt keinen Knoten, zählt aber als ohne Bezug.
    assert counts["facts"]["unlinked"] >= 1


def test_db_check_flags_more_than_five_percent_removed(graph):
    run = start_run(graph, "wowbot-graph-1.dump", {})
    prepare(graph, TEST)
    fill(graph, "t_next", [("npc:1", "questie"), ("item:3", "client"), ("npc:4", "questie")],
         [("npc:1", "drops", "item:3")])
    fill_client(graph, "t_next")
    # Nur eine neue Version, kein neuer Inhalt.
    graph.execute("UPDATE t_next.kg_nodes SET source_version = 'c2' WHERE id = 'npc:1'")
    counts = check_run(graph, run, TEST)
    nodes = counts["tables"]["kg_nodes"]
    # fact:77 kommt aus confirmed_facts und zählt nicht als gelöscht.
    assert (nodes["live"], nodes["next"], nodes["added"], nodes["removed"], nodes["changed"]) == (3, 3, 1, 1, 0)
    assert counts["flagged"] == ["kg_nodes"] and counts["removed_share"]["kg_edges"] == 0
    stored = graph.execute("SELECT status, counts FROM ingest_runs WHERE id = %s", (run,)).fetchone()
    assert stored == ("held", counts)


def test_db_check_fails_on_an_empty_shadow_graph(graph):
    run, counts = held_run(graph, [])
    assert status(graph, run) == "failed" and counts["empty"] == ["kg_nodes"]
    assert "leer" in graph.execute("SELECT detail FROM ingest_runs WHERE id = %s", (run,)).fetchone()[0]


def test_db_check_fails_when_the_dump_lacks_client_tables(graph):
    # Ein Dump von vor ADR-037 enthält sie nicht, der Tausch würde sie auf dem Server leeren.
    run, counts = held_run(graph, [("npc:1", "questie")], skip=CLIENT_TABLES)
    assert status(graph, run) == "failed" and counts["empty"] == list(CLIENT_TABLES)
    detail = graph.execute("SELECT detail FROM ingest_runs WHERE id = %s", (run,)).fetchone()[0]
    assert "client_items" in detail and "client_maps" in detail


def test_db_check_counts_client_tables_and_flags_a_drop(graph):
    graph.execute(ITEM.format("t_live"), (4, "Item 4"))
    run, counts = held_run(graph, [("npc:1", "questie"), ("npc:2", "questie"), ("item:3", "client")])
    assert counts["tables"]["client_items"] == {"live": 2, "next": 1}
    assert counts["tables"]["client_names"] == {"live": 1, "next": 1}
    assert counts["removed_share"]["client_items"] == 0.5 and "client_items" in counts["flagged"]
    assert status(graph, run) == "held"


def test_db_apply_swaps_in_one_transaction_and_rollback_restores(graph):
    run, _ = held_run(graph, [("npc:1", "questie"), ("npc:5", "questie")], item_ids=(3, 8))
    assert apply_run(graph, run, 7, TEST) is Status.APPLIED
    assert rows(graph, "t_live") == {"npc:1", "npc:5"}
    assert rows(graph, "t_live", "client_items") == {3, 8} and rows(graph, "t_prev", "client_items") == {3}
    assert rows(graph, "t_prev") == {"npc:1", "npc:2", "item:3", "fact:77"}
    assert graph.execute("SELECT to_regnamespace('t_next')").fetchone() == (None,)
    assert graph.execute("SELECT status, decided_by FROM ingest_runs WHERE id = %s", (run,)).fetchone() == ("applied", 7)
    rollback_run(graph, run, 8, TEST)
    assert rows(graph, "t_live") == {"npc:1", "npc:2", "item:3", "fact:77"}
    assert rows(graph, "t_live", "kg_edges", "src") == {"npc:1"}
    assert rows(graph, "t_live", "client_items") == {3}
    assert graph.execute("SELECT status, rolled_back_by FROM ingest_runs WHERE id = %s", (run,)).fetchone() == (
        "rolled_back", 8)


def test_db_failed_swap_keeps_the_live_graph(graph):
    run, _ = held_run(graph, [("npc:1", "questie")])
    graph.execute("DROP TABLE t_next.client_factions")
    assert apply_run(graph, run, 7, TEST) is Status.FAILED
    assert rows(graph, "t_live") == {"npc:1", "npc:2", "item:3", "fact:77"}
    row = graph.execute("SELECT status, decided_by, detail FROM ingest_runs WHERE id = %s", (run,)).fetchone()
    assert row[:2] == ("failed", 7) and "Tausch" in row[2]


def test_db_reject_drops_the_shadow_tables(graph):
    run, _ = held_run(graph, [("npc:1", "questie")])
    reject_run(graph, run, 7, TEST)
    assert status(graph, run) == "rejected" and rows(graph, "t_live") == {"npc:1", "npc:2", "item:3", "fact:77"}
    assert graph.execute("SELECT to_regnamespace('t_next'), to_regnamespace('t_view')").fetchone() == (None, None)


def test_db_only_the_latest_applied_run_can_be_rolled_back(graph):
    first, _ = held_run(graph, [("npc:1", "questie")])
    apply_run(graph, first, 7, TEST)
    second, _ = held_run(graph, [("npc:6", "questie")])
    apply_run(graph, second, 7, TEST)
    with pytest.raises(TransitionError):
        rollback_run(graph, first, 8, TEST)
    rollback_run(graph, second, 8, TEST)
    # Auch danach nicht: kg_prev hält jetzt den Stand vor dem zweiten Lauf.
    with pytest.raises(TransitionError):
        rollback_run(graph, first, 8, TEST)
    assert rows(graph, "t_live") == {"npc:1"}


def test_db_drift_marks_changed_missing_and_unchanged_facts(graph):
    same, gone, changed = add_fact(graph, "npc:1"), add_fact(graph, "npc:2"), add_fact(graph, "item:3")
    run = start_run(graph, "wowbot-graph-1.dump", {})
    prepare(graph, TEST)
    fill(graph, "t_next", [("npc:1", "questie"), ("item:3", "client")], [("npc:1", "drops", "item:3")])
    fill_client(graph, "t_next")
    graph.execute("UPDATE t_next.kg_nodes SET name_en = 'Neuer Name' WHERE id = 'item:3'")
    counts = check_run(graph, run, TEST)
    drift = {row[0]: row[1:] for row in graph.execute(
        "SELECT fact_id, kind, detail FROM kg_drift WHERE run_id = %s", (run,))}
    assert drift[same][0] == "unchanged" and drift[gone][0] == "missing" and drift[changed][0] == "changed"
    assert drift[changed][1]["node_changed"] is True
    assert counts["drift"] == {"changed": 1, "missing": 1, "unchanged": 1}
    # Nichts wird automatisch überschrieben: offen bleiben geänderte und fehlende, bis ein Admin entscheidet.
    assert {row[0] for row in graph.execute(OPEN_DRIFT_SQL) if row[0] in (same, gone, changed)} == {gone, changed}
    graph.execute(DECIDE_DRIFT_SQL, {"decision": "keep", "admin": 7, "fact": changed})
    graph.execute(DECIDE_DRIFT_SQL, {"decision": "withdraw", "admin": 7, "fact": gone})
    assert not [row for row in graph.execute(OPEN_DRIFT_SQL) if row[0] in (same, gone, changed)]
    decided = graph.execute("SELECT decision, decided_by FROM kg_drift WHERE fact_id = %s", (changed,)).fetchone()
    assert decided == ("keep", 7)


def test_db_goldset_cost_counts_towards_the_month(graph):
    before = month_cost(graph)
    run = start_run(graph, "wowbot-graph-1.dump", {})
    record_goldset(graph, run, {"passed": 5, "total": 6, "regressions": ["graph-02"]}, 0.0061)
    assert month_cost(graph) == pytest.approx(before + 0.0061)
    row = graph.execute("SELECT goldset, cost_usd FROM ingest_runs WHERE id = %s", (run,)).fetchone()
    assert row[0]["regressions"] == ["graph-02"] and float(row[1]) == pytest.approx(0.0061)


def test_db_data_status_shows_applied_versions_latest_run_and_open_tasks(graph):
    fact = add_fact(graph, "npc:2")
    first, _ = held_run(graph, [("npc:1", "questie"), ("npc:2", "questie")])
    apply_run(graph, first, 7, TEST)
    second, _ = held_run(graph, [("npc:1", "questie")])
    info = data_status(graph)
    assert info["applied"]["id"] == first and info["applied"]["versions"] == {"questiedb": {"version": "b"}}
    assert info["latest"]["id"] == second and info["latest"]["status"] == "held"
    assert info["open_drift"] >= 1
    graph.execute(DECIDE_DRIFT_SQL, {"decision": "keep", "admin": 7, "fact": fact})
    assert data_status(graph)["open_drift"] == info["open_drift"] - 1


def test_db_a_new_fact_enters_the_live_graph_alone(graph):
    other = add_fact(graph, "npc:2", owner="Heil Hilde")
    known = add_fact(graph, "npc:1", owner="Tank Toni")
    missing = add_fact(graph, "npc:999")
    for fact in (known, missing):
        for statement in fact_graph_statements("t_live"):
            graph.execute(statement, {"fact": fact})
    nodes = {row[0]: row[1] for row in graph.execute("SELECT id, props FROM t_live.kg_nodes WHERE type = 'fact'")}
    assert nodes[f"fact:{known}"] == {"statement": "Aussage", "owner": "Tank Toni"}
    assert f"fact:{missing}" in nodes and f"fact:{other}" not in nodes
    edges = graph.execute("SELECT src, dst, props FROM t_live.kg_edges WHERE rel = 'describes'").fetchall()
    assert edges == [(f"fact:{known}", "npc:1", {"owner": "Tank Toni"})]
    skipped = graph.execute("SELECT src, missing FROM t_live.kg_skipped").fetchall()
    assert skipped == [(f"fact:{missing}", ["npc:999"])]

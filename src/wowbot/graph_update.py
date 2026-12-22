"""Graph-Updates: lokal gebauter Dump, auf dem Server geprüft und von einem Admin freigegeben (ADR-032).

Alles läuft als SQL in der Datenbank, der Graph wird nie als Ganzes in Python geladen.
"""

import argparse
import json
import os
import sys
from dataclasses import dataclass
from enum import StrEnum

import psycopg
from psycopg import sql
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


# Der Graph entsteht aus diesen Tabellen. Kommen sie nicht mit, sieht SQL einen anderen Stand (ADR-037).
CLIENT_TABLES = ("client_items", "client_names", "client_recipes", "client_recipe_reagents", "client_mounts",
                 "client_maps")
# Diese Tabellen enthält der Graph-Dump, sie werden gemeinsam getauscht.
GRAPH_TABLES = ("kg_nodes", "kg_edges", "kg_skipped", "client_faction_templates", "client_factions", *CLIENT_TABLES)
# Leer im Schattengraphen hiesse, der Tausch leert sie auf dem Server. Kanten und kg_skipped dürfen fehlen.
REQUIRED_TABLES = ("kg_nodes", "client_faction_templates", "client_factions", *CLIENT_TABLES)
# Gleiche Spalten wie bot_read.kg_nodes und bot_read.kg_edges in schema.sql.
VIEW_COLUMNS = {
    "kg_nodes": "id, type, name_en, name_de, props, source, source_ref, updated_at, trust, source_version",
    "kg_edges": "src, rel, dst, props, source, updated_at, trust, source_version",
}
READER_ROLE = "wowbot_reader"
# Mehr gelöschte Knoten oder Kanten als dieser Anteil werden im Bericht markiert.
MAX_REMOVED_SHARE = 0.05


@dataclass(frozen=True)
class Schemas:
    """live wird getauscht, next nimmt den neuen Dump auf, prev hält den alten Stand, view zeigt next lesend."""

    live: str = "public"
    next: str = "kg_next"
    prev: str = "kg_prev"
    view: str = "bot_next"


def _sql(text: str, **names: str) -> sql.Composed:
    return sql.SQL(text).format(**{key: sql.Identifier(value) for key, value in names.items()})


def _drop_next(conn: psycopg.Connection, s: Schemas) -> None:
    conn.execute(_sql("DROP SCHEMA IF EXISTS {view} CASCADE", view=s.view))
    conn.execute(_sql("DROP SCHEMA IF EXISTS {next} CASCADE", next=s.next))


def prepare(conn: psycopg.Connection, s: Schemas = Schemas()) -> None:
    """Leere Schattentabellen mit Indizes wie live, dazu Views für die Leserolle."""
    with conn.transaction():
        _drop_next(conn, s)
        conn.execute(_sql("CREATE SCHEMA {next}", next=s.next))
        for table in GRAPH_TABLES:
            conn.execute(_sql("CREATE TABLE {next}.{t} (LIKE {live}.{t} INCLUDING ALL)",
                              next=s.next, live=s.live, t=table))
        conn.execute(_sql("CREATE SCHEMA {view}", view=s.view))
        for view, columns in VIEW_COLUMNS.items():
            conn.execute(sql.SQL("CREATE VIEW {}.{} AS SELECT {} FROM {}.{}").format(
                sql.Identifier(s.view), sql.Identifier(view), sql.SQL(columns), sql.Identifier(s.next),
                sql.Identifier(view)))
        conn.execute(_sql("GRANT USAGE ON SCHEMA {view} TO {role}", view=s.view, role=READER_ROLE))
        conn.execute(_sql("GRANT SELECT ON ALL TABLES IN SCHEMA {view} TO {role}", view=s.view, role=READER_ROLE))


# Wie zuvor im Graph-Ingest (ADR-020): Knoten für aktive Fakten mit Bezug, Kante nur zu vorhandenen Knoten.
FACT_NODES_SQL = """
    INSERT INTO {next}.kg_nodes (id, type, name_en, name_de, props, source, source_ref, trust)
    SELECT 'fact:' || f.id, 'fact', 'Confirmed fact #' || f.id, 'Bestätigte Angabe #' || f.id,
           jsonb_strip_nulls(jsonb_build_object('statement', f.statement, 'owner', f.author_name)),
           'confirmed', 'confirmed_facts', 'confirmed'
    FROM public.confirmed_facts f WHERE f.active AND f.entity_id IS NOT NULL
"""
FACT_EDGES_SQL = """
    INSERT INTO {next}.kg_edges (src, rel, dst, props, source, trust)
    SELECT 'fact:' || f.id, 'describes', f.entity_id, jsonb_strip_nulls(jsonb_build_object('owner', f.author_name)),
           'confirmed', 'confirmed'
    FROM public.confirmed_facts f JOIN {next}.kg_nodes n ON n.id = f.entity_id
    WHERE f.active
"""
FACT_SKIPPED_SQL = """
    INSERT INTO {next}.kg_skipped (src, rel, dst, source, reason, missing, ingest_run)
    SELECT 'fact:' || f.id, 'describes', f.entity_id, 'confirmed', 'missing_node', ARRAY[f.entity_id], now()
    FROM public.confirmed_facts f
    WHERE f.active AND f.entity_id IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM {next}.kg_nodes n WHERE n.id = f.entity_id)
"""


def fact_graph_statements(schema: str = "public") -> tuple[sql.Composed, ...]:
    """Dieselben Befehle für genau einen Fakt (Parameter fact), damit er beim Bestätigen sofort im Graphen steht."""
    return tuple(_sql(text.rstrip() + "\n      AND f.id = %(fact)s", next=schema)
                 for text in (FACT_NODES_SQL, FACT_EDGES_SQL, FACT_SKIPPED_SQL))


def add_fact_nodes(conn: psycopg.Connection, s: Schemas = Schemas()) -> dict[str, int]:
    """Faktknoten aus der confirmed_facts des Servers, mit dem Anzeigenamen als owner (ADR-033)."""
    counts = {name: conn.execute(_sql(text, next=s.next)).rowcount
              for name, text in (("nodes", FACT_NODES_SQL), ("edges", FACT_EDGES_SQL), ("skipped", FACT_SKIPPED_SQL))}
    # Der Bericht nennt Fakten, deren Owner der Nachtrag nicht finden konnte.
    counts["without_owner"] = conn.execute(_sql(
        "SELECT count(*) FROM {next}.kg_nodes WHERE type = 'fact' AND NOT props ? 'owner'", next=s.next)).fetchone()[0]
    # Aktive Fakten ohne entity_id bekommen keinen Knoten, der Bericht zeigt sie trotzdem.
    counts["unlinked"] = conn.execute(
        "SELECT count(*) FROM public.confirmed_facts WHERE active AND entity_id IS NULL").fetchone()[0]
    return counts


# Vergleich ohne Faktknoten, die kommen aus confirmed_facts und nicht aus dem Dump. Geändert zählt nur
# der Inhalt, eine neue source_version allein ändert sonst bei jedem Commit fast alles.
COMPARE_SQL = {
    "kg_nodes": """
        WITH live AS (SELECT * FROM {live}.kg_nodes WHERE source <> 'confirmed'),
             next AS (SELECT * FROM {next}.kg_nodes WHERE source <> 'confirmed')
        SELECT (SELECT count(*) FROM live), (SELECT count(*) FROM next),
               (SELECT count(*) FROM next n WHERE NOT EXISTS (SELECT 1 FROM live l WHERE l.id = n.id)),
               (SELECT count(*) FROM live l WHERE NOT EXISTS (SELECT 1 FROM next n WHERE n.id = l.id)),
               (SELECT count(*) FROM live l JOIN next n USING (id)
                WHERE (l.type, l.name_en, l.name_de, l.props, l.source, l.source_ref, l.trust)
                      IS DISTINCT FROM (n.type, n.name_en, n.name_de, n.props, n.source, n.source_ref, n.trust))
    """,
    "kg_edges": """
        WITH live AS (SELECT * FROM {live}.kg_edges WHERE source <> 'confirmed'),
             next AS (SELECT * FROM {next}.kg_edges WHERE source <> 'confirmed')
        SELECT (SELECT count(*) FROM live), (SELECT count(*) FROM next),
               (SELECT count(*) FROM next n WHERE NOT EXISTS (SELECT 1 FROM live l
                    WHERE (l.src, l.rel, l.dst, l.source) = (n.src, n.rel, n.dst, n.source))),
               (SELECT count(*) FROM live l WHERE NOT EXISTS (SELECT 1 FROM next n
                    WHERE (l.src, l.rel, l.dst, l.source) = (n.src, n.rel, n.dst, n.source))),
               (SELECT count(*) FROM live l JOIN next n USING (src, rel, dst, source)
                WHERE (l.props, l.trust) IS DISTINCT FROM (n.props, n.trust))
    """,
}


def compare(conn: psycopg.Connection, s: Schemas = Schemas()) -> dict:
    """Zeilen und Differenzen pro Tabelle. Anteil gelöscht: bei Knoten und Kanten pro Zeile, sonst aus der Zahl."""
    tables: dict[str, dict] = {}
    for table, text in COMPARE_SQL.items():
        live, next_, added, removed, changed = conn.execute(_sql(text, live=s.live, next=s.next)).fetchone()
        tables[table] = {"live": live, "next": next_, "added": added, "removed": removed, "changed": changed}
    for table in GRAPH_TABLES[2:]:
        tables[table] = {
            name: conn.execute(_sql("SELECT count(*) FROM {schema}.{t}", schema=schema, t=table)).fetchone()[0]
            for name, schema in (("live", s.live), ("next", s.next))
        }
    share = {}
    for table, values in tables.items():
        removed = values.get("removed", max(values["live"] - values["next"], 0))
        share[table] = round(removed / values["live"], 4) if values["live"] else 0.0
    return {"tables": tables, "removed_share": share,
            "flagged": [table for table, value in share.items() if value > MAX_REMOVED_SHARE]}


class Drift(StrEnum):
    # Daten zum Ziel geändert, ein möglicher Widerspruch. Fakten sind Freitext, das entscheidet ein Admin.
    CHANGED = "changed"
    MISSING = "missing"
    UNCHANGED = "unchanged"


@dataclass(frozen=True)
class FactState:
    fact_id: int
    entity_id: str
    in_live: bool
    in_next: bool
    node_changed: bool
    edges_new: int
    edges_gone: int


def drift_kind(state: FactState) -> Drift:
    if not state.in_next:
        return Drift.MISSING
    if not state.in_live or state.node_changed or state.edges_new or state.edges_gone:
        return Drift.CHANGED
    return Drift.UNCHANGED


# Kanten des Ziels ohne Faktkanten, die nur in next oder nur in live stehen. Wie compare ohne source_version.
_EDGES = """(SELECT count(*) FROM (
        SELECT src, rel, dst, source, props FROM {a}.kg_edges
        WHERE (src = f.entity_id OR dst = f.entity_id) AND source <> 'confirmed'
        EXCEPT
        SELECT src, rel, dst, source, props FROM {b}.kg_edges
        WHERE (src = f.entity_id OR dst = f.entity_id) AND source <> 'confirmed') AS e)"""
FACT_STATE_SQL = f"""
    SELECT f.id, f.entity_id, l.id IS NOT NULL, n.id IS NOT NULL,
           coalesce((l.type, l.name_en, l.name_de, l.props, l.source, l.source_ref, l.trust)
                    IS DISTINCT FROM (n.type, n.name_en, n.name_de, n.props, n.source, n.source_ref, n.trust)
                    AND l.id IS NOT NULL AND n.id IS NOT NULL, false),
           {_EDGES.format(a="{next}", b="{live}")}, {_EDGES.format(a="{live}", b="{next}")}
    FROM public.confirmed_facts f
    LEFT JOIN {{live}}.kg_nodes l ON l.id = f.entity_id
    LEFT JOIN {{next}}.kg_nodes n ON n.id = f.entity_id
    WHERE f.active AND f.entity_id IS NOT NULL
    ORDER BY f.id
"""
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
INSERT_DRIFT_SQL = "INSERT INTO kg_drift (run_id, fact_id, entity_id, kind, detail) VALUES (%s, %s, %s, %s, %s)"


def record_drift(conn: psycopg.Connection, run_id: int, s: Schemas = Schemas()) -> dict[str, int]:
    """Vergleicht jeden aktiven Fakt mit Bezug mit den neuen Daten. Überschreibt nichts, ein Admin entscheidet."""
    counts = {kind.value: 0 for kind in Drift}
    for row in conn.execute(_sql(FACT_STATE_SQL, live=s.live, next=s.next)).fetchall():
        state = FactState(*row)
        kind = drift_kind(state)
        counts[kind.value] += 1
        detail = {"node_changed": state.node_changed, "edges_new": state.edges_new, "edges_gone": state.edges_gone}
        conn.execute(INSERT_DRIFT_SQL, (run_id, state.fact_id, state.entity_id, kind.value, Jsonb(detail)))
    return counts


def check_run(conn: psycopg.Connection, run_id: int, s: Schemas = Schemas()) -> dict:
    """Ergänzt Faktknoten im Schattengraphen, vergleicht mit live und stellt den Lauf zur Freigabe."""
    with conn.transaction():
        facts = add_fact_nodes(conn, s)
        counts = {**compare(conn, s), "facts": facts, "drift": record_drift(conn, run_id, s)}
        counts["empty"] = [table for table in REQUIRED_TABLES if counts["tables"][table]["next"] == 0]
        conn.execute("UPDATE ingest_runs SET counts = %s WHERE id = %s", (Jsonb(counts), run_id))
        if counts["empty"]:
            transition(conn, run_id, Status.FAILED, detail=(
                f"Im Schattengraphen leer: {', '.join(counts['empty'])}. Dump prüfen, "
                "Dumps von vor ADR-037 enthalten die Client-Tabellen nicht"))
        else:
            transition(conn, run_id, Status.HELD)
    return counts


def _copy(conn: psycopg.Connection, source: str, target: str) -> None:
    conn.execute(sql.SQL("TRUNCATE {}").format(
        sql.SQL(", ").join(sql.Identifier(target, table) for table in GRAPH_TABLES)))
    for table in GRAPH_TABLES:
        conn.execute(_sql("INSERT INTO {target}.{t} SELECT * FROM {source}.{t}", target=target, source=source, t=table))


def apply_run(conn: psycopg.Connection, run_id: int, admin_id: int, s: Schemas = Schemas()) -> Status:
    """Freigabe: alter Stand nach prev, neuer nach live, alles in einer Transaktion. VACUUM folgt getrennt."""
    with conn.transaction():
        transition(conn, run_id, Status.APPROVED, decided_by=admin_id)
    try:
        with conn.transaction():
            conn.execute(_sql("DROP SCHEMA IF EXISTS {prev} CASCADE", prev=s.prev))
            conn.execute(_sql("CREATE SCHEMA {prev}", prev=s.prev))
            for table in GRAPH_TABLES:
                conn.execute(_sql("CREATE TABLE {prev}.{t} AS TABLE {live}.{t}", prev=s.prev, live=s.live, t=table))
            _copy(conn, s.next, s.live)
            transition(conn, run_id, Status.APPLIED)
    except psycopg.Error as error:
        with conn.transaction():
            transition(conn, run_id, Status.FAILED, detail=f"Tausch fehlgeschlagen, live unverändert: {error}")
        return Status.FAILED
    with conn.transaction():
        _drop_next(conn, s)
    return Status.APPLIED


def reject_run(conn: psycopg.Connection, run_id: int, admin_id: int, s: Schemas = Schemas()) -> None:
    with conn.transaction():
        transition(conn, run_id, Status.REJECTED, decided_by=admin_id)
        _drop_next(conn, s)


def fail_run(conn: psycopg.Connection, run_id: int, detail: str, s: Schemas = Schemas()) -> None:
    with conn.transaction():
        transition(conn, run_id, Status.FAILED, detail=detail)
        _drop_next(conn, s)


LATEST_APPLIED_SQL = "SELECT max(id) FROM ingest_runs WHERE status IN ('applied', 'rolled_back')"


def rollback_run(conn: psycopg.Connection, run_id: int, admin_id: int, s: Schemas = Schemas()) -> None:
    """Stellt den Stand vor dem Lauf wieder her. Nur für den zuletzt angewendeten, prev hält nur diesen."""
    with conn.transaction():
        if conn.execute(LATEST_APPLIED_SQL).fetchone()[0] != run_id:
            raise TransitionError(f"Lauf {run_id} ist nicht der zuletzt angewendete")
        transition(conn, run_id, Status.ROLLED_BACK)
        conn.execute("UPDATE ingest_runs SET rolled_back_by = %s WHERE id = %s", (admin_id, run_id))
        _copy(conn, s.prev, s.live)


def vacuum(conn: psycopg.Connection, s: Schemas = Schemas()) -> None:
    """Statistiken vor der ersten Abfrage. Braucht autocommit, VACUUM läuft nicht in einer Transaktion."""
    conn.execute(sql.SQL("VACUUM (ANALYZE) {}").format(
        sql.SQL(", ").join(sql.Identifier(s.live, table) for table in GRAPH_TABLES)))


MONTH_COST_SQL = "SELECT coalesce(sum(cost_usd), 0) FROM ingest_runs WHERE started_at >= date_trunc('month', now())"


def month_cost(conn: psycopg.Connection) -> float:
    """Goldset-Kosten der Graph-Updates im laufenden Monat, für die Monatsgrenze."""
    return float(conn.execute(MONTH_COST_SQL).fetchone()[0])


def record_goldset(conn: psycopg.Connection, run_id: int, summary: dict, cost_usd: float) -> None:
    conn.execute("UPDATE ingest_runs SET goldset = %s, cost_usd = cost_usd + %s WHERE id = %s",
                 (Jsonb(summary), cost_usd, run_id))


PENDING_SQL = """
    SELECT id, dump, versions_before, versions_after, counts, goldset, cost_usd
    FROM ingest_runs WHERE status = 'held' AND reported_at IS NULL ORDER BY id
"""


def pending_reports(conn: psycopg.Connection) -> list[dict]:
    """Läufe, die auf Freigabe warten und noch keinen Bericht in Discord haben."""
    cursor = conn.execute(PENDING_SQL)
    return [dict(zip([column.name for column in cursor.description], row)) for row in cursor.fetchall()]


def mark_reported(conn: psycopg.Connection, run_id: int) -> None:
    conn.execute("UPDATE ingest_runs SET reported_at = now() WHERE id = %s", (run_id,))


def data_status(conn: psycopg.Connection) -> dict:
    """Für /datenstand: Quellversionen des angewendeten Stands, letzter Lauf, offene Prüfaufgaben."""
    applied = conn.execute("SELECT id, finished_at, versions_after FROM ingest_runs WHERE status = 'applied' "
                           "ORDER BY finished_at DESC LIMIT 1").fetchone()
    latest = conn.execute("SELECT id, status, started_at, dump FROM ingest_runs ORDER BY id DESC LIMIT 1").fetchone()
    open_drift = conn.execute(f"SELECT count(*) FROM ({OPEN_DRIFT_SQL}) AS open").fetchone()[0]
    return {
        "applied": None if applied is None else {"id": applied[0], "finished_at": applied[1].isoformat(),
                                                 "versions": applied[2]},
        "latest": None if latest is None else {"id": latest[0], "status": latest[1],
                                               "started_at": latest[2].isoformat(), "dump": latest[3]},
        "open_drift": open_drift,
    }


def versions_from_manifest(manifest: dict, dump: str, sha256: str) -> dict:
    """Quellversionen aus dem Manifest, nur wenn es zu genau diesem Dump gehört."""
    if manifest.get("dump") != dump:
        raise ValueError(f"Das Manifest gehört zu {manifest.get('dump')}, nicht zu {dump}")
    if manifest.get("sha256") != sha256:
        raise ValueError(f"SHA-256 von {dump} passt nicht zum Manifest, Datei unvollständig oder verändert")
    return manifest.get("sources", {})


def with_db_name(url: str, db_name: str | None) -> str:
    """DB_NAME wählt wie in den Shell-Skripten eine andere Datenbank auf demselben Server."""
    return psycopg.conninfo.make_conninfo(url, dbname=db_name) if db_name else url


def main() -> None:
    """Für db_update_graph.sh: start liest das Manifest von stdin und gibt die Lauf-ID aus."""
    from wowbot.config import Settings

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start")
    start.add_argument("dump")
    start.add_argument("sha256")
    check = commands.add_parser("check")
    check.add_argument("run_id", type=int)
    fail = commands.add_parser("fail")
    fail.add_argument("run_id", type=int)
    fail.add_argument("detail")
    args = parser.parse_args()
    url = with_db_name(Settings().database_url, os.environ.get("DB_NAME"))
    with psycopg.connect(url, autocommit=True) as conn:
        if args.command == "start":
            try:
                versions = versions_from_manifest(json.load(sys.stdin), args.dump, args.sha256)
                run_id = start_run(conn, args.dump, versions)
            except (ValueError, RunInProgress) as error:
                sys.exit(str(error))
            try:
                prepare(conn)
            except psycopg.Error as error:
                fail_run(conn, run_id, f"Schattentabellen nicht angelegt: {error}")
                sys.exit(f"Schattentabellen nicht angelegt, zuerst das Schema einspielen (DEPLOY.md): {error}")
            print(run_id)
        elif args.command == "check":
            counts = check_run(conn, args.run_id)
            print(json.dumps({key: counts[key] for key in ("tables", "flagged", "empty", "facts", "drift")}, indent=2))
            if counts["empty"]:
                sys.exit(f"Lauf {args.run_id} fehlgeschlagen, leer: {', '.join(counts['empty'])}")
        else:
            fail_run(conn, args.run_id, args.detail)


if __name__ == "__main__":
    main()

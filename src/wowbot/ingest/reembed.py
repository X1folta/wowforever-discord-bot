"""Bettet alle gespeicherten Vektoren mit dem ONNX-Encoder neu ein, damit kein Index zwei Modelle mischt (ADR-039)."""

import argparse
import logging
import time

from wowbot import encoder
from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.versions import record

log = logging.getLogger(__name__)

# Schlüsselspalten und Text je Tabelle. reports und confirmed_facts entstehen im Bot, vollständig nur auf dem Server.
TABLES = {
    "chunks": (("kind", "entity_id", "lang"), "content"),
    "reports": (("id",), "text"),
    "confirmed_facts": (("id",), "statement"),
}
ENCODE_EVERY = 2048
INDEX_SQL = "CREATE INDEX chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops)"


def record_model(conn) -> None:
    record(conn, encoder.SOURCE, encoder.REVISION, {"model": encoder.MODEL, "files": encoder.FILES})


def check_index(conn) -> None:
    """Neue Vektoren nur in einen Index desselben Modells, ein leerer Index übernimmt die Revision."""
    row = conn.execute(encoder.INDEX_REVISION_SQL).fetchone()
    if row and row[0] == encoder.REVISION:
        return
    if conn.execute("SELECT EXISTS (SELECT 1 FROM chunks)").fetchone()[0]:
        raise SystemExit(
            f"Die Vektoren in chunks stammen nicht von bge-m3 {encoder.REVISION[:7]}, "
            "zuerst python -m wowbot.ingest.reembed laufen lassen."
        )
    record_model(conn)


def reembed(conn, table: str, model) -> int:
    keys, column = TABLES[table]
    rows = conn.execute(f"SELECT {', '.join(keys)}, {column} FROM {table}").fetchall()
    update = f"UPDATE {table} SET embedding = %s WHERE " + " AND ".join(f"{key} = %s" for key in keys)
    started = time.monotonic()
    for start in range(0, len(rows), ENCODE_EVERY):
        part = rows[start : start + ENCODE_EVERY]
        vectors = model.encode([row[-1] for row in part])
        with conn.cursor() as cur:
            cur.executemany(update, [(vector, *row[:-1]) for row, vector in zip(part, vectors)])
        done = start + len(part)
        log.info("%s: %d/%d (%.1f/s)", table, done, len(rows), done / max(time.monotonic() - started, 1e-3))
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables", default=",".join(TABLES), help="Komma-getrennt, Standard: alle")
    # Gerät 0 ist hier die 7900 XTX, Gerät 1 die viel langsamere Grafik im Prozessor.
    parser.add_argument("--device-id", type=int, default=0)
    args = parser.parse_args()
    tables = args.tables.split(",")
    if unknown := set(tables) - set(TABLES):
        parser.error(f"Unbekannte Tabellen: {', '.join(sorted(unknown))}")
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)

    settings = Settings()
    apply_schema(settings.database_url)
    model = encoder.load(args.device_id)
    # Eine Transaktion: bricht der Lauf ab, bleiben die alten Vektoren vollständig stehen.
    with connect(settings.database_url) as conn, conn.transaction():
        if "chunks" in tables:
            # Am Stück neu bauen ist viel schneller als den Index bei jedem Update mitzuführen.
            conn.execute("DROP INDEX IF EXISTS chunks_embedding")
        for table in tables:
            log.info("%s fertig: %d Vektoren", table, reembed(conn, table, model))
        if "chunks" in tables:
            conn.execute(INDEX_SQL)
            record_model(conn)


if __name__ == "__main__":
    main()

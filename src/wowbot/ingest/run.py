"""Lädt den QuestieDB-Export und embeddet nur geänderte Entitäten."""

import argparse
import hashlib
import json
import logging
import time
from itertools import islice
from pathlib import Path

from psycopg.types.json import Jsonb

from wowbot import encoder
from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.documents import KINDS, Catalog, Document, build_document
from wowbot.ingest.reembed import check_index
from wowbot.ingest.versions import record

log = logging.getLogger(__name__)
BATCH_SIZE = 256


def content_hash(doc: Document) -> str:
    payload = json.dumps([doc.text_en, doc.text_de, doc.mixed_de], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def chunks_of(doc: Document) -> list[tuple[str, str]]:
    if doc.text_de == doc.text_en:
        return [("en", doc.text_en)]
    return [("en", doc.text_en), ("de", doc.text_de)]


def batched(items: list, size: int):
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch


def store_batch(conn, batch: list[tuple[Document, str]], commit: str) -> None:
    pairs = [(doc, lang, text) for doc, _ in batch for lang, text in chunks_of(doc)]
    vectors = encoder.embed([text for _, _, text in pairs])
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO entities
                (kind, id, name_en, name_de, data, mixed_de, content_hash, source_commit)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (kind, id) DO UPDATE SET
                name_en = EXCLUDED.name_en, name_de = EXCLUDED.name_de, data = EXCLUDED.data,
                mixed_de = EXCLUDED.mixed_de, content_hash = EXCLUDED.content_hash,
                source_commit = EXCLUDED.source_commit, updated_at = now()
            """,
            [
                (d.kind, d.id, d.name_en, d.name_de, Jsonb(d.data), d.mixed_de, h, commit)
                for d, h in batch
            ],
        )
        cur.executemany(
            "DELETE FROM chunks WHERE kind = %s AND entity_id = %s",
            [(d.kind, d.id) for d, _ in batch],
        )
        cur.executemany(
            """
            INSERT INTO chunks (kind, entity_id, lang, content, embedding)
            VALUES (%s, %s, %s, %s, %s)
            """,
            [
                (doc.kind, doc.id, lang, text, vector)
                for (doc, lang, text), vector in zip(pairs, vectors)
            ],
        )


def sync_kind(conn, catalog: Catalog, kind: str, commit: str, limit: int | None) -> dict:
    existing = dict(
        conn.execute("SELECT id, content_hash FROM entities WHERE kind = %s", (kind,)).fetchall()
    )
    conn.commit()
    documents = {}
    for row in catalog.rows[kind].values():
        document = build_document(catalog, kind, row)
        if document:
            documents[document.id] = document

    changed = []
    for doc in documents.values():
        digest = content_hash(doc)
        if existing.get(doc.id) != digest:
            changed.append((doc, digest))
    removed = [i for i in existing if i not in documents]

    # Ein Teillauf darf bestehende Daten nicht löschen.
    if limit is not None:
        changed, removed = changed[:limit], []

    started = time.monotonic()
    done = 0
    for batch in batched(changed, BATCH_SIZE):
        store_batch(conn, batch, commit)
        done += len(batch)
        rate = done / (time.monotonic() - started)
        log.info("%s: %d/%d (%.1f Entitäten/s)", kind, done, len(changed), rate)

    if removed:
        with conn.transaction():
            conn.execute(
                "DELETE FROM entities WHERE kind = %s AND id = ANY(%s)", (kind, removed)
            )
    return {
        "documents": len(documents),
        "changed": len(changed),
        "removed": len(removed),
        "seconds": round(time.monotonic() - started, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--kinds", default=",".join(KINDS))
    parser.add_argument("--limit", type=int, help="maximal geänderte Entitäten pro Typ")
    # Gerät 0 ist hier die 7900 XTX, Gerät 1 die viel langsamere Grafik im Prozessor.
    parser.add_argument("--device-id", type=int, default=0)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)

    settings = Settings()
    apply_schema(settings.database_url)
    manifest = json.loads((args.directory / "manifest.json").read_text(encoding="utf-8"))
    catalog = Catalog.load(args.directory)
    encoder.load(args.device_id)
    with connect(settings.database_url) as conn:
        check_index(conn)
        conn.commit()
        for kind in args.kinds.split(","):
            stats = sync_kind(conn, catalog, kind, manifest["source_commit"], args.limit)
            log.info("%s fertig: %s", kind, stats)
        record(conn, "questiedb", manifest["source_commit"], {"locale": manifest.get("locale")})
        conn.commit()


if __name__ == "__main__":
    main()

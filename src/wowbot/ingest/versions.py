"""Quellversionen der lokalen Ingests. db_dump.sh schreibt sie als Manifest neben jeden Dump (ADR-032)."""

import hashlib

from psycopg.types.json import Jsonb

UPSERT_SQL = """
    INSERT INTO source_versions (source, version, fetched_at, detail) VALUES (%s, %s, now(), %s)
    ON CONFLICT (source) DO UPDATE
    SET version = EXCLUDED.version, fetched_at = EXCLUDED.fetched_at, detail = EXCLUDED.detail
"""


class Digest:
    """SHA-256 der abgerufenen CSVs. wago.tools hat keine Versionen, der Hash zeigt Änderungen."""

    def __init__(self) -> None:
        self.files: dict[str, str] = {}

    def add(self, name: str, text: str) -> str:
        self.files[name] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return text

    @property
    def version(self) -> str:
        # Sortiert, damit die Abrufreihenfolge die Version nicht ändert.
        lines = "".join(f"{name} {digest}\n" for name, digest in sorted(self.files.items()))
        return "sha256:" + hashlib.sha256(lines.encode("utf-8")).hexdigest()

    def detail(self, **extra) -> dict:
        return {**extra, "files": dict(sorted(self.files.items()))}


def record(conn, source: str, version: str, detail: dict | None = None) -> None:
    conn.execute(UPSERT_SQL, (source, version, Jsonb(detail or {})))


def record_digest(conn, source: str, digest: Digest, **extra) -> None:
    record(conn, source, digest.version, digest.detail(**extra))

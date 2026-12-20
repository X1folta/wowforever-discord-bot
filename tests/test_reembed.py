import numpy as np
import psycopg
import pytest

from conftest import database_url
from wowbot import encoder
from wowbot.db import connect
from wowbot.ingest import reembed
from wowbot.ingest.versions import UPSERT_SQL


class Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConn:
    def __init__(self, revision=None, has_chunks=False, rows=()):
        self.answers = {
            encoder.INDEX_REVISION_SQL: [(revision,)] if revision else [],
            "SELECT EXISTS (SELECT 1 FROM chunks)": [(has_chunks,)],
        }
        self.rows = list(rows)
        self.executed = []
        self.many = []

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if sql.startswith("SELECT") and sql not in self.answers:
            return Result(self.rows)
        return Result(self.answers.get(sql, []))

    def cursor(self):
        conn = self

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def executemany(self, sql, params):
                conn.many.append((sql, list(params)))

        return Cursor()


class FakeModel:
    def __init__(self):
        self.calls = []

    def encode(self, texts):
        self.calls.append(len(texts))
        return np.full((len(texts), encoder.DIM), 0.5, dtype=np.float32)


def recorded(conn):
    return [params for sql, params in conn.executed if sql == UPSERT_SQL]


def test_index_with_the_pinned_revision_passes_without_writing():
    conn = FakeConn(revision=encoder.REVISION, has_chunks=True)
    reembed.check_index(conn)
    assert recorded(conn) == []


def test_empty_index_takes_the_pinned_revision():
    conn = FakeConn(revision=None, has_chunks=False)
    reembed.check_index(conn)
    (params,) = recorded(conn)
    assert params[:2] == (encoder.SOURCE, encoder.REVISION)
    assert params[2].obj == {"model": encoder.MODEL, "files": encoder.FILES}


@pytest.mark.parametrize("revision", [None, "0" * 40])
def test_filled_index_of_another_or_unknown_model_stops_the_ingest(revision):
    conn = FakeConn(revision=revision, has_chunks=True)
    with pytest.raises(SystemExit, match="wowbot.ingest.reembed"):
        reembed.check_index(conn)
    assert recorded(conn) == []


def test_reembed_updates_every_row_by_its_key_in_parts(monkeypatch):
    monkeypatch.setattr(reembed, "ENCODE_EVERY", 2)
    conn = FakeConn(rows=[("npc", 1, "de", "Text 1"), ("npc", 1, "en", "Text 2"), ("item", 5, "en", "Text 3")])
    model = FakeModel()
    assert reembed.reembed(conn, "chunks", model) == 3
    assert conn.executed[0][0] == "SELECT kind, entity_id, lang, content FROM chunks"
    assert model.calls == [2, 1]
    sql = {statement for statement, _ in conn.many}
    assert sql == {"UPDATE chunks SET embedding = %s WHERE kind = %s AND entity_id = %s AND lang = %s"}
    params = [row for _, rows in conn.many for row in rows]
    assert [row[1:] for row in params] == [("npc", 1, "de"), ("npc", 1, "en"), ("item", 5, "en")]
    assert all(row[0].shape == (encoder.DIM,) for row in params)


def test_every_table_with_vectors_is_covered():
    assert reembed.TABLES == {
        "chunks": (("kind", "entity_id", "lang"), "content"),
        "reports": (("id",), "text"),
        "confirmed_facts": (("id",), "statement"),
    }


@pytest.mark.db
def test_db_reembed_writes_new_vectors_into_reports():
    with connect(database_url()) as conn, conn.transaction(force_rollback=True):
        old = np.zeros(encoder.DIM, dtype=np.float32)
        old[0] = 1.0
        report_id = conn.execute(
            "INSERT INTO reports (text, embedding) VALUES ('Murlocs in Goldhain', %s) RETURNING id", (old,)
        ).fetchone()[0]
        reembed.reembed(conn, "reports", FakeModel())
        vector = conn.execute("SELECT embedding FROM reports WHERE id = %s", (report_id,)).fetchone()[0]
        assert np.allclose(vector.to_numpy(), 0.5)


@pytest.mark.db
def test_db_index_revision_query_reads_source_versions():
    with psycopg.connect(database_url()) as conn, conn.transaction(force_rollback=True):
        conn.execute("DELETE FROM source_versions WHERE source = %s", (encoder.SOURCE,))
        assert conn.execute(encoder.INDEX_REVISION_SQL).fetchone() is None
        reembed.record_model(conn)
        assert conn.execute(encoder.INDEX_REVISION_SQL).fetchone() == (encoder.REVISION,)


def test_entity_ingest_embeds_both_languages_with_the_shared_encoder(monkeypatch):
    from contextlib import nullcontext

    from wowbot.ingest import run
    from wowbot.ingest.documents import Document

    texts = []
    monkeypatch.setattr(run.encoder, "embed", lambda batch: texts.extend(batch) or FakeModel().encode(batch))
    conn = FakeConn()
    conn.transaction = nullcontext
    doc = Document("npc", 1, "Hogger", "Hogger", "Hogger, a gnoll", "Hogger, ein Gnoll", False, {})
    run.store_batch(conn, [(doc, "hash")], "commit")
    assert texts == ["Hogger, a gnoll", "Hogger, ein Gnoll"]
    chunks = next(rows for sql, rows in conn.many if "INSERT INTO chunks" in sql)
    assert [row[:4] for row in chunks] == [("npc", 1, "en", "Hogger, a gnoll"), ("npc", 1, "de", "Hogger, ein Gnoll")]

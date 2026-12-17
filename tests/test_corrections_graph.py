import asyncio

from wowbot.corrections import CorrectionStore
from wowbot.graph_update import fact_graph_statements


class FakeCursor:
    def __init__(self, row):
        self.row = row

    async def fetchone(self):
        return self.row


class FakeConn:
    def __init__(self, calls):
        self.calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def transaction(self):
        return self

    async def execute(self, statement, params=None):
        self.calls.append((statement, params))
        # Meldung offen: (Aussage, Vektor), Insert liefert die neue ID.
        return FakeCursor(("Aussage", "[0]") if "reports" in str(statement) else (42,))


class FakePool:
    def __init__(self):
        self.calls = []

    def connection(self):
        return FakeConn(self.calls)


def graph_calls(pool):
    statements = {str(s) for s in fact_graph_statements()}
    return [params for statement, params in pool.calls if str(statement) in statements]


def test_confirmed_fact_with_entity_enters_the_live_graph_at_once():
    pool = FakePool()
    store = CorrectionStore(pool, "model")
    assert asyncio.run(store.confirm(1, 7, None, entity_id="npc:10200", admin_name="Tank Toni")) == 42
    assert graph_calls(pool) == [{"fact": 42}] * len(fact_graph_statements())


def test_correction_with_entity_enters_the_live_graph_and_general_facts_do_not():
    pool = FakePool()
    store = CorrectionStore(pool, "model")

    async def vector(text):
        return "[0]"

    store._vector = vector
    asyncio.run(store.add_fact("Aussage", 7, entity_id="npc:10200", admin_name="Tank Toni"))
    assert graph_calls(pool) == [{"fact": 42}] * len(fact_graph_statements())
    pool.calls.clear()
    asyncio.run(store.add_fact("Allgemein", 7))
    assert graph_calls(pool) == []

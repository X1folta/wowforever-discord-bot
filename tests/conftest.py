"""Gemeinsame Fixtures. Tests mit @pytest.mark.db laufen nur mit erreichbarer Datenbank, model nur mit bge-m3."""

import asyncio

import psycopg
import pytest

SKIP_REASON = "Datenbank nicht erreichbar: DATABASE_URL (.env) zeigt auf keine laufende Postgres, siehe README"
MODEL_SKIP_REASON = "bge-m3 fehlt in HF_HOME/bge-m3, siehe scripts/fetch_model.sh --local"


def _reachable_database_url() -> str | None:
    try:
        from wowbot.config import Settings
        url = Settings().database_url
        with psycopg.connect(url, connect_timeout=2):
            return url
    except Exception:
        return None


_URL: list[str | None] = []


def database_url() -> str | None:
    # Nur einmal pro Lauf prüfen, sonst wartet jeder Test auf den Timeout.
    if not _URL:
        _URL.append(_reachable_database_url())
    return _URL[0]


def _model_cached() -> bool:
    try:
        from wowbot.encoder import model_dir
        model_dir(local_only=True)
        return True
    except Exception:
        return False


def pytest_collection_modifyitems(config, items):
    marked = [item for item in items if item.get_closest_marker("db")]
    if marked and database_url() is None:
        for item in marked:
            item.add_marker(pytest.mark.skip(reason=SKIP_REASON))
    needs_model = [item for item in items if item.get_closest_marker("model")]
    if needs_model and not _model_cached():
        for item in needs_model:
            item.add_marker(pytest.mark.skip(reason=MODEL_SKIP_REASON))


@pytest.fixture
def db_url() -> str:
    return database_url()


class OneConnection:
    """Pool-Ersatz für DB-Tests: immer dieselbe Verbindung, damit alles in einer zurückgerollten Transaktion bleibt."""

    def __init__(self, conn):
        self.conn = conn

    def connection(self):
        conn = self.conn

        class Context:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *exc):
                return False

        return Context()


def run_async(coro):
    # psycopg async braucht unter Windows die Selector-Eventloop.
    loop = asyncio.SelectorEventLoop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()

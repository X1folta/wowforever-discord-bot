import asyncio
from datetime import datetime, timezone

import anthropic
import httpx2
import pytest

from test_graph import FakeLLM, answer, hit, run_graph
from wowbot.agent_runs import (
    BUDGET_TEXT, LLM_DOWN_TEXT, RETRY_DELAYS, MeteredLLM, PostgresRunStore, RunRecord, UnknownModel, cost_usd,
    day_start, run_question,
)
from wowbot.config import PRICES

MODEL = "claude-haiku-5-5"
NOW = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)


class FakeRunStore:
    def __init__(self, spent=()):
        # (requested_by, created_at, cost_usd) aus früheren Läufen
        self.spent = list(spent)
        self.runs = []

    async def spent_since(self, user_id, since):
        return sum(cost for user, created, cost in self.spent if user == user_id and created >= since)

    async def budget_refusals_since(self, user_id, since):
        # Budget-Absagen gelten als jetzt erzeugt, wie mit DEFAULT now() in Postgres.
        return sum(1 for run in self.runs if run.status == "over_budget" and run.requested_by == user_id)

    async def record(self, run):
        self.runs.append(run)
        return len(self.runs)


def ask(llm, store, user_id=7, is_admin=False, budget=0.5, now=NOW, sleeps=None, quiet=False):
    async def sleep(seconds):
        if sleeps is not None:
            sleeps.append(seconds)

    metered = MeteredLLM(llm, MODEL, sleep=sleep)

    async def work():
        return await run_graph(metered, [hit()])

    return asyncio.run(run_question(
        store=store, budget_usd=budget, model=MODEL, user_id=user_id, is_admin=is_admin,
        question="Frage?", work=work, now=now, quiet_after_refusal=quiet,
    ))


def test_cost_from_tokens():
    price = PRICES[MODEL]
    # Ein Prompt über long_from kostet bei Haiku 5.5 den höheren Preis, deshalb der Grenzwert.
    assert cost_usd(MODEL, price.long_from, 0) * 1_000_000 / price.long_from == pytest.approx(price.input)
    assert cost_usd(MODEL, 0, 1_000_000) == pytest.approx(price.output)
    assert cost_usd(MODEL, 1_000_000, 0) == pytest.approx(price.long_input)


def test_long_prompt_uses_the_higher_price():
    price = PRICES[MODEL]
    tokens = price.long_from + 1
    assert cost_usd(MODEL, tokens, 0) == pytest.approx(tokens * price.long_input / 1_000_000)


def test_unknown_model_raises():
    with pytest.raises(UnknownModel):
        cost_usd("claude-gibt-es-nicht", 10, 10)


def test_run_logged_per_question():
    store = FakeRunStore()
    llm = FakeLLM("de", answer())
    outcome = ask(llm, store)
    assert outcome.state["answered"] and outcome.message is None
    assert len(store.runs) == 1
    run = store.runs[0]
    assert run.kind == "question" and run.status == "executed" and run.requested_by == 7
    # Analyse 10/1 plus Antwort 100/20 aus dem Fake
    assert (run.input_tokens, run.output_tokens) == (110, 21)
    assert run.cost_usd == pytest.approx(cost_usd(MODEL, 10, 1) + cost_usd(MODEL, 100, 20))
    assert run.action == {"question": "Frage?"}


def test_run_keeps_the_trace_from_the_state():
    store = FakeRunStore()
    trace = {"route": "sql", "sql": [{"sql": "SELECT 1", "rows": 1}]}

    async def work():
        return {"answer": "Antwort", "trace": trace}

    asyncio.run(run_question(store=store, budget_usd=0.5, model=MODEL, user_id=7, is_admin=False,
                             question="Frage?", work=work, now=NOW))
    assert store.runs[0].trace == trace


def test_run_without_state_has_no_trace():
    store = FakeRunStore()

    async def work():
        return None

    asyncio.run(run_question(store=store, budget_usd=0.5, model=MODEL, user_id=7, is_admin=False,
                             question="Frage?", work=work, now=NOW))
    assert store.runs[0].trace is None


def test_postgres_store_writes_the_trace():
    executed = []

    class Conn:
        async def execute(self, sql, params):
            executed.append((sql, params))

            class Cursor:
                async def fetchone(self):
                    return (1,)
            return Cursor()

    class Pool:
        def connection(self):
            class Ctx:
                async def __aenter__(self):
                    return Conn()

                async def __aexit__(self, *args):
                    return False
            return Ctx()

    trace = {"route": "graph"}
    asyncio.run(PostgresRunStore(Pool()).record(RunRecord("question", "executed", 7, {"question": "?"}, trace=trace)))
    sql, params = executed[0]
    assert "trace" in sql and params[-1].obj == trace


def test_budget_blocks_before_llm():
    store = FakeRunStore([(7, NOW, 0.6)])
    llm = FakeLLM("de", answer())
    outcome = ask(llm, store, budget=0.5)
    assert llm.calls == []
    assert outcome.state is None and outcome.message == BUDGET_TEXT
    assert [run.status for run in store.runs] == ["over_budget"]
    assert store.runs[0].cost_usd == 0


def test_budget_refusal_only_once_per_day_in_threads():
    store = FakeRunStore([(7, NOW, 0.6)])
    llm = FakeLLM("de", answer())
    first = ask(llm, store, quiet=True)
    second = ask(llm, store, quiet=True)
    assert first.message == BUDGET_TEXT
    assert second.message is None and second.state is None
    # Beide Anfragen stehen im Protokoll, das LLM lief nie.
    assert [run.status for run in store.runs] == ["over_budget", "over_budget"] and llm.calls == []
    # Ausserhalb eines Threads kommt die Absage weiterhin.
    assert ask(llm, store).message == BUDGET_TEXT


def test_budget_counts_only_the_same_person():
    store = FakeRunStore([(8, NOW, 5.0)])
    outcome = ask(FakeLLM("de", answer()), store)
    assert outcome.state is not None


def test_budget_resets_at_swiss_midnight():
    # 23:59 Zürich am 13.12. ist 22:59 UTC, Mitternacht Zürich ist 23:00 UTC.
    yesterday = datetime(2026, 12, 13, 22, 59, tzinfo=timezone.utc)
    assert day_start(NOW) == datetime(2026, 12, 13, 23, 0, tzinfo=timezone.utc)
    store = FakeRunStore([(7, yesterday, 5.0)])
    llm = FakeLLM("de", answer())
    outcome = ask(llm, store)
    assert outcome.state is not None and llm.calls


def test_admin_ignores_budget():
    store = FakeRunStore([(7, NOW, 5.0)])
    llm = FakeLLM("de", answer())
    outcome = ask(llm, store, is_admin=True)
    assert outcome.state is not None and llm.calls
    assert store.runs[0].status == "executed"


def _api_error(cls, status):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("Fehler", response=httpx2.Response(status, request=request), body=None)


class FlakyLLM:
    """Wirft die ersten Fehler, danach antwortet das Fake-LLM."""

    def __init__(self, inner, errors):
        self.inner = inner
        self.errors = list(errors)
        self.attempts = 0

    async def complete(self, system, user, schema):
        self.attempts += 1
        if self.errors:
            raise self.errors.pop(0)
        return await self.inner.complete(system, user, schema)


def test_retry_then_success():
    overloaded = _api_error(anthropic.OverloadedError, 529)
    llm = FlakyLLM(FakeLLM("de", answer()), [overloaded, overloaded])
    store, sleeps = FakeRunStore(), []
    outcome = ask(llm, store, sleeps=sleeps)
    assert outcome.state["answered"]
    # Analyse dreimal, dann die Antwort einmal
    assert llm.attempts == 4 and len(llm.inner.calls) == 2
    assert sleeps == list(RETRY_DELAYS) and sleeps[0] < sleeps[1]
    run = store.runs[0]
    assert run.status == "executed" and len(run.errors) == 2 and "OverloadedError" in run.errors[0]


@pytest.mark.parametrize("error", [
    _api_error(anthropic.RateLimitError, 429),
    _api_error(anthropic.InternalServerError, 500),
    anthropic.APITimeoutError(httpx2.Request("POST", "https://api.anthropic.com/v1/messages")),
])
def test_retry_exhausted_marks_failed(error):
    llm = FlakyLLM(FakeLLM("de", answer()), [error] * 3)
    store = FakeRunStore()
    outcome = ask(llm, store, sleeps=[])
    assert llm.attempts == 3 and llm.inner.calls == []
    assert outcome.state is None and outcome.message == LLM_DOWN_TEXT
    run = store.runs[0]
    assert run.status == "failed" and type(error).__name__ in run.result and len(run.errors) == 3


@pytest.mark.parametrize("error", [
    _api_error(anthropic.BadRequestError, 400),
    ValueError("Keine strukturierte Antwort, stop_reason=max_tokens"),
])
def test_non_retryable_error_fails_fast(error):
    llm = FlakyLLM(FakeLLM("de", answer()), [error])
    store, sleeps = FakeRunStore(), []
    outcome = ask(llm, store, sleeps=sleeps)
    assert llm.attempts == 1 and sleeps == []
    assert store.runs[0].status == "failed" and outcome.message != LLM_DOWN_TEXT

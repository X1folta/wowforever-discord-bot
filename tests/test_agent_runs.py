import asyncio

import anthropic
import httpx2
import pytest

from test_graph import FakeLLM, answer, hit, run_graph
from wowbot.agent_runs import (
    LLM_DOWN_TEXT, RETRY_DELAYS, MeteredLLM, UnknownModel, cost_usd, run_question,
)
from wowbot.config import PRICES

MODEL = "claude-haiku-5-5"


class FakeRunStore:
    def __init__(self):
        self.runs = []

    async def record(self, run):
        self.runs.append(run)
        return len(self.runs)


def ask(llm, store, user_id=7, sleeps=None):
    async def sleep(seconds):
        if sleeps is not None:
            sleeps.append(seconds)

    metered = MeteredLLM(llm, MODEL, sleep=sleep)

    async def work():
        return await run_graph(metered, [hit()])

    return asyncio.run(run_question(
        store=store, model=MODEL, user_id=user_id, question="Frage?", work=work,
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

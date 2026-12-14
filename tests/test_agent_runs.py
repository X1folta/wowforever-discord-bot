import asyncio

import pytest

from test_graph import FakeLLM, answer, hit, run_graph
from wowbot.agent_runs import (
    MeteredLLM, UnknownModel, cost_usd, run_question,
)
from wowbot.config import PRICES

MODEL = "claude-haiku-5-5"


class FakeRunStore:
    def __init__(self):
        self.runs = []

    async def record(self, run):
        self.runs.append(run)
        return len(self.runs)


def ask(llm, store, user_id=7):
    metered = MeteredLLM(llm, MODEL)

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

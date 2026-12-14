import pytest

from wowbot.agent_runs import UnknownModel, cost_usd
from wowbot.config import PRICES

MODEL = "claude-haiku-5-5"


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

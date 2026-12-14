"""Tokens und Kosten jedes LLM-Aufrufs, gesammelt pro Run."""

import logging
from contextvars import ContextVar
from dataclasses import dataclass

from wowbot.config import PRICES, ModelPrice
from wowbot.llm import LLM, Completion, SchemaT

log = logging.getLogger(__name__)


class UnknownModel(Exception):
    """Für das Modell fehlt ein Preis in config.PRICES."""


def price_for(model: str) -> ModelPrice:
    try:
        return PRICES[model]
    except KeyError:
        raise UnknownModel(f"Kein Preis für {model} in config.PRICES hinterlegt") from None


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Kosten eines einzelnen Aufrufs. Die Preisstufe hängt an der Länge dieses einen Prompts."""
    price = price_for(model)
    long = price.long_from is not None and input_tokens > price.long_from
    per_input, per_output = (price.long_input, price.long_output) if long else (price.input, price.output)
    return (input_tokens * per_input + output_tokens * per_output) / 1_000_000


@dataclass
class Meter:
    """Sammelt Tokens und Kosten aller LLM-Aufrufe eines Runs."""

    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


# Graph-Knoten laufen in eigenen Tasks, die den Kontext kopieren. Der Meter selbst wird geteilt.
current_meter: ContextVar[Meter | None] = ContextVar("current_meter", default=None)


class MeteredLLM:
    """Bucht jeden Aufruf auf den Meter des laufenden Runs."""

    def __init__(self, inner: LLM, model: str):
        price_for(model)
        self.inner = inner
        self.model = model

    async def complete(self, system: str, user: str, schema: type[SchemaT]) -> Completion:
        result = await self.inner.complete(system, user, schema)
        meter = current_meter.get()
        if meter is None:
            log.warning("LLM-Aufruf ausserhalb eines Runs, Kosten werden nicht protokolliert")
        else:
            meter.input_tokens += result.input_tokens
            meter.output_tokens += result.output_tokens
            meter.cost_usd += cost_usd(self.model, result.input_tokens, result.output_tokens)
        return result

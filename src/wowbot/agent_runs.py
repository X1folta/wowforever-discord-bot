"""Protokoll jeder Agent-Ausführung mit Auftraggeber, Status, Tokens und Kosten.

Der Bot handelt immer im eigenen Namen, die auslösende Person steht in requested_by.
"""

import logging
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Protocol

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from wowbot.config import PRICES, ModelPrice
from wowbot.llm import LLM, Completion, SchemaT

log = logging.getLogger(__name__)

ERROR_TEXT = "Das hat gerade nicht geklappt. Bitte versuch es gleich nochmal. / Something went wrong, please try again."


def describe_error(error: BaseException) -> str:
    return f"{type(error).__name__}: {error}"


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


@dataclass
class RunRecord:
    kind: str
    status: str
    requested_by: int | None
    action: dict[str, Any]
    result: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def charge(self, meter: Meter) -> "RunRecord":
        self.input_tokens, self.output_tokens = meter.input_tokens, meter.output_tokens
        self.cost_usd = meter.cost_usd
        return self


class RunStore(Protocol):
    async def record(self, run: RunRecord) -> int: ...


@dataclass
class QuestionOutcome:
    run_id: int
    state: dict | None = None
    # Text an die Person, wenn es keine Antwort gibt
    message: str | None = None


async def run_question(
    *,
    store: RunStore,
    model: str,
    user_id: int,
    question: str,
    work: Callable[[], Awaitable[dict | None]],
) -> QuestionOutcome:
    """Führt die Frage aus und schreibt genau einen Run."""
    action = {"question": question}
    meter = Meter()
    token = current_meter.set(meter)
    try:
        state = await work()
    except Exception as error:
        log.exception("Frage fehlgeschlagen")
        run = RunRecord("question", "failed", user_id, action, describe_error(error))
        return QuestionOutcome(await store.record(run.charge(meter)), message=ERROR_TEXT)
    finally:
        current_meter.reset(token)
    # Bei einer Nachricht im Thread, die keine Frage ist, bleibt state leer.
    result = state["answer"] if state else "Keine Frage an den Bot"
    run_id = await store.record(RunRecord("question", "executed", user_id, action, result).charge(meter))
    return QuestionOutcome(run_id, state=state)


async def run_system(store: RunStore, name: str, work: Callable[[], Awaitable[str]]) -> str:
    """Hintergrundaufgaben ohne Auftraggeber, sie zählen zu keinem Budget."""
    meter = Meter()
    token = current_meter.set(meter)
    action = {"task": name}
    try:
        result = await work()
    except Exception as error:
        await store.record(RunRecord("system", "failed", None, action, describe_error(error)).charge(meter))
        raise
    finally:
        current_meter.reset(token)
    await store.record(RunRecord("system", "executed", None, action, result).charge(meter))
    return result


RECORD_RUN = """
    INSERT INTO agent_runs (kind, requested_by, status, action, result, input_tokens, output_tokens, cost_usd,
                            decided_at, executed_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s,
            CASE WHEN %s IN ('rejected', 'executed', 'failed') THEN now() END,
            CASE WHEN %s = 'executed' THEN now() END)
    RETURNING id
"""


class PostgresRunStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def record(self, run: RunRecord) -> int:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(RECORD_RUN, (
                run.kind, run.requested_by, run.status, Jsonb(run.action), run.result, run.input_tokens,
                run.output_tokens, run.cost_usd, run.status, run.status,
            ))).fetchone()
        return row[0]

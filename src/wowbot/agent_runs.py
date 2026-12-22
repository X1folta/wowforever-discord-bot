"""Protokoll jeder Agent-Ausführung mit Auftraggeber, Status, Tokens und Kosten, dazu das Tagesbudget.

Der Bot handelt immer im eigenen Namen, die auslösende Person steht in requested_by.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, time, timezone
from typing import Any, Protocol
from zoneinfo import ZoneInfo

import anthropic
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from wowbot.config import PRICES, ModelPrice
from wowbot.llm import LLM, Completion, SchemaT

log = logging.getLogger(__name__)

SWISS_TIME = ZoneInfo("Europe/Zurich")
BUDGET_TEXT = (
    "Für heute hast du dein Fragen-Budget aufgebraucht. Ab Mitternacht geht es weiter. "
    "/ You have used up today's question budget. It resets at midnight (Swiss time)."
)
LLM_DOWN_TEXT = (
    "Mein Sprachmodell ist gerade überlastet oder nicht erreichbar, ich habe es dreimal versucht. "
    "Bitte frag in ein paar Minuten nochmal. / My language model is overloaded or unreachable right now, "
    "I tried three times. Please ask again in a few minutes."
)
# Wartezeit vor dem zweiten und dritten Versuch, in Sekunden.
RETRY_DELAYS = (2.0, 5.0)
ERROR_TEXT = "Das hat gerade nicht geklappt. Bitte versuch es gleich nochmal. / Something went wrong, please try again."


class LLMUnavailable(Exception):
    """Alle Versuche sind an Überlastung, Rate-Limit oder Timeout gescheitert."""


def is_retryable(error: BaseException) -> bool:
    # Nur vorübergehende Fehler: 429, 5xx samt 529 und Timeouts. 4xx und ungültige Antworten nicht.
    if isinstance(error, anthropic.APITimeoutError):
        return True
    return isinstance(error, anthropic.APIStatusError) and (error.status_code == 429 or error.status_code >= 500)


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


def day_start(now: datetime) -> datetime:
    """Letzte Mitternacht in der Schweiz, als UTC."""
    local = now.astimezone(SWISS_TIME)
    return datetime.combine(local.date(), time(), tzinfo=SWISS_TIME).astimezone(timezone.utc)


@dataclass
class Meter:
    """Sammelt Tokens, Kosten und Fehlversuche aller LLM-Aufrufe eines Runs."""

    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    errors: list[str] = field(default_factory=list)


# Graph-Knoten laufen in eigenen Tasks, die den Kontext kopieren. Der Meter selbst wird geteilt.
current_meter: ContextVar[Meter | None] = ContextVar("current_meter", default=None)


class MeteredLLM:
    """Wiederholt vorübergehende Fehler und bucht jeden Aufruf auf den Meter des laufenden Runs.

    Das SDK wiederholt selbst nichts (max_retries=0), sonst stapeln sich beide Schleifen.
    """

    def __init__(self, inner: LLM, model: str, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        price_for(model)
        self.inner = inner
        self.model = model
        self.sleep = sleep

    async def complete(self, system: str, user: str, schema: type[SchemaT]) -> Completion:
        meter = current_meter.get()
        for attempt in range(len(RETRY_DELAYS) + 1):
            try:
                result = await self.inner.complete(system, user, schema)
                break
            except Exception as error:
                if not is_retryable(error):
                    raise
                log.warning("LLM-Versuch %d fehlgeschlagen: %s", attempt + 1, error)
                if meter is not None:
                    meter.errors.append(describe_error(error))
                if attempt == len(RETRY_DELAYS):
                    raise LLMUnavailable(describe_error(error)) from error
                await self.sleep(RETRY_DELAYS[attempt])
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
    errors: list[str] = field(default_factory=list)
    # Route, Graph-Muster und SQL einer Frage, siehe graph.run_trace
    trace: dict[str, Any] | None = None

    def charge(self, meter: Meter) -> "RunRecord":
        self.input_tokens, self.output_tokens = meter.input_tokens, meter.output_tokens
        self.cost_usd, self.errors = meter.cost_usd, list(meter.errors)
        return self


class RunStore(Protocol):
    async def spent_since(self, user_id: int, since: datetime) -> float: ...

    async def budget_refusals_since(self, user_id: int, since: datetime) -> int: ...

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
    budget_usd: float,
    model: str,
    user_id: int,
    is_admin: bool,
    question: str,
    work: Callable[[], Awaitable[dict | None]],
    now: datetime | None = None,
    meter: Meter | None = None,
    quiet_after_refusal: bool = False,
) -> QuestionOutcome:
    """Prüft das Budget, führt die Frage aus und schreibt genau einen Run.

    meter bringt Kosten mit, die schon zu dieser Frage gehören, etwa ein Verwalter-Plan, der keiner war.
    quiet_after_refusal: Im Thread gibt es pro Tag nur eine Budget-Absage, danach bleibt der Bot still.
    """
    now = now or datetime.now(timezone.utc)
    action = {"question": question}
    today = day_start(now)
    if not is_admin and await store.spent_since(user_id, today) >= budget_usd:
        quiet = quiet_after_refusal and await store.budget_refusals_since(user_id, today) > 0
        result = "Budget erreicht, ohne Antwort" if quiet else BUDGET_TEXT
        run_id = await store.record(RunRecord("question", "over_budget", user_id, action, result))
        return QuestionOutcome(run_id, message=None if quiet else BUDGET_TEXT)

    meter = meter or Meter()
    token = current_meter.set(meter)
    try:
        state = await work()
    except Exception as error:
        log.exception("Frage fehlgeschlagen")
        run = RunRecord("question", "failed", user_id, action, describe_error(error))
        text = LLM_DOWN_TEXT if isinstance(error, LLMUnavailable) else ERROR_TEXT
        return QuestionOutcome(await store.record(run.charge(meter)), message=text)
    finally:
        current_meter.reset(token)
    # Bei einer Nachricht im Thread, die keine Frage ist, bleibt state leer.
    result = state["answer"] if state else "Keine Frage an den Bot"
    trace = state.get("trace") if state else None
    run_id = await store.record(RunRecord("question", "executed", user_id, action, result, trace=trace).charge(meter))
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
                            errors, decided_at, executed_at, trace)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
            CASE WHEN %s IN ('rejected', 'over_budget', 'executed', 'failed') THEN now() END,
            CASE WHEN %s = 'executed' THEN now() END, %s)
    RETURNING id
"""
RECENT_RUNS = """
    SELECT id, kind, requested_by, approved_by, status, action, result, cost_usd, created_at
    FROM agent_runs ORDER BY id DESC LIMIT %s
"""


@dataclass(frozen=True)
class RunSummary:
    run_id: int
    kind: str
    requested_by: int | None
    approved_by: int | None
    status: str
    action: dict
    result: str | None
    cost_usd: float
    created_at: datetime


class PostgresRunStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def spent_since(self, user_id: int, since: datetime) -> float:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT coalesce(sum(cost_usd), 0) FROM agent_runs WHERE requested_by = %s AND created_at >= %s",
                (user_id, since),
            )).fetchone()
        return float(row[0])

    async def budget_refusals_since(self, user_id: int, since: datetime) -> int:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                """SELECT count(*) FROM agent_runs
                   WHERE requested_by = %s AND kind = 'question' AND status = 'over_budget' AND created_at >= %s""",
                (user_id, since),
            )).fetchone()
        return row[0]

    async def record(self, run: RunRecord) -> int:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(RECORD_RUN, (
                run.kind, run.requested_by, run.status, Jsonb(run.action), run.result, run.input_tokens,
                run.output_tokens, run.cost_usd, Jsonb(run.errors), run.status, run.status,
                None if run.trace is None else Jsonb(run.trace),
            ))).fetchone()
        return row[0]

    async def recent(self, limit: int) -> list[RunSummary]:
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(RECENT_RUNS, (limit,))).fetchall()
        return [RunSummary(*row[:7], float(row[7]), row[8]) for row in rows]

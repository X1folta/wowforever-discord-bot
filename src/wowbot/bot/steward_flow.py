"""Verwalter-Ablauf als LangGraph: plan, await_approval, execute, record.

Der Plan wartet im Checkpoint auf die Freigabe und übersteht so einen Neustart des Bots.
Wer freigeben darf und ob die Frist noch läuft, prüft der Code vor dem Fortsetzen, nicht das Modell.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol, TypedDict

import discord
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from wowbot.agent_runs import Meter, current_meter, describe_error
from wowbot.bot.steward import CONFIRM_SECONDS, UNDO_MINUTES, Action, PlanError, UndoError, plan_action, preview
from wowbot.llm import LLM

log = logging.getLogger(__name__)

UNDO_SECONDS = UNDO_MINUTES * 60
NOT_ALLOWED = "Das entscheidet, wer den Auftrag gegeben hat, oder ein Admin."
EXPIRED_TEXT = "Abgelaufen, es ist nichts passiert."
DECIDED_TEXT = "Darüber ist schon entschieden."
CANCELLED_TEXT = "Abgebrochen, es ist nichts passiert."
UNKNOWN_TEXT = "Diesen Auftrag kenne ich nicht."
FAILED_TEXT = "That's it. I'm dead. Das hat nicht geklappt, vermutlich fehlt mir ein Recht."
UNDO_TOO_LATE = f"Die {UNDO_MINUTES} Minuten sind um, das lässt sich nicht mehr zurücknehmen."
NO_UNDO_TEXT = "Das lässt sich nicht rückgängig machen."
UNDONE_ALREADY = "Das ist schon zurückgenommen."


@dataclass
class StewardRun:
    run_id: int
    requested_by: int
    status: str
    action: dict
    created_at: datetime
    executed_at: datetime | None = None
    approved_by: int | None = None
    result: str | None = None


@dataclass
class StewardContext:
    """Discord-Objekte für einen Graph-Lauf. Sie stehen nicht im Checkpoint."""

    guild: Any
    source: Any
    now: datetime
    # Erwähnte Mitglieder, nur beim Planen gebraucht
    targets: list = field(default_factory=list)


class StewardState(TypedDict, total=False):
    run_id: int
    request: str
    action: dict | None
    error: str
    approved: bool
    status: str
    result: str
    inverse: dict | None


class StewardStore(Protocol):
    async def create(self, requested_by: int, request: str, now: datetime) -> int: ...
    async def propose(self, run_id: int, action: dict, meter: Meter | None) -> None: ...
    async def fail(self, run_id: int, result: str, meter: Meter | None, now: datetime) -> None: ...
    async def discard(self, run_id: int) -> None: ...
    async def get(self, run_id: int) -> StewardRun | None: ...
    async def set_message(self, run_id: int, channel_id: int, message_id: int) -> None: ...
    async def claim(self, run_id: int, user_id: int, approve: bool, deadline: datetime, now: datetime) -> bool: ...
    async def expire(self, run_id: int) -> bool: ...
    async def expire_due(self, deadline: datetime) -> list[dict]: ...
    async def finish(self, run_id: int, status: str, result: str, inverse: dict | None, now: datetime) -> None: ...
    async def claim_undo(self, run_id: int, deadline: datetime, now: datetime) -> dict | None: ...
    async def revert_undo(self, run_id: int) -> None: ...


class Executor(Protocol):
    async def execute(self, action: Action, guild, source, now: datetime) -> tuple[str, dict | None]: ...
    async def undo(self, inverse: dict, guild) -> str: ...


@dataclass
class Proposal:
    # None, wenn es kein Auftrag war: Dann folgt eine normale Frage mit demselben Meter.
    run_id: int | None
    text: str | None
    meter: Meter
    awaiting: bool = False


@dataclass
class Reply:
    text: str
    # Nur für die klickende Person, die Nachricht mit den Knöpfen bleibt.
    ephemeral: bool = False
    undo: bool = False


def build_steward_graph(llm: LLM, store: StewardStore, executor: Executor, checkpointer):
    async def plan(state: StewardState, runtime: Runtime[StewardContext]) -> StewardState:
        context = runtime.context
        try:
            action = await plan_action(llm, state["request"], context.targets, context.now)
        except PlanError as error:
            return {"action": None, "error": str(error)}
        return {"action": action.to_dict() if action else None}

    async def await_approval(state: StewardState) -> StewardState:
        decision = interrupt({"run_id": state["run_id"]})
        return {"approved": bool(decision.get("approved"))}

    async def execute(state: StewardState, runtime: Runtime[StewardContext]) -> StewardState:
        context = runtime.context
        try:
            text, inverse = await executor.execute(
                Action.from_dict(state["action"]), context.guild, context.source, context.now
            )
        except PlanError as error:
            return {"status": "failed", "result": str(error), "inverse": None}
        except Exception:
            log.exception("Auftrag %s fehlgeschlagen", state["run_id"])
            return {"status": "failed", "result": FAILED_TEXT, "inverse": None}
        return {"status": "executed", "result": text, "inverse": inverse or None}

    async def record(state: StewardState, runtime: Runtime[StewardContext]) -> StewardState:
        await store.finish(state["run_id"], state["status"], state["result"], state.get("inverse"), runtime.context.now)
        return {}

    def after_plan(state: StewardState) -> str:
        return "await_approval" if state.get("action") else END

    def after_approval(state: StewardState) -> str:
        return "execute" if state.get("approved") else END

    graph = StateGraph(StewardState, context_schema=StewardContext)
    graph.add_node("plan", plan)
    graph.add_node("await_approval", await_approval)
    graph.add_node("execute", execute)
    graph.add_node("record", record)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", after_plan, ["await_approval", END])
    graph.add_conditional_edges("await_approval", after_approval, ["execute", END])
    graph.add_edge("execute", "record")
    graph.add_edge("record", END)
    return graph.compile(checkpointer=checkpointer)


class StewardFlow:
    def __init__(self, store: StewardStore, graph, executor: Executor):
        self.store = store
        self.graph = graph
        self.executor = executor

    @staticmethod
    def config(run_id: int) -> dict:
        return {"configurable": {"thread_id": str(run_id)}}

    async def propose(self, request: str, requested_by: int, context: StewardContext) -> Proposal:
        run_id = await self.store.create(requested_by, request, context.now)
        meter = Meter()
        token = current_meter.set(meter)
        try:
            state = await self.graph.ainvoke({"run_id": run_id, "request": request}, self.config(run_id), context=context)
        except Exception as error:
            await self.store.fail(run_id, describe_error(error), meter, context.now)
            raise
        finally:
            current_meter.reset(token)
        if state.get("error"):
            await self.store.fail(run_id, state["error"], meter, context.now)
            return Proposal(run_id, state["error"], meter)
        if not state.get("action"):
            await self.store.discard(run_id)
            await self.graph.checkpointer.adelete_thread(str(run_id))
            return Proposal(None, None, meter)
        await self.store.propose(run_id, state["action"], meter)
        return Proposal(run_id, preview(Action.from_dict(state["action"])), meter, awaiting=True)

    async def decide(self, run_id: int, user_id: int, is_admin: bool, approve: bool, context: StewardContext) -> Reply:
        run = await self.store.get(run_id)
        if run is None:
            return Reply(UNKNOWN_TEXT, ephemeral=True)
        if user_id != run.requested_by and not is_admin:
            return Reply(NOT_ALLOWED, ephemeral=True)
        deadline = context.now - timedelta(seconds=CONFIRM_SECONDS)
        # Nur wer den Run atomar von proposed wegholt, setzt den Graphen fort. Ein Doppelklick führt nichts doppelt aus.
        if not await self.store.claim(run_id, user_id, approve, deadline, context.now):
            if run.status == "expired" or await self.store.expire(run_id):
                return Reply(EXPIRED_TEXT)
            return Reply(DECIDED_TEXT, ephemeral=True)
        state = await self.graph.ainvoke(
            Command(resume={"approved": approve, "by": user_id}), self.config(run_id), context=context
        )
        if not approve:
            return Reply(CANCELLED_TEXT)
        return Reply(state["result"], undo=state["status"] == "executed" and bool(state.get("inverse")))

    async def undo(self, run_id: int, user_id: int, is_admin: bool, guild, now: datetime) -> Reply:
        run = await self.store.get(run_id)
        if run is None:
            return Reply(UNKNOWN_TEXT, ephemeral=True)
        if user_id != run.requested_by and not is_admin:
            return Reply(NOT_ALLOWED, ephemeral=True)
        if run.status == "undone":
            return Reply(UNDONE_ALREADY, ephemeral=True)
        if run.status != "executed" or "undo" not in run.action:
            return Reply(NO_UNDO_TEXT, ephemeral=True)
        deadline = now - timedelta(seconds=UNDO_SECONDS)
        if run.executed_at <= deadline:
            return Reply(UNDO_TOO_LATE, ephemeral=True)
        inverse = await self.store.claim_undo(run_id, deadline, now)
        if inverse is None:
            return Reply(UNDONE_ALREADY, ephemeral=True)
        try:
            text = await self.executor.undo(inverse, guild)
        except UndoError as error:
            await self.store.revert_undo(run_id)
            return Reply(str(error), ephemeral=True)
        except Exception:
            log.exception("Rückgängig für Auftrag %s fehlgeschlagen", run_id)
            await self.store.revert_undo(run_id)
            return Reply(FAILED_TEXT, ephemeral=True)
        return Reply(text)

    async def expire_due(self, now: datetime) -> list[dict]:
        """Markiert offene Vorschläge nach Ablauf und gibt die Nachrichten zurück, die anzupassen sind."""
        return await self.store.expire_due(now - timedelta(seconds=CONFIRM_SECONDS))


STEWARD_COLUMNS = "id, requested_by, status, action, created_at, executed_at, approved_by, result"


class PostgresStewardStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def _one(self, sql: str, params: tuple):
        async with self.pool.connection() as conn:
            return await (await conn.execute(sql, params)).fetchone()

    @staticmethod
    def _charge(meter: Meter | None) -> tuple:
        meter = meter or Meter()
        return meter.input_tokens, meter.output_tokens, meter.cost_usd, Jsonb(meter.errors)

    async def create(self, requested_by: int, request: str, now: datetime) -> int:
        row = await self._one(
            """INSERT INTO agent_runs (kind, requested_by, status, action, created_at)
               VALUES ('steward', %s, 'proposed', %s, %s) RETURNING id""",
            (requested_by, Jsonb({"request": request}), now),
        )
        return row[0]

    async def propose(self, run_id: int, action: dict, meter: Meter | None) -> None:
        await self._one(
            """UPDATE agent_runs SET action = action || %s, input_tokens = %s, output_tokens = %s, cost_usd = %s,
                      errors = %s WHERE id = %s RETURNING id""",
            (Jsonb(action), *self._charge(meter), run_id),
        )

    async def fail(self, run_id: int, result: str, meter: Meter | None, now: datetime) -> None:
        await self._one(
            """UPDATE agent_runs SET status = 'failed', result = %s, decided_at = %s, input_tokens = %s,
                      output_tokens = %s, cost_usd = %s, errors = %s WHERE id = %s RETURNING id""",
            (result, now, *self._charge(meter), run_id),
        )

    async def discard(self, run_id: int) -> None:
        await self._one("DELETE FROM agent_runs WHERE id = %s AND kind = 'steward' RETURNING id", (run_id,))

    async def get(self, run_id: int) -> StewardRun | None:
        row = await self._one(f"SELECT {STEWARD_COLUMNS} FROM agent_runs WHERE id = %s AND kind = 'steward'", (run_id,))
        return StewardRun(*row) if row else None

    async def set_message(self, run_id: int, channel_id: int, message_id: int) -> None:
        await self._one(
            "UPDATE agent_runs SET action = action || %s WHERE id = %s RETURNING id",
            (Jsonb({"message": {"channel_id": channel_id, "message_id": message_id}}), run_id),
        )

    async def claim(self, run_id: int, user_id: int, approve: bool, deadline: datetime, now: datetime) -> bool:
        row = await self._one(
            """UPDATE agent_runs SET status = %s, approved_by = %s, decided_at = %s
               WHERE id = %s AND status = 'proposed' AND created_at > %s RETURNING id""",
            ("approved" if approve else "rejected", user_id, now, run_id, deadline),
        )
        return row is not None

    async def expire(self, run_id: int) -> bool:
        row = await self._one(
            "UPDATE agent_runs SET status = 'expired', decided_at = now() WHERE id = %s AND status = 'proposed' RETURNING id",
            (run_id,),
        )
        return row is not None

    async def expire_due(self, deadline: datetime) -> list[dict]:
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(
                """UPDATE agent_runs SET status = 'expired', decided_at = now()
                   WHERE kind = 'steward' AND status = 'proposed' AND created_at <= %s
                   RETURNING action -> 'message'""",
                (deadline,),
            )).fetchall()
        return [row[0] for row in rows if row[0]]

    async def finish(self, run_id: int, status: str, result: str, inverse: dict | None, now: datetime) -> None:
        # Die Umkehrung steht neben der Aktion, damit Rückgängig auch nach einem Neustart klappt.
        extra = Jsonb({"undo": inverse} if inverse else {})
        await self._one(
            """UPDATE agent_runs SET status = %s, result = %s, action = action || %s,
                      executed_at = CASE WHEN %s = 'executed' THEN %s::timestamptz END
               WHERE id = %s RETURNING id""",
            (status, result, extra, status, now, run_id),
        )

    async def claim_undo(self, run_id: int, deadline: datetime, now: datetime) -> dict | None:
        row = await self._one(
            """UPDATE agent_runs SET status = 'undone', undone_at = %s
               WHERE id = %s AND status = 'executed' AND executed_at > %s AND action -> 'undo' IS NOT NULL
               RETURNING action -> 'undo'""",
            (now, run_id, deadline),
        )
        return row[0] if row else None

    async def revert_undo(self, run_id: int) -> None:
        await self._one(
            "UPDATE agent_runs SET status = 'executed', undone_at = NULL WHERE id = %s AND status = 'undone' RETURNING id",
            (run_id,),
        )


BUTTONS = {
    "ok": ("Ausführen", discord.ButtonStyle.success),
    "no": ("Abbrechen", discord.ButtonStyle.secondary),
    "undo": ("Rückgängig", discord.ButtonStyle.secondary),
}


class StewardButton(discord.ui.DynamicItem[discord.ui.Button], template=r"steward:(?P<verb>ok|no|undo):(?P<run_id>[0-9]+)"):
    """Knopf mit Run-ID im custom_id. Beim Start registriert, deshalb antwortet er auch nach einem Neustart."""

    def __init__(self, verb: str, run_id: int):
        label, style = BUTTONS[verb]
        super().__init__(discord.ui.Button(label=label, style=style, custom_id=f"steward:{verb}:{run_id}"))
        self.verb = verb
        self.run_id = run_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(match["verb"], int(match["run_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await handle_click(interaction.client.steward_flow, self.verb, self.run_id, interaction)


def approval_view(run_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(StewardButton("ok", run_id))
    view.add_item(StewardButton("no", run_id))
    return view


def undo_view(run_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(StewardButton("undo", run_id))
    return view


async def handle_click(flow: StewardFlow, verb: str, run_id: int, interaction: discord.Interaction) -> None:
    await interaction.response.defer()
    now = datetime.now(timezone.utc)
    is_admin = bool(interaction.permissions.administrator)
    try:
        if verb == "undo":
            reply = await flow.undo(run_id, interaction.user.id, is_admin, interaction.guild, now)
        else:
            context = StewardContext(interaction.guild, interaction.channel, now)
            reply = await flow.decide(run_id, interaction.user.id, is_admin, verb == "ok", context)
    except Exception:
        log.exception("Klick auf %s für Auftrag %s fehlgeschlagen", verb, run_id)
        reply = Reply(FAILED_TEXT, ephemeral=True)
    if reply.ephemeral:
        await interaction.followup.send(reply.text, ephemeral=True)
        return
    await interaction.edit_original_response(
        content=reply.text, view=undo_view(run_id) if reply.undo else None,
        allowed_mentions=discord.AllowedMentions.none(),
    )

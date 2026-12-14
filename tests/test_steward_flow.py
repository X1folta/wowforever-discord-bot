import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
from langgraph.checkpoint.memory import InMemorySaver

from wowbot.agent_runs import MeteredLLM
from wowbot.bot.steward import Action, Steward, build_action
from wowbot.bot.steward_flow import (
    CONFIRM_SECONDS, EXPIRED_TEXT, NOT_ALLOWED, StewardContext, StewardFlow, StewardRun, build_steward_graph,
)
from wowbot.llm import Completion, StewardPlan

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
ADMIN, OTHER_ADMIN, MEMBER = 1, 2, 3


class FakeStewardStore:
    def __init__(self):
        self.runs: dict[int, StewardRun] = {}
        self.now = NOW

    async def create(self, requested_by, request, now):
        run_id = len(self.runs) + 1
        self.runs[run_id] = StewardRun(run_id, requested_by, "proposed", {"request": request}, now)
        return run_id

    async def propose(self, run_id, action, meter):
        self.runs[run_id].action.update(action)

    async def fail(self, run_id, result, meter, now):
        run = self.runs[run_id]
        run.status, run.result = "failed", result

    async def discard(self, run_id):
        del self.runs[run_id]

    async def get(self, run_id):
        return self.runs.get(run_id)

    async def set_message(self, run_id, channel_id, message_id):
        self.runs[run_id].action["message"] = {"channel_id": channel_id, "message_id": message_id}

    async def claim(self, run_id, user_id, approve, deadline, now):
        run = self.runs[run_id]
        if run.status != "proposed" or run.created_at <= deadline:
            return False
        run.status, run.approved_by = ("approved" if approve else "rejected"), user_id
        return True

    async def expire(self, run_id):
        run = self.runs[run_id]
        if run.status != "proposed":
            return False
        run.status = "expired"
        return True

    async def expire_due(self, deadline):
        due = [run for run in self.runs.values() if run.status == "proposed" and run.created_at <= deadline]
        for run in due:
            run.status = "expired"
        return [run.action.get("message") for run in due if run.action.get("message")]

    async def finish(self, run_id, status, result, now):
        run = self.runs[run_id]
        run.status, run.result, run.executed_at = status, result, now


class PlanLLM:
    def __init__(self, plan):
        self.plan = plan
        self.calls = 0

    async def complete(self, system, user, schema):
        self.calls += 1
        return Completion(self.plan, 30, 10)


class FakeExecutor:
    def __init__(self):
        self.executed = []

    async def execute(self, action, guild, source, now):
        self.executed.append(action)
        return "Job's done."


EVENT = StewardPlan(action="event", title="Todesminen", when="2026-12-19T20:00", location="Westfall")


def _flow(store, executor, checkpointer=None, plan=EVENT):
    llm = PlanLLM(plan)
    graph = build_steward_graph(MeteredLLM(llm, "claude-haiku-5-5"), store, executor, checkpointer or InMemorySaver())
    return StewardFlow(store, graph, executor), llm


def _context(now=NOW, guild=None, targets=()):
    return StewardContext(guild=guild or MagicMock(), source=MagicMock(), now=now, targets=list(targets))


def _propose(flow, request="Event Todesminen Samstag 20 Uhr", author=ADMIN, now=NOW, targets=()):
    return asyncio.run(flow.propose(request, author, _context(now, targets=targets)))


def _decide(flow, run_id, user, is_admin=True, approve=True, now=NOW):
    return asyncio.run(flow.decide(run_id, user, is_admin, approve, _context(now)))


def test_steward_pauses_for_approval():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, llm = _flow(store, executor)
    proposal = _propose(flow)
    run = store.runs[proposal.run_id]
    assert run.status == "proposed" and run.action["kind"] == "event" and run.action["title"] == "Todesminen"
    assert executor.executed == [] and llm.calls == 1
    assert "Todesminen" in proposal.text


def test_no_order_leaves_no_steward_run():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor, plan=StewardPlan(action="none"))
    proposal = _propose(flow, "Wer gibt die Quest Klaue von Scharfkralle?")
    assert proposal.run_id is None and proposal.text is None and store.runs == {}
    # Die Planung wurde bezahlt und zählt zur folgenden Frage.
    assert proposal.meter.input_tokens == 30


def test_invalid_order_fails_with_reason():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor, plan=StewardPlan(action="event", title="x", when=""))
    proposal = _propose(flow)
    assert store.runs[proposal.run_id].status == "failed" and "Wann" in proposal.text


def test_resume_after_restart():
    store, checkpointer = FakeStewardStore(), InMemorySaver()
    flow, _ = _flow(store, FakeExecutor(), checkpointer)
    run_id = _propose(flow).run_id
    # Neuer Graph und neues Flow-Objekt wie nach einem Neustart, nur Checkpointer und Store bleiben.
    executor = FakeExecutor()
    restarted, llm = _flow(store, executor, checkpointer)
    reply = _decide(restarted, run_id, ADMIN)
    assert len(executor.executed) == 1 and executor.executed[0].title == "Todesminen"
    assert llm.calls == 0
    assert reply.text == "Job's done."
    run = store.runs[run_id]
    assert run.status == "executed" and run.approved_by == ADMIN


def test_reject_executes_nothing():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor)
    run_id = _propose(flow).run_id
    reply = _decide(flow, run_id, ADMIN, approve=False)
    assert executor.executed == [] and store.runs[run_id].status == "rejected" and reply.text == "Abgebrochen, es ist nichts passiert."


def test_expired_click_does_nothing():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor)
    run_id = _propose(flow).run_id
    reply = _decide(flow, run_id, ADMIN, now=NOW + timedelta(seconds=CONFIRM_SECONDS + 1))
    assert executor.executed == [] and store.runs[run_id].status == "expired"
    assert reply.text == EXPIRED_TEXT


def test_background_task_expires_open_runs():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor)
    run_id = _propose(flow).run_id
    asyncio.run(store.set_message(run_id, 10, 20))
    assert asyncio.run(flow.expire_due(NOW + timedelta(seconds=10))) == []
    messages = asyncio.run(flow.expire_due(NOW + timedelta(seconds=CONFIRM_SECONDS + 1)))
    assert messages == [{"channel_id": 10, "message_id": 20}] and store.runs[run_id].status == "expired"


def test_only_author_or_admin_may_approve():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor)
    run_id = _propose(flow).run_id
    reply = _decide(flow, run_id, MEMBER, is_admin=False)
    assert reply.text == NOT_ALLOWED and reply.ephemeral and executor.executed == []
    assert store.runs[run_id].status == "proposed"
    _decide(flow, run_id, OTHER_ADMIN, is_admin=True)
    assert len(executor.executed) == 1 and store.runs[run_id].approved_by == OTHER_ADMIN


def test_author_may_approve_without_admin_rights():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor)
    run_id = _propose(flow, author=MEMBER).run_id
    _decide(flow, run_id, MEMBER, is_admin=False)
    assert len(executor.executed) == 1


def test_double_click_executes_once():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor)
    run_id = _propose(flow).run_id

    async def both():
        context = _context()
        return await asyncio.gather(
            flow.decide(run_id, ADMIN, True, True, context), flow.decide(run_id, OTHER_ADMIN, True, True, context)
        )

    first, second = asyncio.run(both())
    assert len(executor.executed) == 1
    assert sum(reply.ephemeral for reply in (first, second)) == 1


def _member(**changes):
    values = dict(id=5, bot=False, mention="<@5>", nick="Alt", guild_permissions=SimpleNamespace(administrator=False))
    return SimpleNamespace(**{**values, **changes})


def _steward():
    steward = Steward(MagicMock())
    steward._schedule = AsyncMock(return_value=41)
    return steward


def test_member_who_left_fails_the_run():
    store = FakeStewardStore()
    flow, _ = _flow(store, _steward(), plan=StewardPlan(action="jail"))
    run_id = _propose(flow, "Ab ins Verlies", targets=[_member()]).run_id
    assert store.runs[run_id].action["target_id"] == 5
    guild = SimpleNamespace(get_member=MagicMock(return_value=None), fetch_member=AsyncMock(
        side_effect=discord.NotFound(MagicMock(status=404), "weg")))
    reply = asyncio.run(flow.decide(run_id, ADMIN, True, True, _context(guild=guild)))
    assert store.runs[run_id].status == "failed" and "nicht mehr auf dem Server" in reply.text


def test_action_survives_a_round_trip():
    action = build_action(StewardPlan(action="jail", minutes=5, text="x"), [_member()], False, NOW)
    assert Action.from_dict(action.to_dict()) == action
    event = build_action(EVENT, [], False, NOW)
    assert Action.from_dict(event.to_dict()) == event

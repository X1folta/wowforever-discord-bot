import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
from langgraph.checkpoint.memory import InMemorySaver

from wowbot.agent_runs import MeteredLLM
from wowbot.bot.steward import Action, Steward, UndoError, build_action, preview
from wowbot.bot.steward_flow import (
    CONFIRM_SECONDS, EXPIRED_TEXT, NOT_ALLOWED, UNDO_SECONDS, UNDO_TOO_LATE, StewardContext, StewardFlow,
    StewardRun, build_steward_graph,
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

    async def finish(self, run_id, status, result, inverse, now):
        run = self.runs[run_id]
        run.status, run.result, run.executed_at = status, result, now
        if inverse:
            run.action["undo"] = inverse

    async def claim_undo(self, run_id, deadline, now):
        run = self.runs[run_id]
        if run.status != "executed" or run.executed_at <= deadline or "undo" not in run.action:
            return None
        run.status = "undone"
        return run.action["undo"]

    async def revert_undo(self, run_id):
        self.runs[run_id].status = "executed"


class PlanLLM:
    def __init__(self, plan):
        self.plan = plan
        self.calls = 0

    async def complete(self, system, user, schema):
        self.calls += 1
        return Completion(self.plan, 30, 10)


class FakeExecutor:
    def __init__(self, inverse=None):
        self.executed = []
        self.undone = []
        self.inverse = inverse if inverse is not None else {"kind": "event", "event_id": 77}

    async def execute(self, action, guild, source, now):
        self.executed.append(action)
        return "Job's done.", self.inverse or None

    async def undo(self, inverse, guild):
        self.undone.append(inverse)
        return "Zurückgenommen."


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
    assert reply.text == "Job's done." and reply.undo
    run = store.runs[run_id]
    assert run.status == "executed" and run.approved_by == ADMIN and run.action["undo"]["event_id"] == 77


def test_reject_executes_nothing():
    store, executor = FakeStewardStore(), FakeExecutor()
    flow, _ = _flow(store, executor)
    run_id = _propose(flow).run_id
    reply = _decide(flow, run_id, ADMIN, approve=False)
    assert executor.executed == [] and store.runs[run_id].status == "rejected" and not reply.undo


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


def test_preview_lists_changes():
    jail = build_action(StewardPlan(action="jail", minutes=15, text="Ninja-Loot"), [_member()], False, NOW)
    text = preview(jail)
    assert "<@5>" in text and "15 Minuten" in text and "Ninja-Loot" in text and "#das-verlies" in text
    assert "Rückgängig" in text
    reminder = build_action(StewardPlan(action="reminder", when="2026-12-19T19:30", text="Raid!"), [], False, NOW)
    text = preview(reminder)
    assert "Samstag, 19.12.2026 um 19:30" in text and "Raid!" in text and "dieser Kanal" in text
    announce = build_action(StewardPlan(action="announce", text="Server offen"), [], True, NOW)
    text = preview(announce)
    assert "#stadtausrufer" in text and "alle" in text and "Server offen" in text


def test_preview_says_when_there_is_no_undo():
    release = build_action(StewardPlan(action="release"), [_member()], False, NOW)
    assert "Kein Rückgängig" in preview(release)


def _steward():
    steward = Steward(MagicMock())
    steward._schedule = AsyncMock(return_value=41)
    return steward


def test_execute_returns_the_inverse_of_an_event():
    steward = _steward()
    guild = SimpleNamespace(create_scheduled_event=AsyncMock(return_value=SimpleNamespace(id=900)))
    action = build_action(EVENT, [], False, NOW)
    text, inverse = asyncio.run(steward.execute(action, guild, MagicMock(), NOW))
    assert inverse == {"kind": "event", "event_id": 900} and "Todesminen" in text


def test_undo_reverts_event():
    event = SimpleNamespace(delete=AsyncMock())
    guild = SimpleNamespace(get_scheduled_event=MagicMock(return_value=event))
    text = asyncio.run(_steward().undo({"kind": "event", "event_id": 900}, guild))
    guild.get_scheduled_event.assert_called_once_with(900)
    event.delete.assert_awaited_once()
    assert text


def test_undo_reverts_announcement():
    steward = _steward()
    sent = SimpleNamespace(id=55, channel=SimpleNamespace(id=12, mention="#stadtausrufer"))
    channel = SimpleNamespace(name="stadtausrufer", mention="#stadtausrufer", send=AsyncMock(return_value=sent))
    guild = SimpleNamespace(text_channels=[channel])
    action = build_action(StewardPlan(action="announce", text="Server offen"), [], False, NOW)
    _, inverse = asyncio.run(steward.execute(action, guild, MagicMock(), NOW))
    assert inverse == {"kind": "message", "channel_id": 12, "message_id": 55}

    message = SimpleNamespace(delete=AsyncMock(), poll=None)
    target = SimpleNamespace(fetch_message=AsyncMock(return_value=message))
    guild = SimpleNamespace(get_channel_or_thread=MagicMock(return_value=target))
    asyncio.run(steward.undo(inverse, guild))
    target.fetch_message.assert_awaited_once_with(55)
    message.delete.assert_awaited_once()


def test_finished_poll_cannot_be_undone():
    poll = SimpleNamespace(is_finalized=lambda: True)
    message = SimpleNamespace(delete=AsyncMock(), poll=poll)
    guild = SimpleNamespace(get_channel_or_thread=MagicMock(return_value=SimpleNamespace(
        fetch_message=AsyncMock(return_value=message))))
    try:
        asyncio.run(_steward().undo({"kind": "poll", "channel_id": 1, "message_id": 2}, guild))
        raise AssertionError("UndoError erwartet")
    except UndoError:
        pass
    message.delete.assert_not_awaited()


def test_member_who_left_fails_the_run():
    store = FakeStewardStore()
    flow, _ = _flow(store, _steward(), plan=StewardPlan(action="jail"))
    run_id = _propose(flow, "Ab ins Verlies", targets=[_member()]).run_id
    assert store.runs[run_id].action["target_id"] == 5
    guild = SimpleNamespace(get_member=MagicMock(return_value=None), fetch_member=AsyncMock(
        side_effect=discord.NotFound(MagicMock(status=404), "weg")))
    reply = asyncio.run(flow.decide(run_id, ADMIN, True, True, _context(guild=guild)))
    assert store.runs[run_id].status == "failed" and "nicht mehr auf dem Server" in reply.text
    assert not reply.undo


def _executed_run(executor):
    store = FakeStewardStore()
    flow, _ = _flow(store, executor)
    run_id = _propose(flow).run_id
    reply = _decide(flow, run_id, ADMIN)
    return store, flow, run_id, reply


def _undo(flow, run_id, user=ADMIN, is_admin=True, now=NOW):
    return asyncio.run(flow.undo(run_id, user, is_admin, MagicMock(), now))


def test_undo_marks_run_undone():
    executor = FakeExecutor()
    store, flow, run_id, _ = _executed_run(executor)
    assert _undo(flow, run_id, MEMBER, is_admin=False).text == NOT_ALLOWED
    reply = _undo(flow, run_id)
    assert executor.undone == [{"kind": "event", "event_id": 77}] and store.runs[run_id].status == "undone"
    assert reply.text == "Zurückgenommen."
    # Ein zweiter Klick nimmt nichts mehr zurück.
    _undo(flow, run_id)
    assert len(executor.undone) == 1


def test_undo_after_30_minutes_refused():
    executor = FakeExecutor()
    store, flow, run_id, _ = _executed_run(executor)
    reply = _undo(flow, run_id, now=NOW + timedelta(seconds=UNDO_SECONDS + 1))
    assert reply.text == UNDO_TOO_LATE and executor.undone == [] and store.runs[run_id].status == "executed"


def test_failed_undo_keeps_the_run_executed():
    executor = FakeExecutor()
    executor.undo = AsyncMock(side_effect=UndoError("Die Umfrage ist schon beendet."))
    store, flow, run_id, _ = _executed_run(executor)
    reply = _undo(flow, run_id)
    assert "beendet" in reply.text and store.runs[run_id].status == "executed"


def test_no_undo_button_without_inverse():
    executor = FakeExecutor(inverse={})
    store, flow, run_id, reply = _executed_run(executor)
    assert "undo" not in store.runs[run_id].action and not reply.undo
    assert _undo(flow, run_id).ephemeral and executor.undone == []


def test_action_survives_a_round_trip():
    action = build_action(StewardPlan(action="jail", minutes=5, text="x"), [_member()], False, NOW)
    assert Action.from_dict(action.to_dict()) == action
    event = build_action(EVENT, [], False, NOW)
    assert Action.from_dict(event.to_dict()) == event

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from wowbot.bot.steward import (
    DEFAULT_MINUTES, EVENING, MAX_PENALTY_MINUTES, ConfirmView, PlanError, Steward, build_action, parse_when, preview,
    target_problem,
)
from wowbot.llm import StewardPlan

NOW = datetime(2026, 11, 5, 12, 0, tzinfo=timezone.utc)


def _member(**changes):
    values = dict(id=5, bot=False, mention="<@5>", nick="Alt", guild_permissions=SimpleNamespace(administrator=False))
    return SimpleNamespace(**{**values, **changes})


def test_question_is_no_order():
    assert build_action(StewardPlan(action="none"), [], False, NOW) is None


def test_event_needs_title_and_a_future_time():
    plan = StewardPlan(action="event", title="Todesminen", when="2026-11-07T20:00", location="Sentinel Hill")
    action = build_action(plan, [], False, NOW)
    assert action.when == datetime(2026, 11, 7, 19, 0, tzinfo=timezone.utc)
    assert "Samstag" in preview(action) and "Sentinel Hill" in preview(action)
    with pytest.raises(PlanError):
        build_action(StewardPlan(action="event", when="2026-11-07T20:00"), [], False, NOW)
    with pytest.raises(PlanError):
        build_action(StewardPlan(action="event", title="x", when="2026-11-01T20:00"), [], False, NOW)
    with pytest.raises(PlanError):
        build_action(StewardPlan(action="event", title="x", when=""), [], False, NOW)


def test_summer_time_is_respected():
    assert parse_when("2027-07-10T20:00", NOW) == datetime(2027, 7, 10, 18, 0, tzinfo=timezone.utc)


def test_poll_needs_two_different_answers():
    action = build_action(StewardPlan(action="poll", title="Wann?", options=["Fr", "Sa", "Fr"]), [], False, NOW)
    assert action.options == ("Fr", "Sa")
    with pytest.raises(PlanError):
        build_action(StewardPlan(action="poll", title="Wann?", options=["Fr"]), [], False, NOW)


def test_ping_comes_only_from_the_admin_not_the_model():
    plan = StewardPlan(action="announce", text="@everyone Hallo")
    assert build_action(plan, [], False, NOW).ping is False
    assert build_action(plan, [], True, NOW).ping is True
    assert build_action(plan, [], False, NOW).channel == "stadtausrufer"


def test_penalties_need_exactly_one_mention():
    with pytest.raises(PlanError):
        build_action(StewardPlan(action="jail", minutes=5), [], False, NOW)
    with pytest.raises(PlanError):
        build_action(StewardPlan(action="polymorph", minutes=5), [_member(), _member(id=6)], False, NOW)


def test_penalty_duration_has_default_and_limit():
    target = [_member()]
    assert build_action(StewardPlan(action="jail"), target, False, NOW).minutes == DEFAULT_MINUTES
    assert build_action(StewardPlan(action="jail", minutes=9999), target, False, NOW).minutes == MAX_PENALTY_MINUTES
    assert build_action(StewardPlan(action="polymorph", minutes=-3), target, False, NOW).minutes == DEFAULT_MINUTES


def test_admins_and_bots_are_protected():
    assert target_problem(_member(bot=True))
    assert target_problem(_member(guild_permissions=SimpleNamespace(administrator=True)))
    assert target_problem(_member()) is None


def _steward():
    steward = Steward(MagicMock())
    steward._schedule = AsyncMock()
    return steward


def _guild(jail=True, member=None):
    role = SimpleNamespace(name="Gefangener")
    return SimpleNamespace(id=1, roles=[role] if jail else [], voice_channels=[], text_channels=[],
                           get_member=lambda user_id: member)


def test_jail_adds_role_and_schedules_the_release():
    steward = _steward()
    member = _member(add_roles=AsyncMock(), voice=None)
    action = build_action(StewardPlan(action="jail", minutes=5, text="Ninja"), [member], False, NOW)
    text = asyncio.run(steward.execute(action, _guild(member=member), MagicMock(), NOW))
    member.add_roles.assert_awaited_once()
    args = steward._schedule.await_args.args
    assert args[0] == "jail" and args[3] == 5 and args[5] == NOW + timedelta(minutes=5)
    assert "5 Minuten" in text


def test_jailed_voice_user_is_moved_to_the_cell():
    steward = _steward()
    cell = SimpleNamespace(name="Die Zelle")
    member = _member(add_roles=AsyncMock(), move_to=AsyncMock(), voice=SimpleNamespace(channel="Taverne"))
    guild = _guild(member=member)
    guild.voice_channels = [cell]
    action = build_action(StewardPlan(action="jail"), [member], False, NOW)
    asyncio.run(steward.execute(action, guild, MagicMock(), NOW))
    assert member.move_to.await_args.args[0] is cell


def test_admin_cannot_be_jailed():
    steward = _steward()
    member = _member(add_roles=AsyncMock(), guild_permissions=SimpleNamespace(administrator=True))
    action = build_action(StewardPlan(action="jail"), [member], False, NOW)
    with pytest.raises(PlanError):
        asyncio.run(steward.execute(action, _guild(member=member), MagicMock(), NOW))
    member.add_roles.assert_not_awaited()


def test_polymorph_remembers_the_old_name():
    steward = _steward()
    member = _member(edit=AsyncMock())
    action = build_action(StewardPlan(action="polymorph", minutes=3), [member], False, NOW)
    asyncio.run(steward.execute(action, _guild(member=member), MagicMock(), NOW))
    assert steward._schedule.await_args.args[4] == {"nick": "Alt"}
    assert member.edit.await_args.kwargs["nick"] == "Schaf"


def test_finishing_restores_name_and_removes_jail():
    steward = _steward()
    member = _member(edit=AsyncMock(), remove_roles=AsyncMock())
    guild = _guild()
    asyncio.run(steward._undo("polymorph", {"nick": "Alt"}, guild, member))
    assert member.edit.await_args.kwargs["nick"] == "Alt"
    asyncio.run(steward._undo("jail", {}, guild, member))
    member.remove_roles.assert_awaited_once()


def test_finish_survives_a_member_who_left():
    steward = _steward()
    client = MagicMock()
    client.get_guild.return_value.get_member.return_value = None
    asyncio.run(steward._finish(client, "jail", 1, None, 5, {}))


def test_reminder_is_sent_to_its_channel():
    steward = _steward()
    client = MagicMock()
    client.get_channel.return_value.send = AsyncMock()
    asyncio.run(steward._finish(client, "reminder", 1, 2, None, {"text": "Raid!"}))
    assert "Raid!" in client.get_channel.return_value.send.await_args.args[0]


def test_only_the_admin_who_ordered_can_confirm():
    async def run():
        view = ConfirmView(MagicMock(), MagicMock(), author_id=1)
        stranger = MagicMock()
        stranger.user.id = 2
        stranger.permissions.administrator = True
        stranger.response.send_message = AsyncMock()
        owner = MagicMock()
        owner.user.id = 1
        owner.permissions.administrator = True
        return await view.interaction_check(stranger), await view.interaction_check(owner)

    assert asyncio.run(run()) == (False, True)


def test_channel_names_and_pings_are_normalized():
    plan = StewardPlan(action="announce", text="@everyone Der Server ist offen", channel="#Stadtausrufer")
    action = build_action(plan, [], True, NOW)
    assert action.channel == "stadtausrufer"
    assert action.text == "Der Server ist offen"
    assert action.ping is True


def test_murloc_curse_is_limited_and_scheduled():
    steward = _steward()
    member = _member()
    action = build_action(StewardPlan(action="murloc", minutes=9999), [member], False, NOW)
    assert action.minutes == MAX_PENALTY_MINUTES
    asyncio.run(steward.execute(action, _guild(member=member), MagicMock(), NOW))
    assert 5 in steward.cursed
    assert steward._schedule.await_args.args[0] == "murloc"


def test_admins_cannot_be_cursed():
    steward = _steward()
    member = _member(guild_permissions=SimpleNamespace(administrator=True))
    action = build_action(StewardPlan(action="murloc"), [member], False, NOW)
    with pytest.raises(PlanError):
        asyncio.run(steward.execute(action, _guild(member=member), MagicMock(), NOW))
    assert not steward.cursed


def test_curse_ends_with_undo():
    steward = _steward()
    steward.cursed.add(5)
    asyncio.run(steward._undo("murloc", {}, _guild(), _member()))
    assert not steward.cursed



def test_evening_times_are_moved_to_the_afternoon():
    # Echter Fall: "heute Abend ca 09:30" kam als 09:30 zurück und galt als vorbei.
    late = datetime(2026, 11, 6, 9, 19, tzinfo=timezone.utc)
    plan = StewardPlan(action="event", title="Dungeon", when="2026-11-06T09:30")
    assert build_action(plan, [], False, late, evening=True).when == datetime(2026, 11, 6, 20, 30, tzinfo=timezone.utc)
    plan = StewardPlan(action="event", title="Dungeon", when="2026-11-06T21:30")
    assert build_action(plan, [], False, late, evening=True).when.hour == 20
    with pytest.raises(PlanError):
        build_action(StewardPlan(action="event", title="x", when="2026-11-06T09:30"), [], False, late)


def test_evening_words_are_recognized():
    assert EVENING.search("Event für heute Abend ca 09:30")
    assert EVENING.search("raid tonight at 8")
    assert not EVENING.search("Event morgen um 9 Uhr")

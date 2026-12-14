from datetime import datetime, timezone
from types import SimpleNamespace

from wowbot.bot.steward import Action, build_action
from wowbot.llm import StewardPlan

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


EVENT = StewardPlan(action="event", title="Todesminen", when="2026-12-19T20:00", location="Westfall")


def _member(**changes):
    values = dict(id=5, bot=False, mention="<@5>", nick="Alt", guild_permissions=SimpleNamespace(administrator=False))
    return SimpleNamespace(**{**values, **changes})


def test_action_survives_a_round_trip():
    action = build_action(StewardPlan(action="jail", minutes=5, text="x"), [_member()], False, NOW)
    assert Action.from_dict(action.to_dict()) == action
    event = build_action(EVENT, [], False, NOW)
    assert Action.from_dict(event.to_dict()) == event

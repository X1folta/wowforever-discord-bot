import pytest

from wowbot.graph_update import TRANSITIONS, Status, allowed


def test_only_listed_status_changes_are_allowed():
    assert allowed(Status.RUNNING, Status.HELD) and allowed(Status.RUNNING, Status.FAILED)
    assert allowed(Status.HELD, Status.APPROVED) and allowed(Status.HELD, Status.REJECTED)
    assert allowed(Status.APPROVED, Status.APPLIED) and allowed(Status.APPROVED, Status.FAILED)
    assert allowed(Status.APPLIED, Status.ROLLED_BACK)
    assert not allowed(Status.RUNNING, Status.APPLIED)
    assert not allowed(Status.HELD, Status.APPLIED)
    assert not allowed(Status.REJECTED, Status.APPROVED)
    assert not allowed(Status.ROLLED_BACK, Status.APPLIED)


@pytest.mark.parametrize("final", [Status.REJECTED, Status.ROLLED_BACK, Status.FAILED])
def test_final_states_have_no_way_out(final):
    assert not TRANSITIONS.get(final) and not any(allowed(final, other) for other in Status)


def test_transitions_match_the_database_trigger():
    from importlib import resources
    schema = resources.files("wowbot.db").joinpath("schema.sql").read_text(encoding="utf-8")
    pairs = {f"('{old}', '{new}')" for old, targets in TRANSITIONS.items() for new in targets}
    assert all(pair in schema for pair in pairs)

import re
from dataclasses import replace
from pathlib import Path

import pytest

from wowbot.graph_update import CLIENT_TABLES, GRAPH_TABLES, TRANSITIONS, Drift, FactState, Status, allowed, drift_kind

SCRIPTS = Path(__file__).parent.parent / "scripts"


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


def test_dump_and_update_scripts_list_the_graph_tables():
    # Die Shell-Skripte führen die Liste selbst, sie muss zu GRAPH_TABLES passen.
    dump = re.search(r"^graph_tables=\((.*)\)$", (SCRIPTS / "db_dump.sh").read_text(encoding="utf-8"), re.M)
    update = re.search(r'^tables="(.*)"$', (SCRIPTS / "db_update_graph.sh").read_text(encoding="utf-8"), re.M)
    expected = [f"public.{table}" for table in GRAPH_TABLES]
    assert dump.group(1).split() == expected and update.group(1).split() == expected
    assert set(CLIENT_TABLES) <= set(GRAPH_TABLES)


def test_drift_kinds_for_a_fact():
    same = FactState(fact_id=5, entity_id="npc:1", in_live=True, in_next=True, node_changed=False,
                     edges_new=0, edges_gone=0)
    assert drift_kind(same) is Drift.UNCHANGED
    assert drift_kind(replace(same, in_next=False)) is Drift.MISSING
    assert drift_kind(replace(same, in_live=False, in_next=False)) is Drift.MISSING
    assert drift_kind(replace(same, node_changed=True)) is Drift.CHANGED
    assert drift_kind(replace(same, edges_new=1)) is Drift.CHANGED and drift_kind(replace(same, edges_gone=2)) is Drift.CHANGED
    # Vorher fehlte das Ziel, jetzt gibt es Daten dazu.
    assert drift_kind(replace(same, in_live=False)) is Drift.CHANGED

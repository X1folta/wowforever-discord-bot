import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from wowbot.bot.graph_review import (
    UpdateButton,
    decide,
    format_report,
    format_status,
    review_pending,
    status_command,
    with_decision,
)
from wowbot.goldset import GoldsetResult
from wowbot.graph_update import Status, TransitionError, versions_from_manifest

RUN = {
    "id": 12, "dump": "wowbot-graph-20261216-101500.dump",
    "versions_before": {"questiedb": {"version": "31cc4af5a7f1"}, "cmangos": {"version": "28ef6259"}},
    "versions_after": {"questiedb": {"version": "4f2e9b1c0d3e"}, "cmangos": {"version": "28ef6259"}},
    "counts": {
        "tables": {"kg_nodes": {"live": 53011, "next": 53200, "added": 250, "removed": 61, "changed": 12},
                   "kg_edges": {"live": 882068, "next": 830000, "added": 2000, "removed": 54068, "changed": 40},
                   "kg_skipped": {"live": 10, "next": 12},
                   "client_items": {"live": 19307, "next": 19466}},
        "removed_share": {"kg_nodes": 0.0012, "kg_edges": 0.0613}, "flagged": ["kg_edges"],
        "facts": {"nodes": 3, "edges": 2, "skipped": 1, "without_owner": 1, "unlinked": 2},
        "drift": {"changed": 1, "missing": 0, "unchanged": 2},
    },
    "goldset": {"passed": 5, "total": 6, "regressions": ["graph-02"], "skipped": [], "cost_usd": 0.0061},
}


def test_report_names_versions_counts_warning_drift_and_goldset():
    text = format_report(RUN)
    assert "#12" in text and RUN["dump"] in text and len(text) <= 2000
    assert "31cc4af5a7f1 → 4f2e9b1c0d3e" in text and "cmangos: 28ef6259 (unverändert)" in text
    assert "53.011 → 53.200" in text and "+250" in text and "−61" in text
    assert "5 %" in text and "Kanten" in text and "6,1 %" in text
    assert "1 ohne Owner" in text and "Fakten ohne Bezug: 2" in text and "/drift" in text
    assert "client_items: 19.307 → 19.466" in text
    assert "5/6" in text and "Rückschritt, auch in der Wiederholung gescheitert: graph-02" in text


def test_older_report_without_the_unlinked_count_leaves_the_line_out():
    facts = {key: value for key, value in RUN["counts"]["facts"].items() if key != "unlinked"}
    text = format_report({**RUN, "counts": {**RUN["counts"], "facts": facts}})
    assert "ohne Bezug" not in text and "1 ohne Owner" in text


def test_report_names_retried_and_unconfirmed_cases():
    goldset = {**RUN["goldset"], "regressions": [], "retried": ["graph-01"], "unconfirmed": ["graph-03"]}
    text = format_report({**RUN, "goldset": goldset})
    assert "Erst in der Wiederholung bestanden: graph-01" in text
    assert "Wiederholung wegen der Kostengrenze übersprungen: graph-03" in text and "Rückschritt" not in text


def test_report_without_goldset_says_why():
    text = format_report({**RUN, "goldset": {"passed": 0, "total": 0, "regressions": [], "skipped": ["graph-01"],
                                            "cost_usd": 0, "reason": "Monatsgrenze erreicht"}})
    assert "Monatsgrenze erreicht" in text and "graph-01" in text


class FakeStore:
    def __init__(self, applied=Status.APPLIED, error=None):
        self.applied, self.error, self.calls = applied, error, []

    async def apply(self, run_id, admin_id):
        self.calls.append(("apply", run_id, admin_id))
        if self.error:
            raise self.error
        return self.applied

    async def reject(self, run_id, admin_id):
        self.calls.append(("reject", run_id, admin_id))
        if self.error:
            raise self.error

    async def rollback(self, run_id, admin_id):
        self.calls.append(("rollback", run_id, admin_id))
        if self.error:
            raise self.error


def test_only_admins_decide():
    store = FakeStore()
    reply = asyncio.run(decide(store, "ok", 12, 7, False, "Gast"))
    assert reply.ephemeral and not store.calls


@pytest.mark.parametrize("verb, call, undo, words", [
    ("ok", "apply", True, "Freigegeben von Tank Toni"),
    ("no", "reject", False, "Abgelehnt von Tank Toni"),
    ("undo", "rollback", False, "Zurückgenommen von Tank Toni"),
])
def test_admin_decisions(verb, call, undo, words):
    store = FakeStore()
    reply = asyncio.run(decide(store, verb, 12, 7, True, "Tank Toni"))
    assert store.calls == [(call, 12, 7)] and reply.undo is undo and words in reply.text and not reply.ephemeral


class FakeInteraction:
    """Klick eines Admins auf einen Knopf unter dem Bericht, mit dem, was callback braucht."""

    def __init__(self, store, content, admin=True):
        self.client = MagicMock(graph_updates=store)
        self.user = MagicMock(id=7, display_name="Tank Toni")
        self.permissions = MagicMock(administrator=admin)
        self.message = MagicMock(content=content)
        self.response = MagicMock(defer=AsyncMock())
        self.followup = MagicMock(send=AsyncMock())
        self.edits = []

    async def edit_original_response(self, **kwargs):
        self.edits.append(kwargs)


def click(verb, content, store=None, admin=True):
    interaction = FakeInteraction(store or FakeStore(), content, admin)

    async def go():
        await UpdateButton(verb, 2).callback(interaction)

    asyncio.run(go())
    return interaction


def test_approval_edits_the_report_and_offers_undo():
    interaction = click("ok", "**Graph-Update #2** `kg.dump`\nQuellen:")
    edit, = interaction.edits
    assert edit["content"] == "**Graph-Update #2** `kg.dump`\nQuellen:\n\n**Graph-Update #2: Freigegeben von Tank Toni, der neue Graph ist aktiv.**"
    assert [item.custom_id for item in edit["view"].children] == ["kgupdate:undo:2"]
    interaction.response.defer.assert_awaited_once()


def test_long_report_keeps_its_heading_and_the_decision():
    report = "**Graph-Update #2** `kg.dump`\n" + "\n".join(f"- Zeile {i}: " + "x" * 40 for i in range(80))
    content = click("ok", report).edits[0]["content"]
    assert len(content) <= 2000
    assert content.startswith("**Graph-Update #2** `kg.dump`") and "\n…\n" in content
    assert content.endswith("**Graph-Update #2: Freigegeben von Tank Toni, der neue Graph ist aktiv.**")


def test_non_admin_click_leaves_the_report_alone():
    interaction = click("ok", "**Graph-Update #2**", admin=False)
    assert interaction.edits == [] and interaction.followup.send.await_count == 1


def test_with_decision_cuts_the_middle_only_when_needed():
    assert with_decision("Kopf", "ok") == "Kopf\n\n**ok**"
    cut = with_decision("K" * 1000 + "M" * 1000 + "E" * 1000, "ok")
    assert len(cut) == 2000 and cut.startswith("K" * 900) and cut.endswith("E\n\n**ok**")
    assert "M" not in cut[:900]


def test_failed_swap_keeps_the_old_graph():
    reply = asyncio.run(decide(FakeStore(applied=Status.FAILED), "ok", 12, 7, True, "Tank Toni"))
    assert "fehlgeschlagen" in reply.text and "alte Stand" in reply.text and not reply.undo


def test_second_decision_is_refused_quietly():
    reply = asyncio.run(decide(FakeStore(error=TransitionError("x")), "ok", 12, 7, True, "Tank Toni"))
    assert reply.ephemeral and "schon entschieden" in reply.text


def test_button_id_survives_a_restart():
    button = UpdateButton("undo", 12)
    assert button.item.custom_id == "kgupdate:undo:12"
    assert UpdateButton.__discord_ui_compiled_template__.fullmatch("kgupdate:ok:12")


class PendingStore:
    def __init__(self, spent):
        self.spent, self.goldset, self.reported = spent, [], []

    async def pending_reports(self):
        return [dict(RUN, goldset=None)]

    async def month_cost(self):
        return self.spent

    async def record_goldset(self, run_id, summary, cost):
        self.goldset.append((run_id, summary, cost))

    async def mark_reported(self, run_id):
        self.reported.append(run_id)


def test_pending_run_gets_goldset_within_budget_and_a_report():
    store, limits = PendingStore(spent=0.19), []

    async def goldset(limit):
        limits.append(limit)
        return GoldsetResult(cases=[{"id": "graph-01", "passed": True}], cost_usd=0.004)

    channel = MagicMock()
    channel.send = AsyncMock()
    asyncio.run(review_pending(store, goldset, channel, run_usd=0.02, month_usd=0.20))
    assert limits == [pytest.approx(0.01)]
    assert store.goldset[0][0] == 12 and store.goldset[0][2] == 0.004 and store.reported == [12]
    sent = channel.send.await_args
    assert "#12" in sent.args[0] and "1/1" in sent.args[0]
    assert [item.custom_id for item in sent.kwargs["view"].children] == ["kgupdate:ok:12", "kgupdate:no:12"]


def test_month_limit_skips_the_goldset_but_still_reports():
    store = PendingStore(spent=0.25)
    goldset = AsyncMock()
    channel = MagicMock()
    channel.send = AsyncMock()
    asyncio.run(review_pending(store, goldset, channel, run_usd=0.02, month_usd=0.20))
    goldset.assert_not_called()
    assert store.goldset[0][1]["reason"] == "Monatsgrenze erreicht" and store.goldset[0][2] == 0
    assert "Monatsgrenze erreicht" in channel.send.await_args.args[0] and store.reported == [12]


def test_status_lists_versions_last_run_and_open_tasks():
    text = format_status({
        "applied": {"id": 11, "finished_at": "2026-12-01T10:00:00+00:00",
                    "versions": {"questiedb": {"version": "31cc4af", "fetched_at": "2026-11-30T08:00:00+00:00"}}},
        "latest": {"id": 12, "status": "held", "started_at": "2026-12-16T10:00:00+00:00", "dump": RUN["dump"]},
        "open_drift": 2,
    })
    assert "#11" in text and "31cc4af" in text and "2026-11-30" in text
    assert "#12" in text and "wartet auf Freigabe" in text and "2 offene Prüfaufgaben" in text and "/drift" in text
    assert "Noch kein Graph-Update" in format_status({"applied": None, "latest": None, "open_drift": 0})


def test_status_command_is_open_to_everyone():
    command = status_command(MagicMock())
    assert command.name == "datenstand" and command.default_permissions is None


def test_manifest_must_match_the_dump():
    manifest = {"dump": "wowbot-graph-1.dump", "sha256": "abc", "sources": {"questiedb": {"version": "a"}}}
    assert versions_from_manifest(manifest, "wowbot-graph-1.dump", "abc") == {"questiedb": {"version": "a"}}
    with pytest.raises(ValueError):
        versions_from_manifest(manifest, "wowbot-graph-1.dump", "def")
    with pytest.raises(ValueError):
        versions_from_manifest(manifest, "wowbot-graph-2.dump", "abc")


def test_db_name_switches_the_database_like_in_the_shell_scripts():
    from wowbot.graph_update import with_db_name

    url = "postgresql://wowbot:geheim@db:5432/wowbot"
    assert with_db_name(url, None) == url and with_db_name(url, "") == url
    switched = with_db_name(url, "wowbot_probe")
    assert "dbname=wowbot_probe" in switched and "host=db" in switched


def test_report_lists_tables_in_a_fixed_order():
    # jsonb sortiert Schlüssel nach Länge, kg_edges käme sonst vor kg_nodes.
    tables = dict(reversed(list(RUN["counts"]["tables"].items())))
    text = format_report({**RUN, "counts": {**RUN["counts"], "tables": tables}})
    assert text.index("Knoten:") < text.index("Kanten:") < text.index("kg_skipped:")

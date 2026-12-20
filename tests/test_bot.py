import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord

from wowbot.bot.commands import correction_commands, format_reports, is_admin
from wowbot.bot.main import open_answer_thread
from wowbot.corrections import OpenReport


def test_thread_is_created_through_the_channel():
    channel = MagicMock(spec=discord.TextChannel)
    channel.create_thread = AsyncMock(return_value="thread")
    header = discord.Object(id=1)

    assert asyncio.run(open_answer_thread(channel, header, "Frage")) == "thread"
    channel.create_thread.assert_awaited_once_with(name="Frage", message=header)


def test_existing_thread_gets_the_answer_in_place():
    channel = MagicMock(spec=discord.Thread)
    assert asyncio.run(open_answer_thread(channel, discord.Object(id=1), "Frage")) is None


def test_missing_permissions_fall_back_to_channel():
    response = MagicMock(status=403, reason="Forbidden")
    channel = MagicMock(spec=discord.TextChannel)
    channel.create_thread = AsyncMock(side_effect=discord.Forbidden(response, "no"))
    assert asyncio.run(open_answer_thread(channel, discord.Object(id=1), "Frage")) is None


def _interaction(admin: bool):
    interaction = MagicMock()
    interaction.permissions = discord.Permissions(administrator=admin)
    interaction.user.id = 7
    interaction.user.display_name = "Tank Toni"
    interaction.channel_id = 9
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


def _commands(store=None, threshold=2):
    return {c.name: c for c in correction_commands(store or MagicMock(), threshold, None)}


def test_admin_commands_are_hidden_and_report_is_open_to_everyone():
    commands = _commands()
    assert commands["melden"].default_permissions is None
    for name in ("meldungen", "bestaetigen", "ablehnen", "korrektur", "fakten", "fakt_entfernen", "drift",
                 "fakt_behalten"):
        assert commands[name].default_permissions.administrator is True
        assert commands[name].guild_only is True


def test_is_admin_reads_the_real_permissions():
    assert is_admin(_interaction(True)) and not is_admin(_interaction(False))


def test_non_admin_cannot_confirm_even_if_the_command_is_visible():
    store = MagicMock()
    store.confirm = AsyncMock()
    interaction = _interaction(False)
    asyncio.run(_commands(store)["bestaetigen"].callback(interaction, 1))
    store.confirm.assert_not_called()
    assert "nur Admins" in interaction.followup.send.await_args.args[0]


def test_admin_can_confirm_with_new_wording():
    store = MagicMock()
    store.confirm = AsyncMock(return_value=3)
    interaction = _interaction(True)
    asyncio.run(_commands(store)["bestaetigen"].callback(interaction, 1, "Neu formuliert"))
    store.confirm.assert_awaited_once_with(1, 7, "Neu formuliert", entity_id=None, admin_name="Tank Toni")
    assert "Fakt #3" in interaction.followup.send.await_args.args[0]


def _fact_store(exists=True):
    store = MagicMock()
    store.confirm = AsyncMock(return_value=3)
    store.add_fact = AsyncMock(return_value=4)
    store.node_exists = AsyncMock(return_value=exists)
    return store


def test_confirm_with_entity_links_the_fact():
    store, interaction = _fact_store(), _interaction(True)
    asyncio.run(_commands(store)["bestaetigen"].callback(interaction, 1, None, " NPC:10200 "))
    store.node_exists.assert_awaited_once_with("npc:10200")
    store.confirm.assert_awaited_once_with(1, 7, None, entity_id="npc:10200", admin_name="Tank Toni")
    assert "npc:10200" in interaction.followup.send.await_args.args[0]


def test_correction_with_entity_links_the_fact():
    store, interaction = _fact_store(), _interaction(True)
    asyncio.run(_commands(store)["korrektur"].callback(interaction, "Rak'shiri ist eine Katze", "npc:10200"))
    store.add_fact.assert_awaited_once_with("Rak'shiri ist eine Katze", 7, entity_id="npc:10200", admin_name="Tank Toni")


def test_correction_without_entity_stays_unlinked():
    store, interaction = _fact_store(), _interaction(True)
    asyncio.run(_commands(store)["korrektur"].callback(interaction, "Allgemeine Aussage"))
    store.add_fact.assert_awaited_once_with("Allgemeine Aussage", 7, entity_id=None, admin_name="Tank Toni")
    store.node_exists.assert_not_called()


def test_malformed_or_unknown_entity_is_rejected_before_saving():
    for entity, exists in (("rakshiri", True), ("pet:1", True), ("npc:999999", False)):
        store, interaction = _fact_store(exists), _interaction(True)
        asyncio.run(_commands(store)["bestaetigen"].callback(interaction, 1, None, entity))
        asyncio.run(_commands(store)["korrektur"].callback(interaction, "Aussage dazu", entity))
        store.confirm.assert_not_called()
        store.add_fact.assert_not_called()
        assert entity in interaction.followup.send.await_args.args[0]


def test_second_report_says_only_the_admin_is_missing():
    store = MagicMock()
    store.report = AsyncMock(return_value=MagicMock(report_id=4, votes=2, is_new=False))
    interaction = _interaction(False)
    asyncio.run(_commands(store)["melden"].callback(interaction, "Das stimmt nicht"))
    text = interaction.followup.send.await_args.args[0]
    assert "#4" in text and "2x" in text and "Admin" in text


def test_report_list_shows_votes_and_escapes_user_text():
    text = format_reports([OpenReport(2, "**fett**", 3, "Frage?")], [("Andere Frage", 1, 2)])
    assert "(3x gemeldet)" in text and "\\*\\*fett" in text and "Andere Frage" in text
    assert format_reports([], []) == "Keine offenen Meldungen."


def _run_summary(**changes):
    from datetime import datetime, timezone

    from wowbot.agent_runs import RunSummary

    values = dict(run_id=3, kind="question", requested_by=7, approved_by=None, status="executed",
                  action={"question": "Wo ist *Hogger*?"}, result="x", cost_usd=0.00123,
                  created_at=datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc))
    return RunSummary(**{**values, **changes})


def test_protocol_is_admin_only_and_lists_person_status_and_cost():
    from wowbot.bot.commands import format_runs, protocol_command

    command = protocol_command(MagicMock())
    assert command.default_permissions.administrator is True and command.guild_only is True
    text = format_runs([
        _run_summary(),
        _run_summary(run_id=4, kind="steward", requested_by=8, approved_by=9, status="undone",
                     action={"kind": "event", "title": "Todesminen"}),
        _run_summary(run_id=5, kind="system", requested_by=None, action={"task": "haiku"}),
    ])
    assert "**#3**" in text and "<@7>" in text and "**executed**" in text and "$0.0012" in text
    assert "Wo ist \\*Hogger\\*?" in text
    assert "frei durch <@9>" in text and "event Todesminen" in text
    assert "Findus" in text and "haiku" in text


def test_protocol_refuses_non_admins():
    from wowbot.bot.commands import NOT_ALLOWED, protocol_command

    store = MagicMock()
    store.recent = AsyncMock()
    interaction = _interaction(False)
    asyncio.run(protocol_command(store).callback(interaction, 10))
    store.recent.assert_not_awaited()
    assert interaction.followup.send.await_args.args[0] == NOT_ALLOWED


def _frag_setup(monkeypatch, outcome_message=None):
    from types import SimpleNamespace

    from test_graph import FakeLLM, answer, fake_graph, hit
    from wowbot.agent_runs import QuestionOutcome
    from wowbot.bot import main as bot_main

    posted = []

    async def fake_post(bot, state, send, question, user_id, latency_ms, run_id):
        posted.append((state["answer"], run_id))

    async def ask(question, user_id, is_admin, work, meter=None):
        if outcome_message:
            return QuestionOutcome(5, message=outcome_message)
        return QuestionOutcome(5, state=await work())

    monkeypatch.setattr(bot_main, "post_answer", fake_post)
    monkeypatch.setattr(bot_main, "open_answer_thread", AsyncMock(return_value=None))
    bot = SimpleNamespace(graph=fake_graph(FakeLLM("de", answer()), [hit()]), ask=ask)
    interaction = _interaction(False)
    interaction.edit_original_response = AsyncMock()
    interaction.original_response = AsyncMock(return_value=MagicMock())
    return bot_main.ask_command(bot), interaction, posted


def test_frag_shows_steps_and_ends_with_the_question_as_header(monkeypatch):
    command, interaction, posted = _frag_setup(monkeypatch)
    asyncio.run(command.callback(interaction, "Wer ist *Hogger*?"))
    texts = [call.kwargs["content"] for call in interaction.edit_original_response.await_args_list]
    assert texts[0].startswith("⏳") and texts[-1] == "> Wer ist \\*Hogger\\*?"
    assert posted and posted[0][1] == 5


def test_frag_budget_refusal_replaces_the_waiting_message(monkeypatch):
    from wowbot.agent_runs import BUDGET_TEXT

    command, interaction, posted = _frag_setup(monkeypatch, outcome_message=BUDGET_TEXT)
    asyncio.run(command.callback(interaction, "Wer ist Hogger?"))
    assert interaction.edit_original_response.await_args.kwargs["content"] == BUDGET_TEXT and not posted


def test_owner_backfill_uses_the_guild_and_leaves_unknown_members_empty():
    from wowbot.bot.main import member_names
    from wowbot.corrections import backfill_owners

    store = MagicMock()
    store.facts_without_owner = AsyncMock(return_value=[(1, 11), (2, 22)])
    store.set_owner = AsyncMock()
    guild = MagicMock()
    response = MagicMock(status=404, reason="Not Found")

    async def fetch_member(user_id):
        if user_id == 22:
            raise discord.NotFound(response, "Unknown Member")
        return MagicMock(display_name="Heil Hilde")

    guild.fetch_member = fetch_member
    assert asyncio.run(backfill_owners(store, member_names(guild))) == (1, 1)
    store.set_owner.assert_awaited_once_with(1, "Heil Hilde")


def test_drift_lists_open_review_tasks():
    store, interaction = MagicMock(), _interaction(True)
    store.open_drift = AsyncMock(return_value=[(5, "npc:1", "changed", "Rak'shiri ist eine Katze"),
                                               (6, "npc:9", "missing", "Gibt es nur in Forever")])
    asyncio.run(_commands(store)["drift"].callback(interaction))
    text = interaction.followup.send.await_args.args[0]
    assert "#5" in text and "npc:1" in text and "geändert" in text
    assert "#6" in text and "fehlt" in text and "/fakt_behalten" in text and "/fakt_entfernen" in text


def test_keep_fact_closes_its_review_tasks():
    store, interaction = MagicMock(), _interaction(True)
    store.keep_fact = AsyncMock(side_effect=[1, 0])
    command = _commands(store)["fakt_behalten"]
    asyncio.run(command.callback(interaction, 5))
    store.keep_fact.assert_awaited_with(5, 7)
    assert "Fakt #5 bleibt" in interaction.followup.send.await_args.args[0]
    asyncio.run(command.callback(interaction, 5))
    assert "keine offene Prüfaufgabe" in interaction.followup.send.await_args.args[0]
    store.keep_fact = AsyncMock()
    asyncio.run(command.callback(_interaction(False), 5))
    store.keep_fact.assert_not_called()


def test_withdrawing_a_fact_names_the_admin():
    store, interaction = MagicMock(), _interaction(True)
    store.remove_fact = AsyncMock(return_value=True)
    asyncio.run(_commands(store)["fakt_entfernen"].callback(interaction, 5))
    store.remove_fact.assert_awaited_once_with(5, 7)


def test_model_warning_goes_once_to_the_report_channel():
    from types import SimpleNamespace

    from wowbot.bot.main import WowBot

    channel = SimpleNamespace(send=AsyncMock())
    bot = SimpleNamespace(model_warning="Index alt", settings=SimpleNamespace(report_channel_id=5),
                          get_channel=MagicMock(return_value=channel))
    asyncio.run(WowBot._report_model_warning(bot))
    asyncio.run(WowBot._report_model_warning(bot))
    channel.send.assert_awaited_once_with("⚠️ Index alt")
    bot.get_channel.assert_called_once_with(5)


def test_model_warning_without_report_channel_stays_in_the_log(caplog):
    from types import SimpleNamespace

    from wowbot.bot.main import WowBot

    bot = SimpleNamespace(model_warning="Index alt", settings=SimpleNamespace(report_channel_id=None),
                          get_channel=MagicMock())
    asyncio.run(WowBot._report_model_warning(bot))
    assert "REPORT_CHANNEL_ID fehlt" in caplog.text and bot.model_warning is None
    bot.get_channel.assert_not_called()

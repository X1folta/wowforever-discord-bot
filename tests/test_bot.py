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
    interaction.channel_id = 9
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


def _commands(store=None, threshold=2):
    return {c.name: c for c in correction_commands(store or MagicMock(), threshold, None)}


def test_admin_commands_are_hidden_and_report_is_open_to_everyone():
    commands = _commands()
    assert commands["melden"].default_permissions is None
    for name in ("meldungen", "bestaetigen", "ablehnen", "korrektur", "fakten", "fakt_entfernen"):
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
    store.confirm.assert_awaited_once_with(1, 7, "Neu formuliert")
    assert "Fakt #3" in interaction.followup.send.await_args.args[0]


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

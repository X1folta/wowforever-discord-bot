import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord

from wowbot.bot.main import open_answer_thread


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

import asyncio
import random
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

from wowbot.bot.chat import (
    ANNOYED_LINES, CONFIRM_EMOJI, LINE_UNITS, POKE_LINES, WELCOME_HINTS, WELCOMES, ChatReactor, WelcomeWriter,
    item_embed, murlocify, reaction_icon, suggested_item,
    suggestion_text, with_speaker,
)
from wowbot.bot.main import THREAD_HISTORY, WowBot
from wowbot.bot.roles import members_text, who_command
from wowbot.followup import SYSTEM as FOLLOWUP_SYSTEM, format_history, rewrite_followup
from wowbot.haiku import day_context, format_haiku, is_due
from wowbot.ingest.client_items import parse_items
from wowbot.items import ClientItem, find_mentions, without_mentions
from wowbot.llm import FollowUp


class AlwaysReact(random.Random):
    def random(self):
        return 0.0


class NeverReact(random.Random):
    def random(self):
        return 0.99


def test_mentions_are_found_without_duplicates():
    assert find_mentions("Hat wer [Milizdolch] und [milizdolch] oder [Thunderfury]?") == ["Milizdolch", "Thunderfury"]


def test_links_code_and_numbers_are_not_items():
    assert find_mentions("Siehe [Quelle](https://example.org) und `[Code]` und [123]") == []
    assert find_mentions("```\n[Block]\n```") == []


def test_mentions_are_limited_and_can_be_removed():
    assert len(find_mentions("[aaa] [bbb] [ccc] [ddd]")) == 3
    assert without_mentions("[Milizdolch] wer braucht das?") == "wer braucht das?"


def _item(**changes):
    values = dict(
        id=1, name="Milizdolch", description="Scharf", quality=2, item_level=5, required_level=3,
        inventory_type=13, delay_ms=1500, sell_price=24, bonding=1, url=None, lang="de",
    )
    return ClientItem(**{**values, **changes})


def test_item_card_uses_rarity_color_and_language():
    embed = item_embed(_item())
    assert embed.color.value == 0x1EFF00
    assert embed.title == "[Milizdolch]"
    fields = {field.name: field.value for field in embed.fields}
    assert fields["Platz"] == "Einhändig"
    assert fields["Tempo"] == "1.50"
    assert fields["Verkaufspreis"] == "24K"


def test_item_card_skips_empty_values():
    embed = item_embed(_item(required_level=0, delay_ms=0, sell_price=0, bonding=0, description=None, lang="en"))
    names = [field.name for field in embed.fields]
    assert names == ["Item Level", "Slot"]
    assert embed.description is None


def test_parse_items_merges_german_and_skips_nameless():
    header = "ID,Display_lang,Description_lang,OverallQualityID,ItemLevel,RequiredLevel,InventoryType,ItemDelay,SellPrice,Bonding\n"
    english = header + "5,Dagger,Sharp,2,10,3,13,1500,24,1\n6,,,0,0,0,0,0,0,0\n"
    german = header + "5,Dolch,,2,10,3,13,1500,24,1\n"
    assert parse_items(english, german) == [(5, "Dagger", "Dolch", "Sharp", None, 2, 10, 3, 13, 1500, 24, 1)]


def test_reaction_needs_a_trigger_and_keeps_a_pause():
    reactor = ChatReactor(AlwaysReact())
    assert reactor.reaction(1, "schabernack", "Guten Morgen", 0) is None
    assert reactor.reaction(1, "schabernack", "Das war ein Wipe", 0) == "🪦"
    assert reactor.reaction(1, "schabernack", "Noch ein Wipe", 60) is None
    assert reactor.reaction(2, "schabernack", "Wipe", 60) == "🪦"
    assert reactor.reaction(1, "schabernack", "Wipe", 601) == "🪦"


def test_reaction_is_only_sometimes():
    assert ChatReactor(NeverReact()).reaction(1, "schabernack", "Wipe", 0) is None


def test_quiet_channels_get_no_reactions_or_lines():
    reactor = ChatReactor(AlwaysReact())
    assert reactor.reaction(1, "ratssaal", "Wipe", 0) is None
    assert reactor.line(1, "ratssaal", "ding 60", 0) is None


def test_lines_are_rare():
    reactor = ChatReactor()
    assert "Stufe 60" in reactor.line(1, "lions-pride-inn", "DING 60!", 0)
    assert reactor.line(1, "lions-pride-inn", "ding 60", 100) is None
    assert reactor.line(1, "lions-pride-inn", "ding 60", 3601) is not None


def test_word_boundaries_prevent_false_triggers():
    reactor = ChatReactor(AlwaysReact())
    assert reactor.reaction(1, "x", "ich wiped mir die Stirn nicht, sondern swiped", 0) == "🪦"
    assert ChatReactor(AlwaysReact()).reaction(1, "x", "Goldhain ist schön", 0) is None
    assert ChatReactor(AlwaysReact()).reaction(1, "x", "Kein Gold mehr", 0) == "💰"
    assert ChatReactor(AlwaysReact()).reaction(1, "x", "Dingo und Wipeout", 0) is None


def test_poking_too_often_annoys_him():
    reactor = ChatReactor()
    assert reactor.poke(1, 0) in POKE_LINES
    assert reactor.poke(1, 10) in POKE_LINES
    assert reactor.poke(1, 20) in ANNOYED_LINES
    assert reactor.poke(2, 20) in POKE_LINES
    assert reactor.poke(1, 500) in POKE_LINES


def test_history_is_formatted_and_answers_shortened():
    text = format_history([("Wer?", "x" * 1000), ("Wo?", "Dort")])
    assert text.startswith("Frage: Wer?\nAntwort: xxx")
    assert "x" * 601 not in text
    assert text.endswith("Frage: Wo?\nAntwort: Dort")


def test_rewrite_passes_history_and_message():
    llm = MagicMock()
    llm.complete = AsyncMock(return_value="ergebnis")
    result = asyncio.run(rewrite_followup(llm, [("Wer ist Varian?", "Der König")], "und sein Sohn?"))
    assert result == "ergebnis"
    _, prompt, schema = llm.complete.await_args.args
    assert "Wer ist Varian?" in prompt and "und sein Sohn?" in prompt
    assert schema is FollowUp


def test_rewrite_keeps_the_topic_of_the_thread():
    # "Was sind seine Stats" nach einer Pet-Frage muss das Pet weiter nennen, sonst wählt die Analyse die Suche.
    text = " ".join(FOLLOWUP_SYSTEM.split())
    assert "Behalte das Thema" in text and "Jäger-Pet" in text and "Fraktion" in text


def test_haiku_is_due_once_after_the_post_time():
    assert not is_due(datetime(2026, 11, 5, 7, 59, tzinfo=timezone.utc), False)
    assert is_due(datetime(2026, 11, 5, 8, 0, tzinfo=timezone.utc), False)
    assert not is_due(datetime(2026, 11, 5, 9, 0, tzinfo=timezone.utc), True)


def test_haiku_context_and_format():
    assert "Donnerstag" in day_context(date(2026, 11, 5))
    assert "Tag 1 seit" in day_context(date(2026, 11, 5))
    assert format_haiku("Eins\n\n Zwei \n*Drei*\n") == "**Haiku des Tages**\n*Eins*\n*Zwei*\n*Drei*"


def test_members_text_lists_names_sorted_or_says_nobody():
    assert members_text("Tank", ["bert", "Anna"]) == "**Tank:** Anna, bert"
    assert "Niemand" in members_text("Tank", [])


def test_who_command_rejects_foreign_roles():
    interaction = MagicMock()
    interaction.response.send_message = AsyncMock()
    interaction.guild.roles = []
    asyncio.run(who_command().callback(interaction, "Admin"))
    assert interaction.response.send_message.await_args.kwargs["ephemeral"] is True


def _bot():
    bot = SimpleNamespace(
        user=SimpleNamespace(id=9),
        reactor=ChatReactor(AlwaysReact()),
        unit_emojis={},
        _post_item_cards=AsyncMock(),
        _answer_followup=AsyncMock(),
        _answer_mention=AsyncMock(),
        _try_steward=AsyncMock(return_value=(False, None)),
        _chat_along=AsyncMock(),
    )
    return bot


def _message(bot, content, thread_owner=None, addressed=False, role_addressed=False):
    channel = MagicMock(spec=discord.Thread if thread_owner else discord.TextChannel)
    channel.owner_id = thread_owner
    message = MagicMock()
    message.channel, message.content = channel, content
    message.mentions = [bot.user] if addressed else []
    role = SimpleNamespace(id=77)
    message.guild.self_role = role
    message.role_mentions = [role] if role_addressed else []
    message.author.id = 1
    message.reply = AsyncMock()
    return message


def _handle(bot, message):
    asyncio.run(WowBot._handle_message(bot, message))


def test_thread_message_becomes_followup():
    bot = _bot()
    _handle(bot, _message(bot, "und sein Sohn?", thread_owner=9))
    bot._answer_followup.assert_awaited_once()
    bot._chat_along.assert_not_awaited()


def test_foreign_thread_is_only_chat():
    bot = _bot()
    _handle(bot, _message(bot, "und sein Sohn?", thread_owner=5))
    bot._answer_followup.assert_not_awaited()
    bot._chat_along.assert_awaited_once()


def test_item_only_in_thread_is_no_followup():
    bot = _bot()
    _handle(bot, _message(bot, "[Milizdolch]", thread_owner=9))
    bot._post_item_cards.assert_awaited_once()
    bot._answer_followup.assert_not_awaited()


def test_mention_with_text_is_a_question_and_alone_a_poke():
    bot = _bot()
    _handle(bot, _message(bot, "<@9> wer ist Varian?", addressed=True))
    assert bot._answer_mention.await_args.args[1] == "wer ist Varian?"

    bot = _bot()
    message = _message(bot, "<@9>", addressed=True)
    _handle(bot, message)
    bot._answer_mention.assert_not_awaited()
    assert message.reply.await_args.args[0] in POKE_LINES


def test_bot_role_mention_counts_as_being_addressed():
    bot = _bot()
    message = _message(bot, "<@&77>", role_addressed=True)
    _handle(bot, message)
    assert message.reply.await_args.args[0] in POKE_LINES

    bot = _bot()
    _handle(bot, _message(bot, "<@&77> wer ist Varian?", role_addressed=True))
    assert bot._answer_mention.await_args.args[1] == "wer ist Varian?"


def test_other_role_mentions_are_ignored():
    bot = _bot()
    message = _message(bot, "<@&55>")
    message.role_mentions = [SimpleNamespace(id=55)]
    _handle(bot, message)
    bot._chat_along.assert_awaited_once()
    message.reply.assert_not_awaited()


def test_poking_with_the_role_also_annoys_him():
    bot = _bot()
    bot.reactor = ChatReactor()
    replies = []
    for _ in range(3):
        message = _message(bot, "<@&77>", role_addressed=True)
        _handle(bot, message)
        replies.append(message.reply.await_args.args[0])
    assert replies[-1] in ANNOYED_LINES


def test_speaker_icon_matches_the_unit():
    emojis = {"footman": "<:footman:1>", "peasant": "<:peasant:2>"}
    assert with_speaker("It's only a flesh wound.", emojis) == "<:footman:1> It's only a flesh wound."
    assert with_speaker("Ja, Meister?", emojis) == "<:peasant:2> Ja, Meister?"


def test_speaker_without_icons_stays_plain():
    assert with_speaker("Orders?", {}) == "Orders?"
    assert with_speaker("Orders?", {"peasant": "<:peasant:2>"}) == "Orders?"


def test_mapped_lines_really_exist():
    from wowbot.bot.fun import FLAVOR

    lines = {*POKE_LINES, *ANNOYED_LINES}
    lines |= {line for language in FLAVOR.values() for group in language.values() for line in group}
    assert set(LINE_UNITS) <= lines


def test_reaction_prefers_the_icon():
    assert reaction_icon("💰", {"goldmine": "<:goldmine:3>"}) == "<:goldmine:3>"
    assert reaction_icon("💰", {}) == "💰"
    assert reaction_icon("🎉", {"goldmine": "<:goldmine:3>"}) == "🎉"


def test_poke_reply_shows_the_speaker():
    bot = _bot()
    bot.unit_emojis = {name: f"<:{name}:1>" for name in ("peasant", "footman", "knight", "priest", "sorceress", "grunt")}
    message = _message(bot, "<@9>", addressed=True)
    _handle(bot, message)
    assert message.reply.await_args.args[0].startswith("<:")


def test_flavor_carries_the_icon():
    from wowbot.bot.fun import with_flavor

    parts = with_flavor(["Antwort"], "en", False, {"worker": "<:worker:1>", "peasant": "<:peasant:2>"})
    assert parts[0].split("\n-# ")[1].startswith("<:")


def test_welcome_names_the_person_and_both_channels():
    text = WelcomeWriter().write("<@5>", "<#1>", "<#2>", {})
    assert "<@5>" in text and "<#1>" in text and "<#2>" in text


def test_welcome_shows_the_icon_of_the_unit_in_the_scene():
    emojis = {unit: f"<:{unit}:1>" for unit, _ in WELCOMES}
    writer = WelcomeWriter()
    text = writer.write("<@5>", "<#1>", "<#2>", emojis)
    assert text.startswith(f"<:{writer.last[0]}:1> ")


def test_welcome_never_repeats_the_same_scene_twice_in_a_row():
    writer = WelcomeWriter(random.Random(3))
    scenes = []
    for _ in range(200):
        writer.write("<@5>", "<#1>", "<#2>", {})
        scenes.append(writer.last)
    assert all(first != second for first, second in zip(scenes, scenes[1:]))
    assert len(set(scenes)) == len(WELCOMES)


def test_welcome_texts_fit_discord_and_all_have_the_placeholder():
    assert all("{name}" in scene for _, scene in WELCOMES)
    assert all("{teacher}" in hint and "{handbook}" in hint for hint in WELCOME_HINTS)
    longest = max(len(scene) for _, scene in WELCOMES) + max(len(hint) for hint in WELCOME_HINTS)
    assert longest < 2000


def _join_bot():
    return SimpleNamespace(welcomes=WelcomeWriter(), unit_emojis={})


def test_join_greets_in_the_inn_and_pings_only_the_person():
    channel = MagicMock()
    channel.name = "lions-pride-inn"
    channel.send = AsyncMock()
    member = MagicMock()
    member.bot = False
    member.id = 5
    member.mention = "<@5>"
    member.guild.text_channels = [channel]
    asyncio.run(WowBot.on_member_join(_join_bot(), member))
    text = channel.send.await_args.args[0]
    assert "<@5>" in text
    assert channel.send.await_args.kwargs["allowed_mentions"].users == [member]


def test_bots_are_not_greeted():
    channel = MagicMock()
    channel.name = "lions-pride-inn"
    channel.send = AsyncMock()
    member = MagicMock()
    member.bot = True
    member.guild.text_channels = [channel]
    asyncio.run(WowBot.on_member_join(_join_bot(), member))
    channel.send.assert_not_awaited()


def test_admin_order_goes_to_the_steward_and_stops_there():
    bot = _bot()
    bot._try_steward = AsyncMock(return_value=(True, None))
    message = _message(bot, "<@9> mach einen Event", addressed=True)
    message.author.guild_permissions.administrator = True
    _handle(bot, message)
    bot._try_steward.assert_awaited_once()
    bot._answer_mention.assert_not_awaited()


def test_admin_question_falls_through_to_the_answer():
    bot = _bot()
    # Die Planung hat schon Tokens gekostet, sie gehören zum Run der Frage.
    meter = object()
    bot._try_steward = AsyncMock(return_value=(False, meter))
    message = _message(bot, "<@9> wer ist Varian?", addressed=True)
    message.author.guild_permissions.administrator = True
    _handle(bot, message)
    bot._answer_mention.assert_awaited_once()
    assert bot._answer_mention.await_args.args[2] is meter


def test_non_admins_never_reach_the_steward():
    bot = _bot()
    message = _message(bot, "<@9> steck ihn ins Verlies", addressed=True)
    message.author.guild_permissions.administrator = False
    _handle(bot, message)
    bot._try_steward.assert_not_awaited()
    bot._answer_mention.assert_awaited_once()


def test_murloc_keeps_punctuation_and_line_breaks():
    text = murlocify("Hallo Leute!\nwer kommt mit?")
    first, second = text.split("\n")
    assert first.endswith("!") and second.endswith("?")
    assert "Hallo" not in text and "kommt" not in text


def test_murloc_is_stable_per_word():
    assert murlocify("Gold") == murlocify("gold")


def test_murloc_removes_pings_and_links():
    text = murlocify("<@5> <@&7> <#3> <:peasant:1> schau https://example.org")
    assert "<" not in text and "http" not in text


def test_murloc_never_returns_nothing_and_respects_the_limit():
    assert murlocify("<@5>")
    assert len(murlocify("wort " * 2000)) <= 2000
    assert murlocify("123 !!!") == "123 !!!"


def _cursed_message(**changes):
    channel = MagicMock(spec=discord.TextChannel)
    hook = MagicMock()
    hook.name = "Findus Murloc"
    hook.send = AsyncMock()
    channel.webhooks = AsyncMock(return_value=[hook])
    values = dict(content="Hallo Leute", attachments=[])
    message = MagicMock()
    message.channel = channel
    message.delete = AsyncMock()
    for key, value in {**values, **changes}.items():
        setattr(message, key, value)
    return message, hook


def test_curse_reposts_under_the_users_name_and_then_deletes():
    message, hook = _cursed_message()
    asyncio.run(WowBot._speak_murloc(SimpleNamespace(), message))
    kwargs = hook.send.await_args.kwargs
    assert kwargs["username"] == message.author.display_name
    assert "Hallo" not in hook.send.await_args.args[0]
    message.delete.assert_awaited_once()


def test_curse_keeps_messages_with_attachments():
    message, hook = _cursed_message(attachments=["bild"])
    asyncio.run(WowBot._speak_murloc(SimpleNamespace(), message))
    hook.send.assert_not_awaited()
    message.delete.assert_not_awaited()


def test_failed_repost_keeps_the_original():
    message, hook = _cursed_message()
    hook.send = AsyncMock(side_effect=RuntimeError)
    try:
        asyncio.run(WowBot._speak_murloc(SimpleNamespace(), message))
    except RuntimeError:
        pass
    message.delete.assert_not_awaited()


def test_thread_history_is_limited_to_the_thread():
    assert "channel_id = %s" in THREAD_HISTORY
    assert "LIMIT %s" in THREAD_HISTORY


def test_suggestion_text_can_be_read_back():
    assert suggested_item(suggestion_text("Iras Dolch")) == "Iras Dolch"
    assert suggested_item("Meinst du das ernst?") is None
    assert suggested_item("") is None


def _confirm_bot(content, author_id=9, item="karte"):
    message = MagicMock()
    message.content = content
    message.author.id = author_id
    message.edit = AsyncMock()
    message.remove_reaction = AsyncMock()
    messageable = MagicMock()
    messageable.fetch_message = AsyncMock(return_value=message)
    bot = SimpleNamespace(
        user=SimpleNamespace(id=9),
        get_partial_messageable=MagicMock(return_value=messageable),
        items=SimpleNamespace(exact=AsyncMock(return_value=_item() if item else None)),
    )
    return bot, message


def _payload(user_id=1):
    return SimpleNamespace(user_id=user_id, channel_id=2, message_id=3, emoji=CONFIRM_EMOJI)


def test_confirming_turns_the_suggestion_into_the_card():
    bot, message = _confirm_bot(suggestion_text("Milizdolch"))
    asyncio.run(WowBot._confirm_suggestion(bot, _payload()))
    bot.items.exact.assert_awaited_once_with("Milizdolch")
    assert message.edit.await_args.kwargs["content"] is None
    assert message.edit.await_args.kwargs["embed"].title == "[Milizdolch]"
    message.remove_reaction.assert_awaited_once()


def test_bots_own_reaction_does_not_confirm():
    bot, message = _confirm_bot(suggestion_text("Milizdolch"))
    asyncio.run(WowBot._confirm_suggestion(bot, _payload(user_id=9)))
    message.edit.assert_not_awaited()


def test_other_messages_are_not_touched():
    bot, message = _confirm_bot("Meinst du **[Milizdolch]**?", author_id=5)
    asyncio.run(WowBot._confirm_suggestion(bot, _payload()))
    message.edit.assert_not_awaited()

    bot, message = _confirm_bot("Normale Antwort")
    asyncio.run(WowBot._confirm_suggestion(bot, _payload()))
    message.edit.assert_not_awaited()


def test_no_horde_lines_except_zug_zug():
    horde = ("orc", "me busy", "what you want", "something need doing", "work, work", "bear ass", "leet", "hoot")
    from wowbot.bot.fun import FLAVOR, STATUSES

    lines = [*POKE_LINES, *ANNOYED_LINES, *STATUSES]
    lines += [line for language in FLAVOR.values() for group in language.values() for line in group]
    assert not [line for line in lines if any(word in line.lower() for word in horde)]

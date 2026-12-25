import asyncio
import itertools
import logging
import random
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import tasks
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from wowbot import encoder
from wowbot.agent_runs import (
    ERROR_TEXT, LLM_DOWN_TEXT, LLMUnavailable, Meter, MeteredLLM, PostgresRunStore, QuestionOutcome, run_question,
)
from wowbot.bot.chat import (
    CONFIRM_EMOJI, ChatReactor, WelcomeWriter, item_embed, murlocify, reaction_icon, suggested_item, suggestion_text,
    with_speaker,
)
from wowbot.bot.commands import correction_commands, protocol_command
from wowbot.bot.fun import STATUSES, fun_commands, with_flavor
from wowbot.bot.graph_review import UpdateButton, UpdateStore, review_pending, status_command
from wowbot.bot.item_view import card_views
from wowbot.bot.messages import card_embed, split_message
from wowbot.bot.progress import EditThrottle, StepStatus, stream_answer
from wowbot.bot.roles import RolePanel, who_command
from wowbot.bot.steward import Steward
from wowbot.bot.steward_flow import (
    EXPIRED_TEXT, PostgresStewardStore, StewardButton, StewardContext, StewardFlow, approval_view,
    build_steward_graph,
)
from wowbot.cards import CardBuilder
from wowbot.config import Settings
from wowbot.corrections import CorrectionStore, backfill_owners
from wowbot.db import apply_schema, configure_async
from wowbot.followup import rewrite_followup
from wowbot.goldset import GoldsetResult, graph_cases, latest_baseline, load_cases, run_cases
from wowbot.graph import build_graph, run_trace
from wowbot.haiku import HaikuStore, format_haiku, is_due
from wowbot.ingest.client_items import load_items
from wowbot.item_cards import ItemCardBuilder
from wowbot.items import ItemLookup, find_mentions, without_mentions
from wowbot.kg_queries import SHADOW_PATH, GraphResult, GraphRunner, stored_result
from wowbot.links import LinkResolver
from wowbot.llm import AnthropicLLM
from wowbot.retrieval import Retriever
from wowbot.places import PlaceResolver
from wowbot.sql_tools import SqlRunner

log = logging.getLogger(__name__)
FEEDBACK = {"👍": 1, "👎": -1}
HAIKU_CHANNEL = "lions-pride-inn"
TEACHER_CHANNEL = "klassenlehrer"
HANDBOOK_CHANNEL = "findus-handbuch"
MURLOC_WEBHOOK = "Findus Murloc"
HISTORY_SIZE = 3
MIN_QUESTION_LENGTH = 3
MAX_QUESTION_LENGTH = 500

INSERT_ANSWER = """
    INSERT INTO answers (message_id, channel_id, user_id, question, answer, lang, sources,
                         input_tokens, output_tokens, latency_ms, run_id, graph_result)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
UPSERT_FEEDBACK = """
    INSERT INTO feedback (message_id, user_id, value)
    SELECT %(message)s, %(user)s, %(value)s
    WHERE EXISTS (SELECT 1 FROM answers WHERE message_id = %(message)s)
    ON CONFLICT (message_id, user_id) DO UPDATE SET value = EXCLUDED.value, created_at = now()
"""
THREAD_HISTORY = """
    SELECT question, answer, graph_result FROM answers WHERE channel_id = %s ORDER BY created_at DESC LIMIT %s
"""
DELETE_FEEDBACK = """
    DELETE FROM feedback WHERE message_id = %(message)s AND user_id = %(user)s AND value = %(value)s
"""


def member_names(guild: discord.Guild) -> Callable[[int], Awaitable[str | None]]:
    """Anzeigename eines Mitglieds, None wenn es die Guild verlassen hat."""

    async def lookup(user_id: int) -> str | None:
        try:
            return (await guild.fetch_member(user_id)).display_name
        except discord.NotFound:
            return None

    return lookup


class WowBot(discord.Client):
    def __init__(self, settings: Settings):
        # Keine Pings durch Nutzereingaben oder Modelltext.
        # Beide Rechte müssen im Developer Portal aktiviert sein, sonst startet der Bot nicht.
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.settings = settings
        self.tree = app_commands.CommandTree(self)
        self.pool = AsyncConnectionPool(
            settings.database_url, min_size=1, max_size=4, open=False, configure=configure_async,
            # Nach einem Datenbank-Neustart sonst ein Fehler bei der ersten Frage.
            check=AsyncConnectionPool.check_connection,
        )
        # Der Checkpointer braucht autocommit und dict_row, deshalb ein eigener kleiner Pool.
        self.checkpoint_pool = AsyncConnectionPool(
            settings.database_url, min_size=1, max_size=2, open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            check=AsyncConnectionPool.check_connection,
        )
        self.graph = None
        self.llm = None
        self.items = ItemLookup(self.pool)
        self.haikus = None
        self.reactor = ChatReactor()
        self.unit_emojis: dict[str, str] = {}
        self.welcomes = WelcomeWriter()
        self.steward = None
        self.steward_flow = None
        self.runs = PostgresRunStore(self.pool)
        self.model_warning: str | None = None
        # Pro Thread nur eine Nachfrage gleichzeitig, sonst überholen sich die Antworten.
        self.thread_locks: dict[int, asyncio.Lock] = {}
        self.statuses = itertools.cycle(random.sample(STATUSES, len(STATUSES)))

    async def setup_hook(self) -> None:
        await asyncio.to_thread(apply_schema, self.settings.database_url)
        await self.pool.open(wait=True)
        # Modell vorab laden, sonst läuft die erste Frage ins Warten. Nur aus dem Cache: Der Bot soll beim
        # Start keine 2.3 GB laden, das Modell kommt vor dem Deploy ins Volume.
        await asyncio.to_thread(encoder.load, 0, True)
        await asyncio.to_thread(encoder.embed, ["warmup"])
        async with self.pool.connection() as conn:
            row = await (await conn.execute(encoder.INDEX_REVISION_SQL)).fetchone()
        # Nur warnen, ohne Suche wäre der Bot schlechter dran als mit einer ungenauen.
        self.model_warning = encoder.revision_warning(row[0] if row else None)
        if self.model_warning:
            log.warning(self.model_warning)
        corrections = CorrectionStore(self.pool)
        self.corrections = corrections
        self.owners_filled = False
        # Scheitert beim Start, wenn für das Modell kein Preis hinterlegt ist.
        self.llm = MeteredLLM(
            AnthropicLLM(self.settings.anthropic_api_key, self.settings.llm_model), self.settings.llm_model
        )
        self.haikus = HaikuStore(self.pool, self.llm, self.runs)
        self.steward = Steward(self.pool)
        await self.steward.load_cursed()
        await self.checkpoint_pool.open(wait=True)
        checkpointer = AsyncPostgresSaver(self.checkpoint_pool)
        await checkpointer.setup()
        steward_store = PostgresStewardStore(self.pool)
        self.steward_flow = StewardFlow(
            steward_store, build_steward_graph(self.llm, steward_store, self.steward, checkpointer), self.steward
        )
        # Freigabe- und Rückgängig-Knöpfe tragen die Run-ID und funktionieren so auch nach einem Neustart.
        self.add_dynamic_items(StewardButton)
        await self._load_client_items()
        await self._load_emojis()
        parts = (
            self.llm,
            Retriever(self.pool),
            LinkResolver(self.pool),
            CardBuilder(self.pool),
            SqlRunner(self.pool),
            PlaceResolver(self.pool),
            corrections,
            self.settings.retrieval_top_k,
        )
        cards = ItemCardBuilder(self.pool)
        self.graph = build_graph(*parts, kg=GraphRunner(self.pool), items=self.items, item_cards=cards)
        # Das Goldset eines Graph-Updates liest zuerst den Schattengraphen bot_next (ADR-036).
        self.shadow_graph = build_graph(*parts, kg=GraphRunner(self.pool, search_path=SHADOW_PATH), items=self.items,
                                        item_cards=cards)
        self.graph_updates = UpdateStore(self.settings.database_url)
        # Knöpfe der Graph-Updates haben keine Frist und tragen die Lauf-ID wie beim Verwalter.
        self.add_dynamic_items(UpdateButton)
        self.tree.add_command(ask_command(self))
        for command in correction_commands(
            corrections, self.settings.report_threshold, self.settings.report_channel_id
        ):
            self.tree.add_command(command)
        for command in [*fun_commands(self.haikus), who_command(), protocol_command(self.runs),
                        status_command(self.graph_updates)]:
            self.tree.add_command(command)
        # Der Knopf im Rollenkanal muss auch nach einem Neustart antworten.
        self.add_view(RolePanel())
        self.rotate_status.start()
        self.post_haiku.start()
        self.finish_timed_actions.start()
        self.review_graph_updates.start()
        # Guild-Sync wirkt sofort, globale Commands brauchen deutlich länger.
        if self.settings.discord_guild_id:
            guild = discord.Object(id=self.settings.discord_guild_id)
            self.tree.copy_global_to(guild=guild)
            self.tree.clear_commands(guild=None)
            synced = await self.tree.sync(guild=guild)
            await self.tree.sync()
        else:
            synced = await self.tree.sync()
        log.info("Slash-Commands synchronisiert: %s", [c.name for c in synced])

    async def close(self) -> None:
        self.rotate_status.cancel()
        self.post_haiku.cancel()
        self.finish_timed_actions.cancel()
        self.review_graph_updates.cancel()
        await self.pool.close()
        await self.checkpoint_pool.close()
        await super().close()

    async def on_ready(self) -> None:
        log.info("Eingeloggt als %s", self.user)
        await self._fill_owners()
        await self._report_model_warning()

    async def _report_model_warning(self) -> None:
        # Einmal pro Start, on_ready kommt nach jedem Reconnect erneut.
        warning, self.model_warning = self.model_warning, None
        if not warning:
            return
        channel = self.get_channel(self.settings.report_channel_id) if self.settings.report_channel_id else None
        if channel is None:
            log.warning("Modellwarnung nicht gemeldet, REPORT_CHANNEL_ID fehlt oder der Kanal ist nicht sichtbar")
            return
        try:
            await channel.send(f"⚠️ {warning}")
        except discord.HTTPException:
            log.exception("Modellwarnung liess sich nicht senden")

    async def _fill_owners(self) -> None:
        # Einmal pro Start, on_ready kommt nach jedem Reconnect erneut.
        if self.owners_filled:
            return
        self.owners_filled = True
        guild = self.get_guild(self.settings.discord_guild_id or 0)
        if guild is None:
            return
        filled, missing = await backfill_owners(self.corrections, member_names(guild))
        if filled or missing:
            log.info("Anzeigenamen nachgetragen: %d, ohne Namen geblieben: %d", filled, missing)

    @tasks.loop(minutes=20)
    async def rotate_status(self) -> None:
        await self.change_presence(activity=discord.CustomActivity(name=next(self.statuses)))

    @rotate_status.before_loop
    async def wait_for_login(self) -> None:
        await self.wait_until_ready()

    # Halbstündlich prüfen statt zu einer festen Zeit, so kommt ein verpasstes Haiku nach einem Neustart nach.
    @tasks.loop(minutes=30)
    async def post_haiku(self) -> None:
        now = datetime.now(timezone.utc)
        if not is_due(now, await self.haikus.is_posted(now.date())):
            return
        channel = discord.utils.get(self.get_all_channels(), name=HAIKU_CHANNEL)
        if channel is None:
            log.warning("Kanal %s für das Haiku nicht gefunden", HAIKU_CHANNEL)
            return
        await channel.send(format_haiku(await self.haikus.today(now.date())))
        await self.haikus.mark_posted(now.date())

    @post_haiku.before_loop
    async def wait_for_login_haiku(self) -> None:
        await self.wait_until_ready()

    @post_haiku.error
    async def haiku_failed(self, error: BaseException) -> None:
        # Sonst gäbe es nach einem einzigen Fehler nie wieder ein Haiku.
        log.error("Haiku fehlgeschlagen", exc_info=error)
        await asyncio.sleep(1800)
        self.post_haiku.restart()

    @tasks.loop(seconds=30)
    async def finish_timed_actions(self) -> None:
        now = datetime.now(timezone.utc)
        await self.steward.run_due(self, now)
        for ref in await self.steward_flow.expire_due(now):
            message = self.get_partial_messageable(ref["channel_id"]).get_partial_message(ref["message_id"])
            try:
                await message.edit(content=EXPIRED_TEXT, view=None)
            except discord.HTTPException:
                log.exception("Abgelaufener Vorschlag %s liess sich nicht anpassen", ref)

    @finish_timed_actions.before_loop
    async def wait_for_login_timed(self) -> None:
        await self.wait_until_ready()

    @finish_timed_actions.error
    async def timed_actions_failed(self, error: BaseException) -> None:
        # Sonst käme nach einem Fehler niemand mehr aus dem Verlies.
        log.error("Zeitaufgaben fehlgeschlagen", exc_info=error)
        await asyncio.sleep(60)
        self.finish_timed_actions.restart()

    # Eingespielte Graph-Updates prüfen und melden, freigeben kann nur ein Admin per Knopf.
    @tasks.loop(minutes=2)
    async def review_graph_updates(self) -> None:
        channel = self.get_channel(self.settings.report_channel_id) if self.settings.report_channel_id else None
        if channel is None:
            if await self.graph_updates.pending_reports():
                log.warning("Graph-Update wartet, aber REPORT_CHANNEL_ID fehlt oder der Kanal ist nicht sichtbar")
            return
        await review_pending(self.graph_updates, self._run_goldset, channel,
                             run_usd=self.settings.update_goldset_run_usd,
                             month_usd=self.settings.update_goldset_month_usd)

    @review_graph_updates.before_loop
    async def wait_for_login_updates(self) -> None:
        await self.wait_until_ready()

    @review_graph_updates.error
    async def review_graph_updates_failed(self, error: BaseException) -> None:
        log.error("Prüfung der Graph-Updates fehlgeschlagen", exc_info=error)
        await asyncio.sleep(60)
        self.review_graph_updates.restart()

    async def _run_goldset(self, limit_usd: float) -> GoldsetResult:
        folder = Path(self.settings.goldset_dir)
        cases = graph_cases(load_cases(folder / "goldset.jsonl"))
        return await run_cases(self.shadow_graph, self.llm, cases, latest_baseline(folder / "baselines"), limit_usd)

    async def _load_emojis(self) -> None:
        try:
            self.unit_emojis = {emoji.name: str(emoji) for emoji in await self.fetch_application_emojis()}
            log.info("%d Emojis geladen", len(self.unit_emojis))
        except discord.HTTPException:
            # Ohne Icons sagt er seine Sprüche einfach als Text.
            log.exception("Emojis konnten nicht geladen werden")

    async def _load_client_items(self) -> None:
        async with self.pool.connection() as conn:
            row = await (await conn.execute("SELECT EXISTS (SELECT 1 FROM client_items)")).fetchone()
        if row[0]:
            return
        try:
            count = await asyncio.to_thread(load_items, self.settings.database_url)
            log.info("%d Items aus dem Forever-Client geladen", count)
        except Exception:
            # Der Bot soll auch starten, wenn nur die Item-Karten fehlen.
            log.exception("Items konnten nicht geladen werden")

    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        channel = discord.utils.get(member.guild.text_channels, name=HAIKU_CHANNEL)
        if channel is None:
            log.warning("Kanal %s für die Begrüssung nicht gefunden", HAIKU_CHANNEL)
            return
        teacher = discord.utils.get(member.guild.text_channels, name=TEACHER_CHANNEL)
        handbook = discord.utils.get(member.guild.text_channels, name=HANDBOOK_CHANNEL)
        text = self.welcomes.write(
            member.mention,
            teacher.mention if teacher else TEACHER_CHANNEL,
            handbook.mention if handbook else HANDBOOK_CHANNEL,
            self.unit_emojis,
        )
        try:
            # Sonst gilt keine Erwähnung als Ping, die neue Person soll es aber merken.
            await channel.send(text, allowed_mentions=discord.AllowedMentions(users=[member]))
        except discord.HTTPException:
            log.exception("Begrüssung konnte nicht gesendet werden")

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        try:
            if message.author.id in self.steward.cursed:
                await self._speak_murloc(message)
            else:
                await self._handle_message(message)
        except Exception:
            log.exception("Nachricht konnte nicht verarbeitet werden")

    async def _speak_murloc(self, message: discord.Message) -> None:
        channel = message.channel
        parent = channel.parent if isinstance(channel, discord.Thread) else channel
        # Bilder würden beim Löschen verloren gehen, solche Nachrichten bleiben stehen.
        if message.attachments or not message.content or not isinstance(parent, discord.TextChannel):
            return
        hooks = await parent.webhooks()
        hook = discord.utils.get(hooks, name=MURLOC_WEBHOOK) or await parent.create_webhook(name=MURLOC_WEBHOOK)
        extra = {"thread": channel} if channel is not parent else {}
        # Erst senden, dann löschen: Scheitert das Senden, bleibt die Nachricht erhalten.
        await hook.send(
            murlocify(message.content),
            username=message.author.display_name,
            avatar_url=message.author.display_avatar.url,
            allowed_mentions=discord.AllowedMentions.none(),
            **extra,
        )
        await message.delete()

    async def _handle_message(self, message: discord.Message) -> None:
        channel, text = message.channel, message.content
        mentions = find_mentions(text)
        if mentions:
            await self._post_item_cards(message, mentions)
        own_thread = isinstance(channel, discord.Thread) and channel.owner_id == self.user.id
        # Discord schlägt beim Tippen von @Findus auch die Rolle des Bots vor, die zählt genauso.
        self_role = message.guild.self_role
        addressed = self.user in message.mentions or (self_role is not None and self_role in message.role_mentions)
        # Nur ein Item im Thread ist keine Nachfrage, die Karte reicht dann.
        question = without_mentions(strip_self_mentions(text, self.user.id, self_role.id if self_role else None))
        if own_thread and len(question) >= MIN_QUESTION_LENGTH:
            await self._answer_followup(message, question[:MAX_QUESTION_LENGTH])
        elif addressed and len(question) >= MIN_QUESTION_LENGTH:
            # Aufträge nimmt er nur von Admins an, alle anderen stellen eine normale Frage.
            meter = None
            if message.author.guild_permissions.administrator:
                handled, meter = await self._try_steward(message, question)
                if handled:
                    return
            await self._answer_mention(message, question[:MAX_QUESTION_LENGTH], meter)
        elif addressed:
            line = self.reactor.poke(message.author.id, time.monotonic())
            await message.reply(with_speaker(line, self.unit_emojis), mention_author=False)
        elif not mentions and not own_thread:
            await self._chat_along(message)

    async def _try_steward(self, message: discord.Message, text: str) -> tuple[bool, Meter | None]:
        """True, wenn es ein Auftrag war. Sonst kommt der Meter der Planung zur folgenden Frage."""
        targets = [member for member in message.mentions if member.id != self.user.id]
        context = StewardContext(message.guild, message.channel, datetime.now(timezone.utc), targets)
        try:
            proposal = await self.steward_flow.propose(text, message.author.id, context)
        except Exception as error:
            log.exception("Auftrag konnte nicht geplant werden")
            await message.reply(LLM_DOWN_TEXT if isinstance(error, LLMUnavailable) else ERROR_TEXT, mention_author=False)
            return True, None
        if proposal.run_id is None:
            return False, proposal.meter
        if not proposal.awaiting:
            await message.reply(proposal.text, mention_author=False)
            return True, None
        reply = await message.reply(proposal.text, view=approval_view(proposal.run_id), mention_author=False)
        # Damit der Hintergrundtask den Vorschlag nach Ablauf als abgelaufen markieren kann.
        await self.steward_flow.store.set_message(proposal.run_id, reply.channel.id, reply.id)
        return True, None

    async def _post_item_cards(self, message: discord.Message, names: list[str]) -> None:
        for name in names:
            item = await self.items.exact(name)
            if item:
                await message.reply(embed=item_embed(item), mention_author=False)
                continue
            suggestion = await self.items.suggestion(name)
            if suggestion:
                reply = await message.reply(suggestion_text(suggestion), mention_author=False)
                await reply.add_reaction(CONFIRM_EMOJI)

    async def _chat_along(self, message: discord.Message) -> None:
        channel_name, now = getattr(message.channel, "name", ""), time.monotonic()
        line = self.reactor.line(message.channel.id, channel_name, message.content, now)
        if line:
            await message.reply(with_speaker(line, self.unit_emojis), mention_author=False)
            return
        emoji = self.reactor.reaction(message.channel.id, channel_name, message.content, now)
        if emoji:
            await message.add_reaction(reaction_icon(emoji, self.unit_emojis))

    async def _answer_followup(self, message: discord.Message, text: str) -> None:
        lock = self.thread_locks.setdefault(message.channel.id, asyncio.Lock())
        async with lock, message.channel.typing():
            async with self.pool.connection() as conn:
                rows = await (await conn.execute(THREAD_HISTORY, (message.channel.id, HISTORY_SIZE))).fetchall()
            # Die Abfrage liefert das Neueste zuerst, das Modell liest den Verlauf von oben nach unten.
            history = [(question, answer) for question, answer, _ in reversed(rows)]
            stored = rows[0][2] if rows else None

            async def work() -> dict | None:
                rewritten = await rewrite_followup(self.llm, history, text)
                question = rewritten.parsed.question.strip()
                if not rewritten.parsed.is_question or not question:
                    return None
                start: dict = {"question": question}
                if stored:
                    # Neue Daten brauchen den letzten Lauf nur für Nachfragen wie „und für einen Magier?“.
                    key = "previous" if rewritten.parsed.from_previous else "last_graph"
                    start[key] = GraphResult.from_stored(stored)
                state = await self.graph.ainvoke(start)
                state["question"] = question
                state["input_tokens"] += rewritten.input_tokens
                state["output_tokens"] += rewritten.output_tokens
                return state

            # Im eigenen Thread kann jede Nachricht eine Nachfrage sein, deshalb nur eine Budget-Absage pro Tag.
            await self._run_question(text, message.author, message.channel.send, work, quiet=True)

    async def _answer_mention(self, message: discord.Message, question: str, meter: Meter | None = None) -> None:
        async with message.channel.typing():
            thread = await open_answer_thread(message.channel, message, question[:90])

            async def work() -> dict:
                return await self.graph.ainvoke({"question": question})

            await self._run_question(question, message.author, (thread or message.channel).send, work, meter)

    async def ask(
        self, question: str, user_id: int, is_admin: bool, work, meter: Meter | None = None, quiet: bool = False
    ) -> QuestionOutcome:
        async def traced() -> dict | None:
            state = await work()
            if state:
                state["trace"] = run_trace(state)
            return state

        return await run_question(
            store=self.runs, budget_usd=self.settings.daily_budget_usd, model=self.settings.llm_model,
            user_id=user_id, is_admin=is_admin, question=question, work=traced, meter=meter,
            quiet_after_refusal=quiet,
        )

    async def _run_question(
        self,
        question: str,
        author: discord.Member,
        send: Callable[..., Awaitable[discord.Message]],
        work: Callable[[], Awaitable[dict | None]],
        meter: Meter | None = None,
        quiet: bool = False,
    ) -> None:
        started = time.monotonic()
        outcome = await self.ask(question, author.id, author.guild_permissions.administrator, work, meter, quiet)
        if outcome.message:
            await send(outcome.message)
        elif outcome.state:
            state = outcome.state
            latency_ms = int((time.monotonic() - started) * 1000)
            await post_answer(self, state, send, state["question"], author.id, latency_ms, outcome.run_id)

    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if str(payload.emoji) == CONFIRM_EMOJI:
            try:
                await self._confirm_suggestion(payload)
            except Exception:
                log.exception("Vorschlag konnte nicht bestätigt werden")
            return
        await self._feedback(payload, UPSERT_FEEDBACK)

    async def _confirm_suggestion(self, payload: discord.RawReactionActionEvent) -> None:
        if payload.user_id == self.user.id:
            return
        # Der Name steht im Text, so klappt die Bestätigung auch nach einem Neustart.
        message = await self.get_partial_messageable(payload.channel_id).fetch_message(payload.message_id)
        name = suggested_item(message.content) if message.author.id == self.user.id else None
        item = await self.items.exact(name) if name else None
        if item is None:
            return
        # Die Nachfrage wird zur Karte, ein zweiter Klick findet dann keinen Vorschlag mehr.
        await message.edit(content=None, embed=item_embed(item))
        await message.remove_reaction(CONFIRM_EMOJI, self.user)

    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        await self._feedback(payload, DELETE_FEEDBACK)

    async def _feedback(self, payload: discord.RawReactionActionEvent, sql: str) -> None:
        value = FEEDBACK.get(str(payload.emoji))
        if value is None or payload.user_id == self.user.id:
            return
        params = {"message": payload.message_id, "user": payload.user_id, "value": value}
        async with self.pool.connection() as conn:
            await conn.execute(sql, params)


def strip_self_mentions(text: str, user_id: int, role_id: int | None) -> str:
    text = text.replace(f"<@{user_id}>", "").replace(f"<@!{user_id}>", "")
    return text.replace(f"<@&{role_id}>", "").strip() if role_id else text.strip()


async def open_answer_thread(channel, header: discord.abc.Snowflake, name: str) -> discord.Thread | None:
    # Followup-Nachrichten kennen ihren Server nicht, daher über den Kanal gehen.
    if not isinstance(channel, discord.TextChannel):
        return None
    try:
        return await channel.create_thread(name=name, message=header)
    except discord.HTTPException:
        # Ohne Thread-Rechte soll die Antwort trotzdem ankommen.
        log.exception("Thread konnte nicht erstellt werden")
        return None


def rare_world_drops(state: dict) -> int:
    """Seltene Drops nur zählen, wenn die Karten aus einem Gear-Ergebnis stammen."""
    result, cards = state.get("graph_result"), state.get("item_cards") or []
    if not isinstance(result, GraphResult) or result.pattern != "instance_gear" or not any(c.drop for c in cards):
        return 0
    return result.data.get("below_min_chance") or 0


async def send_item_cards(send: Callable[..., Awaitable[discord.Message]], state: dict) -> None:
    cards = state.get("item_cards") or []
    lang = "de" if state.get("language") == "de" else "en"
    try:
        for view in card_views(cards, lang, rare_world_drops(state)):
            await send(view=view)
    except discord.HTTPException:
        # Die Antwort steht schon im Thread, fehlende Karten sollen sie nicht abbrechen.
        log.exception("Itemkarten konnten nicht gesendet werden")


async def post_answer(
    bot: WowBot,
    state: dict,
    send: Callable[..., Awaitable[discord.Message]],
    question: str,
    user_id: int,
    latency_ms: int,
    run_id: int,
) -> None:
    message = None
    parts = with_flavor(split_message(state["answer"]), state["language"], state.get("answered"), bot.unit_emojis)
    for index, part in enumerate(parts):
        # Die Karte hängt am letzten Teil. Links in <> erzeugen keine Vorschau.
        extra = {}
        if index == len(parts) - 1 and state.get("card"):
            extra["embed"] = card_embed(state["card"])
        message = await send(part, **extra)
    await send_item_cards(send, state)

    async with bot.pool.connection() as conn:
        await conn.execute(
            INSERT_ANSWER,
            (
                message.id, message.channel.id, user_id, question, state["answer"],
                state["language"], Jsonb(state["sources"]),
                state["input_tokens"], state["output_tokens"], latency_ms, run_id,
                Jsonb(stored) if (stored := stored_result(state.get("graph_result"))) else None,
            ),
        )
    for emoji in FEEDBACK:
        await message.add_reaction(emoji)
    log.info(
        "Antwort: lang=%s route=%s beantwortet=%s %d ms, %d/%d Tokens",
        state["language"], state.get("route"), state.get("answered"), latency_ms,
        state["input_tokens"], state["output_tokens"],
    )


def ask_command(bot: WowBot) -> app_commands.Command:
    @app_commands.command(name="frag", description="Frag den WoW-Forever-Bot / Ask the WoW Forever bot")
    @app_commands.describe(frage="Deine Frage auf Deutsch oder Englisch")
    @app_commands.guild_only()
    async def frag(interaction: discord.Interaction, frage: app_commands.Range[str, 3, 500]) -> None:
        # Muss innerhalb von 3 Sekunden passieren, die Antwort folgt später.
        await interaction.response.defer(thinking=True)
        started = time.monotonic()
        # Die Wartenachricht zeigt den laufenden Schritt und wird am Schluss zur Kopfzeile der Antwort.
        throttle = EditThrottle(lambda text: interaction.edit_original_response(content=text))
        status = StepStatus()

        async def on_step(step: str, language: str | None) -> None:
            await throttle.update(status.text(step, language))

        async def work() -> dict:
            return await stream_answer(bot.graph, frage, on_step)

        outcome = await bot.ask(frage, interaction.user.id, interaction.permissions.administrator, work)
        if outcome.message:
            await throttle.finish(outcome.message)
            return
        state = outcome.state
        latency_ms = int((time.monotonic() - started) * 1000)
        try:
            await throttle.finish(f"> {discord.utils.escape_markdown(frage)}")
            header = await interaction.original_response()
            thread = await open_answer_thread(interaction.channel, header, frage[:90])
            send = thread.send if thread else partial(interaction.followup.send, wait=True)
            await post_answer(bot, state, send, frage, interaction.user.id, latency_ms, outcome.run_id)
        except Exception:
            log.exception("Antwort konnte nicht zugestellt werden")
            await interaction.followup.send(ERROR_TEXT)

    return frag


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # Jeder HTTP-Aufruf einzeln überdeckt sonst die relevanten Zeilen.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
    settings = Settings()
    WowBot(settings).run(settings.discord_token, log_handler=None)


if __name__ == "__main__":
    main()

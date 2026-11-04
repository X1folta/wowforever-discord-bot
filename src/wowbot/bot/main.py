import asyncio
import itertools
import logging
import random
import time

import discord
from discord import app_commands
from discord.ext import tasks
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from wowbot.bot.commands import correction_commands
from wowbot.bot.fun import STATUSES, fun_commands, with_flavor
from wowbot.bot.messages import card_embed, split_message
from wowbot.bot.roles import RolePanel
from wowbot.cards import CardBuilder
from wowbot.config import Settings
from wowbot.corrections import CorrectionStore
from wowbot.db import apply_schema, configure_async
from wowbot.embeddings import embed
from wowbot.graph import build_graph
from wowbot.links import LinkResolver
from wowbot.llm import AnthropicLLM
from wowbot.retrieval import Retriever
from wowbot.places import PlaceResolver
from wowbot.sql_tools import SqlRunner

log = logging.getLogger(__name__)
FEEDBACK = {"👍": 1, "👎": -1}
ERROR_TEXT = "Das hat gerade nicht geklappt. Bitte versuch es gleich nochmal. / Something went wrong, please try again."

INSERT_ANSWER = """
    INSERT INTO answers (message_id, channel_id, user_id, question, answer, lang, sources,
                         input_tokens, output_tokens, latency_ms)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
UPSERT_FEEDBACK = """
    INSERT INTO feedback (message_id, user_id, value)
    SELECT %(message)s, %(user)s, %(value)s
    WHERE EXISTS (SELECT 1 FROM answers WHERE message_id = %(message)s)
    ON CONFLICT (message_id, user_id) DO UPDATE SET value = EXCLUDED.value, created_at = now()
"""
DELETE_FEEDBACK = """
    DELETE FROM feedback WHERE message_id = %(message)s AND user_id = %(user)s AND value = %(value)s
"""


class WowBot(discord.Client):
    def __init__(self, settings: Settings):
        # Keine Pings durch Nutzereingaben oder Modelltext.
        super().__init__(intents=discord.Intents.default(), allowed_mentions=discord.AllowedMentions.none())
        self.settings = settings
        self.tree = app_commands.CommandTree(self)
        self.pool = AsyncConnectionPool(
            settings.database_url, min_size=1, max_size=4, open=False, configure=configure_async,
            # Nach einem Datenbank-Neustart sonst ein Fehler bei der ersten Frage.
            check=AsyncConnectionPool.check_connection,
        )
        self.graph = None
        self.statuses = itertools.cycle(random.sample(STATUSES, len(STATUSES)))

    async def setup_hook(self) -> None:
        await asyncio.to_thread(apply_schema, self.settings.database_url)
        await self.pool.open(wait=True)
        # Modell vorab laden, sonst läuft die erste Frage ins Warten.
        await asyncio.to_thread(embed, ["warmup"], self.settings.embedding_model)
        corrections = CorrectionStore(self.pool, self.settings.embedding_model)
        self.graph = build_graph(
            AnthropicLLM(self.settings.anthropic_api_key, self.settings.llm_model),
            Retriever(self.pool, self.settings.embedding_model),
            LinkResolver(self.pool),
            CardBuilder(self.pool),
            SqlRunner(self.pool),
            PlaceResolver(self.pool),
            corrections,
            self.settings.retrieval_top_k,
        )
        self.tree.add_command(ask_command(self))
        for command in correction_commands(
            corrections, self.settings.report_threshold, self.settings.report_channel_id
        ):
            self.tree.add_command(command)
        for command in fun_commands():
            self.tree.add_command(command)
        # Der Knopf im Rollenkanal muss auch nach einem Neustart antworten.
        self.add_view(RolePanel())
        self.rotate_status.start()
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
        await self.pool.close()
        await super().close()

    async def on_ready(self) -> None:
        log.info("Eingeloggt als %s", self.user)

    @tasks.loop(minutes=20)
    async def rotate_status(self) -> None:
        await self.change_presence(activity=discord.CustomActivity(name=next(self.statuses)))

    @rotate_status.before_loop
    async def wait_for_login(self) -> None:
        await self.wait_until_ready()

    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        await self._feedback(payload, UPSERT_FEEDBACK)

    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        await self._feedback(payload, DELETE_FEEDBACK)

    async def _feedback(self, payload: discord.RawReactionActionEvent, sql: str) -> None:
        value = FEEDBACK.get(str(payload.emoji))
        if value is None or payload.user_id == self.user.id:
            return
        params = {"message": payload.message_id, "user": payload.user_id, "value": value}
        async with self.pool.connection() as conn:
            await conn.execute(sql, params)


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


def ask_command(bot: WowBot) -> app_commands.Command:
    @app_commands.command(name="frag", description="Frag den WoW-Forever-Bot / Ask the WoW Forever bot")
    @app_commands.describe(frage="Deine Frage auf Deutsch oder Englisch")
    @app_commands.guild_only()
    async def frag(interaction: discord.Interaction, frage: app_commands.Range[str, 3, 500]) -> None:
        # Muss innerhalb von 3 Sekunden passieren, die Antwort folgt später.
        await interaction.response.defer(thinking=True)
        started = time.monotonic()
        try:
            state = await bot.graph.ainvoke({"question": frage})
        except Exception:
            log.exception("Frage fehlgeschlagen")
            await interaction.followup.send(ERROR_TEXT)
            return

        latency_ms = int((time.monotonic() - started) * 1000)
        try:
            header = await interaction.followup.send(f"> {discord.utils.escape_markdown(frage)}", wait=True)
            thread = await open_answer_thread(interaction.channel, header, frage[:90])

            message = None
            parts = with_flavor(split_message(state["answer"]), state["language"], state.get("answered"))
            for index, part in enumerate(parts):
                # Die Karte hängt am letzten Teil. Links in <> erzeugen keine Vorschau.
                extra = {}
                if index == len(parts) - 1 and state.get("card"):
                    extra["embed"] = card_embed(state["card"])
                if thread:
                    message = await thread.send(part, **extra)
                else:
                    message = await interaction.followup.send(part, wait=True, **extra)

            async with bot.pool.connection() as conn:
                await conn.execute(
                    INSERT_ANSWER,
                    (
                        message.id, message.channel.id, interaction.user.id, frage, state["answer"],
                        state["language"], Jsonb(state["sources"]),
                        state["input_tokens"], state["output_tokens"], latency_ms,
                    ),
                )
            for emoji in FEEDBACK:
                await message.add_reaction(emoji)
        except Exception:
            log.exception("Antwort konnte nicht zugestellt werden")
            await interaction.followup.send(ERROR_TEXT)
            return
        log.info(
            "Antwort: lang=%s route=%s beantwortet=%s %d ms, %d/%d Tokens",
            state["language"], state.get("route"), state.get("answered"), latency_ms,
            state["input_tokens"], state["output_tokens"],
        )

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

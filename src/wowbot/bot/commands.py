"""Commands zum Melden und Korrigieren. Melden darf jeder, entscheiden nur Admins."""

import logging

import discord
from discord import app_commands

from wowbot.bot.messages import split_message
from wowbot.corrections import CorrectionStore

log = logging.getLogger(__name__)

NOT_ALLOWED = "Das dürfen nur Admins dieses Servers."
ERROR_TEXT = "Das hat gerade nicht geklappt. Bitte versuch es gleich nochmal."
GONE = "Meldung #{id} gibt es nicht oder sie ist schon entschieden."


def is_admin(interaction: discord.Interaction) -> bool:
    # Serverbetreiber können Command-Rechte umstellen, deshalb prüft der Code selbst noch einmal.
    return bool(interaction.permissions.administrator)


def format_reports(reports, disliked) -> str:
    lines = []
    for report in reports:
        lines.append(f"**#{report.report_id}** ({report.votes}x gemeldet) {discord.utils.escape_markdown(report.text)}")
        if report.question:
            lines.append(f"-# Zur Frage: {discord.utils.escape_markdown(report.question)}")
    if not lines:
        lines.append("Keine offenen Meldungen.")
    if disliked:
        lines.append("\n**Mit 👎 bewertet, noch nicht gemeldet:**")
        lines += [f"- {discord.utils.escape_markdown(question)}" for question, _, _ in disliked]
    return "\n".join(lines)


async def _send(interaction: discord.Interaction, text: str) -> None:
    for part in split_message(text):
        await interaction.followup.send(part, ephemeral=True)


def correction_commands(store: CorrectionStore, threshold: int, notify_channel_id: int | None) -> list:
    async def notify(interaction: discord.Interaction, report_id: int, votes: int, text: str) -> None:
        channel = interaction.client.get_channel(notify_channel_id) if notify_channel_id else None
        if channel is None:
            return
        try:
            await channel.send(
                f"Meldung **#{report_id}** wurde {votes}x gemeldet und wartet auf eine Entscheidung:\n"
                f"{discord.utils.escape_markdown(text)}\n-# `/bestaetigen {report_id}` oder `/ablehnen {report_id}`"
            )
        except discord.HTTPException:
            log.exception("Admin-Kanal nicht erreichbar")

    @app_commands.command(name="melden", description="Melde einen Fehler des Bots / Report a bot mistake")
    @app_commands.describe(text="Was ist falsch, und was stimmt stattdessen?")
    @app_commands.guild_only()
    async def melden(interaction: discord.Interaction, text: app_commands.Range[str, 5, 500]) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            result = await store.report(text, interaction.user.id, interaction.channel_id)
        except Exception:
            log.exception("Meldung fehlgeschlagen")
            await interaction.followup.send(ERROR_TEXT, ephemeral=True)
            return
        reply = f"Danke, das ist Meldung #{result.report_id}."
        if not result.is_new:
            reply = f"Danke, das passt zu Meldung #{result.report_id}, die jetzt {result.votes}x gemeldet ist."
        if result.votes >= threshold:
            reply += " Ein Admin muss sie nur noch bestätigen."
        await interaction.followup.send(reply, ephemeral=True)
        # Genau beim Erreichen der Schwelle, sonst käme bei jeder weiteren Stimme eine Nachricht.
        if result.votes == threshold:
            await notify(interaction, result.report_id, result.votes, text)

    def admin_command(name: str, description: str):
        def wrap(function):
            command = app_commands.command(name=name, description=description)(function)
            command.guild_only = True
            command.default_permissions = discord.Permissions(administrator=True)
            return command

        return wrap

    @admin_command("meldungen", "Offene Meldungen ansehen (Admin)")
    async def meldungen(interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        if not is_admin(interaction):
            await interaction.followup.send(NOT_ALLOWED, ephemeral=True)
            return
        await _send(interaction, format_reports(await store.open_reports(), await store.disliked_answers()))

    @admin_command("bestaetigen", "Meldung als gültige Aussage übernehmen (Admin)")
    @app_commands.describe(meldung="Nummer der Meldung", aussage="Optional: die Aussage sauber neu formuliert")
    async def bestaetigen(
        interaction: discord.Interaction,
        meldung: int,
        aussage: app_commands.Range[str, 5, 500] | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        if not is_admin(interaction):
            await interaction.followup.send(NOT_ALLOWED, ephemeral=True)
            return
        fact_id = await store.confirm(meldung, interaction.user.id, aussage)
        text = GONE.format(id=meldung) if fact_id is None else f"Bestätigt, gilt ab sofort als Fakt #{fact_id}."
        await interaction.followup.send(text, ephemeral=True)

    @admin_command("ablehnen", "Meldung ablehnen (Admin)")
    @app_commands.describe(meldung="Nummer der Meldung")
    async def ablehnen(interaction: discord.Interaction, meldung: int) -> None:
        await interaction.response.defer(ephemeral=True)
        if not is_admin(interaction):
            await interaction.followup.send(NOT_ALLOWED, ephemeral=True)
            return
        done = await store.reject(meldung, interaction.user.id)
        await interaction.followup.send(f"Meldung #{meldung} abgelehnt." if done else GONE.format(id=meldung), ephemeral=True)

    @admin_command("korrektur", "Direkt eine gültige Aussage eintragen (Admin)")
    @app_commands.describe(aussage="Die Aussage, die ab sofort gilt")
    async def korrektur(interaction: discord.Interaction, aussage: app_commands.Range[str, 5, 500]) -> None:
        await interaction.response.defer(ephemeral=True)
        if not is_admin(interaction):
            await interaction.followup.send(NOT_ALLOWED, ephemeral=True)
            return
        fact_id = await store.add_fact(aussage, interaction.user.id)
        await interaction.followup.send(f"Eingetragen, gilt ab sofort als Fakt #{fact_id}.", ephemeral=True)

    @admin_command("fakten", "Bestätigte Aussagen ansehen (Admin)")
    async def fakten(interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        if not is_admin(interaction):
            await interaction.followup.send(NOT_ALLOWED, ephemeral=True)
            return
        facts = await store.list_facts()
        lines = [f"**#{fact_id}** {discord.utils.escape_markdown(text)}" for fact_id, text in facts]
        await _send(interaction, "\n".join(lines) or "Noch keine bestätigten Aussagen.")

    @admin_command("fakt_entfernen", "Bestätigte Aussage zurücknehmen (Admin)")
    @app_commands.describe(fakt="Nummer des Fakts")
    async def fakt_entfernen(interaction: discord.Interaction, fakt: int) -> None:
        await interaction.response.defer(ephemeral=True)
        if not is_admin(interaction):
            await interaction.followup.send(NOT_ALLOWED, ephemeral=True)
            return
        done = await store.remove_fact(fakt)
        await interaction.followup.send(f"Fakt #{fakt} entfernt." if done else f"Fakt #{fakt} gibt es nicht.", ephemeral=True)

    return [melden, meldungen, bestaetigen, ablehnen, korrektur, fakten, fakt_entfernen]

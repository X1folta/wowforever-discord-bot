"""Kleinigkeiten, damit der Bot nicht nur auf Fragen wartet."""

import random
from datetime import datetime, timezone

import discord
from discord import app_commands

from wowbot.haiku import HaikuStore, format_haiku

STATUSES = (
    "Würfelt Need auf alles",
    "Wartet auf den Tank",
    "Sucht noch immer Mankriks Frau",
    "Liest Questtexte. Als Einziger.",
    "Repariert nach dem Wipe",
    "Zählt zehn von zehn Eberlenden",
    "Läuft zu Fuss durchs Brachland",
    "Sitzt am Lagerfeuer",
    "Beantwortet Fragen mit /frag",
    "Hat die Flasche vergessen",
    "Ja, Meister?",
    "Arbeit, Arbeit",
    "Braucht mehr Gold",
    "Muss mehr Farmen bauen",
)

# Im Stil der Warcraft-3-Arbeiter. Steht neben der Antwort, damit sie selbst sachlich bleibt.
FLAVOR = {
    "de": {
        True: ("Arbeit erledigt!", "Zu Befehl, Meister.", "Wird gemacht, Meister.", "Noch mehr Arbeit?"),
        False: ("Das kann ich nicht, Meister.", "Dafür fehlt mir das Gold.", "Da bin ich überfragt, Meister."),
    },
    "en": {
        True: ("Job's done!", "Yes, milord.", "Right away, milord.", "More work?"),
        False: ("I can't do that, milord.", "Not enough gold for that.", "That's beyond me, milord."),
    },
}


def with_flavor(parts: list[str], language: str, answered: bool, limit: int = 2000) -> list[str]:
    lines = FLAVOR.get(language, FLAVOR["en"])[bool(answered)]
    line = f"\n-# {random.choice(lines)}"
    # Passt der Spruch nicht mehr, fällt er weg, die Antwort geht vor.
    if not parts or len(parts[-1]) + len(line) > limit:
        return parts
    return [*parts[:-1], parts[-1] + line]


def roll_comment(result: int, highest: int) -> str:
    if highest < 2:
        return ""
    if result == highest:
        return " Perfekt. Das schreit nach Neid im Raid."
    if result == 1:
        return " Autsch. Der Loot war ohnehin nicht für dich."
    return ""


def fun_commands(haikus: HaikuStore) -> list:
    @app_commands.command(name="wuerfeln", description="Würfeln wie im Spiel / Roll like in the game")
    @app_commands.describe(bis="Höchste Zahl, sonst 100")
    @app_commands.guild_only()
    async def wuerfeln(interaction: discord.Interaction, bis: app_commands.Range[int, 1, 1000000] = 100) -> None:
        result = random.randint(1, bis)
        name = discord.utils.escape_markdown(interaction.user.display_name)
        await interaction.response.send_message(
            f"🎲 **{name}** würfelt **{result}** (1 bis {bis}).{roll_comment(result, bis)}"
        )

    @app_commands.command(name="haiku", description="Das WoW-Haiku des Tages / Today's WoW haiku")
    @app_commands.guild_only()
    async def haiku(interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        text = await haikus.today(datetime.now(timezone.utc).date())
        await interaction.followup.send(format_haiku(text))

    return [wuerfeln, haiku]

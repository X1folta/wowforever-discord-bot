"""Rollen des Servers und die Auswahl per Knopf. Das Anlegen übernimmt scripts/setup_discord.py."""

import logging
from dataclasses import dataclass

import discord
from discord import app_commands

log = logging.getLogger(__name__)

PANEL_BUTTON_ID = "rollen:oeffnen"
ERROR_TEXT = "Das hat gerade nicht geklappt. Bitte versuch es gleich nochmal."
MISSING_TEXT = "Diese Rolle gibt es auf dem Server nicht mehr. Bitte sag einem Admin Bescheid."


@dataclass(frozen=True)
class RoleDef:
    name: str
    color: int | None = None


@dataclass(frozen=True)
class RoleGroup:
    placeholder: str
    roles: tuple[RoleDef, ...]
    single: bool = False


# Vergibt nur ein Admin von Hand, deshalb nicht im Menü. Schaltet den privaten Bereich frei.
FOUNDER_ROLE = "Gründervater"
# Vergibt nur der Verwalter, sperrt alles ausser dem Verlies.
JAIL_ROLE = "Gefangener"

# Discord färbt Namen nach der obersten Rolle mit Farbe. Mit nur einem Main bleibt die Farbe eindeutig.
ROLE_GROUPS = (
    RoleGroup("Dein Main", (
        RoleDef("Krieger", 0xC79C6E),
        RoleDef("Paladin", 0xF58CBA),
        RoleDef("Jäger", 0xABD473),
        RoleDef("Schurke", 0xFFF569),
        RoleDef("Priester", 0xFFFFFF),
        RoleDef("Schamane", 0x0070DE),
        RoleDef("Magier", 0x69CCF0),
        RoleDef("Hexenmeister", 0x9482C9),
        RoleDef("Druide", 0xFF7D0A),
    ), single=True),
    RoleGroup("Was spielst du in der Gruppe?", (
        RoleDef("Tank"),
        RoleDef("Heiler"),
        RoleDef("DPS"),
    )),
    RoleGroup("Deine Berufe", tuple(RoleDef(name) for name in (
        "Alchemie", "Bergbau", "Ingenieurskunst", "Kräuterkunde", "Kürschnerei", "Lederverarbeitung",
        "Schmiedekunst", "Schneiderei", "Verzauberkunst", "Angeln", "Erste Hilfe", "Kochkunst",
    ))),
)


def role_changes(owned: set[str], group: list[str], selected: list[str]) -> tuple[set[str], set[str]]:
    # Rollen ausserhalb der Gruppe bleiben unberührt.
    wanted = set(selected)
    current = owned & set(group)
    return wanted - current, current - wanted


def summary(owned: set[str]) -> str:
    names = [role.name for group in ROLE_GROUPS for role in group.roles if role.name in owned]
    if not names:
        return "Du hast noch keine Rollen gewählt."
    return "Deine Rollen: " + ", ".join(names)


class RoleSelect(discord.ui.Select):
    def __init__(self, group: RoleGroup, owned: set[str]):
        options = [
            discord.SelectOption(label=role.name, default=role.name in owned)
            for role in group.roles
        ]
        # Mindestens null, sonst liesse sich die letzte Rolle einer Gruppe nicht abwählen.
        limit = 1 if group.single else len(options)
        super().__init__(placeholder=group.placeholder, min_values=0, max_values=limit, options=options)
        self.group = group

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        member = interaction.user
        owned = {role.name for role in member.roles}
        names = [role.name for role in self.group.roles]
        add, remove = role_changes(owned, names, self.values)
        add_roles = [discord.utils.get(interaction.guild.roles, name=name) for name in add]
        remove_roles = [discord.utils.get(interaction.guild.roles, name=name) for name in remove]
        if None in add_roles or None in remove_roles:
            await interaction.followup.send(MISSING_TEXT, ephemeral=True)
            return
        try:
            if add_roles:
                await member.add_roles(*add_roles, reason="Rollenauswahl")
            if remove_roles:
                await member.remove_roles(*remove_roles, reason="Rollenauswahl")
        except discord.HTTPException:
            log.exception("Rollen konnten nicht geändert werden")
            await interaction.followup.send(ERROR_TEXT, ephemeral=True)
            return
        for option in self.options:
            option.default = option.value in self.values
        await interaction.edit_original_response(content=summary((owned | add) - remove), view=self.view)


class RoleMenu(discord.ui.View):
    """Persönliches Menü, zeigt die eigenen Rollen vorausgewählt an."""

    def __init__(self, owned: set[str]):
        super().__init__(timeout=300)
        for group in ROLE_GROUPS:
            self.add_item(RoleSelect(group, owned))


class RolePanel(discord.ui.View):
    """Dauerhafter Knopf im Rollenkanal, funktioniert auch nach einem Neustart."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Rollen wählen", style=discord.ButtonStyle.primary, custom_id=PANEL_BUTTON_ID)
    async def open_menu(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        owned = {role.name for role in interaction.user.roles}
        await interaction.response.send_message(summary(owned), view=RoleMenu(owned), ephemeral=True)


def members_text(role_name: str, names: list[str]) -> str:
    if not names:
        return f"Niemand hat die Rolle **{role_name}** gewählt. Das Menü ist beim Klassenlehrer."
    listed = ", ".join(discord.utils.escape_markdown(name) for name in sorted(names, key=str.casefold))
    return f"**{role_name}:** {listed}"


def who_command() -> app_commands.Command:
    names = [role.name for group in ROLE_GROUPS for role in group.roles]

    @app_commands.command(name="wer_kann", description="Wer hat diesen Beruf, diese Klasse oder Gruppenrolle?")
    @app_commands.describe(rolle="Zum Beispiel Schneiderei, Tank oder Magier")
    @app_commands.guild_only()
    async def wer_kann(interaction: discord.Interaction, rolle: str) -> None:
        role = discord.utils.get(interaction.guild.roles, name=rolle) if rolle in names else None
        if role is None:
            await interaction.response.send_message(f"Die Rolle {rolle} gibt es hier nicht.", ephemeral=True)
            return
        await interaction.response.send_message(members_text(role.name, [m.display_name for m in role.members]))

    @wer_kann.autocomplete("rolle")
    async def complete(_interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        matches = [name for name in names if current.casefold() in name.casefold()]
        return [app_commands.Choice(name=name, value=name) for name in matches[:25]]

    return wer_kann

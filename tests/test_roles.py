import asyncio
from unittest.mock import AsyncMock, MagicMock

from wowbot.bot.fun import FLAVOR, STATUSES, fun_commands, roll_comment, with_flavor
from wowbot.bot.roles import (
    FOUNDER_ROLE, PANEL_BUTTON_ID, ROLE_GROUPS, RoleMenu, RolePanel, RoleSelect, role_changes, summary,
)


def test_changes_stay_inside_the_group():
    add, remove = role_changes({"Tank", "Krieger", "Admin"}, ["Tank", "Heiler", "DPS"], ["Heiler"])
    assert add == {"Heiler"}
    assert remove == {"Tank"}


def test_empty_selection_removes_the_whole_group():
    add, remove = role_changes({"Tank", "DPS", "Krieger"}, ["Tank", "Heiler", "DPS"], [])
    assert add == set()
    assert remove == {"Tank", "DPS"}


def test_summary_ignores_foreign_roles():
    assert summary({"Tank", "Admin", "@everyone"}) == "Deine Rollen: Tank"
    assert "noch keine" in summary({"@everyone"})


def test_role_names_are_unique_and_fit_discord_limits():
    names = [role.name for group in ROLE_GROUPS for role in group.roles]
    assert len(names) == len(set(names))
    assert len(ROLE_GROUPS) <= 5
    assert all(len(group.roles) <= 25 for group in ROLE_GROUPS)


def test_menu_preselects_owned_roles():
    async def build():
        return RoleMenu({"Tank"})

    menu = asyncio.run(build())
    chosen = [option.label for select in menu.children for option in select.options if option.default]
    assert chosen == ["Tank"]


def test_only_one_main_and_only_mains_have_colors():
    async def build():
        return RoleMenu(set())

    menu = asyncio.run(build())
    assert menu.children[0].max_values == 1
    assert menu.children[1].max_values == 3
    colored = [group for group in ROLE_GROUPS if any(role.color for role in group.roles)]
    assert colored == [ROLE_GROUPS[0]]


def test_founder_role_cannot_be_self_assigned():
    assert FOUNDER_ROLE not in [role.name for group in ROLE_GROUPS for role in group.roles]


def test_panel_survives_restarts():
    async def build():
        return RolePanel()

    panel = asyncio.run(build())
    assert panel.is_persistent()
    assert panel.children[0].custom_id == PANEL_BUTTON_ID


def _select_interaction(owned):
    interaction = MagicMock()
    interaction.user.roles = [MagicMock(**{"name": name}) for name in owned]
    for role, name in zip(interaction.user.roles, owned):
        role.name = name
    interaction.user.add_roles = AsyncMock()
    interaction.user.remove_roles = AsyncMock()
    guild_roles = []
    for group in ROLE_GROUPS:
        for definition in group.roles:
            role = MagicMock()
            role.name = definition.name
            guild_roles.append(role)
    interaction.guild.roles = guild_roles
    interaction.response.defer = AsyncMock()
    interaction.edit_original_response = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


def test_select_swaps_roles_and_reports_new_state():
    async def run():
        group = ROLE_GROUPS[1]
        view = RoleMenu({"Tank"})
        select = next(item for item in view.children if item.group is group)
        assert isinstance(select, RoleSelect)
        select._values = ["Heiler"]
        select._selected_values = ["Heiler"]
        interaction = _select_interaction(["Tank", "Krieger"])
        await select.callback(interaction)
        return interaction

    interaction = asyncio.run(run())
    assert [role.name for role in interaction.user.add_roles.await_args.args] == ["Heiler"]
    assert [role.name for role in interaction.user.remove_roles.await_args.args] == ["Tank"]
    content = interaction.edit_original_response.await_args.kwargs["content"]
    assert content == "Deine Rollen: Krieger, Heiler"


def test_roll_comments_only_on_extremes():
    assert "Perfekt" in roll_comment(100, 100)
    assert "Autsch" in roll_comment(1, 100)
    assert roll_comment(50, 100) == ""
    assert roll_comment(1, 1) == ""


def test_statuses_fit_discord_limit():
    assert all(len(status) <= 128 for status in STATUSES)


def test_roll_command_exists():
    assert [command.name for command in fun_commands(MagicMock())] == ["wuerfeln", "haiku"]


def test_flavor_follows_language_and_outcome():
    assert with_flavor(["Antwort"], "de", True)[0].split("\n-# ")[1] in FLAVOR["de"][True]
    assert with_flavor(["No idea"], "en", False)[0].split("\n-# ")[1] in FLAVOR["en"][False]


def test_flavor_goes_on_the_last_part_only():
    parts = with_flavor(["eins", "zwei"], "de", True)
    assert parts[0] == "eins"
    assert parts[1].startswith("zwei\n-# ")


def test_flavor_never_breaks_the_length_limit():
    full = "x" * 2000
    assert with_flavor([full], "de", True) == [full]

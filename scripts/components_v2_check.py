"""Prüft, ob Components V2 in einem Antwort-Thread funktionieren, bevor die Itemkarten darauf bauen.

Postet wie /frag eine Kopfzeile in den Kanal, öffnet daran einen Thread und schickt dort Text,
eine Testkarte mit Components V2 und die Feedback-Reaktionen. Danach wird die Karte einmal bearbeitet.
Aufruf: python scripts/components_v2_check.py <kanal-id>
"""

import argparse
import asyncio
import sys

import discord
from discord import ui

from wowbot.config import Settings

EPIC_PURPLE = 0xA335EE


class TestCard(ui.LayoutView):
    def __init__(self, footer: str):
        super().__init__(timeout=None)
        self.add_item(ui.Container(
            ui.Section(
                ui.TextDisplay("### Wilde Gladiatorenkette\nEpisch, Brust, Kette"),
                ui.TextDisplay("Itemlevel 57, benötigt Stufe 52"),
                accessory=ui.Button(label="Wiki", url="https://warcraft.wiki.gg/wiki/Savage_Gladiator_Chain"),
            ),
            ui.Separator(),
            ui.TextDisplay("369 Rüstung\n+13 Stärke\n+14 Beweglichkeit\n+13 Ausdauer\nSet: Der Gladiator"),
            ui.TextDisplay("Droppt bei Gorosh der Derwisch, 15 %"),
            ui.TextDisplay("Kette, nicht Platte: tragbar, Wahl nur wegen der Werte"),
            ui.Separator(visible=False),
            ui.TextDisplay(f"-# {footer}"),
            accent_colour=EPIC_PURPLE,
        ))


async def check(client: discord.Client, channel_id: int) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []

    async def step(name: str, action):
        try:
            value = await action()
            results.append((name, "ok"))
            return value
        except discord.HTTPException as error:
            results.append((name, f"Fehler {error.status} {error.code}: {error.text[:200]}"))
            return None

    channel = await client.fetch_channel(channel_id)
    if not isinstance(channel, discord.TextChannel):
        return [("Kanal", f"kein Textkanal: {type(channel).__name__}")]
    header = await step("Kopfzeile im Kanal", lambda: channel.send("> Testfrage: Gear für Krieger in BRD"))
    if header is None:
        return results
    thread = await step("Thread an der Kopfzeile", lambda: channel.create_thread(name="Components-V2-Test",
                                                                                   message=header))
    if thread is None:
        return results
    await step("Text im Thread", lambda: thread.send("Normaler Antworttext vor der Karte."))
    card = await step("Karte mit Components V2 im Thread",
                      lambda: thread.send(view=TestCard("Werte aus CMaNGOS (Classic), Test")))
    if card is None:
        return results
    for emoji in ("👍", "👎"):
        await step(f"Reaktion {emoji} an der Karte", lambda emoji=emoji: card.add_reaction(emoji))
    await step("Karte bearbeiten", lambda: card.edit(view=TestCard("Werte aus CMaNGOS (Classic), bearbeitet")))
    print(f"Thread: {thread.jump_url}")
    return results


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("channel_id", type=int, help="Textkanal, in dem der Bot Threads öffnen darf")
    channel_id = parser.parse_args().channel_id
    client = discord.Client(intents=discord.Intents.none())
    results: list[tuple[str, str]] = []

    @client.event
    async def on_ready():
        try:
            results.extend(await check(client, channel_id))
        finally:
            await client.close()

    asyncio.run(client.start(Settings().discord_token))
    for name, outcome in results:
        print(f"{name}: {outcome}")
    if any(outcome != "ok" for _, outcome in results):
        sys.exit(1)


if __name__ == "__main__":
    main()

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

from wowbot.bot.item_view import card_views
from wowbot.config import Settings
from wowbot.item_cards import ItemCard, ItemDrop

CARD = ItemCard(id=11726, name="Wilde Gladiatorenkette", quality="epic", slot="chest", armor_type="mail",
                weapon_type=None, item_level=57, required_level=52,
                url="https://warcraft.wiki.gg/wiki/Savage_Gladiator_Chain",
                drop=ItemDrop("Gorosh der Derwisch", 15.0), deviates_from="plate")


def sample_card(rare_drops: int) -> ui.LayoutView:
    # Dieselbe Darstellung wie im Bot, damit der Test genau das prüft, was /frag sendet.
    return card_views([CARD], "de", rare_drops)[0]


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
                      lambda: thread.send(view=sample_card(239)))
    if card is None:
        return results
    for emoji in ("👍", "👎"):
        await step(f"Reaktion {emoji} an der Karte", lambda emoji=emoji: card.add_reaction(emoji))
    await step("Karte bearbeiten", lambda: card.edit(view=sample_card(240)))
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

import re

import discord

from wowbot.cards import QuestCard

DISCORD_LIMIT = 2000
FIELD_LIMIT = 1024
MASKED_LINK = re.compile(r"\[[^\]]*\]\(<[^>]*>\)")


def card_embed(card: QuestCard) -> discord.Embed:
    embed = discord.Embed(title=card.title[:256], url=card.url)
    for label, value in card.fields:
        # Lange Listen am letzten vollständigen Eintrag kürzen, damit kein Link zerbricht.
        text = value if len(value) <= FIELD_LIMIT else value[:FIELD_LIMIT].rsplit(", ", 1)[0]
        embed.add_field(name=label, value=text, inline=True)
    embed.set_footer(text=card.footer)
    return embed


def _outside_link(text: str, cut: int) -> int:
    # Ein Schnitt mitten im Link würde ihn für Discord unbrauchbar machen.
    for match in MASKED_LINK.finditer(text):
        if match.start() < cut < match.end():
            return match.start()
    return cut


def split_message(text: str, limit: int = DISCORD_LIMIT) -> list[str]:
    """Teilt bevorzugt an Absätzen, dann an Zeilen und Wörtern, nie innerhalb eines Links."""
    parts = []
    rest = text.strip()
    while len(rest) > limit:
        window = rest[:limit]
        cut = max(window.rfind("\n\n"), window.rfind("\n"), window.rfind(" "))
        cut = _outside_link(rest, cut if cut > 0 else limit)
        if cut <= 0:
            cut = limit
        parts.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        parts.append(rest)
    return parts

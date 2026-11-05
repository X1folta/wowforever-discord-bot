"""Lädt Warcraft-3-Icons als Emojis zu Discord. Mehrfach ausführbar, Vorhandenes bleibt.

Die Bilder bleiben lokal in assets/, der Server holt sie sich nachher von Discord.
Aufruf: python scripts/upload_emojis.py
"""

import base64
import sys
import time
from pathlib import Path

import httpx

from wowbot.config import Settings

API = "https://discord.com/api/v10"
ICONS = Path(__file__).parent.parent / "assets" / "warcraft3_icons" / "warcraft3_icons"

# Nur Findus kann diese verwenden: die sprechenden Einheiten und seine Reaktionen.
BOT_EMOJIS = {
    "peasant": "BTNPeasant", "footman": "BTNFootman", "knight": "BTNKnight", "rifleman": "BTNRifleman",
    "priest": "BTNPriest", "sorceress": "BTNSorceress", "worker": "BTNBloodElfWorker", "grunt": "BTNGrunt",
    "goldmine": "BTNGoldmine", "chicken": "BTNCritterChicken", "ankh": "BTNAnkh", "murloc": "BTNMurloc",
}
# Diese stehen allen auf dem Server zur Verfügung.
SERVER_EMOJIS = {
    "peasant": "BTNPeasant", "footman": "BTNFootman", "knight": "BTNKnight", "priest": "BTNPriest",
    "paladin": "BTNHeroPaladin", "archmage": "BTNHeroArchMage", "mountainking": "BTNHeroMountainKing",
    "bloodmage": "BTNHeroBloodElfPrince", "medivh": "BTNMedivh", "jaina": "BTNJaina", "arthas": "BTNArthas",
    "inn": "BTNInn", "farm": "BTNFarm", "goldmine": "BTNGoldmine", "treasure": "BTNChestOfGold",
    "townhall": "BTNTownHall", "keep": "BTNKeep", "grunt": "BTNGrunt", "chicken": "BTNCritterChicken",
    "sheep": "BTNSheep",
}


class Api:
    def __init__(self, token: str):
        self.client = httpx.Client(base_url=API, headers={"Authorization": f"Bot {token}"}, timeout=30)

    def call(self, method: str, path: str, **kwargs):
        while True:
            response = self.client.request(method, path, **kwargs)
            if response.status_code == 429:
                time.sleep(float(response.json().get("retry_after", 1)) + 0.2)
                continue
            if response.is_error:
                sys.exit(f"{method} {path} fehlgeschlagen: {response.status_code} {response.text[:300]}")
            return response.json()


def data_uri(file_name: str) -> str:
    return "data:image/png;base64," + base64.b64encode((ICONS / f"{file_name}.png").read_bytes()).decode()


def upload(api: Api, path: str, wanted: dict[str, str], existing: set[str], label: str) -> None:
    for name, file_name in wanted.items():
        if name in existing:
            continue
        api.call("POST", path, json={"name": name, "image": data_uri(file_name)})
        print(f"{label}: {name} hochgeladen")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings()
    api = Api(settings.discord_token)
    app_id = api.call("GET", "/users/@me")["id"]
    guild_id = settings.discord_guild_id

    app_path = f"/applications/{app_id}/emojis"
    existing = {emoji["name"] for emoji in api.call("GET", app_path)["items"]}
    upload(api, app_path, BOT_EMOJIS, existing, "Bot")

    guild_path = f"/guilds/{guild_id}/emojis"
    existing = {emoji["name"] for emoji in api.call("GET", guild_path)}
    upload(api, guild_path, SERVER_EMOJIS, existing, "Server")
    print("Fertig.")


if __name__ == "__main__":
    main()

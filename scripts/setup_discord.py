"""Richtet den Discord-Server ein. Mehrfach ausführbar, Vorhandenes wird angepasst statt doppelt angelegt.

Nutzt nur die REST-API, ein zweiter Login neben dem laufenden Bot entsteht dadurch nicht.
Aufruf: python scripts/setup_discord.py [--neues-bild]
"""

import base64
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from wowbot.bot.roles import FOUNDER_ROLE, PANEL_BUTTON_ID, ROLE_GROUPS
from wowbot.config import Settings

API = "https://discord.com/api/v10"
AVATAR = Path(__file__).parent.parent / "assets" / "findus-avatar.png"
LAUNCH = int(datetime(2026, 11, 4, 23, 0, tzinfo=timezone.utc).timestamp())

CATEGORY, TEXT, VOICE = 4, 0, 2
VIEW, SEND, EMBED, ADD_REACTIONS, READ_HISTORY = 1 << 10, 1 << 11, 1 << 14, 1 << 6, 1 << 16
ATTACH, MANAGE_CHANNELS, MANAGE_ROLES = 1 << 15, 1 << 4, 1 << 28
PUBLIC_THREADS, PRIVATE_THREADS, SEND_IN_THREADS = 1 << 35, 1 << 36, 1 << 38
BOT_PERMISSIONS = (
    VIEW | SEND | EMBED | ATTACH | ADD_REACTIONS | READ_HISTORY
    | MANAGE_CHANNELS | MANAGE_ROLES | PUBLIC_THREADS | SEND_IN_THREADS
)
BOT_CHANNEL_RIGHTS = VIEW | SEND | EMBED | READ_HISTORY

# Vorhandene Kategorien und Kanäle werden umbenannt statt gelöscht.
RENAMES = {
    (CATEGORY, "textkanäle"): "Goldhain",
    (CATEGORY, "sprachkanäle"): "Am Lagerfeuer",
    (TEXT, "allgemein"): "lions-pride-inn",
    (VOICE, "allgemein"): "Lion's Pride Inn",
}

READ_ONLY, PRIVATE, FOUNDERS = "read_only", "private", "founders"
LAYOUT = (
    ("Goldhain", None, (
        ("anschlagbrett", TEXT, READ_ONLY, "Was hier wo läuft"),
        ("stadtausrufer", TEXT, READ_ONLY, "Wichtiges von der Gildenleitung"),
        ("klassenlehrer", TEXT, READ_ONLY, "Main, Gruppenrolle und Berufe wählen"),
        ("lions-pride-inn", TEXT, None, "Das Gasthaus von Goldhain, hier trifft sich alles"),
        ("schabernack", TEXT, None, "Wipes, Bugs und Fundstücke"),
        ("ansichtskarten", TEXT, None, "Schöne Orte und peinliche Tode"),
    )),
    ("Sturmwind", None, (
        ("auktionshaus", TEXT, None, "Berufe und Handel: Wer baut mir das, wer braucht das?"),
        ("kriegsrat", TEXT, None, "Raid-Planung, die ersten Raids öffnen am 9. Dezember"),
    )),
    ("Karazhan", None, (
        ("bibliothek", TEXT, None, "/frag stellt Findus eine Frage"),
        ("das-verlies", TEXT, PRIVATE, "Meldungen, die auf eine Entscheidung warten"),
    )),
    ("Am Lagerfeuer", None, (
        ("Lion's Pride Inn", VOICE, None, None),
        ("Kriegsrat", VOICE, None, None),
    )),
    ("Rat von Tirisfal", FOUNDERS, (
        ("ratssaal", TEXT, FOUNDERS, "Nur für die Gründerväter"),
        ("Geheime Sitzung", VOICE, FOUNDERS, None),
    )),
)

WELCOME = f"""# Willkommen in Goldhain!
Hier trifft sich unsere Gilde für **World of Warcraft: Forever**. Start: <t:{LAUNCH}:F> (<t:{LAUNCH}:R>).

**So geht es los**
1. Wähle bei <#LEHRER> deinen Main, deine Gruppenrolle und deine Berufe.
2. Setz dich ins Gasthaus <#GASTHAUS>. Die ersten Raids öffnen am 9. Dezember, geplant wird dann im <#KRIEGSRAT>.

**Findus, unser Bot**
- `/frag` beantwortet in der <#BIBLIOTHEK> Fragen zum Spiel auf Deutsch oder Englisch, die Antwort kommt im Thread mit Quellen.
- Im Thread kannst du einfach weiterfragen, ohne `/frag`. Auch `@Findus` mit einer Frage funktioniert.
- `[Itemname]` im Chat zeigt eine Karte des Gegenstands, auf Deutsch oder Englisch.
- `/wer_kann` zeigt, wer einen Beruf, eine Klasse oder Gruppenrolle hat.
- `/haiku` zeigt das Haiku des Tages, das er jeden Morgen in die Taverne schreibt.
- 👍 oder 👎 unter einer Antwort hilft, ihn besser zu machen.
- `/melden` meldet einen Fehler. Stimmt eine Meldung, gilt sie nach der Freigabe durch einen Admin.
- `/wuerfeln` würfelt wie im Spiel, zum Beispiel wenn ihr Loot auslosen wollt.
Findus kann sich irren, gerade bei neuen Forever-Inhalten. Im Zweifel zählt, was im Spiel steht.

**Wer spielt gerade?**
Discord zeigt das Spiel neben deinem Namen, wenn du unter *Einstellungen, Aktivitäts-Privatsphäre* die Aktivitätsanzeige einschaltest."""

PANEL_TEXT = """# Beim Klassenlehrer
Klick auf den Knopf, nur du siehst dein Menü. Du kannst alles jederzeit ändern.

**Main:** Färbt deinen Namen in der Klassenfarbe. Wechselst du den Main, wechselt auch die Farbe.
**Gruppenrolle:** Tank, Heiler oder DPS, mehrere sind erlaubt.
**Berufe:** Damit andere wissen, wen sie fragen können."""

PANEL_COMPONENTS = [{
    "type": 1,
    "components": [{"type": 2, "style": 1, "label": "Rollen wählen", "custom_id": PANEL_BUTTON_ID}],
}]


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
            return response.json() if response.content else None


def bot_permissions(roles: list[dict], member: dict, guild_id: str) -> int:
    permissions = 0
    for role in roles:
        if role["id"] == guild_id or role["id"] in member["roles"]:
            permissions |= int(role["permissions"])
    return permissions


def invite_url(bot_id: str, guild_id: str) -> str:
    return (
        f"https://discord.com/oauth2/authorize?client_id={bot_id}&scope=bot+applications.commands"
        f"&permissions={BOT_PERMISSIONS}&guild_id={guild_id}"
    )


def sync_roles(api: Api, guild_id: str, roles: list[dict]) -> str:
    existing = {role["name"]: role for role in roles}
    founder = existing.get(FOUNDER_ROLE)
    if founder is None:
        founder = api.call("POST", f"/guilds/{guild_id}/roles", json={"name": FOUNDER_ROLE})
        print("Rolle angelegt:", FOUNDER_ROLE)
    for group in ROLE_GROUPS:
        for definition in group.roles:
            body = {"name": definition.name, "mentionable": True, "color": definition.color or 0}
            current = existing.get(definition.name)
            if current is None:
                # Neue Rollen landen unten, die zuerst angelegten Klassen bleiben also oben.
                api.call("POST", f"/guilds/{guild_id}/roles", json=body)
                print("Rolle angelegt:", definition.name)
            elif current["mentionable"] != body["mentionable"] or current["color"] != body["color"]:
                api.call("PATCH", f"/guilds/{guild_id}/roles/{current['id']}", json=body)
                print("Rolle angepasst:", definition.name)
    return founder["id"]


def overwrites(mode: str | None, guild_id: str, bot_id: str, founder_id: str) -> list[dict] | None:
    if mode == READ_ONLY:
        deny = SEND | PUBLIC_THREADS | PRIVATE_THREADS | SEND_IN_THREADS
    elif mode == PRIVATE:
        deny = VIEW
    elif mode == FOUNDERS:
        return [
            {"id": guild_id, "type": 0, "allow": "0", "deny": str(VIEW)},
            {"id": founder_id, "type": 0, "allow": str(VIEW), "deny": "0"},
            {"id": bot_id, "type": 1, "allow": str(BOT_CHANNEL_RIGHTS), "deny": "0"},
        ]
    else:
        return None
    return [
        {"id": guild_id, "type": 0, "allow": "0", "deny": str(deny)},
        {"id": bot_id, "type": 1, "allow": str(BOT_CHANNEL_RIGHTS), "deny": "0"},
    ]


def sync_channels(api: Api, guild_id: str, bot_id: str, founder_id: str) -> dict[str, dict]:
    channels = api.call("GET", f"/guilds/{guild_id}/channels")

    def find(kind: int, name: str) -> dict | None:
        wanted = name.casefold()
        return next((c for c in channels if c["type"] == kind and c["name"].casefold() == wanted), None)

    for (kind, old), new in RENAMES.items():
        channel = find(kind, old)
        if channel and not find(kind, new):
            channels[channels.index(channel)] = api.call("PATCH", f"/channels/{channel['id']}", json={"name": new})
            print("Umbenannt:", old, "->", new)

    result, order, position = {}, [], 0
    for category_name, category_mode, children in LAYOUT:
        category = find(CATEGORY, category_name)
        category_rights = overwrites(category_mode, guild_id, bot_id, founder_id)
        if category is None:
            body = {"name": category_name, "type": CATEGORY}
            if category_rights:
                body["permission_overwrites"] = category_rights
            category = api.call("POST", f"/guilds/{guild_id}/channels", json=body)
            channels.append(category)
            print("Kategorie angelegt:", category_name)
        elif category_rights:
            api.call("PATCH", f"/channels/{category['id']}", json={"permission_overwrites": category_rights})
        order.append({"id": category["id"], "position": position})
        position += 1
        for name, kind, mode, topic in children:
            body = {"name": name, "type": kind, "parent_id": category["id"]}
            if topic:
                body["topic"] = topic
            permission = overwrites(mode, guild_id, bot_id, founder_id)
            if permission:
                body["permission_overwrites"] = permission
            channel = find(kind, name)
            if channel is None:
                channel = api.call("POST", f"/guilds/{guild_id}/channels", json=body)
                channels.append(channel)
                print("Kanal angelegt:", name)
            else:
                # Der Typ lässt sich hier nicht ändern und wurde oben schon verglichen.
                patch = {key: value for key, value in body.items() if key not in ("type", "name")}
                api.call("PATCH", f"/channels/{channel['id']}", json=patch)
            order.append({"id": channel["id"], "position": position})
            position += 1
            result[name] = channel
    api.call("PATCH", f"/guilds/{guild_id}/channels", json=order)
    return result


def upsert_message(api: Api, channel_id: str, bot_id: str, content: str, components: list | None = None) -> None:
    # Die älteste eigene Nachricht wird aktualisiert, ein erneuter Lauf postet also nichts doppelt.
    history = api.call("GET", f"/channels/{channel_id}/messages", params={"limit": 50})
    own = [message for message in history if message["author"]["id"] == bot_id]
    body = {"content": content, "allowed_mentions": {"parse": []}}
    if components:
        body["components"] = components
    if own:
        api.call("PATCH", f"/channels/{channel_id}/messages/{own[-1]['id']}", json=body)
    else:
        api.call("POST", f"/channels/{channel_id}/messages", json=body)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings()
    guild_id = str(settings.discord_guild_id)
    api = Api(settings.discord_token)
    me = api.call("GET", "/users/@me")
    bot_id = me["id"]

    if not me.get("avatar") or "--neues-bild" in sys.argv:
        image = base64.b64encode(AVATAR.read_bytes()).decode()
        api.call("PATCH", "/users/@me", json={"avatar": f"data:image/png;base64,{image}"})
        print("Profilbild gesetzt.")

    roles = api.call("GET", f"/guilds/{guild_id}/roles")
    member = api.call("GET", f"/guilds/{guild_id}/members/{bot_id}")
    if bot_permissions(roles, member, guild_id) & BOT_PERMISSIONS != BOT_PERMISSIONS:
        print("Dem Bot fehlen Rechte. Öffne diesen Link, wähle den Server und bestätige:")
        print(invite_url(bot_id, guild_id))
        sys.exit(2)

    founder_id = sync_roles(api, guild_id, roles)
    channels = sync_channels(api, guild_id, bot_id, founder_id)

    welcome = WELCOME
    for placeholder, name in (
        ("LEHRER", "klassenlehrer"), ("GASTHAUS", "lions-pride-inn"),
        ("KRIEGSRAT", "kriegsrat"), ("BIBLIOTHEK", "bibliothek"),
    ):
        welcome = welcome.replace(f"#{placeholder}", f"#{channels[name]['id']}")
    upsert_message(api, channels["anschlagbrett"]["id"], bot_id, welcome)
    upsert_message(api, channels["klassenlehrer"]["id"], bot_id, PANEL_TEXT, PANEL_COMPONENTS)

    print("Fertig.")
    print("REPORT_CHANNEL_ID =", channels["das-verlies"]["id"])


if __name__ == "__main__":
    main()

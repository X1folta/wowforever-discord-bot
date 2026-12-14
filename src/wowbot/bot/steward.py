"""Findus als Verwalter: Admins beauftragen ihn frei, ausgeführt wird erst nach einem Klick.

Das Modell schlägt nur eine der festen Aktionen vor. Was erlaubt ist, entscheidet dieser Code.
Ablauf, Freigabe und Rückgängig steuert steward_flow, hier liegen Planung, Ausführung und Umkehr.
"""

import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import discord
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from wowbot.bot.roles import JAIL_ROLE
from wowbot.llm import LLM, StewardPlan

log = logging.getLogger(__name__)

SWISS_TIME = ZoneInfo("Europe/Zurich")
WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
DEFAULT_MINUTES = 10
MAX_PENALTY_MINUTES = 60
EVENT_HOURS = 2
POLL_HOURS = 24
MAX_POLL_OPTIONS = 10
CONFIRM_SECONDS = 300
UNDO_MINUTES = 30
ANNOUNCE_CHANNEL = "stadtausrufer"
JAIL_TEXT_CHANNEL = "das-verlies"
# Erkennt Abendangaben, damit "heute Abend 09:30" nicht als Morgen gilt.
EVENING = re.compile(r"\b(abends?|nachmittags?|evening|tonight|afternoon|pm)\b", re.IGNORECASE)
JAIL_VOICE_CHANNEL = "Die Zelle"
SHEEP_NAME = "Schaf"

SYSTEM = """Du bist der Verwalter eines WoW-Gildenservers auf Discord. Ein Admin gibt dir einen Auftrag.
Jetzt ist {now} in der Schweiz.

Wähle genau eine Aktion:
- event: Termin im Discord-Kalender. title, when, optional location und text.
- poll: Umfrage. title ist die Frage, options die Antworten.
- announce: Ankündigung. Formuliere text selbst, kurz und mit etwas WoW-Flair, keine erfundenen Fakten. channel nur, wenn genannt.
- reminder: Erinnerung zu einem Zeitpunkt. when und text. channel nur, wenn genannt.
- jail: Eine erwähnte Person für minutes Minuten ins Verlies stecken. text ist der Haftgrund, falls genannt.
- release: Eine erwähnte Person aus dem Verlies holen oder eine Verwandlung aufheben.
- polymorph: Eine erwähnte Person für minutes Minuten in ein Schaf verwandeln.
- murloc: Eine erwähnte Person spricht für minutes Minuten nur noch Murloc.
- none: Es ist eine Frage zum Spiel oder kein Auftrag.

when ist Ortszeit im Format YYYY-MM-DDTHH:MM. Löse "Samstag" oder "morgen" vom heutigen Datum aus auf.
Uhrzeiten mit Abend, abends oder Nachmittag sind nach 12 Uhr, "Abend 09:30" ist also 21:30.
Fehlt eine Uhrzeit, lass when leer. Erfinde keine Personen, Zeiten oder Orte."""


class PlanError(Exception):
    """Der Auftrag lässt sich nicht ausführen, der Text geht an den Admin."""


class UndoError(Exception):
    """Die Aktion lässt sich nicht mehr zurücknehmen, der Text geht an die Person."""


@dataclass(frozen=True)
class Action:
    kind: str
    title: str = ""
    text: str = ""
    location: str = ""
    when: datetime | None = None
    options: tuple[str, ...] = ()
    minutes: int = 0
    channel: str = ""
    # Nur die ID: Das Mitglied wird bei der Ausführung neu geladen, der Plan liegt im Checkpoint.
    target_id: int | None = None
    ping: bool = field(default=False)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["when"] = self.when.isoformat() if self.when else None
        data["options"] = list(self.options)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Action":
        names = cls.__dataclass_fields__.keys()
        values = {key: value for key, value in data.items() if key in names}
        values["when"] = datetime.fromisoformat(values["when"]) if values.get("when") else None
        values["options"] = tuple(values.get("options") or ())
        return cls(**values)


def now_text(now: datetime) -> str:
    local = now.astimezone(SWISS_TIME)
    return f"{WEEKDAYS[local.weekday()]}, {local:%Y-%m-%d %H:%M}"


def format_when(when: datetime) -> str:
    local = when.astimezone(SWISS_TIME)
    return f"{WEEKDAYS[local.weekday()]}, {local:%d.%m.%Y um %H:%M}"


def parse_when(value: str, now: datetime, evening: bool = False) -> datetime:
    try:
        when = datetime.fromisoformat(value.strip()).replace(tzinfo=SWISS_TIME)
    except ValueError as error:
        raise PlanError("Wann genau, Meister? Mir fehlt das Datum oder die Uhrzeit.") from error
    # Das Modell übernimmt "09:30" teils wörtlich, obwohl der Admin abends schrieb.
    if evening and when.hour < 12:
        when += timedelta(hours=12)
    if when <= now:
        raise PlanError(f"{format_when(when)} ist schon vorbei, Meister.")
    return when.astimezone(timezone.utc)


def _penalty_minutes(minutes: int) -> int:
    if minutes <= 0:
        return DEFAULT_MINUTES
    return min(minutes, MAX_PENALTY_MINUTES)


def build_action(
    plan: StewardPlan, targets: list, wants_everyone: bool, now: datetime, evening: bool = False
) -> Action | None:
    """Macht aus dem Vorschlag eine geprüfte Aktion. None heisst, es war kein Auftrag."""
    kind = plan.action
    if kind == "none":
        return None
    title = plan.title.strip()
    # Pings setzt nur der Code, das Modell schreibt sie teils trotzdem in den Text.
    text = plan.text.replace("@everyone", "").replace("@here", "").strip()
    channel = plan.channel.strip().lstrip("#").casefold()
    if kind == "event":
        if not title:
            raise PlanError("Wie soll der Event heissen, Meister?")
        return Action(kind, title=title[:100], text=text[:1000], location=plan.location.strip()[:100],
                      when=parse_when(plan.when, now, evening))
    if kind == "poll":
        options = tuple(dict.fromkeys(option.strip()[:55] for option in plan.options if option.strip()))
        if not title or len(options) < 2:
            raise PlanError("Für eine Umfrage brauche ich eine Frage und mindestens zwei Antworten.")
        return Action(kind, title=title[:300], options=options[:MAX_POLL_OPTIONS])
    if kind == "announce":
        if not text:
            raise PlanError("Was soll ich ausrufen, Meister?")
        # Ein Ping an alle zählt nur, wenn der Admin ihn selbst verlangt hat, nicht das Modell.
        return Action(kind, text=text[:1900], channel=channel or ANNOUNCE_CHANNEL, ping=wants_everyone)
    if kind == "reminder":
        if not text:
            raise PlanError("Woran soll ich erinnern, Meister?")
        return Action(kind, text=text[:1500], when=parse_when(plan.when, now, evening), channel=channel)
    if kind in ("jail", "polymorph", "murloc", "release"):
        # Die Person kommt nur aus einer echten Erwähnung, nie aus dem Modelltext.
        if len(targets) != 1:
            raise PlanError("Bitte erwähne genau eine Person mit @, Meister.")
        minutes = 0 if kind == "release" else _penalty_minutes(plan.minutes)
        return Action(kind, text=text[:200], minutes=minutes, target_id=targets[0].id)
    raise PlanError("Das kann ich nicht, Meister.")


def undo_note(kind: str) -> str:
    if kind == "release":
        return "Kein Rückgängig: Freilassen lässt sich nicht umkehren."
    limits = {"poll": ", solange die Umfrage läuft", "reminder": ", solange sie nicht verschickt ist"}
    return f"Rückgängig: {UNDO_MINUTES} Minuten lang über den Knopf am Ergebnis{limits.get(kind, '')}."


def preview(action: Action) -> str:
    """Zeigt vor der Freigabe alles, was sich ändert: Ort, Zeit, Text und betroffene Personen."""
    kind = action.kind
    who = f"<@{action.target_id}>" if action.target_id else ""
    if kind == "event":
        lines = [f"**Event im Discord-Kalender:** {action.title}",
                 f"**Wann:** {format_when(action.when)}, {EVENT_HOURS} Stunden"]
        if action.location:
            lines.append(f"**Ort:** {action.location}")
        if action.text:
            lines.append(f"**Beschreibung:** {action.text}")
    elif kind == "poll":
        lines = [f"**Umfrage in diesem Kanal, {POLL_HOURS} Stunden:** {action.title}",
                 *[f"- {option}" for option in action.options]]
    elif kind == "announce":
        ping = "mit Ping an alle" if action.ping else "ohne Ping"
        lines = [f"**Ankündigung in #{action.channel}, {ping}:**", action.text]
    elif kind == "reminder":
        where = f"#{action.channel}" if action.channel else "dieser Kanal"
        lines = [f"**Erinnerung:** {format_when(action.when)} in {where}", action.text]
    elif kind == "jail":
        lines = [f"**Verlies:** {who} für {action.minutes} Minuten",
                 f"**Ändert:** Rolle {JAIL_ROLE}, Nachricht in #{JAIL_TEXT_CHANNEL}, "
                 f"im Sprachchat Umzug nach {JAIL_VOICE_CHANNEL}"]
        if action.text:
            lines.append(f"**Grund:** {action.text}")
    elif kind == "polymorph":
        lines = [f"**Schaf:** {who} für {action.minutes} Minuten", f"**Ändert:** Spitzname wird {SHEEP_NAME}"]
    elif kind == "murloc":
        lines = [f"**Murloc-Fluch:** {who} für {action.minutes} Minuten",
                 "**Ändert:** Nachrichten der Person erscheinen nur noch auf Murloc"]
    else:
        lines = [f"**Freilassen:** {who}", "**Ändert:** hebt Verlies, Schaf und Murloc-Fluch auf"]
    if who:
        lines.append(f"**Betroffen:** {who}")
    lines.append(f"-# {undo_note(kind)}")
    return "\n".join(lines)


async def plan_action(llm: LLM, text: str, targets: list, now: datetime) -> Action | None:
    result = await llm.complete(SYSTEM.format(now=now_text(now)), text, StewardPlan)
    evening = EVENING.search(text) is not None
    return build_action(result.parsed, targets, "everyone" in text.casefold(), now, evening)


def target_problem(member) -> str | None:
    if member.bot:
        return "An Bots vergreife ich mich nicht, Meister."
    if member.guild_permissions.administrator:
        return "Admins stehen über dem Gesetz. Das Verlies und das Schaf wirken bei ihnen nicht."
    return None


class Steward:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool
        # Muss bei jeder Nachricht schnell gehen, deshalb im Speicher statt per Datenbankabfrage.
        self.cursed: set[int] = set()

    async def load_cursed(self) -> None:
        async with self.pool.connection() as conn:
            rows = await (
                await conn.execute("SELECT user_id FROM timed_actions WHERE kind = 'murloc' AND NOT done")
            ).fetchall()
        self.cursed = {row[0] for row in rows}

    async def _schedule(self, kind: str, guild_id: int, channel_id: int | None, user_id: int | None,
                        payload: dict, due: datetime) -> int:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                """INSERT INTO timed_actions (kind, guild_id, channel_id, user_id, payload, due_at)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
                (kind, guild_id, channel_id, user_id, Jsonb(payload), due),
            )).fetchone()
        return row[0]

    async def execute(self, action: Action, guild: discord.Guild, source, now: datetime) -> tuple[str, dict | None]:
        """Führt aus und gibt Text und Umkehrung zurück. Ohne sinnvolle Umkehr ist sie None."""
        member = await self._member(guild, action.target_id) if action.target_id else None
        return await getattr(self, f"_do_{action.kind}")(action, guild, source, now, member)

    async def _member(self, guild: discord.Guild, user_id: int):
        member = guild.get_member(user_id)
        if member is not None:
            return member
        try:
            return await guild.fetch_member(user_id)
        except discord.NotFound:
            raise PlanError(f"<@{user_id}> ist nicht mehr auf dem Server, Meister. Es ist nichts passiert.") from None

    async def undo(self, inverse: dict, guild: discord.Guild) -> str:
        kind = inverse["kind"]
        if kind == "event":
            event = guild.get_scheduled_event(inverse["event_id"])
            if event is None:
                raise UndoError("Den Event gibt es nicht mehr, Meister.")
            await event.delete()
            return "Zurückgenommen. Der Event ist aus dem Kalender gelöscht."
        if kind in ("message", "poll"):
            channel = guild.get_channel_or_thread(inverse["channel_id"])
            try:
                message = await channel.fetch_message(inverse["message_id"]) if channel else None
            except discord.NotFound:
                message = None
            if message is None:
                raise UndoError("Die Nachricht ist schon weg, Meister.")
            if kind == "poll" and (message.poll is None or message.poll.is_finalized()):
                raise UndoError("Die Umfrage ist schon beendet, das lässt sich nicht mehr zurücknehmen.")
            await message.delete()
            return "Zurückgenommen. Die Umfrage ist gelöscht." if kind == "poll" else "Zurückgenommen. Die Ankündigung ist gelöscht."
        return await self._undo_timed(inverse["timed_action_id"], guild)

    async def _undo_timed(self, timed_action_id: int, guild: discord.Guild) -> str:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                "UPDATE timed_actions SET done = true WHERE id = %s AND NOT done RETURNING kind, user_id, payload",
                (timed_action_id,),
            )).fetchone()
        if row is None:
            raise UndoError("Das ist schon vorbei oder wurde schon aufgehoben, Meister.")
        kind, user_id, payload = row
        if kind == "reminder":
            return "Zurückgenommen. Die Erinnerung ist gestrichen."
        if kind == "murloc":
            self.cursed.discard(user_id)
        member = guild.get_member(user_id)
        if member:
            await self._undo(kind, payload, guild, member)
        return f"Zurückgenommen. <@{user_id}> ist wieder frei."

    def _channel(self, guild: discord.Guild, name: str):
        return discord.utils.get(guild.text_channels, name=name)

    async def _do_event(self, action: Action, guild, _source, _now, _member):
        event = await guild.create_scheduled_event(
            name=action.title,
            start_time=action.when,
            end_time=action.when + timedelta(hours=EVENT_HOURS),
            location=action.location or "Azeroth",
            description=action.text or discord.utils.MISSING,
            entity_type=discord.EntityType.external,
            privacy_level=discord.PrivacyLevel.guild_only,
        )
        return f"Job's done. Der Event **{action.title}** steht im Kalender.", {"kind": "event", "event_id": event.id}

    async def _do_poll(self, action: Action, _guild, source, _now, _member):
        poll = discord.Poll(question=action.title, duration=timedelta(hours=POLL_HOURS))
        for option in action.options:
            poll.add_answer(text=option)
        message = await source.send(poll=poll)
        inverse = {"kind": "poll", "channel_id": message.channel.id, "message_id": message.id}
        return "Job's done. Die Umfrage läuft 24 Stunden.", inverse

    async def _do_announce(self, action: Action, guild, _source, _now, _member):
        channel = self._channel(guild, action.channel)
        if channel is None:
            raise PlanError(f"Den Kanal {action.channel} finde ich nicht, Meister.")
        mentions = discord.AllowedMentions(everyone=action.ping)
        message = await channel.send(f"@everyone\n{action.text}" if action.ping else action.text, allowed_mentions=mentions)
        inverse = {"kind": "message", "channel_id": message.channel.id, "message_id": message.id}
        return f"Job's done. Steht in {channel.mention}.", inverse

    async def _do_reminder(self, action: Action, guild, source, _now, _member):
        channel = self._channel(guild, action.channel) if action.channel else source
        if channel is None:
            raise PlanError(f"Den Kanal {action.channel} finde ich nicht, Meister.")
        timed_id = await self._schedule("reminder", guild.id, channel.id, None, {"text": action.text}, action.when)
        return f"Wird gemacht, Meister. Ich erinnere am {format_when(action.when)}.", {"kind": "timed", "timed_action_id": timed_id}

    async def _do_jail(self, action: Action, guild, _source, now, member):
        problem = target_problem(member)
        if problem:
            raise PlanError(problem)
        role = discord.utils.get(guild.roles, name=JAIL_ROLE)
        if role is None:
            raise PlanError(f"Die Rolle {JAIL_ROLE} fehlt, Meister.")
        await member.add_roles(role, reason=f"Verlies: {action.text or 'ohne Grund'}")
        cell = discord.utils.get(guild.voice_channels, name=JAIL_VOICE_CHANNEL)
        if cell and member.voice and member.voice.channel:
            await member.move_to(cell, reason="Verlies")
        timed_id = await self._schedule("jail", guild.id, None, member.id, {}, now + timedelta(minutes=action.minutes))
        jail = self._channel(guild, JAIL_TEXT_CHANNEL)
        reason = f" Grund: {action.text}" if action.text else ""
        if jail:
            await jail.send(
                f"Die Wache schliesst hinter {member.mention} ab. {action.minutes} Minuten im Verlies.{reason}",
                allowed_mentions=discord.AllowedMentions(users=[member]),
            )
        return f"Job's done. {member.mention} sitzt {action.minutes} Minuten im Verlies.", {"kind": "timed", "timed_action_id": timed_id}

    async def _do_polymorph(self, action: Action, guild, _source, now, member):
        problem = target_problem(member)
        if problem:
            raise PlanError(problem)
        # Den alten Namen merken, Discord kennt ihn danach nicht mehr.
        timed_id = await self._schedule("polymorph", guild.id, None, member.id, {"nick": member.nick},
                                        now + timedelta(minutes=action.minutes))
        await member.edit(nick=SHEEP_NAME, reason="Polymorph")
        return f"Mäh. {member.mention} ist für {action.minutes} Minuten ein Schaf.", {"kind": "timed", "timed_action_id": timed_id}

    async def _do_murloc(self, action: Action, guild, _source, now, member):
        problem = target_problem(member)
        if problem:
            raise PlanError(problem)
        timed_id = await self._schedule("murloc", guild.id, None, member.id, {}, now + timedelta(minutes=action.minutes))
        self.cursed.add(member.id)
        return f"Mrglglgl! {member.mention} spricht {action.minutes} Minuten nur noch Murloc.", {"kind": "timed", "timed_action_id": timed_id}

    async def _do_release(self, action: Action, guild, _source, _now, member):
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(
                """UPDATE timed_actions SET done = true
                   WHERE guild_id = %s AND user_id = %s AND NOT done AND kind IN ('jail', 'polymorph', 'murloc')
                   RETURNING kind, payload""",
                (guild.id, member.id),
            )).fetchall()
        if not rows:
            return f"{member.mention} sitzt nirgends ein, Meister.", None
        for kind, payload in rows:
            await self._undo(kind, payload, guild, member)
        return f"{member.mention} ist wieder frei.", None

    async def _undo(self, kind: str, payload: dict, guild, member) -> None:
        if kind == "jail":
            role = discord.utils.get(guild.roles, name=JAIL_ROLE)
            if role:
                await member.remove_roles(role, reason="Verlies abgesessen")
        elif kind == "polymorph":
            await member.edit(nick=payload.get("nick"), reason="Polymorph vorbei")
        elif kind == "murloc":
            self.cursed.discard(member.id)

    async def run_due(self, client: discord.Client, now: datetime) -> None:
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(
                """SELECT id, kind, guild_id, channel_id, user_id, payload FROM timed_actions
                   WHERE NOT done AND due_at <= %s ORDER BY due_at""",
                (now,),
            )).fetchall()
        for row_id, kind, guild_id, channel_id, user_id, payload in rows:
            # Auch wenn die Person weg ist, darf der Fluch nicht bestehen bleiben.
            if kind == "murloc":
                self.cursed.discard(user_id)
            try:
                await self._finish(client, kind, guild_id, channel_id, user_id, payload)
            except discord.HTTPException:
                log.exception("Aufgabe %s konnte nicht beendet werden", row_id)
            # Auch nach einem Fehler erledigt, sonst versucht er es ewig. Wer gegangen ist, bleibt gegangen.
            async with self.pool.connection() as conn:
                await conn.execute("UPDATE timed_actions SET done = true WHERE id = %s", (row_id,))

    async def _finish(self, client, kind, guild_id, channel_id, user_id, payload) -> None:
        if kind == "reminder":
            channel = client.get_channel(channel_id)
            if channel:
                await channel.send(f"Erinnerung, Meister: {payload['text']}")
            return
        guild = client.get_guild(guild_id)
        member = guild.get_member(user_id) if guild else None
        if member:
            await self._undo(kind, payload, guild, member)

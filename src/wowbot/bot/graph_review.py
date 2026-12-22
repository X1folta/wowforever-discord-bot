"""Bericht und Freigabe eines Graph-Updates in Discord, dazu /datenstand (ADR-032, ADR-034).

Der Knopf hat keine Frist, anders als beim Verwalter. Entscheiden dürfen nur Admins.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import discord
import psycopg
from discord import app_commands

from wowbot.goldset import GoldsetResult, budget
from wowbot.graph_update import (
    GRAPH_TABLES,
    Status,
    TransitionError,
    apply_run,
    data_status,
    mark_reported,
    month_cost,
    pending_reports,
    record_goldset,
    reject_run,
    rollback_run,
    vacuum,
)

log = logging.getLogger(__name__)

TABLE_LABELS = {"kg_nodes": "Knoten", "kg_edges": "Kanten"}
STATUS_LABELS = {
    "running": "wird eingespielt", "held": "wartet auf Freigabe", "approved": "wird getauscht",
    "applied": "angewendet", "rejected": "abgelehnt", "rolled_back": "zurückgenommen", "failed": "fehlgeschlagen",
}
MONTH_LIMIT = "Monatsgrenze erreicht"


def _number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _percent(share: float) -> str:
    return f"{share * 100:.1f} %".replace(".", ",")


def _version(entry: dict | None) -> str:
    return (entry or {}).get("version", "keine")[:16]


def _versions(before: dict, after: dict) -> list[str]:
    lines = []
    for source in sorted(set(before) | set(after)):
        old, new = _version(before.get(source)), _version(after.get(source))
        lines.append(f"- {source}: {new} (unverändert)" if old == new else f"- {source}: {old} → {new}")
    return lines


def _goldset(goldset: dict | None) -> list[str]:
    if not goldset:
        return ["Goldset: nicht gelaufen"]
    lines = [f"Goldset (Graph-Fälle): {goldset['passed']}/{goldset['total']} bestanden, "
             f"Kosten {goldset['cost_usd']:.4f} USD"]
    if goldset.get("reason"):
        lines.append(f"- {goldset['reason']}")
    if goldset.get("regressions"):
        lines.append(f"- Rückschritt, auch in der Wiederholung gescheitert: {', '.join(goldset['regressions'])}")
    if goldset.get("retried"):
        lines.append(f"- Erst in der Wiederholung bestanden: {', '.join(goldset['retried'])}")
    if goldset.get("unconfirmed"):
        lines.append(f"- Gescheitert, Wiederholung wegen der Kostengrenze übersprungen: "
                     f"{', '.join(goldset['unconfirmed'])}")
    if goldset.get("skipped"):
        lines.append(f"- Übersprungen wegen der Kostengrenze: {', '.join(goldset['skipped'])}")
    return lines


def format_report(run: dict) -> str:
    counts = run.get("counts") or {}
    lines = [f"**Graph-Update #{run['id']}** `{run['dump']}`", "Quellen:"]
    lines += _versions(run.get("versions_before") or {}, run.get("versions_after") or {})
    lines.append("Graph:")
    tables = counts.get("tables") or {}
    for table, values in sorted(tables.items(), key=lambda item: GRAPH_TABLES.index(item[0])):
        label = TABLE_LABELS.get(table, table)
        line = f"- {label}: {_number(values['live'])} → {_number(values['next'])}"
        if "added" in values:
            line += f" (+{_number(values['added'])}, −{_number(values['removed'])}, ~{_number(values['changed'])})"
        lines.append(line)
    for table in counts.get("flagged") or []:
        share = counts["removed_share"][table]
        lines.append(f"⚠️ Mehr als 5 % gelöscht: {TABLE_LABELS.get(table, table)} ({_percent(share)})")
    facts = counts.get("facts") or {}
    if facts:
        lines.append(f"Fakten: {facts['nodes']} Knoten, {facts['edges']} Kanten, {facts['skipped']} ohne Ziel, "
                     f"{facts.get('without_owner', 0)} ohne Owner")
        if "unlinked" in facts:  # fehlt in Berichten von vor dem Zähler
            lines.append(f"Fakten ohne Bezug: {facts['unlinked']}")
    drift = counts.get("drift") or {}
    if drift:
        lines.append(f"Drift: {drift['changed']} geändert, {drift['missing']} fehlen, {drift['unchanged']} unverändert"
                     + (", offene Prüfaufgaben mit `/drift`" if drift["changed"] or drift["missing"] else ""))
    lines += _goldset(run.get("goldset"))
    text = "\n".join(lines)
    return text if len(text) <= 2000 else text[:1990] + "\n…"


def format_status(info: dict) -> str:
    applied, latest = info.get("applied"), info.get("latest")
    if applied is None and latest is None:
        return "Noch kein Graph-Update eingespielt."
    lines = ["**Datenstand**"]
    if applied is None:
        lines.append("Noch kein Graph-Update angewendet.")
    else:
        lines.append(f"Angewendet: Lauf #{applied['id']} am {applied['finished_at'][:10]}")
        for source, entry in sorted((applied.get("versions") or {}).items()):
            fetched = entry.get("fetched_at")
            lines.append(f"- {source}: {_version(entry)}" + (f", Abruf {fetched[:10]}" if fetched else ""))
    if latest is not None and (applied is None or latest["id"] != applied["id"]):
        lines.append(f"Letzter Lauf: #{latest['id']}, {STATUS_LABELS.get(latest['status'], latest['status'])}, "
                     f"gestartet {latest['started_at'][:10]}")
    lines.append(f"{info['open_drift']} offene Prüfaufgaben" + (" (`/drift`)" if info["open_drift"] else ""))
    return "\n".join(lines)


class UpdateStore:
    """Graph-Updates in der Datenbank. Die SQL-Funktionen sind synchron und laufen in einem Thread."""

    def __init__(self, database_url: str):
        self.database_url = database_url

    async def _run(self, function: Callable, *args):
        def work():
            with psycopg.connect(self.database_url, autocommit=True) as conn:
                return function(conn, *args)

        return await asyncio.to_thread(work)

    async def pending_reports(self) -> list[dict]:
        return await self._run(pending_reports)

    async def month_cost(self) -> float:
        return await self._run(month_cost)

    async def record_goldset(self, run_id: int, summary: dict, cost: float) -> None:
        await self._run(record_goldset, run_id, summary, cost)

    async def mark_reported(self, run_id: int) -> None:
        await self._run(mark_reported, run_id)

    async def status(self) -> dict:
        return await self._run(data_status)

    async def apply(self, run_id: int, admin_id: int) -> Status:
        def work(conn, run_id, admin_id):
            status = apply_run(conn, run_id, admin_id)
            if status is Status.APPLIED:
                vacuum(conn)
            return status

        return await self._run(work, run_id, admin_id)

    async def reject(self, run_id: int, admin_id: int) -> None:
        await self._run(reject_run, run_id, admin_id)

    async def rollback(self, run_id: int, admin_id: int) -> None:
        def work(conn, run_id, admin_id):
            rollback_run(conn, run_id, admin_id)
            vacuum(conn)

        await self._run(work, run_id, admin_id)


@dataclass
class Reply:
    text: str
    undo: bool = False
    ephemeral: bool = False


async def decide(store, verb: str, run_id: int, admin_id: int, is_admin: bool, name: str) -> Reply:
    if not is_admin:
        return Reply("Graph-Updates geben nur Admins frei.", ephemeral=True)
    try:
        if verb == "ok":
            if await store.apply(run_id, admin_id) is Status.FAILED:
                return Reply(f"Graph-Update #{run_id}: Tausch fehlgeschlagen, der alte Stand bleibt. Details in "
                             "`ingest_runs`.")
            return Reply(f"Graph-Update #{run_id}: Freigegeben von {name}, der neue Graph ist aktiv.", undo=True)
        if verb == "no":
            await store.reject(run_id, admin_id)
            return Reply(f"Graph-Update #{run_id}: Abgelehnt von {name}, der alte Stand bleibt.")
        await store.rollback(run_id, admin_id)
        return Reply(f"Graph-Update #{run_id}: Zurückgenommen von {name}, der vorherige Graph ist wieder aktiv.")
    except TransitionError:
        return Reply(f"Graph-Update #{run_id} ist schon entschieden, oder ein neuerer Lauf wurde angewendet.",
                     ephemeral=True)


DISCORD_LIMIT = 2000
CUT = "\n…\n"


def with_decision(original: str, decision: str, limit: int = DISCORD_LIMIT) -> str:
    """Hängt die Entscheidung an den Bericht. Zu lang: Mitte kürzen, Überschrift und letzte Entscheidungen bleiben."""
    suffix = f"\n\n**{decision}**"
    if len(original) + len(suffix) <= limit:
        return original + suffix
    room = limit - len(suffix) - len(CUT)
    head = room // 2
    return original[:head] + CUT + original[len(original) - (room - head):] + suffix


BUTTONS = {
    "ok": ("Freigeben", discord.ButtonStyle.success),
    "no": ("Ablehnen", discord.ButtonStyle.danger),
    "undo": ("Zurücknehmen", discord.ButtonStyle.secondary),
}


class UpdateButton(discord.ui.DynamicItem[discord.ui.Button], template=r"kgupdate:(?P<verb>ok|no|undo):(?P<run_id>[0-9]+)"):
    """Knopf mit Lauf-ID im custom_id, ohne Frist. Beim Start registriert, deshalb auch nach einem Neustart aktiv."""

    def __init__(self, verb: str, run_id: int):
        label, style = BUTTONS[verb]
        super().__init__(discord.ui.Button(label=label, style=style, custom_id=f"kgupdate:{verb}:{run_id}"))
        self.verb = verb
        self.run_id = run_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(match["verb"], int(match["run_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        try:
            reply = await decide(interaction.client.graph_updates, self.verb, self.run_id, interaction.user.id,
                                 bool(interaction.permissions.administrator), interaction.user.display_name)
        except Exception:
            log.exception("Klick auf %s für Graph-Update %s fehlgeschlagen", self.verb, self.run_id)
            reply = Reply("Das hat nicht geklappt, Details im Log.", ephemeral=True)
        if reply.ephemeral:
            await interaction.followup.send(reply.text, ephemeral=True)
            return
        original = interaction.message.content if interaction.message else ""
        await interaction.edit_original_response(
            content=with_decision(original, reply.text), view=buttons(self.run_id, "undo") if reply.undo else None,
            allowed_mentions=discord.AllowedMentions.none(),
        )


def buttons(run_id: int, *verbs: str) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    for verb in verbs or ("ok", "no"):
        view.add_item(UpdateButton(verb, run_id))
    return view


GoldsetRunner = Callable[[float], Awaitable[GoldsetResult]]


async def review_pending(store, goldset: GoldsetRunner, channel, *, run_usd: float, month_usd: float) -> None:
    """Prüft wartende Läufe mit dem Goldset innerhalb der Kostengrenzen und meldet sie mit Knöpfen."""
    for run in await store.pending_reports():
        if run.get("goldset") is None:
            limit = budget(run_usd, month_usd, await store.month_cost())
            if limit > 0:
                result = await goldset(limit)
                summary, cost = result.summary(), result.cost_usd
            else:
                summary, cost = {**GoldsetResult().summary(), "reason": MONTH_LIMIT}, 0.0
            await store.record_goldset(run["id"], summary, cost)
            run = {**run, "goldset": summary}
        await channel.send(format_report(run), view=buttons(run["id"]), allowed_mentions=discord.AllowedMentions.none())
        await store.mark_reported(run["id"])


def status_command(store) -> app_commands.Command:
    @app_commands.command(name="datenstand", description="Quellversionen, letztes Graph-Update und offene Prüfungen")
    @app_commands.guild_only()
    async def datenstand(interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            text = format_status(await store.status())
        except Exception:
            log.exception("Datenstand nicht lesbar")
            text = "Der Datenstand ist gerade nicht lesbar."
        await interaction.followup.send(text, ephemeral=True)

    return datenstand

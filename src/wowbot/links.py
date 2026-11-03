"""Verlinkt genannte Entitäten deterministisch, das Modell erzeugt nie selbst eine URL."""

import re
from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

from wowbot.retrieval import Hit

ENTITY_SQL = """
    SELECT kind, id, data FROM entities
    WHERE (kind, id) IN (SELECT * FROM unnest(%(kinds)s::text[], %(ids)s::bigint[]))
"""
LINK_SQL = """
    SELECT kind, entity_id, name_en, name_de, url, title FROM wiki_links
    WHERE url IS NOT NULL
      AND (kind, entity_id) IN (SELECT * FROM unnest(%(kinds)s::text[], %(ids)s::bigint[]))
"""


@dataclass(frozen=True)
class LinkTarget:
    kind: str
    id: int
    name_en: str
    name_de: str | None
    url: str
    title: str | None = None

    def label(self, lang: str) -> str:
        return (self.name_de if lang == "de" else None) or self.name_en


def _slot(values, index: int) -> list:
    return (values[index] if values and len(values) > index else None) or []


def references(kind: str, data: dict) -> set[tuple[str, int]]:
    refs: set[tuple[str, int]] = set()

    def add(target: str, ids) -> None:
        refs.update((target, i) for i in (ids or []) if i)

    if kind == "quest":
        started, finished, goals = data.get("startedBy"), data.get("finishedBy"), data.get("objectives")
        add("npc", _slot(started, 0))
        add("object", _slot(started, 1))
        add("item", _slot(started, 2))
        add("npc", _slot(finished, 0))
        add("object", _slot(finished, 1))
        add("npc", [o[0] for o in _slot(goals, 0) if o])
        add("object", [o[0] for o in _slot(goals, 1) if o])
        add("item", [o[0] for o in _slot(goals, 2) if o])
        add("quest", data.get("preQuestSingle"))
        add("quest", [data.get("nextQuestInChain")])
        if (data.get("zoneOrSort") or 0) > 0:
            refs.add(("zone", data["zoneOrSort"]))
    elif kind == "item":
        add("npc", data.get("npcDrops"))
        add("object", data.get("objectDrops"))
        add("npc", data.get("vendors"))
        add("quest", [data.get("startQuest")])
        add("quest", data.get("questRewards"))
    elif kind in ("npc", "object"):
        add("quest", data.get("questStarts"))
        add("quest", data.get("questEnds"))
        add("zone", [int(zone) for zone in (data.get("spawns") or {})])
    return refs


def _clean_url(url: str) -> str:
    # Klammern in der Adresse würden Discords Link-Syntax beenden.
    return url.replace("(", "%28").replace(")", "%29")


def prioritize(targets: list[LinkTarget], hits: list[Hit]) -> list[LinkTarget]:
    # Bei gleichem Namen gewinnt die wichtigste genutzte Quelle, nicht die Abfragereihenfolge.
    rank = {(hit.kind, hit.id): index for index, hit in reversed(list(enumerate(hits)))}
    return sorted(targets, key=lambda t: (rank.get((t.kind, t.id), len(hits)), t.kind, t.id))


def apply_links(text: str, targets: list[LinkTarget], lang: str) -> str:
    urls: dict[str, str] = {}
    for target in targets:
        for name in (target.label(lang), target.name_en):
            urls.setdefault(name, target.url)
    if not urls:
        return text
    pattern = re.compile(
        r"(?<!\w)(" + "|".join(re.escape(n) for n in sorted(urls, key=len, reverse=True)) + r")(?!\w)"
    )
    seen: set[str] = set()

    def replace(match: re.Match) -> str:
        name = match.group(1)
        # Nur die erste Nennung, sonst wird der Text unlesbar.
        if name in seen:
            return name
        seen.add(name)
        return f"[{name}](<{_clean_url(urls[name])}>)"

    return pattern.sub(replace, text)


def format_wiki_list(targets: list[LinkTarget], lang: str) -> str:
    return ", ".join(f"[{t.label(lang)}](<{_clean_url(t.url)}>)" for t in targets)


class LinkResolver:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def resolve(self, hits: list[Hit]) -> list[LinkTarget]:
        refs = {(hit.kind, hit.id) for hit in hits}
        for hit in hits:
            refs |= references(hit.kind, hit.data)

        async with self.pool.connection() as conn:
            # Eine Ebene weiter, z.B. vom Startgegenstand zu dem NPC, der ihn fallen lässt.
            first = [ref for ref in refs if ref[0] != "zone"]
            rows = await (
                await conn.execute(
                    ENTITY_SQL, {"kinds": [k for k, _ in first], "ids": [i for _, i in first]}
                )
            ).fetchall()
            for kind, entity_id, data in rows:
                refs |= references(kind, data)

            ordered = list(refs)
            rows = await (
                await conn.execute(
                    LINK_SQL, {"kinds": [k for k, _ in ordered], "ids": [i for _, i in ordered]}
                )
            ).fetchall()
        return [LinkTarget(*row) for row in rows]

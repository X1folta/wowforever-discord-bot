"""Quest-Karten direkt aus den Daten, das Modell kann hier nichts dazuerfinden."""

from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

from wowbot.retrieval import Hit

NAMES_SQL = """
    SELECT t.kind, t.id, e.name_en, e.name_de, w.url, w.name_en
    FROM unnest(%(kinds)s::text[], %(ids)s::bigint[]) AS t(kind, id)
    LEFT JOIN entities e ON e.kind = t.kind AND e.id = t.id
    LEFT JOIN wiki_links w ON w.kind = t.kind AND w.entity_id = t.id
"""
LABELS = {
    "de": {
        "start": "Start", "end": "Abgabe", "level": "Stufe", "from": "ab", "zone": "Zone",
        "experience": "Erfahrung", "reputation": "Reputation", "rewards": "Belohnung",
        "money": "Geld", "data": "Spieldaten: QuestieDB", "xp_note": "Erfahrung aus Classic-Daten, in Forever evtl. anders",
        "rep_note": "Reputation laut QuestieDB, nicht bestätigt",
        "wiki": "Teilweise aus Classic-Seiten im Warcraft Wiki (CC BY-SA 4.0)",
    },
    "en": {
        "start": "Start", "end": "Turn in", "level": "Level", "from": "from", "zone": "Zone",
        "experience": "Experience", "reputation": "Reputation", "rewards": "Rewards",
        "money": "Money", "data": "Game data: QuestieDB", "xp_note": "Experience from Classic data, may differ in Forever",
        "rep_note": "Reputation per QuestieDB, unconfirmed",
        "wiki": "Partly from Classic pages on Warcraft Wiki (CC BY-SA 4.0)",
    },
}


@dataclass(frozen=True)
class QuestCard:
    title: str
    url: str | None
    fields: list[tuple[str, str]]
    footer: str


def format_money(copper: int, lang: str) -> str:
    gold, rest = divmod(copper, 10000)
    silver, copper_rest = divmod(rest, 100)
    units = ("g", "s", "c") if lang == "en" else ("G", "S", "K")
    parts = [f"{value}{unit}" for value, unit in zip((gold, silver, copper_rest), units) if value]
    return " ".join(parts) or f"0{units[2]}"


def effective_facts(facts: dict) -> dict:
    # Classic-Seiten im Wiki stehen vor QuestieDB, weil die Werte teils abweichen.
    wiki = facts.get("wiki", {})
    return {
        "experience": wiki.get("experience", facts.get("experience")),
        "experience_from_wiki": "experience" in wiki,
        "reputation": wiki.get("reputation", facts.get("reputation")),
        "reputation_from_wiki": "reputation" in wiki,
        "money_copper": wiki.get("money_copper"),
    }


def format_reputation(reputation: list[dict] | None) -> str | None:
    if not reputation:
        return None
    return ", ".join(f"{entry['value']:+d} {entry['faction']}" for entry in reputation)


def facts_text(hit: Hit, lang: str) -> str:
    """Die gleichen Fakten für das Modell, damit Text und Karte nicht auseinanderlaufen."""
    if hit.kind != "quest":
        return ""
    labels = LABELS[lang]
    facts = effective_facts(hit.facts)
    lines = []
    if facts["experience"]:
        lines.append(f"{labels['experience']}: {facts['experience']}")
    reputation = format_reputation(facts["reputation"])
    if reputation:
        lines.append(f"{labels['reputation']}: {reputation}")
    if facts["money_copper"]:
        lines.append(f"{labels['money']}: {format_money(facts['money_copper'], lang)}")
    return "\n".join(lines)


def _level(data: dict, lang: str) -> str | None:
    level, required = data.get("questLevel"), data.get("requiredLevel")
    if not level:
        return None
    return f"{level} ({LABELS[lang]['from']} {required})" if required else str(level)


def _slot(values, index: int) -> list:
    return (values[index] if values and len(values) > index else None) or []


def _footer(facts: dict, lang: str) -> str:
    labels = LABELS[lang]
    notes = [labels["data"]]
    if facts["experience"] and not facts["experience_from_wiki"]:
        notes.append(labels["xp_note"])
    if facts["reputation"] and not facts["reputation_from_wiki"]:
        notes.append(labels["rep_note"])
    if facts["experience_from_wiki"] or facts["reputation_from_wiki"] or facts["money_copper"]:
        notes.append(labels["wiki"])
    return ". ".join(notes)


class CardBuilder:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def build(self, hit: Hit, lang: str) -> QuestCard:
        data, labels = hit.data, LABELS[lang]
        started, finished = data.get("startedBy"), data.get("finishedBy")
        groups = {
            "start": [("npc", i) for i in _slot(started, 0)]
            + [("object", i) for i in _slot(started, 1)]
            + [("item", i) for i in _slot(started, 2)],
            "end": [("npc", i) for i in _slot(finished, 0)] + [("object", i) for i in _slot(finished, 1)],
            "rewards": [("item", i) for i in hit.facts.get("reward_items", [])],
        }
        zone_id = data.get("zoneOrSort") or 0
        refs = [ref for refs in groups.values() for ref in refs] + [("quest", hit.id)]
        if zone_id > 0:
            refs.append(("zone", zone_id))

        async with self.pool.connection() as conn:
            rows = await (
                await conn.execute(
                    NAMES_SQL, {"kinds": [k for k, _ in refs], "ids": [i for _, i in refs]}
                )
            ).fetchall()
        entries = {(row[0], row[1]): row for row in rows}

        def render(ref: tuple[str, int]) -> str | None:
            row = entries.get(ref)
            if not row:
                return None
            name = (row[3] if lang == "de" else None) or row[2] or row[5]
            if not name:
                return None
            if row[4]:
                url = row[4].replace("(", "%28").replace(")", "%29")
                return f"[{name}]({url})"
            return name

        def joined(key: str) -> str | None:
            parts = [text for text in map(render, groups[key]) if text]
            return ", ".join(parts) or None

        facts = effective_facts(hit.facts)
        rewards = [joined("rewards")]
        if facts["money_copper"]:
            rewards.append(format_money(facts["money_copper"], lang))
        fields = [
            (labels["start"], joined("start")),
            (labels["end"], joined("end")),
            (labels["level"], _level(data, lang)),
            (labels["zone"], render(("zone", zone_id)) if zone_id > 0 else None),
            (labels["experience"], str(facts["experience"]) if facts["experience"] else None),
            (labels["reputation"], format_reputation(facts["reputation"])),
            (labels["rewards"], ", ".join(r for r in rewards if r) or None),
        ]
        quest_row = entries.get(("quest", hit.id))
        return QuestCard(
            title=(hit.name_de if lang == "de" else None) or hit.name_en,
            url=quest_row[4] if quest_row else None,
            fields=[(label, value) for label, value in fields if value],
            footer=_footer(facts, lang),
        )

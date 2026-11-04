"""Quest-Karten direkt aus den Daten, das Modell kann hier nichts dazuerfinden."""

from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

from wowbot.provenance import OTHER_VERSION_LINK, STATUS_TEXT, is_forever_page, source_status
from wowbot.retrieval import Hit

NAMES_SQL = """
    SELECT t.kind, t.id, e.name_en, e.name_de, w.url, z.name, w.title
    FROM unnest(%(kinds)s::text[], %(ids)s::bigint[]) AS t(kind, id)
    LEFT JOIN entities e ON e.kind = t.kind AND e.id = t.id
    LEFT JOIN wiki_links w ON w.kind = t.kind AND w.entity_id = t.id
    LEFT JOIN zones z ON t.kind = 'zone' AND z.id = t.id
"""
LABELS = {
    "de": {
        "start": "Start", "end": "Abgabe", "level": "Stufe", "from": "ab", "zone": "Zone",
        "experience": "Erfahrung", "reputation": "Reputation", "rewards": "Belohnung",
        "money": "Geld", "xp_note": "Erfahrung aus Classic-Daten, in Forever evtl. anders",
        "rep_note": "Reputation laut QuestieDB, nicht bestätigt",
        "conflict": "QuestieDB und Wiki widersprechen sich, der Wiki-Wert kann aus einer späteren Version stammen",
        "wiki": "Teilweise aus dem Warcraft Wiki (CC BY-SA 4.0)",
    },
    "en": {
        "start": "Start", "end": "Turn in", "level": "Level", "from": "from", "zone": "Zone",
        "experience": "Experience", "reputation": "Reputation", "rewards": "Rewards",
        "money": "Money", "xp_note": "Experience from Classic data, may differ in Forever",
        "rep_note": "Reputation per QuestieDB, unconfirmed",
        "conflict": "QuestieDB and the wiki disagree, the wiki value may come from a later version",
        "wiki": "Partly from Warcraft Wiki (CC BY-SA 4.0)",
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


def _conflict(primary, wiki):
    return wiki if primary is not None and wiki is not None and primary != wiki else None


def effective_facts(facts: dict) -> dict:
    # QuestieDB führt Classic-Werte, Wiki-Seiten zeigen teils spätere Versionen.
    # Das Wiki füllt nur Lücken, ein Widerspruch wird angezeigt statt still entschieden.
    wiki = facts.get("wiki", {})
    experience, reputation = facts.get("experience"), facts.get("reputation")
    return {
        "experience": experience if experience is not None else wiki.get("experience"),
        "experience_from_wiki": experience is None and "experience" in wiki,
        "experience_conflict": _conflict(experience, wiki.get("experience")),
        "reputation": reputation if reputation is not None else wiki.get("reputation"),
        "reputation_from_wiki": reputation is None and "reputation" in wiki,
        "reputation_conflict": _conflict(reputation, wiki.get("reputation")),
        "money_copper": wiki.get("money_copper"),
    }


def format_experience(facts: dict) -> str | None:
    if not facts["experience"]:
        return None
    conflict = facts["experience_conflict"]
    return f"{facts['experience']} (Wiki: {conflict})" if conflict else str(facts["experience"])


def format_reputation(reputation: list[dict] | None) -> str | None:
    if not reputation:
        return None
    # Forever-Quests haben teils halbe Werte wie 12.5.
    return ", ".join(f"{entry['value']:+g} {entry['faction']}" for entry in reputation)


def format_reputation_with_conflict(facts: dict) -> str | None:
    text = format_reputation(facts["reputation"])
    conflict = format_reputation(facts["reputation_conflict"])
    return f"{text} (Wiki: {conflict})" if text and conflict else text


def facts_text(hit: Hit, lang: str) -> str:
    """Die gleichen Fakten für das Modell, damit Text und Karte nicht auseinanderlaufen."""
    if hit.kind != "quest":
        return ""
    labels = LABELS[lang]
    facts = effective_facts(hit.facts)
    lines = []
    experience = format_experience(facts)
    if experience:
        lines.append(f"{labels['experience']}: {experience}")
    reputation = format_reputation_with_conflict(facts)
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


def _footer(facts: dict, lang: str, is_new: bool, wiki_title: str | None) -> str:
    labels = LABELS[lang]
    notes = [STATUS_TEXT[source_status(is_new, wiki_title)][lang].rstrip(".")]
    if wiki_title and not is_forever_page(wiki_title):
        notes.append(OTHER_VERSION_LINK[lang].rstrip("."))
    if facts["experience"] and not facts["experience_from_wiki"]:
        notes.append(labels["xp_note"])
    if facts["reputation"] and not facts["reputation_from_wiki"]:
        notes.append(labels["rep_note"])
    has_conflict = facts["experience_conflict"] is not None or facts["reputation_conflict"] is not None
    if has_conflict:
        notes.append(labels["conflict"])
    if has_conflict or facts["experience_from_wiki"] or facts["reputation_from_wiki"] or facts["money_copper"]:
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
            # Bei Zonen kommt der Name aus der eigenen Tabelle, auch ohne Wiki-Seite.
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
            (labels["experience"], format_experience(facts)),
            (labels["reputation"], format_reputation_with_conflict(facts)),
            (labels["rewards"], ", ".join(r for r in rewards if r) or None),
        ]
        quest_row = entries.get(("quest", hit.id))
        return QuestCard(
            title=(hit.name_de if lang == "de" else None) or hit.name_en,
            url=quest_row[4] if quest_row else None,
            fields=[(label, value) for label, value in fields if value],
            footer=_footer(facts, lang, bool(data.get("is_new")), quest_row[6] if quest_row else None),
        )

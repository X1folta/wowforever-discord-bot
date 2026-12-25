"""LLM-Aufrufe hinter einer kleinen Schnittstelle, damit lokale Modelle später passen."""

from dataclasses import dataclass
from typing import Literal, Protocol, TypeVar

import anthropic
from pydantic import BaseModel, Field

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class GraphQuery(BaseModel):
    """Festes Abfragemuster im Wissensgraphen. Der Code prüft alle Werte, bevor etwas ausgeführt wird."""

    pattern: Literal["entity_details", "quest_chain", "material_sources", "item_sources", "zone_quests",
                     "compare_to_family", "instance_gear"]
    entity: str = Field(default="", description="Name der Quest, des NPCs, Items oder Rezepts genau wie geschrieben")
    entity_type: Literal["any", "npc", "quest", "item", "spell", "object"] = "any"
    level_min: int | None = Field(default=None, description="Nur zone_quests: niedrigste Queststufe")
    level_max: int | None = Field(default=None, description="Nur zone_quests: höchste Queststufe")
    reward: Literal["any", "item"] = Field(default="any", description="Nur zone_quests: item für Gegenstandsbelohnung")
    max_depth: int = Field(default=15, description="Nur quest_chain: höchstens 15 Schritte")
    faction: Literal["any", "alliance", "horde"] = Field(
        default="any",
        description="Nur material_sources und item_sources: Fraktion, wenn die Frage Allianz oder Horde nennt")
    player_class: Literal["any", "warrior", "paladin", "hunter", "rogue", "priest", "shaman", "mage", "warlock",
                          "druid"] = Field(default="any", description="Nur instance_gear: Klasse aus der Frage")
    player_level: int | None = Field(default=None, description="Nur instance_gear: Stufe des Charakters, sonst leer")
    slot: Literal["any", "head", "neck", "shoulder", "back", "chest", "wrist", "hands", "waist", "legs", "feet",
                  "finger", "trinket", "shield"] = Field(default="any", description="Nur instance_gear: gefragter Slot")


class QuestionAnalysis(BaseModel):
    language: Literal["de", "en"] = Field(description="Sprache der Frage, im Zweifel en")
    route: Literal["search", "sql", "both", "graph"] = Field(
        description="sql für Zählen, Filtern, Listen, Rangfolgen, Zufall; search für Einzelheiten zu "
        "genannten Dingen; both wenn beides nötig ist; graph für die im Prompt genannten Fragen über mehrere Schritte"
    )
    search_queries: list[str] = Field(
        description="Ein bis drei Suchanfragen auf Englisch und Deutsch, mit vollständigen Namen"
    )
    places: list[str] = Field(
        default_factory=list,
        description="Orte, auf die sich die Frage bezieht, genau wie geschrieben und nicht übersetzt",
    )
    graph: GraphQuery | None = Field(default=None, description="Nur bei route graph")


class SqlPlan(BaseModel):
    sql: str = Field(description="Genau ein SELECT für PostgreSQL, ohne Semikolon")


class GeneratedAnswer(BaseModel):
    answerable: bool = Field(description="Nur true, wenn der Kontext die Frage beantwortet")
    answer: str = Field(description="Antwort in der geforderten Sprache, höchstens 1200 Zeichen")
    source_ids: list[str] = Field(description="IDs der genutzten Quellen, z.B. quest:123")
    item_ids: list[str] = Field(
        default_factory=list,
        description="Gegenstände, die die Antwort nennt, in ihrer Reihenfolge, höchstens 10: id aus dem "
        "Graph-Ergebnis, item_id aus sql:result oder eine Quellen-ID, immer als item:<Zahl>. Die Karten dazu "
        "baut das System",
    )
    missing: str = Field(
        default="",
        description="Wenn nicht beantwortbar: ein kurzer Satz in der Antwortsprache, was in den Daten "
        "fehlt. Nenne sie meine Daten oder my data, nie Kontext",
    )
    confidence: Literal["high", "low"] = Field(
        default="high",
        description="low, wenn die Quellen die Antwort nur teilweise, widersprüchlich oder nicht für Forever belegen",
    )
    uncertain_about: str = Field(
        default="",
        description="Nur bei low: ein kurzer Satz in der Antwortsprache, was unsicher ist und warum",
    )


class FollowUp(BaseModel):
    is_question: bool = Field(description="Ob die Nachricht eine Frage oder Bitte an den Bot ist")
    question: str = Field(default="", description="Die eigenständige Frage in der Sprache der Nachricht")
    from_previous: bool = Field(
        default=False,
        description="Ob die Frage nur nach etwas fragt, das schon im Ergebnis der letzten Antwort steht, "
                    "etwa Rang, Wert oder Reihenfolge eines dort genannten Eintrags")


class Haiku(BaseModel):
    text: str = Field(description="Das Haiku, genau drei Zeilen, ohne Überschrift")


class StewardPlan(BaseModel):
    action: Literal["event", "poll", "announce", "reminder", "jail", "release", "polymorph", "murloc", "none"]
    title: str = Field(default="", description="Name des Events oder Frage der Umfrage")
    when: str = Field(default="", description="Ortszeit als YYYY-MM-DDTHH:MM, leer wenn nicht genannt")
    location: str = Field(default="", description="Ort des Events")
    text: str = Field(default="", description="Ankündigung, Erinnerung, Beschreibung oder Haftgrund")
    options: list[str] = Field(default_factory=list, description="Antworten der Umfrage")
    minutes: int = Field(default=0, description="Dauer in Minuten, 0 wenn nicht genannt")
    channel: str = Field(default="", description="Kanalname ohne #, nur wenn ausdrücklich genannt")


@dataclass(frozen=True)
class Completion:
    parsed: BaseModel
    input_tokens: int
    output_tokens: int


class LLM(Protocol):
    async def complete(self, system: str, user: str, schema: type[SchemaT]) -> Completion: ...


class AnthropicLLM:
    def __init__(self, api_key: str, model: str):
        # Wiederholungen macht agent_runs.MeteredLLM, damit jeder Fehlversuch im Protokoll landet.
        self.client = anthropic.AsyncAnthropic(api_key=api_key, timeout=60.0, max_retries=0)
        self.model = model

    async def complete(self, system: str, user: str, schema: type[SchemaT]) -> Completion:
        response = await self.client.messages.parse(
            model=self.model,
            max_tokens=2048,
            thinking={"type": "disabled"},
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=schema,
        )
        if response.parsed_output is None:
            raise ValueError(f"Keine strukturierte Antwort, stop_reason={response.stop_reason}")
        return Completion(
            response.parsed_output, response.usage.input_tokens, response.usage.output_tokens
        )

import asyncio
import re
from collections import Counter
from typing import get_args

import pytest

from test_graph import FakeCarder, FakeCorrections, FakeLinker, FakePlaces, FakeSearcher, FakeSql, hit

from wowbot.graph import (ANALYZE_SYSTEM, GRAPH_HEADER, GRAPH_SOURCE, REFUSALS, SQL_SOURCE, build_graph, graph_cited,
                          run_trace)
from wowbot.bot.item_view import card_text
from wowbot.item_cards import ItemCard
from wowbot.kg_queries import PATTERNS, GraphResult, InvalidGraphQuery
from wowbot.llm import Completion, GeneratedAnswer, GraphQuery, QuestionAnalysis, SqlPlan
from wowbot.places import PlaceMatch

RAKSHIRI = GraphQuery(pattern="compare_to_family", entity="Rak'shiri", entity_type="npc")


class GraphLLM:
    def __init__(self, route="graph", graph=RAKSHIRI, ids=(GRAPH_SOURCE,), places=(), language="de", item_ids=(),
                 answer="Rak'shiri greift alle **1,5 s** an."):
        self.route, self.graph, self.ids, self.places, self.language = route, graph, list(ids), list(places), language
        self.item_ids, self.answer = list(item_ids), answer
        self.prompts = []

    async def complete(self, system, user, schema):
        self.prompts.append(user)
        if schema is QuestionAnalysis:
            return Completion(QuestionAnalysis(language=self.language, route=self.route, search_queries=["q"],
                                               places=self.places, graph=self.graph), 10, 1)
        if schema is SqlPlan:
            return Completion(SqlPlan(sql="SELECT 1"), 1, 1)
        return Completion(GeneratedAnswer(answerable=True, answer=self.answer, source_ids=self.ids,
                                          item_ids=self.item_ids), 100, 20)


class FakeKg:
    def __init__(self, result=None, error=None):
        self.result = result or GraphResult(
            "compare_to_family", {"pet": {"id": "npc:10200", "stats": {"attack_speed_s": 1.5}}},
            Counter({"cmangos": 5, "questie": 2}), {"classic", "wild_family"})
        self.error = error
        self.calls = []

    async def run(self, query, zones):
        self.calls.append((query, zones))
        if self.error:
            raise self.error
        return self.result


class CountingSearcher(FakeSearcher):
    def __init__(self, hits):
        super().__init__(hits)
        self.searched = 0

    async def search(self, queries, lang, top_k):
        self.searched += 1
        return self.hits


class FakeItemCards:
    """Steht für die Datenbank: Karteninhalte kommen nur von hier, nie aus dem Antworttext."""

    def __init__(self):
        self.calls = []

    async def build(self, ids, lang, entries):
        self.calls.append((ids, lang, entries))
        return [ItemCard(id=i, name=f"DB {i}", quality="rare", slot="wrist", armor_type="plate", weapon_type=None,
                         item_level=57, required_level=52) for i in ids]


def run(llm, kg, hits=(), sql=None, places=(), item_cards=None, question="Welche Werte hat Rak'shiri?", **start):
    searcher = CountingSearcher(list(hits))
    graph = build_graph(llm, searcher, FakeLinker(), FakeCarder(), sql or FakeSql([]), FakePlaces(places),
                        FakeCorrections(), 8, kg=kg, item_cards=item_cards)
    return asyncio.run(graph.ainvoke({"question": question, **start})), searcher


def test_graph_route_chosen_for_multi_hop():
    kg, sql = FakeKg(), FakeSql([])
    result, searcher = run(GraphLLM(), kg, sql=sql)
    assert kg.calls == [(RAKSHIRI, [])]
    assert result["answered"] and "1,5 s" in result["answer"]
    assert searcher.searched == 0 and sql.received == []
    assert result["sources"] == [{"kind": "graph", "pattern": "compare_to_family",
                                  "edge_sources": {"cmangos": 5, "questie": 2}}]


def test_graph_result_reaches_the_model_as_data():
    llm = GraphLLM()
    run(llm, FakeKg())
    context = llm.prompts[1]
    assert f'<source id="{GRAPH_SOURCE}">' in context and '"attack_speed_s": 1.5' in context
    assert "compare_to_family" in context


def test_graph_answer_cites_edge_sources():
    result, _ = run(GraphLLM(), FakeKg())
    answer = result["answer"]
    assert "CMaNGOS (5), QuestieDB (2)" in answer
    assert "wilder Tiere derselben Familie" in answer
    assert "CMaNGOS-Datenbank (GPL-3.0) für Classic" in answer


def test_graph_answer_in_english_cites_sources_in_english():
    result, _ = run(GraphLLM(language="en"), FakeKg())
    assert "edges from CMaNGOS (5), QuestieDB (2)" in result["answer"]
    assert "wild animals of the same family" in result["answer"]


def test_trace_keeps_graph_query_and_status():
    result, _ = run(GraphLLM(), FakeKg())
    trace = run_trace(result)
    assert trace["route"] == "graph" and trace["sql"] == []
    assert trace["graph"]["query"]["pattern"] == "compare_to_family"
    assert trace["graph"]["query"]["entity"] == "Rak'shiri"
    assert trace["graph"]["status"] == "ok" and trace["graph"]["detail"] is None


def test_trace_marks_empty_and_rejected_graph_results():
    empty, _ = run(GraphLLM(ids=("quest:2",)), FakeKg(result=GraphResult("item_sources", {"found": False})),
                   hits=[hit()])
    assert run_trace(empty)["graph"]["status"] == "leer"
    rejected, _ = run(GraphLLM(ids=("quest:2",)), FakeKg(error=InvalidGraphQuery("Kein Name angegeben")),
                      hits=[hit()])
    assert run_trace(rejected)["graph"] == {"query": RAKSHIRI.model_dump(), "status": "abgelehnt",
                                            "detail": "Kein Name angegeben"}


def test_invalid_graph_params_fall_back_to_search():
    kg = FakeKg(error=InvalidGraphQuery("Unbekannte Entität"))
    result, searcher = run(GraphLLM(ids=("quest:2",)), kg, hits=[hit()])
    assert searcher.searched == 1 and result["answered"]
    assert all(source["kind"] != "graph" for source in result["sources"])


def test_empty_graph_result_falls_back_to_search():
    kg = FakeKg(result=GraphResult("material_sources", {"found": False}))
    _, searcher = run(GraphLLM(ids=("quest:2",)), kg, hits=[hit()])
    assert searcher.searched == 1


def test_graph_route_without_pattern_searches():
    kg = FakeKg()
    _, searcher = run(GraphLLM(graph=None, ids=("quest:2",)), kg, hits=[hit()])
    assert kg.calls == [] and searcher.searched == 1


def test_graph_without_runner_searches():
    llm = GraphLLM(ids=("quest:2",))
    graph = build_graph(llm, FakeSearcher([hit()]), FakeLinker(), FakeCarder(), FakeSql([]), FakePlaces(),
                        FakeCorrections(), 8)
    assert asyncio.run(graph.ainvoke({"question": "x"}))["answered"]


def test_zone_pattern_gets_only_resolved_zones():
    query = GraphQuery(pattern="zone_quests", level_min=20, level_max=25)
    kg = FakeKg(result=GraphResult("zone_quests", {"quests": [{"id": "quest:1"}]}, Counter({"questie": 1})))
    run(GraphLLM(graph=query, places=["Eschental"]), kg, places=[PlaceMatch("Eschental", "Ashenvale")])
    assert kg.calls == [(query, ["Ashenvale"])]


@pytest.mark.parametrize("query", [GraphQuery(pattern="zone_quests"),
                                   GraphQuery(pattern="instance_gear", player_class="warrior")])
def test_unknown_place_on_zone_pattern_refuses_without_graph(query):
    kg = FakeKg()
    result, _ = run(GraphLLM(graph=query, places=["Nirgendwo"]), kg)
    assert kg.calls == [] and not result["answered"] and "Nirgendwo" in result["answer"]


def test_gear_header_keeps_details_in_the_cards():
    header = " ".join(GRAPH_HEADER["instance_gear"].split())
    assert "einem Itemnamen, beim Haupttyp bis zu drei, lass keine Gruppe aus" in header and "item_ids" in header
    assert "zeigen die Karten darunter, wiederhole sie nicht" in header
    assert "below_min_chance ergänzt das System unter den Karten" in header and "nenne keine" in header


@pytest.mark.parametrize("query", [GraphQuery(pattern="zone_quests"),
                                   GraphQuery(pattern="instance_gear", player_class="warrior", slot="trinket")])
def test_zone_pattern_without_place_falls_back_to_sql(query):
    kg, sql = FakeKg(), FakeSql([[{"item_id": 1, "name_en": "Ring"}]])
    llm = GraphLLM(graph=query, ids=("sql:result",), answer="**Ring**")
    result, _ = run(llm, kg, sql=sql)
    assert kg.calls == [] and sql.received == ["SELECT 1"]
    assert result["route"] == "sql" and result["graph_query"] is None and result["answered"]


def test_sql_citation_without_sql_run_counts_as_graph_result():
    result, _ = run(GraphLLM(ids=("sql:result",)), FakeKg())
    assert result["answered"] and result["sources"][0]["kind"] == "graph"
    # Lief SQL, bleibt sql:result das SQL-Ergebnis und das Graph-Ergebnis gilt nicht als zitiert.
    query = GraphQuery(pattern="zone_quests")
    result, _ = run(GraphLLM(graph=query, ids=("sql:result",), answer="**Ring**"), FakeKg(),
                    sql=FakeSql([[{"item_id": 1, "name_en": "Ring"}]]))
    assert result["route"] == "sql" and all(source["kind"] != "graph" for source in result["sources"])


@pytest.mark.parametrize(("cited", "has_graph", "sql_attempted", "expected"), [
    ([SQL_SOURCE], True, False, True),
    ([GRAPH_SOURCE], True, True, True),
    ([SQL_SOURCE], True, True, False),
    ([SQL_SOURCE], False, False, False),
    ([GRAPH_SOURCE], False, False, False),
    ([], True, False, False),
])
def test_sql_citation_counts_as_graph_only_without_sql_and_with_a_graph_result(cited, has_graph, sql_attempted,
                                                                              expected):
    assert graph_cited(cited, has_graph, sql_attempted) is expected


def test_uncited_graph_result_is_a_refusal():
    result, _ = run(GraphLLM(ids=()), FakeKg())
    assert not result["answered"] and result["answer"].startswith(REFUSALS["de"])


def test_every_pattern_has_runner_and_header():
    patterns = set(get_args(GraphQuery.model_fields["pattern"].annotation))
    assert patterns == set(PATTERNS) == set(GRAPH_HEADER)


def test_analyze_prompt_describes_every_pattern():
    # Ein Muster, das der Prompt nicht nennt, wählt das Modell nie. instance_gear fehlt dort mit Absicht.
    for pattern in get_args(GraphQuery.model_fields["pattern"].annotation):
        if pattern == "instance_gear":
            assert not re.search(rf"^  {pattern}:", ANALYZE_SYSTEM, re.MULTILINE)
            continue
        assert re.search(rf"^  {pattern}: \S", ANALYZE_SYSTEM, re.MULTILINE), pattern


def test_analyze_prompt_sets_faction_for_both_material_patterns():
    line = next(line for line in ANALYZE_SYSTEM.splitlines() if "faction" in line)
    assert "item_sources" in line and "material_sources" in line
    assert "item_sources" in GraphQuery.model_fields["faction"].description


def _pattern_text(pattern):
    # Beschreibung eines Musters im Prompt, bis zum nächsten Muster oder zur Regel für entity.
    match = re.search(rf"^  {pattern}: (.*?)(?=^  [a-z_]+: |^  Trage |^\S)", ANALYZE_SYSTEM, re.MULTILINE | re.DOTALL)
    return " ".join(match.group(1).split())


def test_compare_to_family_needs_no_pet_keyword():
    text = _pattern_text("compare_to_family")
    assert "auch ohne das Wort Pet" in text and "Angriffstempo" in text
    assert "Jäger-Pet" not in text


def test_compare_to_family_needs_a_name():
    text = _pattern_text("compare_to_family")
    assert "mit Namen genannten" in text and "Ohne Namen" in text and "bleibt sql" in text


def test_compare_header_names_the_family_and_the_rank_in_words():
    header = GRAPH_HEADER["compare_to_family"]
    assert "Familiennamen" in header and "Katzen ähnlicher Stufe" in header and "nie Gegner" in header
    assert "rank ist normal, elite, rare, rare_elite oder boss" in header


def test_non_pet_npc_on_compare_falls_back_to_search():
    # Ohne das Wort Pet trifft das Muster auch NPCs ohne Tierwerte, dann antwortet die Suche.
    kg = FakeKg(result=GraphResult("compare_to_family", {"entity": {"id": "npc:448"}, "found": False}))
    result, searcher = run(GraphLLM(graph=GraphQuery(pattern="compare_to_family", entity="Hogger"), ids=("quest:2",)),
                           kg, hits=[hit()])
    assert kg.calls and searcher.searched == 1 and result["answered"]
    assert all(source["kind"] != "graph" for source in result["sources"])


def test_farming_needs_a_named_item_and_reputation_stays_sql():
    text = " ".join(ANALYZE_SYSTEM.split())
    assert "Ruf durch Töten bleibt sql, auch als Frage, wo man Ruf farmt." in text
    assert "Wo man einen genannten Gegenstand farmt, geht an graph." in text
    assert "Nur mit Gegenstand: Ruf und andere Farmziele bleiben sql." in text


def test_item_sources_result_reaches_the_model():
    data = {"item": {"id": "item:2589"}, "farm_zones": [{"zone_en": "The Barrens"}], "single_npcs": [], "obtain": []}
    kg = FakeKg(result=GraphResult("item_sources", data, Counter({"cmangos": 3})))
    llm = GraphLLM(graph=GraphQuery(pattern="item_sources", entity="Leinenstoff", faction="horde"))
    result, _ = run(llm, kg)
    assert "Muster item_sources" in llm.prompts[1] and "The Barrens" in llm.prompts[1]
    assert result["sources"][0]["pattern"] == "item_sources"


def test_sources_header_explains_the_farm_figure_and_levels():
    header = " ".join(GRAPH_HEADER["item_sources"].split())
    assert "per_100_kills" in header and "expected_per_round" not in header
    assert ("Die Zahl sagt, wie viele Stück du im Schnitt pro 100 Kills an diesen Mobs bekommst. Zonen, in denen "
            "sie zusammen seltener als 20-mal stehen, zählen nicht.") in header
    assert "mob_levels" in header and "weniger als 5 %" not in header
    assert "in dieser Reihenfolge, jede mit ihrem Wert per_100_kills" in header


def test_sources_header_names_spawn_points():
    header = " ".join(GRAPH_HEADER["item_sources"].split())
    assert "gather_zones" in header and "spawn_points" in header
    assert "Spawnpunkte" in header and "nicht gleichzeitig" in header


def test_existing_routes_unchanged():
    # Mit Graph-Runner laufen search, sql und both wie bisher und rufen den Graphen nie auf.
    kg = FakeKg()
    for route in ("search", "sql", "both"):
        rows = [{"quest_id": 2, "name_en": "x"}]
        run(GraphLLM(route=route, graph=None, ids=("quest:2",)), kg, hits=[hit()], sql=FakeSql([rows, rows, rows]))
    assert kg.calls == []


def test_empty_farm_zones_are_no_refusal():
    # Erze haben nur gather_zones, die Pflicht zur Zonenliste führte sonst zu Absagen.
    from wowbot.graph import SOURCES_HEADER
    assert "Ist farm_zones leer, etwa bei Erzen, ist das keine Absage" in SOURCES_HEADER


def test_farm_rank_is_read_not_counted():
    from wowbot.graph import SOURCES_HEADER
    assert "nimm rank und zähle nicht selbst" in SOURCES_HEADER


GEAR_ENTRY = {"id": "item:22205", "name_en": "Black Steel Bindings", "chance_percent": 1.83, "deviates_from": None,
              "dropped_by": {"id": "npc:9476", "name_en": "Watchman Doomgrip", "name_de": None}}
BRD = [PlaceMatch("BRD", "Blackrock Depths")]
GEAR_QUESTION = "Welches Gear bekommt ein Krieger in BRD?"
GEAR = GraphResult("instance_gear", {"groups": [{"group": "plate", "items": [GEAR_ENTRY]}], "found": True},
                   Counter({"cmangos": 1, "questie": 1}), {"classic"})


def test_item_cards_only_for_items_in_the_used_result():
    query = GraphQuery(pattern="instance_gear", player_class="warrior")
    llm = GraphLLM(graph=query, item_ids=("item:22205", "item:99999", "npc:9476", "item:22205"),
                   answer="**Schwarzstahlbindungen** mit +99 Stärke", places=["BRD"])
    cards = FakeItemCards()
    result, _ = run(llm, FakeKg(result=GEAR), places=BRD, item_cards=cards, question=GEAR_QUESTION)
    # Erfundene IDs fallen weg, der Eintrag aus dem Graph-Ergebnis geht mit, der Antworttext nicht.
    assert cards.calls == [([22205], "de", {22205: GEAR_ENTRY})]
    assert [(card.name, card.stats) for card in result["item_cards"]] == [("DB 22205", {})]
    rendered = card_text(result["item_cards"][0], "de")
    assert "99" not in rendered and "Stärke" not in rendered


def test_no_item_cards_without_ids_or_uncited_result():
    query = GraphQuery(pattern="instance_gear", player_class="warrior")
    cards = FakeItemCards()
    result, _ = run(GraphLLM(graph=query, places=["BRD"]), FakeKg(result=GEAR), places=BRD, item_cards=cards,
                    question=GEAR_QUESTION)
    assert cards.calls == [] and result["item_cards"] == []
    result, _ = run(GraphLLM(graph=query, ids=("quest:2",), item_ids=("item:22205",), places=["BRD"]),
                    FakeKg(result=GEAR), hits=[hit()], places=BRD, item_cards=cards, question=GEAR_QUESTION)
    assert cards.calls == [] and not result.get("item_cards")


def test_code_picks_instance_gear_even_when_the_model_does_not():
    kg = FakeKg(result=GEAR)
    run(GraphLLM(route="search", graph=None, places=["BRD"]), kg, places=BRD, question=GEAR_QUESTION)
    assert kg.calls == [(GraphQuery(pattern="instance_gear", player_class="warrior"), ["Blackrock Depths"])]


def test_instance_gear_from_the_model_without_the_code_rule_goes_to_sql():
    kg, sql = FakeKg(result=GEAR), FakeSql([[{"item_id": 1, "name_en": "Helm of Might"}]])
    query = GraphQuery(pattern="instance_gear", player_class="warrior")
    llm = GraphLLM(graph=query, ids=("sql:result",), places=["BRD"], answer="**Helm der Macht**")
    result, _ = run(llm, kg, sql=sql, places=BRD, question="Welche Werte hat der Helm der Macht?")
    assert kg.calls == [] and result["route"] == "sql" and result["graph_query"] is None


def test_class_only_followup_reuses_zone_level_and_slot_of_the_last_gear_run():
    last = GraphResult("instance_gear", {"zone": "Blackrock Depths", "class": "warrior", "level": 58,
                                         "slot": "chest", "groups": [], "found": True})
    kg = FakeKg(result=GEAR)
    run(GraphLLM(route="search", graph=None), kg, places=[PlaceMatch("Blackrock Depths", "Blackrock Depths")],
        question="und für einen Magier?", last_graph=last)
    query = GraphQuery(pattern="instance_gear", player_class="mage", player_level=58, slot="chest")
    assert kg.calls == [(query, ["Blackrock Depths"])]

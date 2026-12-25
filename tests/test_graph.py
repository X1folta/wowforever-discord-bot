import asyncio

from psycopg.errors import QueryCanceled

from wowbot.cards import QuestCard
from wowbot.graph import MIXED_NOTICE, REFUSALS, SQL_SOURCE, build_graph, format_context, run_trace, small_text
from wowbot.links import LinkTarget
from wowbot.llm import Completion, GeneratedAnswer, QuestionAnalysis, SqlPlan
from wowbot.places import PlaceMatch, ZoneInfo, choose_fuzzy
from wowbot.provenance import STATUS_TEXT, FALLBACK, FOREVER_DATA, FOREVER_WIKI, WIKI_FOREVER, WIKI_OTHER
from wowbot.retrieval import Hit, focus_query, fts_query, limit_wiki_sections, reciprocal_rank_fusion
from wowbot.sql_tools import UnsafeSql


def hit(mixed=False, lang="de", kind="quest", is_new=False, content="ctx") -> Hit:
    return Hit(
        kind, 2, "Sharptalon's Claw", "Klaue von Scharfkralle", mixed, "a" * 40, lang, content, 1.0,
        {"is_new": is_new},
    )


class FakeLLM:
    def __init__(self, language, answer, route="search", plans=("SELECT 1",), places=()):
        self.language = language
        self.generated = answer
        self.route = route
        self.plans = list(plans)
        self.places = list(places)
        self.calls = []
        self.prompts = []

    async def complete(self, system, user, schema):
        self.calls.append(schema)
        self.prompts.append(user)
        if schema is QuestionAnalysis:
            parsed = QuestionAnalysis(
                language=self.language, route=self.route, search_queries=["q"], places=self.places
            )
            return Completion(parsed, 10, 1)
        if schema is SqlPlan:
            return Completion(SqlPlan(sql=self.plans.pop(0)), 5, 2)
        return Completion(self.generated, 100, 20)


class FakeSearcher:
    def __init__(self, hits):
        self.hits = hits

    async def search(self, queries, lang, top_k):
        return self.hits

    async def fetch(self, kind, entity_id, lang):
        return self.hits


class FakeLinker:
    def __init__(self, targets=()):
        self.targets = list(targets)

    async def resolve(self, hits):
        return self.targets


class FakeCarder:
    async def build(self, hit, lang):
        return QuestCard(hit.name_en, None, [("Start", "x")], "f")


class FakeSql:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.received = []

    async def run(self, sql):
        self.received.append(sql)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return sql, outcome


class FakePlaces:
    def __init__(self, matches=()):
        self.matches = {match.mentioned: match for match in matches}

    async def resolve(self, place):
        return self.matches.get(place, PlaceMatch(place))

    async def describe(self, zone):
        return ZoneInfo(zone, ["Schlingendorntal"], 112, "https://wiki/STV_(Classic)")


class FakeCorrections:
    def __init__(self, facts=()):
        self.facts = list(facts)

    async def relevant(self, queries, lang):
        return self.facts


WIKI = LinkTarget("quest", 2, "Sharptalon's Claw", "Klaue von Scharfkralle", "https://wiki/a_(quest)")


def fake_graph(llm, hits, targets=(), sql=None, places=(), facts=()):
    return build_graph(
        llm, FakeSearcher(hits), FakeLinker(targets), FakeCarder(), sql or FakeSql([]), FakePlaces(places),
        FakeCorrections(facts), 8,
    )


async def run_graph(llm, hits, **fakes):
    return await fake_graph(llm, hits, **fakes).ainvoke({"question": "Frage?"})


def run(llm, hits, targets=(), sql=None, places=(), facts=()):
    return asyncio.run(run_graph(llm, hits, targets=targets, sql=sql, places=places, facts=facts))


def answer(answerable=True, ids=("quest:2",), text="Antwort"):
    return GeneratedAnswer(answerable=answerable, answer=text, source_ids=list(ids))


def test_answer_links_names_in_text_and_counts_tokens():
    reply = answer(text="Das ist **Klaue von Scharfkralle**.")
    result = run(FakeLLM("de", reply), [hit()], [WIKI])
    assert result["answered"]
    assert "**[Klaue von Scharfkralle](<https://wiki/a_%28quest%29>)**" in result["answer"]
    assert "github" not in result["answer"]
    assert result["input_tokens"] == 110
    assert result["output_tokens"] == 21


def test_quest_answer_keeps_source_status_on_the_card():
    result = run(FakeLLM("de", answer()), [hit(mixed=True)], [WIKI])
    assert result["answer"] == f"Antwort\n\n-# {MIXED_NOTICE}"
    assert result["card"].title == "Sharptalon's Claw"


def test_card_only_when_quest_is_the_main_source():
    npc = Hit("npc", 234, "Gryan", None, False, "c", "de", "ctx", 1.0)
    result = run(FakeLLM("de", answer(ids=("npc:234", "quest:2"))), [npc, hit()])
    assert result["answered"]
    assert result["card"] is None


def test_fallback_says_why_when_no_forever_source_exists():
    npc_wiki = LinkTarget("npc", 2, "Claw", None, "https://wiki/b", "Claw (Classic)")
    result = run(FakeLLM("en", answer(ids=("npc:2",))), [hit(kind="npc", lang="en")], [npc_wiki])
    assert STATUS_TEXT[FALLBACK]["en"] in result["answer"]
    assert "does not show a Forever page" in result["answer"]


def test_forever_page_is_reported_as_forever_source():
    npc_wiki = LinkTarget("npc", 2, "Claw", None, "https://wiki/b", "Claw (Forever)")
    result = run(FakeLLM("en", answer(ids=("npc:2",))), [hit(kind="npc", lang="en")], [npc_wiki])
    assert STATUS_TEXT[FOREVER_WIKI]["en"] in result["answer"]
    assert "does not show" not in result["answer"]


def test_entry_outside_era_base_counts_as_forever_data():
    result = run(FakeLLM("en", answer(ids=("npc:2",))), [hit(kind="npc", lang="en", is_new=True)])
    assert STATUS_TEXT[FOREVER_DATA]["en"] in result["answer"]
    assert "No wiki page found." in result["answer"]


def test_german_answer_flags_mixed_data():
    assert MIXED_NOTICE in run(FakeLLM("de", answer()), [hit(mixed=True)])["answer"]


def test_english_answer_has_no_mixed_notice_and_uses_english_name():
    reply = answer(text="It is Sharptalon's Claw.")
    result = run(FakeLLM("en", reply), [hit(mixed=True, lang="en")], [WIKI])
    assert MIXED_NOTICE not in result["answer"]
    assert "[Sharptalon's Claw](<" in result["answer"]


def test_no_hits_refuse_without_calling_generation():
    llm = FakeLLM("en", answer())
    result = run(llm, [])
    assert result["answer"] == REFUSALS["en"]
    assert GeneratedAnswer not in llm.calls


def test_refusal_explains_gap_and_has_no_card():
    gap = GeneratedAnswer(answerable=False, answer="", source_ids=[], missing="Keine Lore vorhanden.")
    result = run(FakeLLM("de", gap), [hit()])
    assert result["card"] is None
    assert result["answer"] == f"{REFUSALS['de']} Keine Lore vorhanden."


def test_invented_source_counts_as_unanswered():
    result = run(FakeLLM("de", answer(ids=("quest:999",))), [hit()])
    assert not result["answered"]
    assert result["sources"] == []


def test_context_hides_internal_place_format():
    text = format_context([hit(content="Abgabe: Gryan [Westfall (56.3, 47.5)]")], "de")
    assert "Abgabe: Gryan in Westfall (56.3, 47.5)" in text


def test_sql_route_answers_from_rows_without_search():
    sql = FakeSql([[{"count": 35}]])
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,), text="Es sind **35**."), route="sql")
    result = run(llm, [], sql=sql)
    assert result["answered"]
    assert "Es sind **35**." in result["answer"]
    assert '"count": 35' in llm.prompts[-1]
    assert result["sources"] == [{"kind": "sql", "query": "SELECT 1"}]


def test_single_random_quest_loads_details_for_the_card():
    sql = FakeSql([[{"quest_id": 2, "name_en": "Claw"}]])
    llm = FakeLLM("de", answer(ids=("quest:2", SQL_SOURCE)), route="sql")
    result = run(llm, [hit()], sql=sql)
    assert result["card"] is not None


def test_rejected_sql_gets_one_retry_with_the_reason():
    sql = FakeSql([UnsafeSql("Tabelle nicht freigegeben"), [{"count": 1}]])
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=["DROP x", "SELECT 2"])
    result = run(llm, [], sql=sql)
    assert result["answered"]
    assert "Tabelle nicht freigegeben" in llm.prompts[2]


def test_third_attempt_sees_all_errors_and_view_columns():
    sql = FakeSql([RuntimeError('column "experience" does not exist'),
                   RuntimeError('column "quest_id" does not exist'), [{"anzahl": 3}]])
    plans = ["SELECT count(*) FROM quest_reward_details WHERE experience = 0",
             "SELECT count(DISTINCT quest_id) FROM quests WHERE experience = 0",
             "SELECT count(*) AS anzahl FROM quests WHERE experience = 0"]
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=plans)
    result = run(llm, [], sql=sql)
    assert result["answered"]
    third = llm.prompts[3]
    assert '"experience" does not exist' in third and '"quest_id" does not exist' in third
    assert "quests(id, name_en" in third and "quest_reward_details(quest_id" in third


def test_failed_sql_falls_back_to_search():
    sql = FakeSql([UnsafeSql("a"), UnsafeSql("b"), UnsafeSql("c")])
    llm = FakeLLM("de", answer(), route="sql", plans=["x", "y", "z"])
    result = run(llm, [hit()], sql=sql)
    assert result["answered"]
    assert result["sql_rows"] is None


TIMEOUT = "canceling statement due to statement timeout"


def test_timeout_gets_only_one_more_attempt():
    # Jeder Versuch kostet das volle Zeitlimit, drei Versuche wären für Discord zu lang.
    sql = FakeSql([QueryCanceled(TIMEOUT), QueryCanceled(TIMEOUT), [{"count": 1}]])
    llm = FakeLLM("de", answer(), route="sql", plans=["SELECT a", "SELECT b", "SELECT c"])
    result = run(llm, [hit()], sql=sql)
    assert sql.received == ["SELECT a", "SELECT b"]
    assert result["sql_rows"] is None and result["answered"]
    assert TIMEOUT in llm.prompts[2]


def test_timeout_then_faster_query_answers():
    sql = FakeSql([QueryCanceled(TIMEOUT), [{"count": 1}]])
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=["SELECT a", "SELECT b"])
    result = run(llm, [], sql=sql)
    assert result["answered"] and result["sql_rows"] == [{"count": 1}]


def test_timeout_on_the_last_attempt_ends_normally():
    sql = FakeSql([UnsafeSql("a"), RuntimeError("b"), QueryCanceled(TIMEOUT)])
    llm = FakeLLM("de", answer(), route="sql", plans=["x", "y", "z"])
    result = run(llm, [hit()], sql=sql)
    assert sql.received == ["x", "y", "z"] and result["sql_rows"] is None


def test_category_word_filter_is_rejected_before_running():
    gem = ("SELECT item_name_en FROM drop_chances WHERE source_name_en ILIKE '%Iron Deposit%' "
           "AND item_name_en ILIKE '%gem%'")
    plain = "SELECT item_name_en FROM drop_chances WHERE source_name_en ILIKE '%Iron Deposit%'"
    sql = FakeSql([[{"item_name_en": "Aquamarine"}]])
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[gem, plain])
    result = run(llm, [], sql=sql)
    assert sql.received == [plain] and result["sql_rows"] == [{"item_name_en": "Aquamarine"}]
    assert "Gattungswort" in llm.prompts[2]


def test_trace_keeps_every_sql_attempt_with_rows_or_error():
    sql = FakeSql([UnsafeSql("Tabelle nicht freigegeben"), QueryCanceled(TIMEOUT), [{"count": 1}, {"count": 2}]])
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=["SELECT a", "SELECT b", "SELECT c"])
    trace = run_trace(run(llm, [], sql=sql))
    assert trace["route"] == "sql" and trace["question"] == "Frage?" and trace["answered"] is True
    assert trace["graph"] is None
    assert trace["sql"] == [
        {"sql": "SELECT a", "error": "abgelehnt", "detail": "Tabelle nicht freigegeben"},
        {"sql": "SELECT b", "error": "zu langsam", "detail": TIMEOUT},
        {"sql": "SELECT c", "rows": 2},
    ]


def test_trace_without_sql_is_empty_list():
    trace = run_trace(run(FakeLLM("de", answer()), [hit()]))
    assert trace["route"] == "search" and trace["sql"] == [] and trace["graph"] is None


def test_trace_detail_is_shortened():
    sql = FakeSql([RuntimeError("x" * 1000), [{"count": 1}]])
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=["SELECT a", "SELECT b"])
    attempt = run_trace(run(llm, [], sql=sql))["sql"][0]
    assert attempt["error"] == "fehlgeschlagen" and len(attempt["detail"]) <= 300


def test_prompts_count_nodes_as_spawn_points():
    from wowbot.graph import ANSWER_SYSTEM, SQL_SYSTEM
    sql_rules = " ".join(SQL_SYSTEM.split())
    assert "object_spawns" in sql_rules and "SUM(spawn_points)" in sql_rules
    assert "objects nennt nur die Hauptzone" in sql_rules
    answer_rules = " ".join(ANSWER_SYSTEM.split())
    assert "Spawnpunkte" in answer_rules and "nicht gleichzeitig" in answer_rules


def test_sql_prompt_filters_items_by_required_level():
    from wowbot.graph import SQL_SYSTEM
    rules = " ".join(SQL_SYSTEM.split())
    assert "coalesce(nullif(required_level, 0), quest_required_level, 0) <= Stufe" in rules
    assert "ORDER BY coalesce(nullif(required_level, 0), quest_required_level, 0) DESC, item_level DESC" in rules
    assert "Nur wenn die Frage eine Spielerstufe oder Klasse nennt" in rules
    assert "niedrigste Mindeststufe der Belohnungsquests" in rules and "required_skill_rank" in rules
    assert "item_level das Itemlevel" in rules and "item_stats hat weder Stufen noch slot" in rules
    # Allgemeine Formulierungen verleiteten bei Dropfragen zu Filtern auf Itemgruppen.
    assert "Bei Gegenständen in items" not in rules and "Nimm immer item_level" not in rules
    assert "Schmuckstücken" not in rules
    assert "Schaden und DPS gibt es nicht" not in rules


def test_answer_prompt_names_required_level_and_item_level():
    from wowbot.graph import ANSWER_SYSTEM
    rules = " ".join(ANSWER_SYSTEM.split())
    assert "„benötigt Stufe X“" in rules and "„Itemlevel Y“" in rules and "nie nur „Stufe“" in rules
    assert "wörtlich „benötigt keine Stufe“" in rules and "„Quest ab Stufe X“" in rules
    assert "nur, wenn sie im Ergebnis steht" in rules and "required_level 0 heisst ohne" not in rules


def test_answer_prompt_asks_for_item_ids_without_ranking_or_effects():
    from wowbot.graph import ANSWER_SYSTEM
    rules = " ".join(ANSWER_SYSTEM.split())
    assert "trage sie in item_ids ein" in rules and "nie zum Satzsubjekt" in rules
    assert "Set-Boni stehen nicht in meinen Daten, nenne keine" in rules
    assert "schreib nie Best in Slot, Meta oder das beste" in rules and "nicht bewertet" not in rules
    assert "dem besten Gegenstand, sag nicht ab" in rules and "überlass die Wahl dem Spieler" in rules


def test_answer_prompt_keeps_zone_names_uninflected():
    from wowbot.graph import ANSWER_SYSTEM
    rules = " ".join(ANSWER_SYSTEM.split())
    assert "Zonennamen beugst du nie" in rules and "„Zone: Verwüstete Lande“" in rules
    assert "„- Verwüstete Lande: …“" in rules and "nie „in den Verwüsteten Landen“" in rules


def test_farm_answers_start_without_a_zone_name():
    # Im Goldset beugte das Modell den Namen sonst im Einleitungssatz, die Liste blieb korrekt.
    from wowbot.graph import SOURCES_HEADER
    assert "„**Teufelsstoff** farmst du hier:“" in SOURCES_HEADER
    assert "Kein Einleitungssatz mit einem Zonennamen" in SOURCES_HEADER


def test_answer_prompt_calls_animals_tameable_only_with_data():
    from wowbot.graph import ANSWER_SYSTEM
    rules = " ".join(ANSWER_SYSTEM.split())
    assert "Ein Tier nennst du nur zähmbar, wenn tameable im Ergebnis true ist" in rules
    assert "Zähmbarkeit nicht in meinen Daten steht" in rules and "nie aus Familie, Name oder Tierart ab" in rules


def test_both_route_combines_rows_and_search():
    sql = FakeSql([[{"count": 3}]])
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE, "quest:2")), route="both")
    result = run(llm, [hit()], sql=sql)
    assert len(result["sources"]) == 2


def test_fts_query_quotes_words_and_ignores_operators():
    assert fts_query("Klaue & | von!") == "'klaue' | 'von'"
    assert fts_query("!!") is None


def test_rrf_prefers_items_found_by_several_rankings():
    scores = reciprocal_rank_fusion([[("a", 1), ("b", 2)], [("b", 2)]])
    assert scores[("b", 2)] > scores[("a", 1)]


def test_unknown_place_refuses_without_sql_and_suggests():
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", places=["Stormwing"])
    sql = FakeSql([])
    match = PlaceMatch("Stormwing", suggestions=["Stormwind City"])
    result = run(llm, [], sql=sql, places=[match])
    assert result["answered"] is False
    assert sql.received == []
    assert "Stormwing" in result["answer"] and "Stormwind City" in result["answer"]


def test_unknown_place_on_both_route_still_searches():
    llm = FakeLLM("de", answer(), route="both", places=["Irgendwo"])
    sql = FakeSql([])
    result = run(llm, [hit()], sql=sql)
    assert sql.received == [] and result["answered"] is True


def test_subzone_counts_parent_zone_and_says_so():
    plan = "SELECT count(*) FROM quests WHERE zone = 'Westfall'"
    reply = answer(ids=(SQL_SOURCE,), text="In Westfall **35**.")
    llm = FakeLLM("de", reply, route="sql", plans=[plan], places=["Späherkuppe"])
    match = PlaceMatch("Späherkuppe", "Westfall", is_part=True)
    result = run(llm, [], sql=FakeSql([[{"count": 35}]]), places=[match])
    assert "Erlaubte Zonen: Westfall" in llm.prompts[1]
    assert "Hinweis zum Ort: Späherkuppe ist ein Teilgebiet von Westfall" in llm.prompts[2]
    assert "-# Späherkuppe ist ein Teilgebiet von Westfall" in result["answer"]


def test_instance_subzones_are_allowed_zones():
    # Questie führt die Bosse der Blackrocktiefen unter einer eigenen Zone.
    plan = "SELECT count(*) FROM npcs WHERE zone IN ('Blackrock Depths', 'Blackrock Depths Shadowforge City')"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan], places=["BRD"])
    match = PlaceMatch("BRD", "Blackrock Depths", corrected_to="Blackrock Depths",
                       family=("Blackrock Depths", "Blackrock Depths Shadowforge City"))
    sql = FakeSql([[{"count": 103}]])
    result = run(llm, [], sql=sql, places=[match])
    assert "Erlaubte Zonen: Blackrock Depths, Blackrock Depths Shadowforge City" in llm.prompts[1]
    assert sql.received == [plan]
    assert "„BRD“ als Blackrock Depths gewertet." in result["answer"]


def test_invented_zone_is_rejected_before_running():
    bad = "SELECT count(*) FROM quests WHERE zone ILIKE 'Hillsbrad Foothills'"
    good = "SELECT count(*) FROM quests WHERE zone ILIKE 'Westfall'"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[bad, good], places=["Westfall"])
    sql = FakeSql([[{"count": 35}]])
    run(llm, [], sql=sql, places=[PlaceMatch("Westfall", "Westfall")])
    assert sql.received == [good]
    assert "Zone nicht erlaubt" in llm.prompts[2]


def test_count_without_zone_has_status_but_no_zone_notice():
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=["SELECT count(*) FROM quests"])
    result = run(llm, [], sql=FakeSql([[{"count": 1}]]))
    assert STATUS_TEXT[FALLBACK]["de"] in result["answer"]
    assert "Zonen in QuestieDB" not in result["answer"]


def test_zone_count_shows_zone_notice_and_status():
    plan = "SELECT count(*) FROM quests WHERE zone = 'Westfall'"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan], places=["Westfall"])
    result = run(llm, [], sql=FakeSql([[{"count": 35}]]), places=[PlaceMatch("Westfall", "Westfall")])
    assert "Zonen in QuestieDB" in result["answer"]
    assert STATUS_TEXT[FALLBACK]["de"] in result["answer"]


def test_new_quest_query_reports_forever_data():
    plan = "SELECT count(*) FROM quests WHERE not_in_era_base"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan])
    assert STATUS_TEXT[FOREVER_DATA]["de"] in run(llm, [], sql=FakeSql([[{"count": 1}]]))["answer"]


def test_subzone_name_in_sql_is_rejected_before_running():
    bad = "SELECT count(*) FROM quests WHERE zone = 'Westfall' AND name_de ILIKE '%Späherkuppe%'"
    good = "SELECT count(*) FROM quests WHERE zone = 'Westfall'"
    reply = answer(ids=(SQL_SOURCE,))
    llm = FakeLLM("de", reply, route="sql", plans=[bad, good], places=["Späherkuppe"])
    sql = FakeSql([[{"count": 35}]])
    run(llm, [], sql=sql, places=[PlaceMatch("Späherkuppe", "Westfall", is_part=True)])
    assert sql.received == [good]


def test_search_question_about_a_zone_gets_the_zone_as_source():
    reply = answer(ids=("place:Stranglethorn Vale",), text="Das ist eine Zone.")
    llm = FakeLLM("de", reply, places=["Schlingendorntal"])
    result = run(llm, [], places=[PlaceMatch("Schlingendorntal", "Stranglethorn Vale")])
    assert result["answered"] is True
    assert "Quests mit dieser Zone in den Daten: 112" in llm.prompts[1]
    assert "STV_%28Classic%29" in result["answer"]
    assert {"kind": "zone", "name": "Stranglethorn Vale"} in result["sources"]


def test_unknown_place_on_search_route_still_searches():
    result = run(FakeLLM("de", answer(), places=["Irgendwo"]), [hit()])
    assert result["answered"] is True


def test_corrected_place_is_shown_and_used():
    plan = "SELECT count(*) FROM quests WHERE zone = 'Stormwind City'"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan], places=["Stormwing"])
    match = PlaceMatch("Stormwing", "Stormwind City", corrected_to="Stormwind")
    result = run(llm, [], sql=FakeSql([[{"count": 77}]]), places=[match])
    assert "-# „Stormwing“ als Stormwind gewertet." in result["answer"]


def test_money_query_is_flagged_and_readable():
    plan = "SELECT id AS quest_id, money_copper FROM quests ORDER BY money_copper DESC"
    rows = [{"quest_id": 1, "money_copper": 59700}, {"quest_id": 2, "money_copper": 100}]
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan])
    result = run(llm, [], sql=FakeSql([rows]))
    assert "5G 97S" in llm.prompts[2] and "59700" not in llm.prompts[2]
    assert "Geldwerte stammen aus dem Warcraft Wiki" in result["answer"]


def test_fuzzy_corrects_only_with_clear_gap():
    clear = [("Stormwind", "Stormwind City", False, 0.67), ("Goldhain", "Elwynn Forest", True, 0.36)]
    assert choose_fuzzy("Stormwing", clear).zone == "Stormwind City"
    close = [("Silverwind Refuge", "Ashenvale", True, 0.61), ("Silverwing", "Warsong Gulch", True, 0.50)]
    match = choose_fuzzy("Silverwind", close)
    assert match.zone is None and match.suggestions == ["Silverwind Refuge", "Silverwing"]


def test_fuzzy_ignores_weak_matches():
    assert choose_fuzzy("Winterfell", [("Winterspring", "Winterspring", False, 0.53)]).zone is None
    assert choose_fuzzy("Mordor", []).suggestions == []


def test_same_zone_under_two_names_is_no_ambiguity():
    rows = [("Stormwind", "Stormwind City", False, 0.67), ("Stormwind City", "Stormwind City", False, 0.47)]
    assert choose_fuzzy("Stormwing", rows).corrected_to == "Stormwind"


def test_experience_query_says_values_are_incomplete():
    plan = "SELECT count(*) FROM quests WHERE experience = 0"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan])
    assert "Erfahrung ist nur für einen Teil" in run(llm, [], sql=FakeSql([[{"count": 3}]]))["answer"]


def test_money_query_has_no_questiedb_status():
    plan = "SELECT money_copper FROM quests"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan])
    assert "QuestieDB" not in run(llm, [], sql=FakeSql([[{"money_copper": 100}]]))["answer"]


def test_context_names_the_query_behind_a_number():
    plan = "SELECT count(*) FROM quest_classes WHERE class = 'druid'"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan])
    run(llm, [], sql=FakeSql([[{"count": 86}]]))
    assert f"Abfrage: {plan}" in llm.prompts[2]


def wiki_hit(version="general", entity_id=7000, page=7):
    return Hit(
        "wiki", entity_id, "Molten Core", None, False, "1", "en", "Warcraft Wiki: Molten Core", 1.0,
        {"version": version, "page_id": page, "url": "https://wiki/MC"},
    )


def test_wiki_answer_names_the_version_status():
    reply = answer(ids=("wiki:7000",))
    result = run(FakeLLM("de", reply), [wiki_hit()], [LinkTarget("wiki", 7000, "Molten Core", None, "https://wiki/MC", "Molten Core")])
    assert STATUS_TEXT[WIKI_OTHER]["de"] in result["answer"]
    assert result["card"] is None


def test_forever_wiki_answer_has_forever_status():
    reply = answer(ids=("wiki:7000",))
    result = run(FakeLLM("en", reply), [wiki_hit("forever")], [LinkTarget("wiki", 7000, "Isle", None, "https://wiki/I", "Isle")])
    assert STATUS_TEXT[WIKI_FOREVER]["en"] in result["answer"]


def test_sections_of_one_page_share_a_link():
    hits = [wiki_hit(entity_id=7000), wiki_hit(entity_id=7001)]
    target = "https://wiki/MC"
    targets = [LinkTarget("wiki", i, "Molten Core", None, target, "Molten Core") for i in (7000, 7001)]
    result = run(FakeLLM("de", answer(ids=("wiki:7000", "wiki:7001"))), hits, targets)
    assert result["answer"].count("Mehr im Warcraft Wiki") == 1
    assert result["answer"].split("Mehr im Warcraft Wiki")[1].count(target) == 1


def test_one_wiki_page_cannot_fill_all_places():
    hits = [wiki_hit(entity_id=7000 + i) for i in range(6)] + [hit()]
    kept = limit_wiki_sections(hits, 8)
    assert len([h for h in kept if h.kind == "wiki"]) == 3 and any(h.kind == "quest" for h in kept)


def test_game_name_is_removed_from_search_unless_nothing_else_remains():
    assert focus_query("Warlock abilities in World of Warcraft: Forever") == "Warlock abilities in"
    assert focus_query("WoW Forever") == "WoW Forever"
    assert focus_query("Classic+ Hogger") == "Hogger"


def test_empty_sql_result_falls_back_to_search():
    llm = FakeLLM("de", answer(), route="sql")
    result = run(llm, [hit()], sql=FakeSql([[]]))
    assert result["answered"] is True and "ctx" in llm.prompts[-1]


def test_english_refusal_drops_a_german_reason():
    gap = GeneratedAnswer(answerable=False, answer="", source_ids=[], missing="Im Ergebnis fehlt eine Quest.")
    result = run(FakeLLM("en", gap), [hit(lang="en")])
    assert result["answer"] == REFUSALS["en"]


def test_english_refusal_keeps_an_english_reason():
    gap = GeneratedAnswer(answerable=False, answer="", source_ids=[], missing="My data has no such quest.")
    assert "My data has no such quest." in run(FakeLLM("en", gap), [hit(lang="en")])["answer"]


def test_forever_section_beats_a_slightly_better_retail_section():
    general = Hit("wiki", 1, "Class", None, False, "1", "en", "c", 0.05, {"version": "general", "page_id": 1})
    forever = Hit("wiki", 2, "Isle", None, False, "1", "en", "c", 0.04, {"version": "forever", "page_id": 2})
    assert [h.id for h in limit_wiki_sections([general, forever], 8)] == [2, 1]


FACT = Hit("fact", 5, "Bestätigte Angabe", None, False, "manual", "de", "Forever hat neun Klassen.", 1.0)


def test_confirmed_fact_reaches_the_model_and_is_marked():
    llm = FakeLLM("de", answer(ids=("fact:5",), text="Es gibt **neun** Klassen."))
    result = run(llm, [hit()], facts=[FACT])
    assert 'id="fact:5"' in llm.prompts[1] and "Forever hat neun Klassen." in llm.prompts[1]
    assert result["answered"] is True and result["card"] is None
    assert "von einem Admin dieses Servers bestätigte" in result["answer"]
    assert {"kind": "fact", "id": 5} in result["sources"]


def test_fact_also_counts_on_the_sql_route():
    llm = FakeLLM("de", answer(ids=("fact:5", SQL_SOURCE)), route="sql", plans=["SELECT count(*) FROM quests"])
    result = run(llm, [], sql=FakeSql([[{"count": 1}]]), facts=[FACT])
    assert 'id="fact:5"' in llm.prompts[-1]
    assert "von einem Admin" in result["answer"]


def test_fact_not_cited_leaves_no_note():
    result = run(FakeLLM("de", answer()), [hit()], facts=[FACT])
    assert "von einem Admin" not in result["answer"]


def test_only_a_fact_can_answer_without_any_search_hit():
    result = run(FakeLLM("de", answer(ids=("fact:5",))), [], facts=[FACT])
    assert result["answered"] is True and "Keine Wiki-Seite" not in result["answer"]


def test_drop_query_names_cmangos_instead_of_questie():
    plan = "SELECT source_name_en, chance_percent FROM drop_chances WHERE item_name_en ILIKE '%Bindings%'"
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql", plans=[plan])
    result = run(llm, [], sql=FakeSql([[{"source_name_en": "Garr", "chance_percent": 4.0}]]))
    assert "CMaNGOS" in result["answer"]
    assert STATUS_TEXT[FALLBACK]["de"] not in result["answer"]


def test_sql_source_says_whether_the_result_is_complete():
    from wowbot.sql_tools import MAX_ROWS
    few = format_context([], "de", [{"name_en": "Thor"}], sql="SELECT name_en FROM npcs LIMIT 30")
    assert "Zeilen: 1, vollständig" in few
    many = format_context([], "de", [{"name_en": "x"}] * MAX_ROWS, sql="SELECT name_en FROM npcs")
    assert "Obergrenze erreicht" in many


def test_zone_notice_only_when_the_result_depends_on_zones():
    from wowbot.graph import SQL_NOTICE, format_notes
    # real-15: zone stand nur in der Ausgabe, der Hinweis passte nicht.
    selected = "SELECT name_de, zone, money_copper FROM quests WHERE money_copper IS NOT NULL ORDER BY money_copper DESC"
    assert SQL_NOTICE["de"] not in format_notes([], [], "de", False, selected)
    for sql in ("SELECT count(*) FROM quests WHERE zone = 'Westfall'",
                "SELECT zone, count(*) FROM quests GROUP BY zone",
                "SELECT n.name_de FROM npcs n JOIN quests q ON q.zone = n.zone"):
        assert SQL_NOTICE["de"] in format_notes([], [], "de", False, sql)


def test_classic_and_recipe_views_get_their_notice():
    from wowbot.graph import CLASSIC_NOTICE, RECIPE_NOTICE, format_notes
    notes = format_notes([], [], "de", False, "SELECT spell_name_de FROM trainer_spells")
    assert CLASSIC_NOTICE["de"] in notes and len(notes) == 1
    notes = format_notes([], [], "de", False, "SELECT name_de FROM npcs WHERE tameable")
    assert CLASSIC_NOTICE["de"] in notes
    notes = format_notes([], [], "de", False, "SELECT count FROM recipe_reagents")
    assert notes == [RECIPE_NOTICE["de"]]


def _unsure(reason, ids=("quest:2",), answerable=True):
    return GeneratedAnswer(answerable=answerable, answer="Wohl **Hogger**.", source_ids=list(ids),
                           confidence="low", uncertain_about=reason)


def test_low_confidence_adds_note_de():
    from wowbot.graph import LOW_CONFIDENCE

    result = run(FakeLLM("de", _unsure("Die Quelle nennt zwei Questgeber.")), [hit()])
    lines = result["answer"].split("\n")
    note = small_text(LOW_CONFIDENCE["de"].format(reason="Die Quelle nennt zwei Questgeber."))
    assert result["answered"] and note in lines
    # Direkt unter der Antwort, vor den Quellenhinweisen
    assert lines.index(note) == 2


def test_low_confidence_adds_note_en():
    from wowbot.graph import LOW_CONFIDENCE, LOW_CONFIDENCE_PLAIN

    result = run(FakeLLM("en", _unsure("The source lists two quest givers.")), [hit(lang="en")])
    assert small_text(LOW_CONFIDENCE["en"].format(reason="The source lists two quest givers.")) in result["answer"]
    # Ein deutscher Grund unter einer englischen Antwort fällt weg, der Hinweis bleibt.
    result = run(FakeLLM("en", _unsure("Die Quelle nennt zwei Questgeber.")), [hit(lang="en")])
    assert small_text(LOW_CONFIDENCE_PLAIN["en"]) in result["answer"] and "Questgeber" not in result["answer"]


def test_high_confidence_adds_no_note():
    from wowbot.graph import LOW_CONFIDENCE_PLAIN

    result = run(FakeLLM("de", answer()), [hit()])
    assert LOW_CONFIDENCE_PLAIN["de"].split(":")[0] not in result["answer"]


def test_refusal_wins_over_confidence():
    from wowbot.graph import LOW_CONFIDENCE_PLAIN

    # Ohne belegbare Quelle gilt die Absage, ein Unsicherheitshinweis kommt nicht dazu.
    result = run(FakeLLM("de", _unsure("Unklar.", ids=())), [hit()])
    assert not result["answered"] and result["answer"].startswith(REFUSALS["de"])
    assert "Unklar" not in result["answer"] and LOW_CONFIDENCE_PLAIN["de"] not in result["answer"]
    result = run(FakeLLM("de", _unsure("Unklar.", answerable=False)), [hit()])
    assert not result["answered"] and "Unklar" not in result["answer"]


class FakeItems:
    def __init__(self, names):
        self.names = names
        self.texts = []

    async def translations(self, text):
        self.texts.append(text)
        return self.names


def test_sql_prompt_gets_the_english_names_of_german_items():
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql")
    items = FakeItems([("Helm der Macht", "Helm of Might")])
    graph = build_graph(llm, FakeSearcher([]), FakeLinker(), FakeCarder(), FakeSql([[{"armor": 608}]]), FakePlaces(),
                        FakeCorrections(), 8, items=items)
    asyncio.run(graph.ainvoke({"question": "Welche Werte hat der Helm der Macht?"}))
    assert items.texts == ["Welche Werte hat der Helm der Macht?"]
    assert "Gegenstände aus der Frage mit englischem Namen: Helm der Macht = Helm of Might" in llm.prompts[1]


def test_sql_prompt_without_known_items_has_no_name_line():
    llm = FakeLLM("de", answer(ids=(SQL_SOURCE,)), route="sql")
    graph = build_graph(llm, FakeSearcher([]), FakeLinker(), FakeCarder(), FakeSql([[{"count": 1}]]), FakePlaces(),
                        FakeCorrections(), 8, items=FakeItems([]))
    asyncio.run(graph.ainvoke({"question": "Wie viele Quests?"}))
    assert "Gegenstände aus der Frage" not in llm.prompts[1]


def test_sql_rules_forbid_own_translations_of_known_items():
    from wowbot.graph import SQL_SYSTEM
    rules = " ".join(SQL_SYSTEM.split())
    assert 'Steht eine Zeile "Gegenstände aus der Frage" da, nimm für name_en genau diese englischen Namen' in rules

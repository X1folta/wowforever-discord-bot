import asyncio

from wowbot.cards import QuestCard
from wowbot.graph import MIXED_NOTICE, REFUSALS, SQL_SOURCE, build_graph, format_context
from wowbot.links import LinkTarget
from wowbot.llm import Completion, GeneratedAnswer, QuestionAnalysis, SqlPlan
from wowbot.provenance import STATUS_TEXT, FALLBACK, FOREVER_DATA, FOREVER_WIKI
from wowbot.retrieval import Hit, fts_query, reciprocal_rank_fusion
from wowbot.sql_tools import UnsafeSql


def hit(mixed=False, lang="de", kind="quest", is_new=False, content="ctx") -> Hit:
    return Hit(
        kind, 2, "Sharptalon's Claw", "Klaue von Scharfkralle", mixed, "a" * 40, lang, content, 1.0,
        {"is_new": is_new},
    )


class FakeLLM:
    def __init__(self, language, answer, route="search", plans=("SELECT 1",)):
        self.language = language
        self.generated = answer
        self.route = route
        self.plans = list(plans)
        self.calls = []
        self.prompts = []

    async def complete(self, system, user, schema):
        self.calls.append(schema)
        self.prompts.append(user)
        if schema is QuestionAnalysis:
            parsed = QuestionAnalysis(language=self.language, route=self.route, search_queries=["q"])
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


WIKI = LinkTarget("quest", 2, "Sharptalon's Claw", "Klaue von Scharfkralle", "https://wiki/a_(quest)")


def run(llm, hits, targets=(), sql=None):
    graph = build_graph(llm, FakeSearcher(hits), FakeLinker(targets), FakeCarder(), sql or FakeSql([]), 8)
    return asyncio.run(graph.ainvoke({"question": "Frage?"}))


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


def test_failed_sql_falls_back_to_search():
    sql = FakeSql([UnsafeSql("a"), UnsafeSql("b")])
    llm = FakeLLM("de", answer(), route="sql", plans=["x", "y"])
    result = run(llm, [hit()], sql=sql)
    assert result["answered"]
    assert result["sql_rows"] is None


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

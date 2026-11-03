import asyncio

from wowbot.cards import QuestCard
from wowbot.graph import MIXED_NOTICE, REFUSALS, build_graph
from wowbot.links import LinkTarget
from wowbot.llm import Completion, GeneratedAnswer, QuestionAnalysis
from wowbot.retrieval import Hit, fts_query, reciprocal_rank_fusion


def hit(mixed=False, lang="de", kind="quest") -> Hit:
    return Hit(kind, 2, "Sharptalon's Claw", "Klaue von Scharfkralle", mixed, "a" * 40, lang, "ctx", 1.0)


class FakeLLM:
    def __init__(self, language, answer):
        self.language = language
        self.generated = answer
        self.calls = []

    async def complete(self, system, user, schema):
        self.calls.append(schema)
        if schema is QuestionAnalysis:
            return Completion(QuestionAnalysis(language=self.language, search_queries=["q"]), 10, 1)
        return Completion(self.generated, 100, 20)


class FakeSearcher:
    def __init__(self, hits):
        self.hits = hits

    async def search(self, queries, lang, top_k):
        return self.hits


class FakeLinker:
    def __init__(self, targets=()):
        self.targets = list(targets)

    async def resolve(self, hits):
        return self.targets


class FakeCarder:
    async def build(self, hit, lang):
        return QuestCard(hit.name_en, None, [("Start", "x")], "f")


WIKI = LinkTarget("quest", 2, "Sharptalon's Claw", "Klaue von Scharfkralle", "https://wiki/a_(quest)")


def run(llm, hits, targets=()):
    graph = build_graph(llm, FakeSearcher(hits), FakeLinker(targets), FakeCarder(), 8)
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


def test_notes_are_small_and_quest_answers_skip_the_wiki_list():
    result = run(FakeLLM("de", answer()), [hit(mixed=True)], [WIKI])
    assert result["answer"] == (
        f"Antwort\n\n-# {MIXED_NOTICE}\n-# Grundlage: Spieldaten aus QuestieDB."
    )


def test_answer_without_card_lists_wiki_links():
    npc_wiki = LinkTarget("npc", 2, "Sharptalon's Claw", "Klaue von Scharfkralle", "https://wiki/b")
    result = run(FakeLLM("en", answer(ids=("npc:2",))), [hit(kind="npc", lang="en")], [npc_wiki])
    assert result["card"] is None
    assert "More on Warcraft Wiki: [Sharptalon's Claw](<https://wiki/b>)" in result["answer"]


def test_quest_answer_carries_a_card_and_refusal_explains_gap():
    assert run(FakeLLM("de", answer()), [hit()])["card"].title == "Sharptalon's Claw"
    gap = GeneratedAnswer(answerable=False, answer="", source_ids=[], missing="Zählen geht nicht.")
    result = run(FakeLLM("de", gap), [hit()])
    assert result["card"] is None
    assert result["answer"] == f"{REFUSALS['de']} Zählen geht nicht."


def test_answer_without_wiki_page_says_so():
    result = run(FakeLLM("en", answer(ids=("npc:2",))), [hit(lang="en", kind="npc")])
    assert "no wiki page found" in result["answer"]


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


def test_model_refusal_is_respected():
    assert run(FakeLLM("de", answer(answerable=False)), [hit()])["answer"] == REFUSALS["de"]


def test_invented_source_counts_as_unanswered():
    result = run(FakeLLM("de", answer(ids=("quest:999",))), [hit()])
    assert not result["answered"]
    assert result["sources"] == []


def test_fts_query_quotes_words_and_ignores_operators():
    assert fts_query("Klaue & | von!") == "'klaue' | 'von'"
    assert fts_query("!!") is None


def test_rrf_prefers_items_found_by_several_rankings():
    scores = reciprocal_rank_fusion([[("a", 1), ("b", 2)], [("b", 2)]])
    assert scores[("b", 2)] > scores[("a", 1)]

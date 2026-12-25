import asyncio
from collections import Counter
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from test_graph import FakeCarder, FakeCorrections, FakeLinker, FakePlaces, FakeSearcher, FakeSql
from test_graph_route import CountingSearcher, FakeKg, GraphLLM

from wowbot.bot.main import INSERT_ANSWER, THREAD_HISTORY, WowBot, post_answer
from wowbot.followup import SYSTEM as FOLLOWUP_SYSTEM
from wowbot.graph import GRAPH_SOURCE, build_graph, run_trace
from wowbot.kg_queries import MAX_STORED_BYTES, GraphResult, stored_result
from wowbot.llm import Completion, FollowUp

FARM = GraphResult(
    "item_sources",
    {"item": {"id": "item:4338", "name": "Mageweave Cloth"}, "found": True,
     "farm_zones": [{"zone": "Searing Gorge", "per_100_kills": 77.2}, {"zone": "Blasted Lands", "per_100_kills": 74.9},
                    {"zone": "Badlands", "per_100_kills": 73.6}, {"zone": "The Hinterlands", "per_100_kills": 73.1}]},
    Counter({"cmangos": 12, "questie": 3}), {"classic"})


def test_stored_result_round_trips_and_respects_the_limit():
    stored = stored_result(FARM)
    assert GraphResult.from_stored(stored) == FARM
    assert stored_result(None) is None
    huge = GraphResult("zone_quests", {"quests": ["x" * 100] * (MAX_STORED_BYTES // 100)})
    assert stored_result(huge) is None


def test_followup_on_the_previous_result_needs_no_new_query_or_search():
    kg, sql, searcher = FakeKg(), FakeSql([]), CountingSearcher([])
    llm = GraphLLM(route="search")
    graph = build_graph(llm, searcher, FakeLinker(), FakeCarder(), sql, FakePlaces(), FakeCorrections(), 8, kg=kg)
    state = asyncio.run(graph.ainvoke({"question": "Welchen Rang hat The Hinterlands beim Magiestoff-Farmen?",
                                       "previous": FARM}))
    assert kg.calls == [] and searcher.searched == 0 and sql.received == []
    assert state["answered"] and state["graph_result"] == FARM
    context = llm.prompts[-1]
    assert f'<source id="{GRAPH_SOURCE}">' in context and '"The Hinterlands", "per_100_kills": 73.1' in context
    assert run_trace(state)["graph"] == {"query": None, "status": "vorherig", "detail": None}


def test_followup_prompt_explains_when_the_previous_result_is_enough():
    assert "from_previous" in FOLLOWUP_SYSTEM and "Rang" in FOLLOWUP_SYSTEM


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    async def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows):
        self.rows, self.executed = rows, []

    async def execute(self, query, params=None):
        self.executed.append((query, params))
        return FakeCursor(self.rows)


class FakePool:
    def __init__(self, rows=()):
        self.conn = FakeConnection(list(rows))

    def connection(self):
        pool = self

        class Context:
            async def __aenter__(self):
                return pool.conn

            async def __aexit__(self, *exc):
                return False

        return Context()


class Typing:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class FollowUpLLM:
    def __init__(self, parsed):
        self.parsed = parsed

    async def complete(self, system, user, schema):
        return Completion(self.parsed, 3, 2)


def _followup(parsed, rows):
    graph = SimpleNamespace(ainvoke=AsyncMock(return_value={"answer": "Rang 4", "input_tokens": 10,
                                                             "output_tokens": 5}))
    states = []

    async def run_question(text, author, send, work, quiet=False):
        states.append(await work())

    bot = SimpleNamespace(thread_locks={}, pool=FakePool(rows), llm=FollowUpLLM(parsed), graph=graph,
                          _run_question=run_question)
    message = MagicMock()
    message.channel.id = 5
    message.channel.typing = Typing
    asyncio.run(WowBot._answer_followup(bot, message, "und Hinterlands?"))
    return graph.ainvoke.await_args.args[0], states[0]


def test_followup_passes_the_stored_result_when_the_model_says_so():
    rows = [("Wo farme ich Magiestoff?", "Sengende Schlucht …", stored_result(FARM)), ("Hallo?", "Hi", None)]
    start, state = _followup(FollowUp(is_question=True, question="Welchen Rang hat Hinterlands?",
                                      from_previous=True), rows)
    assert start == {"question": "Welchen Rang hat Hinterlands?", "previous": FARM}
    assert state["input_tokens"] == 13 and state["question"] == "Welchen Rang hat Hinterlands?"


def test_followup_queries_again_without_the_flag_or_without_a_stored_result():
    rows = [("Wo farme ich Magiestoff?", "…", stored_result(FARM))]
    start, _ = _followup(FollowUp(is_question=True, question="Und Runenstoff?"), rows)
    # Ohne Flag fragt der Graph neu, der letzte Lauf kommt nur für die Gear-Regel mit.
    assert start == {"question": "Und Runenstoff?", "last_graph": FARM}
    start, _ = _followup(FollowUp(is_question=True, question="Rang?", from_previous=True), [("a", "b", None)])
    assert start == {"question": "Rang?"}


def test_answer_row_keeps_the_graph_result():
    assert "graph_result" in INSERT_ANSWER and "graph_result" in THREAD_HISTORY
    pool = FakePool()
    message = MagicMock()
    message.id, message.channel.id = 11, 5
    message.add_reaction = AsyncMock()
    bot = SimpleNamespace(pool=pool, unit_emojis={})
    state = {"answer": "Rang 4", "language": "de", "answered": True, "sources": [], "input_tokens": 1,
             "output_tokens": 1, "graph_result": FARM}
    asyncio.run(post_answer(bot, state, AsyncMock(return_value=message), "Frage", 1, 10, 7))
    params = pool.conn.executed[0][1]
    assert params[-1].obj == stored_result(FARM)
    asyncio.run(post_answer(bot, {**state, "graph_result": None}, AsyncMock(return_value=message), "F", 1, 10, 7))
    assert pool.conn.executed[1][1][-1] is None

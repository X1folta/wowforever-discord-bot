import asyncio
import importlib.util
from pathlib import Path

from wowbot.goldset import case_start, plain
from wowbot.item_cards import ItemCard, ItemDrop
from wowbot.kg_queries import GraphResult
from wowbot.llm import Completion, FollowUp, GraphQuery

spec = importlib.util.spec_from_file_location("run_eval", Path(__file__).parent.parent / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def checks(case, answer):
    return run_eval.score(case, {"answer": answer, "answered": True}, None)


def test_contains_ignores_markdown_and_spacing():
    case = {"contains": [["Platz 4", "Rang 4"]], "not_contains": ["Platz 5", "Rang 5"]}
    for answer in ("den **Rang** 4", "den Rang **4**", "auf `Platz`\n  4", "_Rang_ 4"):
        assert checks(case, answer) == {"refusal": True, "contains": True, "not_contains": True}, answer
    assert not checks(case, "auf **Platz 5**")["not_contains"]
    assert plain("a **b**  __c__\n`d` *e*") == "a b c d e"


def test_text_checks_include_item_cards_but_count_does_not():
    card = ItemCard(id=1, name="Quellgurt", quality="rare", slot="waist", armor_type="mail", weapon_type=None,
                    item_level=55, required_level=50, drop=ItemDrop("Quellfürst", 15.0), deviates_from="plate")
    case = {"contains": ["Kette, nicht Platte"], "contains_any": ["Quellgurt"], "not_contains": ["Best in Slot"]}
    state = {"answer": "Kette (nicht Platte): Gurt", "answered": True, "language": "de", "item_cards": [card]}
    assert run_eval.score(case, state, None) == {"refusal": True, "contains": True, "contains_any": True,
                                                  "not_contains": True}
    assert not run_eval.score(case, {**state, "item_cards": []}, None)["contains"]
    # Die Chance in der Karte zählt nicht als genannte Anzahl.
    assert not run_eval.score({}, state, 15)["count"]


def test_contains_accepts_alternatives():
    case = {"contains": [["Blackrock", "Schwarzfels"]]}
    assert checks(case, "unterhalb des Schwarzfelsvulkans")["contains"]
    assert checks(case, "im Blackrock")["contains"]
    assert not checks(case, "im Vulkan")["contains"]


def test_contains_still_requires_every_entry():
    case = {"contains": ["Leinenstoff", ["Grobes Sprengpulver", "Coarse Blasting Powder"]]}
    assert checks(case, "Leinenstoff und Coarse Blasting Powder")["contains"]
    assert not checks(case, "nur Leinenstoff")["contains"]


def test_contains_any_needs_one_fact():
    case = {"contains_any": [["Durotan"], ["Kriegshäuptling", "Warchief"], ["Orgrimmar"]]}
    assert checks(case, "Thrall ist der Warchief der Horde")["contains_any"]
    assert not checks(case, "Thrall ist ein Orc")["contains_any"]
    assert "contains" not in checks(case, "x")


def test_contains_any_with_min():
    case = {"contains_any": {"min": 2, "facts": [["Blackrock", "Schwarzfels"], ["Feuerlande", "Firelands"], ["Molten Core"]]}}
    assert checks(case, "Er lebt unter dem Schwarzfels und stammt aus den Feuerlanden")["contains_any"]
    assert not checks(case, "Er lebt unter dem Schwarzfels")["contains_any"]


def test_alternatives_of_one_fact_count_once():
    case = {"contains_any": {"min": 2, "facts": [["Feuerfürst", "Feuerlord", "Firelord"], ["Feuerlande"]]}}
    assert not checks(case, "der Feuerlord, auch Firelord genannt")["contains_any"]


def graph_state(pattern="item_sources", faction="horde", data=None, used=True):
    return {"answer": "x", "answered": True, "graph_query": GraphQuery(pattern=pattern, entity="x", faction=faction),
            "graph_result": GraphResult(pattern, data or {}), "sources": [{"kind": "graph"}] if used else []}


def test_graph_checks_pattern_faction_and_use():
    case = {"graph_pattern": "item_sources", "graph_faction": "horde", "graph_used": True}
    assert run_eval.score(case, graph_state(), None) == {
        "refusal": True, "graph_pattern": True, "graph_faction": True, "graph_used": True}
    result = run_eval.score(case, graph_state(pattern="material_sources", faction="any", used=False), None)
    assert not (result["graph_pattern"] or result["graph_faction"] or result["graph_used"])


def test_graph_checks_fail_without_graph_route():
    case = {"graph_pattern": "item_sources", "graph_faction": "horde", "graph_used": True}
    result = run_eval.score(case, {"answer": "x", "answered": True, "sources": [{"kind": "sql"}]}, None)
    assert result == {"refusal": True, "graph_pattern": False, "graph_faction": False, "graph_used": False}


def test_graph_contains_finds_a_marked_entry_anywhere_in_the_result():
    data = {"farm_zones": [], "single_npcs": [{"id": "npc:1245", "name_en": "Kogan Forgestone", "attackable_by": "horde"}]}
    case = {"graph_contains": [{"name_en": "Kogan Forgestone", "attackable_by": "horde"}]}
    assert run_eval.score(case, graph_state(data=data), None)["graph_contains"]
    data["single_npcs"][0]["attackable_by"] = "both"
    assert not run_eval.score(case, graph_state(data=data), None)["graph_contains"]
    assert not run_eval.score(case, {"answer": "x", "answered": True}, None)["graph_contains"]


class FollowUpLLM:
    def __init__(self, parsed):
        self.parsed, self.prompts = parsed, []

    async def complete(self, system, user, schema):
        self.prompts.append(user)
        return Completion(self.parsed, 1, 1)


def test_history_rewrites_the_question_like_the_bot():
    llm = FollowUpLLM(FollowUp(is_question=True, question="Was sind die Stats von Rak'shiri?"))
    case = {"question": "Was sind seine Stats", "history": [["Gibt es ein Pet in Winterspring?", "Ja, Rak'shiri"]]}
    assert asyncio.run(case_start(llm, case)) == {"question": "Was sind die Stats von Rak'shiri?"}
    assert "Ja, Rak'shiri" in llm.prompts[0] and "Was sind seine Stats" in llm.prompts[0]
    assert asyncio.run(case_start(llm, {"question": "Wer ist Thrall?"})) == {"question": "Wer ist Thrall?"}
    assert len(llm.prompts) == 1
    ignored = FollowUpLLM(FollowUp(is_question=False))
    assert asyncio.run(case_start(ignored, case)) is None


STORED = {"pattern": "item_sources", "data": {"found": True, "farm_zones": [{"zone_de": "Hinterland"}]},
          "edge_sources": {"cmangos": 2}, "notes": ["classic"]}


def test_stored_result_comes_along_only_when_the_rewrite_asks_for_it():
    case = {"question": "Welche Mobs dort?", "history": [["Wo farme ich Magiestoff?", "Hinterland"]],
            "previous": STORED}
    asked = FollowUpLLM(FollowUp(is_question=True, question="Welche Mobs im Hinterland?", from_previous=True))
    start = asyncio.run(case_start(asked, case))
    assert start["previous"] == GraphResult.from_stored(STORED)
    fresh = FollowUpLLM(FollowUp(is_question=True, question="Welche Mobs im Hinterland?"))
    start = asyncio.run(case_start(fresh, case))
    assert "previous" not in start and start["last_graph"] == GraphResult.from_stored(STORED)


def test_previous_check_needs_the_stored_result():
    case = {"previous": STORED, "refusal_open": True}
    used = {"answer": "", "graph_status": {"status": "vorherig", "detail": None}}
    assert run_eval.score(case, used, None) == {"previous": True}
    queried = {"answer": "", "graph_status": {"status": "ok", "detail": None}}
    assert run_eval.score(case, queried, None) == {"previous": False}
    assert run_eval.score(case, {"answer": ""}, None) == {"previous": False}


def test_followup_check_needs_a_rewritten_question():
    case = {"history": [["a", "b"]], "refusal_open": True}
    assert run_eval.score(case, {"answer": "", "rewritten": "Frage?"}, None) == {"followup": True}
    assert run_eval.score(case, {"answer": "", "rewritten": None}, None) == {"followup": False}

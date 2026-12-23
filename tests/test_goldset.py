import asyncio
import json
from pathlib import Path

import pytest

from wowbot.agent_runs import current_meter
from wowbot.goldset import GOLDSET_VERSION, budget, graph_cases, latest_baseline, load_cases, run_cases


class FakeGraph:
    """Antwortet pro Frage mit festem Text und bucht feste Kosten auf den laufenden Meter."""

    def __init__(self, answers, cost=0.01):
        self.answers, self.cost, self.asked = answers, cost, []

    async def ainvoke(self, state):
        self.asked.append(state["question"])
        current_meter.get().cost_usd += self.cost
        answer = self.answers[state["question"]]
        if isinstance(answer, list):
            answer = answer.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"answer": answer, "answered": True, "route": "graph"}


def case(id_, contains):
    return {"id": id_, "question": f"Frage {id_}", "route": ["graph"], "contains": [contains]}


def baseline(passed: dict[str, bool], cost=0.01):
    return {"summary": {"goldset_version": GOLDSET_VERSION},
            "results": [{"id": id_, "checks": {"contains": ok}, "cost_usd": cost} for id_, ok in passed.items()]}


def test_graph_cases_are_the_ones_routed_to_the_graph():
    cases = [case("a", "x"), {"id": "b", "question": "?", "route": ["sql", "both"]}, {"id": "c", "question": "?"}]
    assert [c["id"] for c in graph_cases(cases)] == ["a"]
    assert graph_cases([{**case("d", "x"), "graph_update": False}]) == []
    real = graph_cases(load_cases(Path(__file__).parent.parent / "eval" / "goldset.jsonl"))
    assert real and all("graph" in c["route"] for c in real)


def test_latest_baseline_has_the_current_goldset_version(tmp_path):
    for name, version in (("baseline_v_20261201T000000Z.json", GOLDSET_VERSION),
                          ("baseline_v_20261214T000000Z.json", GOLDSET_VERSION),
                          ("baseline_old_20261220T000000Z.json", GOLDSET_VERSION - 1)):
        (tmp_path / name).write_text(json.dumps({"summary": {"goldset_version": version}, "name": name}), encoding="utf-8")
    assert latest_baseline(tmp_path)["name"] == "baseline_v_20261214T000000Z.json"
    assert latest_baseline(tmp_path / "leer") is None


def test_run_stops_before_the_limit_and_names_regressions():
    cases = [case("a", "Arathi"), case("b", "Winterspring"), case("c", "Felwood")]
    graph = FakeGraph({"Frage a": "In Arathi", "Frage b": "Keine Ahnung", "Frage c": "Felwood"})
    result = asyncio.run(run_cases(graph, None, cases, baseline({"a": True, "b": True, "c": False}), 0.035))
    assert graph.asked == ["Frage a", "Frage b", "Frage b"] and result.skipped == ["c"]
    assert result.cost_usd == pytest.approx(0.03)
    assert (result.passed, result.total, result.regressions) == (1, 2, ["b"])
    summary = result.summary()
    assert summary["regressions"] == ["b"] and summary["skipped"] == ["c"] and summary["passed"] == 1
    assert [r["attempts"] for r in summary["cases"]] == [1, 2] and summary["cases"][1]["cost_usd"] == 0.02


def test_a_case_failing_twice_is_a_regression_even_if_the_baseline_failed():
    cases = [case("a", "Arathi"), case("b", "Felwood")]
    graph = FakeGraph({"Frage a": "Keine Ahnung", "Frage b": "Keine Ahnung"})
    result = asyncio.run(run_cases(graph, None, cases, baseline({"a": False}), 1.0))
    assert graph.asked == ["Frage a", "Frage a", "Frage b", "Frage b"]
    assert result.regressions == ["a", "b"] and result.retried == []


def test_a_case_passing_on_retry_counts_as_passed():
    graph = FakeGraph({"Frage a": ["Keine Ahnung", "In Arathi"]})
    result = asyncio.run(run_cases(graph, None, [case("a", "Arathi")], None, 1.0))
    assert (result.passed, result.regressions, result.retried) == (1, [], ["a"])
    assert result.cases[0]["attempts"] == 2 and result.cost_usd == pytest.approx(0.02)


def test_a_retry_beyond_the_limit_is_not_run():
    graph = FakeGraph({"Frage a": "Keine Ahnung"})
    result = asyncio.run(run_cases(graph, None, [case("a", "Arathi")], baseline({"a": True}), 0.015))
    assert graph.asked == ["Frage a"] and result.unconfirmed == ["a"] and result.regressions == []
    assert result.summary()["unconfirmed"] == ["a"]


def test_a_failing_case_does_not_stop_the_run():
    cases = [case("a", "Arathi"), case("b", "Felwood")]
    graph = FakeGraph({"Frage a": RuntimeError("LLM weg"), "Frage b": "Felwood"})
    result = asyncio.run(run_cases(graph, None, cases, None, 1.0))
    assert [(r["id"], r["passed"]) for r in result.cases] == [("a", False), ("b", True)]
    assert "LLM weg" in result.cases[0]["error"] and result.regressions == ["a"]


def test_budget_is_capped_by_run_and_month():
    assert budget(0.02, 0.20, 0.0) == pytest.approx(0.02)
    assert budget(0.02, 0.20, 0.19) == pytest.approx(0.01)
    assert budget(0.02, 0.20, 0.25) == 0

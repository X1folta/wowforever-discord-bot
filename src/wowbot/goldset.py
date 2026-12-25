"""Goldset: Bewertung der Fälle für eval/run_eval.py und die Prüfung eines Graph-Updates im Bot (ADR-036)."""

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from wowbot.agent_runs import Meter, current_meter
from wowbot.bot.item_view import card_text
from wowbot.followup import rewrite_followup
from wowbot.kg_queries import GraphResult

log = logging.getLogger(__name__)

# Bei jeder Änderung an Fällen oder Prüfregeln erhöhen, ältere Läufe behalten ihre Version.
GOLDSET_VERSION = 7


def ratio(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


MARKDOWN = re.compile(r"\*\*|__|[*_`]")
SPACE = re.compile(r"\s+")


def plain(text: str) -> str:
    """Ohne Markdown-Zeichen und mit einfachem Leerraum, sonst trennt etwa „den Rang **4**“ den Fakt."""
    return SPACE.sub(" ", MARKDOWN.sub("", text)).strip()


def mentions(answer: str, fact: str | list[str]) -> bool:
    """Ein Fakt ist ein Wort oder eine Liste gleichwertiger Schreibweisen (DE und EN)."""
    return any(plain(text) in plain(answer) for text in ([fact] if isinstance(fact, str) else fact))


def shown_text(state: dict) -> str:
    """Antwort samt Itemkarten, in Discord stehen die Karten direkt unter dem Text."""
    lang = "de" if state.get("language") == "de" else "en"
    return "\n".join([state["answer"], *(card_text(card, lang) for card in state.get("item_cards") or [])])


def contains_entry(data, wanted: dict) -> bool:
    """Sucht im Graph-Ergebnis an beliebiger Stelle einen Eintrag mit allen Werten aus wanted."""
    if isinstance(data, dict):
        if all(data.get(key) == value for key, value in wanted.items()):
            return True
        return any(contains_entry(value, wanted) for value in data.values())
    if isinstance(data, list):
        return any(contains_entry(value, wanted) for value in data)
    return False


async def case_start(llm, case: dict) -> dict | None:
    """Startzustand wie im Bot: Verlauf wird erst umgeschrieben, None heisst, er hätte nicht geantwortet.
    previous ist ein gespeichertes Graph-Ergebnis wie in answers.graph_result."""
    if not case.get("history"):
        return {"question": case["question"]}
    rewritten = await rewrite_followup(llm, [tuple(pair) for pair in case["history"]], case["question"])
    question = rewritten.parsed.question.strip()
    if not rewritten.parsed.is_question or not question:
        return None
    start: dict = {"question": question}
    if case.get("previous"):
        key = "previous" if rewritten.parsed.from_previous else "last_graph"
        start[key] = GraphResult.from_stored(case["previous"])
    return start


async def case_state(graph: Any, llm: Any, case: dict) -> dict:
    start = await case_start(llm, case)
    state = {"answer": "", "answered": False, "sources": []} if start is None else await graph.ainvoke(start)
    state["rewritten"] = start["question"] if start and case.get("history") else None
    return state


def score(case: dict, state: dict, expected_count: int | None) -> dict:
    answer, shown = state["answer"], shown_text(state)
    hit_keys = {hit.key for hit in state.get("hits") or []}
    checks: dict[str, bool] = {}
    if "route" in case:
        checks["route"] = state.get("route") in case["route"]
    if "expected" in case:
        checks["recall"] = all(key in hit_keys for key in case["expected"])
    if not case.get("refusal_open"):
        checks["refusal"] = bool(state.get("answered")) != bool(case.get("must_refuse"))
    if "contains" in case:
        checks["contains"] = all(mentions(shown, fact) for fact in case["contains"])
    if "contains_any" in case:
        # Liste von Fakten (min 1) oder {"min": n, "facts": [...]}.
        spec = case["contains_any"]
        facts, needed = (spec, 1) if isinstance(spec, list) else (spec["facts"], spec.get("min", 1))
        checks["contains_any"] = sum(mentions(shown, fact) for fact in facts) >= needed
    if "not_contains" in case:
        checks["not_contains"] = not any(mentions(shown, text) for text in case["not_contains"])
    if "sql_contains" in case:
        checks["sql"] = all(text.lower() in (state.get("sql") or "").lower() for text in case["sql_contains"])
    if "not_sql_contains" in case:
        checks["not_sql"] = not any(text.lower() in (state.get("sql") or "").lower() for text in case["not_sql_contains"])
    if expected_count is not None:
        checks["count"] = str(expected_count) in answer
    graph_query, graph_result = state.get("graph_query"), state.get("graph_result")
    if "graph_pattern" in case:
        checks["graph_pattern"] = graph_query is not None and graph_query.pattern == case["graph_pattern"]
    if "graph_faction" in case:
        checks["graph_faction"] = graph_query is not None and graph_query.faction == case["graph_faction"]
    if "graph_used" in case:
        used = any(source.get("kind") == "graph" for source in state.get("sources") or [])
        checks["graph_used"] = used == case["graph_used"]
    if "graph_contains" in case:
        data = graph_result.data if graph_result is not None else {}
        checks["graph_contains"] = all(contains_entry(data, wanted) for wanted in case["graph_contains"])
    if "history" in case:
        checks["followup"] = bool(state.get("rewritten"))
    if "previous" in case:
        # Die Antwort kommt aus dem gespeicherten Ergebnis, ohne neue Abfrage.
        checks["previous"] = (state.get("graph_status") or {}).get("status") == "vorherig"
    return checks


def load_cases(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def graph_cases(cases: list[dict]) -> list[dict]:
    """Fälle, die über den Wissensgraphen laufen sollen. Nur diese prüft ein Graph-Update.
    graph_update false nimmt einen Fall heraus, der nicht in 5 von 5 Läufen besteht."""
    return [case for case in cases if "graph" in case.get("route", []) and case.get("graph_update", True)]


STAMP = re.compile(r"_(\d{8}T\d{6}Z)\.json$")


def latest_baseline(folder: Path, version: int = GOLDSET_VERSION) -> dict | None:
    """Neueste Baseline mit derselben Goldset-Version, ältere bewerten nach anderen Regeln."""
    found = []
    for path in folder.glob("baseline_*.json") if folder.is_dir() else []:
        stamp = STAMP.search(path.name)
        data = json.loads(path.read_text(encoding="utf-8"))
        if stamp and data.get("summary", {}).get("goldset_version") == version:
            found.append((stamp.group(1), data))
    return max(found, key=lambda item: item[0])[1] if found else None


def budget(run_usd: float, month_usd: float, month_spent: float) -> float:
    return max(0.0, min(run_usd, month_usd - month_spent))


# Ohne Baseline-Wert für einen Fall, grob ein Graph-Fall mit Haiku.
DEFAULT_CASE_USD = 0.002


@dataclass
class GoldsetResult:
    cases: list[dict] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    regressions: list[str] = field(default_factory=list)
    retried: list[str] = field(default_factory=list)
    unconfirmed: list[str] = field(default_factory=list)
    cost_usd: float = 0.0

    @property
    def passed(self) -> int:
        return sum(case["passed"] for case in self.cases)

    @property
    def total(self) -> int:
        return len(self.cases)

    def summary(self) -> dict:
        return {"goldset_version": GOLDSET_VERSION, "passed": self.passed, "total": self.total,
                "regressions": self.regressions, "retried": self.retried, "unconfirmed": self.unconfirmed,
                "skipped": self.skipped, "cost_usd": round(self.cost_usd, 6), "cases": self.cases}


async def _attempt(graph: Any, llm: Any, case: dict) -> tuple[dict, float]:
    meter = Meter()
    token = current_meter.set(meter)
    entry: dict = {"id": case["id"]}
    try:
        state = await case_state(graph, llm, case)
        entry["checks"] = score(case, state, None)
        entry["passed"] = all(entry["checks"].values())
    except Exception as error:
        log.exception("Goldset-Fall %s fehlgeschlagen", case["id"])
        entry.update(checks={}, passed=False, error=str(error))
    finally:
        current_meter.reset(token)
    return entry, meter.cost_usd


async def run_cases(graph: Any, llm: Any, cases: list[dict], baseline: dict | None, limit_usd: float) -> GoldsetResult:
    """Jeder Fall muss bestehen, ein Fehlschlag läuft einmal neu. Die Baseline liefert nur die Kostenschätzung."""
    before = {r["id"]: r for r in (baseline or {}).get("results", [])}
    result = GoldsetResult()
    for case in cases:
        expected = before.get(case["id"], {}).get("cost_usd", DEFAULT_CASE_USD)
        if result.cost_usd + expected > limit_usd:
            result.skipped.append(case["id"])
            continue
        entry, cost = await _attempt(graph, llm, case)
        result.cost_usd += cost
        attempts = 1
        if not entry["passed"]:
            if result.cost_usd + expected > limit_usd:
                result.unconfirmed.append(case["id"])
            else:
                entry, retry_cost = await _attempt(graph, llm, case)
                result.cost_usd += retry_cost
                cost += retry_cost
                attempts = 2
                (result.retried if entry["passed"] else result.regressions).append(case["id"])
        entry.update(attempts=attempts, cost_usd=round(cost, 6))
        result.cases.append(entry)
    return result

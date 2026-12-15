"""Lässt das Goldset durch den echten Graphen laufen und misst Routing, Recall und Absagen."""

import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from psycopg_pool import AsyncConnectionPool

from wowbot.agent_runs import Meter, MeteredLLM, current_meter
from wowbot.cards import CardBuilder
from wowbot.config import Settings
from wowbot.corrections import CorrectionStore
from wowbot.db import apply_schema, configure_async
from wowbot.graph import build_graph
from wowbot.kg_queries import GraphRunner
from wowbot.links import LinkResolver
from wowbot.llm import AnthropicLLM
from wowbot.places import PlaceResolver
from wowbot.retrieval import Retriever
from wowbot.sql_tools import SqlRunner

HERE = Path(__file__).parent
# Bei jeder Änderung an Fällen oder Prüfregeln erhöhen, ältere Läufe behalten ihre Version.
GOLDSET_VERSION = 2


def ratio(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def mentions(answer: str, fact: str | list[str]) -> bool:
    """Ein Fakt ist ein Wort oder eine Liste gleichwertiger Schreibweisen (DE und EN)."""
    return any(text in answer for text in ([fact] if isinstance(fact, str) else fact))


def score(case: dict, state: dict, expected_count: int | None) -> dict:
    answer = state["answer"]
    hit_keys = {hit.key for hit in state.get("hits") or []}
    checks: dict[str, bool] = {}
    if "route" in case:
        checks["route"] = state.get("route") in case["route"]
    if "expected" in case:
        checks["recall"] = all(key in hit_keys for key in case["expected"])
    if not case.get("refusal_open"):
        checks["refusal"] = bool(state.get("answered")) != bool(case.get("must_refuse"))
    if "contains" in case:
        checks["contains"] = all(mentions(answer, fact) for fact in case["contains"])
    if "contains_any" in case:
        # Liste von Fakten (min 1) oder {"min": n, "facts": [...]}.
        spec = case["contains_any"]
        facts, needed = (spec, 1) if isinstance(spec, list) else (spec["facts"], spec.get("min", 1))
        checks["contains_any"] = sum(mentions(answer, fact) for fact in facts) >= needed
    if "not_contains" in case:
        checks["not_contains"] = not any(text in answer for text in case["not_contains"])
    if "sql_contains" in case:
        checks["sql"] = all(text.lower() in (state.get("sql") or "").lower() for text in case["sql_contains"])
    if "not_sql_contains" in case:
        checks["not_sql"] = not any(text.lower() in (state.get("sql") or "").lower() for text in case["not_sql_contains"])
    if expected_count is not None:
        checks["count"] = str(expected_count) in answer
    return checks


async def main() -> None:
    settings = Settings()
    apply_schema(settings.database_url)
    pool = AsyncConnectionPool(
        settings.database_url, min_size=1, max_size=2, open=False, configure=configure_async
    )
    await pool.open(wait=True)
    graph = build_graph(
        # Gleiche Wiederholungen und Preise wie im Bot, ein Modell ohne Preis bricht sofort ab.
        MeteredLLM(AnthropicLLM(settings.anthropic_api_key, settings.llm_model), settings.llm_model),
        Retriever(pool, settings.embedding_model),
        LinkResolver(pool),
        CardBuilder(pool),
        SqlRunner(pool),
        PlaceResolver(pool),
        CorrectionStore(pool, settings.embedding_model),
        settings.retrieval_top_k,
        kg=GraphRunner(pool),
    )
    cases = [json.loads(line) for line in (HERE / "goldset.jsonl").read_text(encoding="utf-8").splitlines()]
    results = []
    for case in cases:
        expected_count = None
        if "contains_sql_count" in case:
            async with pool.connection() as conn:
                row = await (await conn.execute(case["contains_sql_count"])).fetchone()
            expected_count = row[0]
        started = time.monotonic()
        meter = Meter()
        token = current_meter.set(meter)
        try:
            state = await graph.ainvoke({"question": case["question"]})
        finally:
            current_meter.reset(token)
        latency = time.monotonic() - started
        checks = score(case, state, expected_count)
        cost = meter.cost_usd
        results.append({
            "id": case["id"], "origin": case["origin"], "question": case["question"],
            "route": state.get("route"), "sql": state.get("sql"), "answered": state.get("answered"),
            "answer": state["answer"], "hits": [hit.key for hit in state.get("hits") or []],
            "checks": checks, "expected_count": expected_count,
            "latency_s": round(latency, 2), "cost_usd": round(cost, 6), "llm_errors": meter.errors,
        })
        marker = "ok " if all(checks.values()) else "FEHLER"
        print(f"{marker} {case['id']} route={state.get('route')} {latency:.1f}s {checks}")
    await pool.close()

    summary = {
        name: ratio([r["checks"][name] for r in results if name in r["checks"]])
        for name in ("route", "recall", "refusal", "contains", "contains_any", "not_contains", "sql", "not_sql", "count")
    }
    summary["goldset_version"] = GOLDSET_VERSION
    summary["all_checks"] = ratio([all(r["checks"].values()) for r in results])
    summary["latency_avg_s"] = round(sum(r["latency_s"] for r in results) / len(results), 2)
    summary["cost_total_usd"] = round(sum(r["cost_usd"] for r in results), 5)
    print("\n" + json.dumps(summary, indent=2))

    output = HERE / "results"
    output.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = output / f"{stamp}.json"
    path.write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Gespeichert: {path}")


if __name__ == "__main__":
    # psycopg kann unter Windows nicht mit der Standard-Eventloop arbeiten.
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())

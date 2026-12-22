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
from wowbot.goldset import GOLDSET_VERSION, case_question, load_cases, ratio, score
from wowbot.graph import build_graph
from wowbot.items import ItemLookup
from wowbot.kg_queries import GraphRunner
from wowbot.links import LinkResolver
from wowbot.llm import AnthropicLLM
from wowbot.places import PlaceResolver
from wowbot.retrieval import Retriever
from wowbot.sql_tools import SqlRunner

HERE = Path(__file__).parent


async def main() -> None:
    settings = Settings()
    apply_schema(settings.database_url)
    pool = AsyncConnectionPool(
        settings.database_url, min_size=1, max_size=2, open=False, configure=configure_async
    )
    await pool.open(wait=True)
    # Gleiche Wiederholungen und Preise wie im Bot, ein Modell ohne Preis bricht sofort ab.
    llm = MeteredLLM(AnthropicLLM(settings.anthropic_api_key, settings.llm_model), settings.llm_model)
    graph = build_graph(
        llm,
        Retriever(pool),
        LinkResolver(pool),
        CardBuilder(pool),
        SqlRunner(pool),
        PlaceResolver(pool),
        CorrectionStore(pool),
        settings.retrieval_top_k,
        kg=GraphRunner(pool),
        items=ItemLookup(pool),
    )
    cases = load_cases(HERE / "goldset.jsonl")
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
            question = await case_question(llm, case)
            if question is None:
                state = {"answer": "", "answered": False, "sources": []}
            else:
                state = await graph.ainvoke({"question": question})
            state["rewritten"] = question if case.get("history") else None
        finally:
            current_meter.reset(token)
        latency = time.monotonic() - started
        checks = score(case, state, expected_count)
        cost = meter.cost_usd
        results.append({
            "id": case["id"], "origin": case["origin"], "question": case["question"],
            "route": state.get("route"), "sql": state.get("sql"), "answered": state.get("answered"),
            "rewritten": state["rewritten"],
            "graph_query": state["graph_query"].model_dump() if state.get("graph_query") else None,
            "answer": state["answer"], "hits": [hit.key for hit in state.get("hits") or []],
            "checks": checks, "expected_count": expected_count,
            "latency_s": round(latency, 2), "cost_usd": round(cost, 6), "llm_errors": meter.errors,
        })
        marker = "ok " if all(checks.values()) else "FEHLER"
        print(f"{marker} {case['id']} route={state.get('route')} {latency:.1f}s {checks}")
    await pool.close()

    summary = {
        name: ratio([r["checks"][name] for r in results if name in r["checks"]])
        for name in ("route", "recall", "refusal", "contains", "contains_any", "not_contains", "sql", "not_sql", "count",
                     "graph_pattern", "graph_faction", "graph_used", "graph_contains", "followup")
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

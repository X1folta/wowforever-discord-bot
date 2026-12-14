import asyncio
import time

from test_graph import FakeLLM, FakeSql, answer, fake_graph, hit
from wowbot.bot.progress import STEP_LABELS, EditThrottle, StepStatus, stream_answer


def _steps(llm, hits, **fakes):
    seen = []

    async def on_step(name, language):
        seen.append((name, language))

    state = asyncio.run(stream_answer(fake_graph(llm, hits, **fakes), "Frage?", on_step))
    return seen, state


def test_stream_reports_steps_in_order():
    seen, state = _steps(FakeLLM("de", answer()), [hit()])
    assert [name for name, _ in seen] == ["analyze", "retrieve", "generate"]
    # Die Sprache ist erst nach der Analyse bekannt.
    assert seen[0][1] is None and seen[-1][1] == "de"
    assert state["answered"]

    llm = FakeLLM("en", answer(ids=("sql:result",)), route="sql")
    seen, _ = _steps(llm, [], sql=FakeSql([[{"n": 35}]]))
    assert [name for name, _ in seen] == ["analyze", "resolve_places", "run_sql", "generate"]


def test_final_message_equals_non_streaming():
    streamed = _steps(FakeLLM("de", answer(text="Das ist **Klaue von Scharfkralle**.")), [hit()])[1]
    plain = asyncio.run(
        fake_graph(FakeLLM("de", answer(text="Das ist **Klaue von Scharfkralle**.")), [hit()]).ainvoke({"question": "Frage?"})
    )
    for key in ("answer", "answered", "sources", "card", "language", "route", "input_tokens", "output_tokens"):
        assert streamed[key] == plain[key], key


def test_edit_throttle():
    edits = []

    async def edit(text):
        edits.append((time.monotonic(), text))

    async def burst():
        throttle = EditThrottle(edit, interval=0.2)
        for index in range(20):
            await throttle.update(f"Schritt {index}")
            await asyncio.sleep(0.01)
        await throttle.finish("fertig")

    asyncio.run(burst())
    times = [stamp for stamp, _ in edits]
    assert all(later - earlier >= 0.19 for earlier, later in zip(times, times[1:]))
    # Der erste Schritt kommt sofort, der letzte Stand bleibt nicht hängen.
    assert edits[0][1] == "Schritt 0" and edits[-1][1] == "fertig"
    assert len(edits) <= 4


def test_no_edit_after_finish():
    edits = []

    async def edit(text):
        edits.append(text)

    async def run():
        throttle = EditThrottle(edit, interval=0.2)
        await throttle.update("a")
        await throttle.update("b")
        await throttle.finish("fertig")
        await asyncio.sleep(0.3)

    asyncio.run(run())
    assert edits[-1] == "fertig" and "b" not in edits


def test_step_status_shows_done_and_current_step():
    status = StepStatus()
    assert status.text("analyze", None) == f"⏳ {STEP_LABELS['analyze']['de']} / {STEP_LABELS['analyze']['en']} …"
    text = status.text("retrieve", "en")
    assert text.splitlines() == [f"✓ {STEP_LABELS['analyze']['en']}", f"⏳ {STEP_LABELS['retrieve']['en']} …"]

"""Fortschritt bei /frag: der Graph läuft mit astream, die Nachricht zeigt den aktuellen Schritt.

Der Antworttext selbst kommt erst fertig, siehe ADR zum Streaming: Links, Absage ohne Quelle und
Hinweise entstehen nach dem Modellaufruf und würden gestreamten Text wieder ändern.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

STEP_LABELS = {
    "analyze": {"de": "Frage verstehen", "en": "Understanding the question"},
    "resolve_places": {"de": "Ort prüfen", "en": "Checking the place"},
    "run_sql": {"de": "Datenbank abfragen", "en": "Querying the database"},
    "run_graph": {"de": "Zusammenhänge nachschlagen", "en": "Looking up connections"},
    "retrieve": {"de": "Suchen", "en": "Searching"},
    "generate": {"de": "Antwort schreiben", "en": "Writing the answer"},
}
# Discord verträgt mehr, eine Bearbeitung pro Sekunde reicht und schont das Rate-Limit.
EDIT_INTERVAL = 1.0


async def stream_answer(graph, question: str, on_step: Callable[[str, str | None], Awaitable[None]]) -> dict:
    """Liefert denselben Endzustand wie ainvoke und meldet jeden begonnenen Schritt mit der Sprache, sobald bekannt."""
    state: dict = {}
    async for mode, payload in graph.astream({"question": question}, stream_mode=["tasks", "values"]):
        if mode == "values":
            state = payload
        # Der Start eines Tasks hat weder result noch error, nur sein Ende.
        elif "result" not in payload and "error" not in payload and payload["name"] in STEP_LABELS:
            await on_step(payload["name"], state.get("language"))
    return state


class StepStatus:
    """Baut den Text: erledigte Schritte mit Haken, der laufende mit Sanduhr."""

    def __init__(self):
        self.done: list[str] = []
        self.current: str | None = None

    @staticmethod
    def label(step: str, language: str | None) -> str:
        labels = STEP_LABELS[step]
        return labels[language] if language else f"{labels['de']} / {labels['en']}"

    def text(self, step: str, language: str | None) -> str:
        if self.current and self.current != step:
            self.done.append(self.current)
        self.current = step
        lines = [f"✓ {self.label(name, language)}" for name in self.done]
        return "\n".join([*lines, f"⏳ {self.label(step, language)} …"])


class EditThrottle:
    """Höchstens eine Bearbeitung pro interval. Zwischenstände werden verworfen, der letzte kommt verzögert."""

    def __init__(self, edit: Callable[[str], Awaitable[None]], interval: float = EDIT_INTERVAL):
        self.edit = edit
        self.interval = interval
        self.last = float("-inf")
        self.pending: str | None = None
        self.timer: asyncio.Task | None = None
        self.closed = False

    async def update(self, text: str) -> None:
        if self.closed:
            return
        self.pending = text
        if self.timer is None:
            self.timer = asyncio.create_task(self._send_when_allowed())

    async def _send_when_allowed(self) -> None:
        # asyncio weckt bis zu einer Uhrauflösung zu früh, unter Windows rund 15 ms. Deshalb erneut prüfen.
        while (wait := self.last + self.interval - time.monotonic()) > 0:
            await asyncio.sleep(wait)
        text, self.pending, self.timer = self.pending, None, None
        self.last = time.monotonic()
        await self.edit(text)

    async def finish(self, text: str) -> None:
        """Letzte Bearbeitung, ebenfalls im Takt. Danach ändert der Throttle nichts mehr."""
        self.closed = True
        if self.timer is not None:
            self.timer.cancel()
            try:
                await self.timer
            except asyncio.CancelledError:
                pass
            self.timer = None
        self.pending = text
        await self._send_when_allowed()

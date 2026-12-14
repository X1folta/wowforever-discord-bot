---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/llm
---

# ADR-017 Eigene Wiederholungen statt SDK

**Kontext:** Das Anthropic-SDK wiederholt fehlgeschlagene Aufrufe selbst. Diese Versuche waren unsichtbar: Sie tauchten weder im Log noch im Protokoll auf, und am Ende sah die Person nur einen allgemeinen Fehler.

**Entscheidung:**
- `max_retries=0` im SDK. `MeteredLLM` wiederholt selbst, höchstens drei Versuche, mit 2 und 5 Sekunden Wartezeit.
- Wiederholt werden nur Rate-Limit (429), Überlastung (529), andere 5xx und Timeouts. Validierungsfehler und andere 4xx nie, sie würden nur wieder scheitern.
- Jeder Fehlversuch landet im Log und in `agent_runs.errors`.
- Nach dem dritten Fehlschlag bekommt die Person eine klare Meldung, dass das Sprachmodell überlastet ist, und der Run endet als `failed`.

**Folgen:** Ausfälle beim Anbieter sind im Protokoll sichtbar und von Fehlern im Code unterscheidbar. Das Eval nutzt dieselbe Hülle und dieselben Regeln.

**Grenzen:** Die Wartezeit ist fest und beachtet den `retry-after`-Header nicht. Bei kurzen Lastspitzen reicht das, bei längeren Ausfällen hilft auch das SDK nicht.

Code: `src/wowbot/agent_runs.py`, [[llm.py]], [[run_eval.py]]

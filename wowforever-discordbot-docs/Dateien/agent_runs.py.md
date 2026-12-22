---
tags:
  - typ/datei
  - schicht/daten
  - thema/llm
code: "src/wowbot/agent_runs.py"
---

# agent_runs.py

Protokoll, Kosten und Budget aller LLM-Anfragen.

- `MeteredLLM`: Hülle um [[AnthropicLLM]], zählt Tokens und Kosten pro Aufruf und wiederholt bei Überlastung, Rate-Limit und Timeout höchstens dreimal
- `Meter` und `current_meter`: sammeln Kosten über alle Graph-Knoten einer Anfrage
- `run_question`: prüft das Tagesbudget, führt die Frage aus und schreibt genau einen Run, mit der Spur aus dem Zustand in `trace`. Eine Budget-Absage ist `over_budget`, im Thread kommt sie nur einmal pro Tag (`budget_refusals_since`)
- `run_system`: Run ohne Auftraggeber für Haiku und Begrüssung
- `PostgresRunStore`: SQL für `agent_runs`, genutzt auch von `/protokoll`

Siehe [[Agent-Läufe und Budget]], [[ADR-015 Agent-Läufe mit Protokoll und Tagesbudget]], [[ADR-017 Eigene Wiederholungen statt SDK]], [[ADR-027 Spur pro Frage in agent_runs]].

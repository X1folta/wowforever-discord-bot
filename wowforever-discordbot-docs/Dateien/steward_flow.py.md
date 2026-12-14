---
tags:
  - typ/datei
  - schicht/discord
  - thema/llm
  - thema/sicherheit
code: "src/wowbot/bot/steward_flow.py"
---

# bot/steward_flow.py

Verwalter-Aufträge als Graph mit Freigabe.

- `build_steward_graph`: Knoten `plan`, `await_approval`, `execute`, `record`
- `StewardFlow`: vorschlagen, entscheiden, zurücknehmen, ablaufen lassen. Prüft, wer klicken darf
- `PostgresStewardStore`: Zustandswechsel in `agent_runs`, atomar per UPDATE
- `StewardButton`: persistenter Button mit Run-ID im `custom_id`

Die Aktionen selbst und ihre Umkehrung stehen in `src/wowbot/bot/steward.py`. Siehe [[Freigabe mit Interrupt]] und [[ADR-016 Verwalter als Graph mit Freigabe]].

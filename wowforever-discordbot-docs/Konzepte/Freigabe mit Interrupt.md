---
tags:
  - typ/konzept
  - schicht/discord
  - thema/llm
  - thema/sicherheit
---

# Freigabe mit Interrupt

Ein Mensch gibt frei, bevor der Bot etwas auf dem Server verändert.

```mermaid
flowchart LR
  P[plan] --> A[await_approval]
  A -->|interrupt| W((Klick))
  W -->|Command resume| E[execute]
  E --> R[record]
```

1. `plan`: Das Modell wählt eine feste Aktion, der Code prüft die Grenzen.
2. `await_approval`: `interrupt()` hält den Graphen an. Der Zustand liegt im Postgres-Checkpointer unter der Run-ID.
3. Der Klick auf einen persistenten Button setzt mit `Command(resume=…)` fort, auch nach einem Neustart.
4. `execute` führt aus und speichert die Umkehrung, `record` schreibt das Ergebnis.

**Wer darf klicken:** die auftraggebende Person oder ein Admin. Der Wechsel auf `approved` ist ein atomares UPDATE, ein doppelter Klick führt nicht doppelt aus.

Code: [[steward_flow.py]], Entscheidung: [[ADR-016 Verwalter als Graph mit Freigabe]], Grundlage: [[LangGraph-Zustandsgraph]]

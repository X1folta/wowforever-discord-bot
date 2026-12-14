---
tags:
  - typ/datei
  - schicht/discord
  - thema/async
code: "src/wowbot/bot/progress.py"
---

# bot/progress.py

Schrittanzeige für `/frag`.

- `stream_answer`: liest den Graphen mit `astream` und meldet jeden gestarteten Knoten
- `StepStatus`: Text mit Häkchen für erledigte Schritte, zweisprachig bis die Sprache feststeht
- `EditThrottle`: bearbeitet die Nachricht höchstens einmal pro Sekunde, der letzte Stand geht nie verloren

Siehe [[ADR-018 Schrittanzeige statt Token-Streaming]] und [[Discord-Interaktionen]].

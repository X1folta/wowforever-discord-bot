---
tags:
  - typ/entscheidung
  - schicht/ingest
  - schicht/daten
  - meilenstein/m2
---

# ADR-003 Suchtext und Fakten trennen

**Kontext:** Jede Textänderung löst teures Neu-Embedding aus. Neue Felder wie Erfahrung sollten das nicht tun.

**Entscheidung:** Suchtexte stehen in `chunks`, Fakten in `entities.facts`. Beim Antworten werden beide kombiniert.

**Folgen:** [[facts.py]] läuft in Sekunden. Fakten verbessern aber nicht die Suche selbst.

Code: [[facts.py]], `format_context` in [[graph.py]]

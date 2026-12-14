---
tags:
  - typ/datei
  - schicht/eval
  - thema/tests
  - meilenstein/m2
code: "eval/goldset.jsonl"
---

# eval/goldset.jsonl

72 Testfragen, echte Fragen der Freunde und gezielte synthetische Fälle. Felder: `route`, `expected`, `contains`, `contains_any`, `not_contains`, `must_refuse`, `refusal_open`, `sql_contains`, `not_sql_contains`, `contains_sql_count`.

Ein Eintrag in `contains` darf eine Liste gleichwertiger Schreibweisen in DE und EN sein. `contains_any` verlangt mindestens `min` von mehreren Fakten, für offene Lore-Fragen. Seit Version 2, siehe [[ADR-014 Goldset-Prüfungen mit Alternativen]].

Grenze: Prüfungen wurden teils beim Fehlerbeheben geschärft. Ein hoher Wert ist deshalb kein Qualitätsbeweis.

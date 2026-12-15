---
tags:
  - typ/datei
  - schicht/eval
  - thema/tests
  - meilenstein/m2
code: "eval/goldset.jsonl"
---

# eval/goldset.jsonl

85 Testfragen, echte Fragen der Freunde und gezielte synthetische Fälle. Felder: `route`, `expected`, `contains`, `contains_any`, `not_contains`, `must_refuse`, `refusal_open`, `sql_contains`, `not_sql_contains`, `contains_sql_count`, `graph_pattern`, `graph_faction`, `graph_used`, `graph_contains`, `history`.

`graph_contains` ist eine Liste von Teilobjekten, die irgendwo im Graph-Ergebnis vorkommen müssen, etwa `{"name_en": "Kogan Forgestone", "attackable_by": "horde"}`. `history` ist eine Liste aus Frage und Antwort, die Frage des Falls gilt dann als Nachfrage im Thread.

Ein Eintrag in `contains` darf eine Liste gleichwertiger Schreibweisen in DE und EN sein. `contains_any` verlangt mindestens `min` von mehreren Fakten, für offene Lore-Fragen. Seit Version 2, siehe [[ADR-014 Goldset-Prüfungen mit Alternativen]]. Version 3 bringt die Fälle graph-01 bis graph-08 für die Route `graph`, siehe [[ADR-026 Goldset Version 3 mit Graph-Fällen]]. Version 4 ergänzt graph-09 bis graph-11 sowie item-01 und item-02 und stellt graph-02 auf den Silberwald um, siehe [[ADR-031 Goldset Version 4 mit Farm- und Itemfällen]].

Grenze: Prüfungen wurden teils beim Fehlerbeheben geschärft. Ein hoher Wert ist deshalb kein Qualitätsbeweis.

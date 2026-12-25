---
tags:
  - typ/datei
  - schicht/eval
  - thema/tests
  - meilenstein/m2
code: "eval/goldset.jsonl"
---

# eval/goldset.jsonl

87 Testfragen, echte Fragen der Freunde und gezielte synthetische Fälle. Felder: `route`, `expected`, `contains`, `contains_any`, `not_contains`, `must_refuse`, `refusal_open`, `sql_contains`, `not_sql_contains`, `contains_sql_count`, `graph_pattern`, `graph_faction`, `graph_used`, `graph_contains`, `history`, `previous`, `graph_update`.

`graph_contains` ist eine Liste von Teilobjekten, die irgendwo im Graph-Ergebnis vorkommen müssen, etwa `{"name_en": "Kogan Forgestone", "attackable_by": "horde"}`. `history` ist eine Liste aus Frage und Antwort, die Frage des Falls gilt dann als Nachfrage im Thread. `previous` ist ein gespeichertes Graph-Ergebnis im Format von `answers.graph_result`. Die Prüfung `previous` besteht, wenn der Graph das Ergebnis ohne neue Abfrage nutzt (Status `vorherig`). `graph_update: false` nimmt einen Graph-Fall aus der Prüfung beim Graph-Update heraus. Dort kommt nur, was in 5 von 5 Läufen besteht, sonst meldet das Update Fehlalarme.

Ein Eintrag in `contains` darf eine Liste gleichwertiger Schreibweisen in DE und EN sein. Verglichen wird ohne Markdown-Zeichen und mit einfachem Leerraum, „den Rang **4**“ enthält also „Rang 4“. `contains_any` verlangt mindestens `min` von mehreren Fakten, für offene Lore-Fragen. Seit Version 2, siehe [[ADR-014 Goldset-Prüfungen mit Alternativen]]. Version 3 bringt die Fälle graph-01 bis graph-08 für die Route `graph`, siehe [[ADR-026 Goldset Version 3 mit Graph-Fällen]]. Version 4 ergänzt graph-09 bis graph-11 sowie item-01 und item-02 und stellt graph-02 auf den Silberwald um, siehe [[ADR-031 Goldset Version 4 mit Farm- und Itemfällen]]. Version 6 ergänzt graph-12, eine Nachfrage auf ein gespeichertes Graph-Ergebnis, und lässt bei pack-13 „100 %“ und „100 Prozent“ gelten, siehe [[Evaluation mit Goldset]]. Version 7 ergänzt gear-01, Ausrüstung für einen Krieger in BRD. syn-07 prüft seitdem den Inhalt statt der Route: mindestens 3 der Quests auf Stufe 30 in Ashenvale, über SQL oder `zone_quests`.

Grenze: Prüfungen wurden teils beim Fehlerbeheben geschärft. Ein hoher Wert ist deshalb kein Qualitätsbeweis.

---
tags:
  - typ/datei
  - schicht/eval
  - thema/tests
  - thema/graph
  - meilenstein/m5
code: "src/wowbot/goldset.py"
---

# goldset.py

Bewertung der Goldset-Fälle für [[run_eval.py]] und für die Prüfung eines Graph-Updates im Bot, siehe [[ADR-036 Goldset vor der Freigabe eines Graph-Updates]].

- `GOLDSET_VERSION`, `ratio`, `mentions`, `contains_entry`, `score`: die Prüfregeln, vorher in [[run_eval.py]]
- `plain`: entfernt `**`, `__`, `*`, `_` und Backticks und fasst Leerraum zusammen. `mentions` vergleicht Antwort und Fakt so, für `contains`, `contains_any` und `not_contains`
- `shown_text`: Antwort samt Text der Itemkarten aus [[item_view.py]]. Ab Version 7 prüfen `contains`, `contains_any` und `not_contains` diesen Text, weil die Karten in Discord direkt unter der Antwort stehen. Die Zählprüfung bleibt beim Antworttext, sonst zählte eine Dropchance als Anzahl
- `case_start`, `case_state`: Startzustand und Lauf eines Falls wie im Bot. Mit `history` wird die Frage erst umgeschrieben, mit `previous` kommt das gespeicherte Graph-Ergebnis mit, wenn die Umschreibung `from_previous` setzt, siehe [[ADR-041 Nachfragen aus dem gespeicherten Graph-Ergebnis]], sonst als `last_graph` wie im Bot
- `load_cases`, `graph_cases`: Fälle aus [[goldset.jsonl]], nur die mit Route `graph` und ohne `graph_update: false`
- `latest_baseline`: neueste Baseline mit derselben Goldset-Version
- `budget`: Grenze pro Lauf, gekürzt auf den Rest des Monats
- `run_cases`: lässt Fälle laufen, solange der nächste nach seinen Baseline-Kosten ins Limit passt. Ein Fehlschlag läuft einmal neu, scheitert er wieder, ist er ein Rückschritt
- `GoldsetResult.summary`: wird in `ingest_runs.goldset` gespeichert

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

- `GOLDSET_VERSION`, `ratio`, `mentions`, `contains_entry`, `case_question`, `score`: die Prüfregeln, vorher in [[run_eval.py]]
- `load_cases`, `graph_cases`: Fälle aus [[goldset.jsonl]], nur die mit Route `graph`
- `latest_baseline`: neueste Baseline mit derselben Goldset-Version
- `budget`: Grenze pro Lauf, gekürzt auf den Rest des Monats
- `run_cases`: lässt Fälle laufen, solange der nächste nach seinen Baseline-Kosten ins Limit passt. Ein Fehlschlag läuft einmal neu, scheitert er wieder, ist er ein Rückschritt
- `GoldsetResult.summary`: wird in `ingest_runs.goldset` gespeichert

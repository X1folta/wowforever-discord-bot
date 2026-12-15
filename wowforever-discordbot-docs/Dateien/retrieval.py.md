---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/rag
  - thema/sql
  - meilenstein/m1
code: "src/wowbot/retrieval.py"
---

# retrieval.py

Hybrid-Suche, siehe [[Hybrid-Suche]].

- Klassen: [[Retriever]], [[Hit]]
- `fts_query`: baut eine ODER-Abfrage aus Wörtern
- `reciprocal_rank_fusion`: siehe [[Reciprocal Rank Fusion]]
- `select_language`: nimmt den Chunk in der Antwortsprache, sonst Englisch

Die Namenssuche vergleicht über `name_key`, Apostrophe sind egal, siehe [[names.py]].

`MIN_COSINE = 0.40` ist eine Schätzung und noch nicht kalibriert.

---
tags:
  - typ/entscheidung
  - thema/rag
  - schicht/abfrage
  - meilenstein/m1
---

# ADR-006 Volltextsuche statt echtem BM25

**Kontext:** Das Projektziel nennt BM25. Das pgvector-Image bringt es nicht mit.

**Entscheidung:** Vorerst Postgres `ts_rank_cd` mit der Konfiguration `simple`, die nicht stemmt und damit für beide Sprachen passt.

**Offen:** Vergleich mit echtem BM25 über das Goldset.

Code: [[retrieval.py]], [[Hybrid-Suche]]

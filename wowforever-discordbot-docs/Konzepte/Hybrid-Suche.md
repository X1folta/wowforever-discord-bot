---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/rag
---

# Hybrid-Suche

Drei Rankings pro Suchanfrage, kombiniert per [[Reciprocal Rank Fusion]]:

1. **Vektor:** Kosinusähnlichkeit in `chunks.embedding`, findet Bedeutung
2. **Volltext:** `ts_rank_cd` auf `chunks.fts`, findet exakte Wörter, siehe [[ADR-006 Volltextsuche statt echtem BM25]], [[ADR-007 Orte im Code auflösen]]
3. **Namen:** Trigramme auf `name_en` und `name_de`, verzeiht Tippfehler

Ist der beste Vektorwert unter `MIN_COSINE` und gibt es keinen Namenstreffer, gilt die Frage als ohne Kontext.

Code: [[Retriever]]

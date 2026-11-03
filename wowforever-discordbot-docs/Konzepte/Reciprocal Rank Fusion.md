---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/rag
---

# Reciprocal Rank Fusion

Score pro Treffer: Summe von `1 / (k + rang)` über alle Rankings, hier `k = 60`.

**Vorteil:** Die Scores der Verfahren müssen nicht vergleichbar sein, nur die Reihenfolge zählt.

Code: `reciprocal_rank_fusion` in [[retrieval.py]]

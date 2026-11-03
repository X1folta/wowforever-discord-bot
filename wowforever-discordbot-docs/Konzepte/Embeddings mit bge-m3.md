---
tags:
  - typ/konzept
  - thema/rag
  - schicht/ingest
---

# Embeddings mit bge-m3

Mehrsprachiges Modell mit 1024 Dimensionen, MIT-Lizenz, Dateien rund 2.3 GB. Deutsche und englische Fragen treffen dieselben Inhalte, daher ein Chunk pro Sprache.

Der Ingest läuft auf der CPU, weil das Image CPU-Torch nutzt. Für künftige grosse Läufe ist die AMD 7900 XTX geplant. Für einzelne Fragen reicht die CPU.

Code: [[embeddings.py]]

---
tags:
  - typ/konzept
  - thema/rag
  - schicht/ingest
---

# Embeddings mit bge-m3

Mehrsprachiges Modell mit 1024 Dimensionen, MIT-Lizenz, Dateien rund 2.3 GB. Deutsche und englische Fragen treffen dieselben Inhalte, daher ein Chunk pro Sprache.

Ein ONNX-Modell in fester Revision für Ingest und Suche. Der Ingest läuft lokal mit DirectML auf der AMD 7900 XTX, der Bot auf dem Server mit der CPU, beide liefern dieselben Vektoren. Für einzelne Fragen reicht die CPU. Grund: [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]].

Code: [[encoder.py]]

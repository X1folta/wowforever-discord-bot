---
tags:
  - typ/datei
  - schicht/abfrage
  - schicht/ingest
  - thema/rag
  - thema/async
  - meilenstein/m1
code: "src/wowbot/embeddings.py"
---

# embeddings.py

Lädt das Modell einmal und berechnet normalisierte Vektoren, siehe [[Embeddings mit bge-m3]].

- `_model(name)`: `lru_cache` hält genau eine Modellinstanz
- `embed(texts, model_name, batch_size)`: Rückgabe als NumPy-Array

Das Rechnen blockiert, deshalb ruft [[Retriever]] es mit `asyncio.to_thread` auf, damit Discord-Ereignisse weiterlaufen.

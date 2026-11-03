---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/llm
  - thema/rag
  - meilenstein/m1
  - meilenstein/m2
code: "src/wowbot/graph.py"
---

# graph.py

Herz der Abfrage, siehe [[Abfrage-Ablauf]] und [[LangGraph-Zustandsgraph]].

- Zustand: [[QueryState]]
- Schnittstellen: `Searcher`, `Linker`, `Carder`, `SqlExecutor`, siehe [[Protocol-Schnittstellen]]
- Knoten in `build_graph`: `analyze`, `run_sql`, `retrieve`, `generate`, `refuse`
- Router: `after_analyze`, `after_sql`, `after_retrieve`
- Hilfen: `format_context`, `format_notes`, `small_text`, `_readable_places`

Regeln, die im Code statt im Prompt liegen:
- Ohne belegte Quelle wird abgesagt.
- Karte nur, wenn die wichtigste Quelle eine Quest ist.
- Scheitert SQL zweimal, bleibt die Suche als zweiter Weg.

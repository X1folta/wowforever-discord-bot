---
tags:
  - typ/ablauf
  - schicht/abfrage
  - thema/rag
  - thema/llm
  - meilenstein/m1
  - meilenstein/m2
---

# Abfrage-Ablauf

Umgesetzt in [[graph.py]] als [[LangGraph-Zustandsgraph]].

```mermaid
flowchart TD
  S[Start] --> A[analyze]
  A -->|search| R[retrieve]
  A -->|sql oder both| Q[run_sql]
  Q -->|sql erfolgreich| G[generate]
  Q -->|both oder sql gescheitert| R
  R -->|Treffer oder Zeilen| G
  R -->|nichts| X[refuse]
  G --> E[Ende]
  X --> E
```

1. **analyze:** [[QuestionAnalysis]] bestimmt Sprache, Route und Suchanfragen.
2. **run_sql:** Haiku schreibt ein SELECT, [[sql_tools.py]] prüft und führt es aus, siehe [[Text-to-SQL-Absicherung]]. Es gibt zwei Versuche.
3. **retrieve:** [[Retriever]] kombiniert Vektor, Volltext und Namen, siehe [[Hybrid-Suche]].
4. **generate:** Haiku antwortet nur aus dem Kontext und liefert [[GeneratedAnswer]]. Ohne belegbare Quelle wird abgesagt.
5. **Nachbereitung:** [[links.py]] verlinkt Namen, [[cards.py]] baut die Karte, [[provenance.py]] liefert den [[Quellenstatus]].

Der Bot in [[bot-main.py]] speichert danach Antwort, Tokens und Latenz in `answers`.

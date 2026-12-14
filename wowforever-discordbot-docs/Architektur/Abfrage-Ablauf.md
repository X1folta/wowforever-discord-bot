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
  A -->|sql oder both| P[resolve_places]
  P -->|alle Orte bekannt| Q[run_sql]
  P -->|unbekannt, both| R
  P -->|unbekannt, sql| Y[refuse_place]
  Y --> E
  Q -->|sql erfolgreich| G[generate]
  Q -->|both oder sql gescheitert| R
  R -->|Treffer oder Zeilen| G
  R -->|nichts| X[refuse]
  G --> E[Ende]
  X --> E
```

1. **analyze:** [[QuestionAnalysis]] bestimmt Sprache, Route, Suchanfragen und genannte Orte.
2. **resolve_places:** [[PlaceResolver]] löst Orte gegen die Daten auf, siehe [[Ortsprüfung]]. Unbekannte Orte ergeben bei `sql` eine Absage ohne weiteren LLM-Aufruf.
3. **run_sql:** Haiku schreibt ein SELECT, [[sql_tools.py]] prüft und führt es aus, siehe [[Text-to-SQL-Absicherung]]. Es gibt zwei Versuche.
4. **retrieve:** [[Retriever]] kombiniert Vektor, Volltext und Namen, siehe [[Hybrid-Suche]].
5. **generate:** Haiku antwortet nur aus dem Kontext und liefert [[GeneratedAnswer]]. Ohne belegbare Quelle wird abgesagt.
6. **Nachbereitung:** [[links.py]] verlinkt Namen, [[cards.py]] baut die Karte, [[provenance.py]] liefert den [[Quellenstatus]].

Vor dem Graphen prüft [[agent_runs.py]] das Tagesbudget. Bei `/frag` zeigt [[progress.py]] den aktuellen Knoten an. Der Bot in [[bot-main.py]] speichert danach Antwort, Tokens und Latenz in `answers` und genau einen Run in `agent_runs`, siehe [[Agent-Läufe und Budget]].

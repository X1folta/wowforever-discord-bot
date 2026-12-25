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
  A -->|sql, both oder Ort genannt| P[resolve_places]
  A -->|graph ohne Ort| K[run_graph]
  A -->|graph ohne Muster| R
  P -->|graph| K
  P -->|alle Orte bekannt| Q[run_sql]
  K -->|Ergebnis| G
  K -->|leer, ungültig oder Fehler| R
  P -->|unbekannt, both| R
  P -->|unbekannt, sql oder zone_quests| Y[refuse_place]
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
3. **run_graph:** Für Fragen über mehrere Schritte wählt die Analyse ein festes Muster als [[GraphQuery]], der [[GraphRunner]] führt es im [[Wissensgraph]] aus, siehe [[ADR-022 Feste Graph-Muster statt freier Abfragen]]. Der Analyse-Prompt beschreibt jedes Muster mit seinem Anwendungsfall, ein Test prüft, dass keines fehlt. Bei `zone_quests` mit unbekanntem Ort wird abgesagt, sonst fällt jeder Fehlschlag auf die Suche zurück.
4. **run_sql:** Haiku schreibt ein SELECT, [[sql_tools.py]] prüft und führt es aus, siehe [[Text-to-SQL-Absicherung]]. Es gibt bis zu drei Versuche, jeder sieht die Fehler der vorherigen. Nach einem Zeitlimit folgt nur noch ein Versuch, weil jeder weitere wieder das volle Limit von 3 Sekunden kosten kann.
5. **retrieve:** [[Retriever]] kombiniert Vektor, Volltext und Namen, siehe [[Hybrid-Suche]].
6. **generate:** Haiku antwortet nur aus dem Kontext und liefert [[GeneratedAnswer]]. Ohne belegbare Quelle wird abgesagt.
7. **Nachbereitung:** [[links.py]] verlinkt Namen, [[cards.py]] baut die Karte, [[item_cards.py]] die Itemkarten aus `item_ids`, [[item_view.py]] zeigt sie in Discord, [[provenance.py]] liefert den [[Quellenstatus]].

Vor dem Graphen prüft [[agent_runs.py]] das Tagesbudget. Bei `/frag` zeigt [[progress.py]] den aktuellen Knoten an. Der Bot in [[bot-main.py]] speichert danach Antwort, Tokens und Latenz in `answers` und genau einen Run in `agent_runs`, siehe [[Agent-Läufe und Budget]].

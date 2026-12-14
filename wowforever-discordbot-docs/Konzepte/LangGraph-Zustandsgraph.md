---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/llm
---

# LangGraph-Zustandsgraph

Knoten sind asynchrone Funktionen, die Teile von [[QueryState]] zurückgeben. Bedingte Kanten entscheiden über den nächsten Schritt.

**Warum LangGraph:** Der Ablauf hat Verzweigungen und Rückfallwege. Das bleibt explizit und testbar und lässt sich später um Nachfragen oder Tracing erweitern.

Code: [[graph.py]], Ablauf: [[Abfrage-Ablauf]]

**Zweiter Graph:** Der Verwalter nutzt `interrupt()` und einen Postgres-Checkpointer, damit ein Auftrag auf die Freigabe warten kann, auch über einen Neustart, siehe [[Freigabe mit Interrupt]].

**Streaming:** `/frag` liest den Graphen mit `astream` und zeigt den aktuellen Knoten an, siehe [[progress.py]].

---
tags:
  - typ/klasse
  - schicht/abfrage
  - thema/graph
  - thema/sicherheit
---

# GraphRunner

Führt eine geprüfte [[GraphQuery]] aus: `check_query`, dann das Muster innerhalb von `read_only` mit Leserolle, `READ ONLY` und 2 s Zeitlimit. Der Parameter `search_path` wählt mit `SHADOW_PATH` den Schattengraphen eines Graph-Updates, siehe [[ADR-034 Schattentabellen und Tausch per SQL]]. Liefert ein `GraphResult` mit Daten, Kantenquellen und Hinweisen.

Erstellt in [[bot-main.py]] und [[run_eval.py]], genutzt vom Knoten `run_graph` in [[graph.py]]. Definiert in [[kg_queries.py]].

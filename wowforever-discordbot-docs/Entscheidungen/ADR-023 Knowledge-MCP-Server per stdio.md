---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/graph
  - thema/sicherheit
  - meilenstein/m5
---

# ADR-023 Knowledge-MCP-Server per stdio

**Kontext:** Der [[Wissensgraph]] soll nicht nur dem Bot dienen. Werkzeuge wie Claude Code sollen ihn direkt abfragen können, ohne Zugriff auf Schreibrechte oder Rohdaten.

**Entscheidung:** Eigener [[Knowledge-MCP-Server]] in [[mcp_server.py]] mit dem offiziellen Python-SDK `mcp` 2.3.0 (MIT).
- Nur stdio, lokal gestartet. Kein offener Port.
- Fünf Tools, alle als nur lesend markiert: `search_entities`, `get_entity`, `neighbors`, `find_path`, `quest_chain`.
- Jede Abfrage läuft wie beim Bot über `read_only` aus [[kg_queries.py]]: Leserolle `wowbot_reader`, `READ ONLY`, 2 s Zeitlimit, nur die Views in `bot_read`.
- Jeder Knoten und jede Kante trägt `source`, `source_version`, `updated_at` und `trust`, siehe [[ADR-020 Quellenvorrang und Herkunft pro Zeile]].
- Höchstens 50 Ergebnisse pro Aufruf, mehr zeigt `truncated`. `find_path` sucht von beiden Enden, höchstens 4 Schritte und 5000 Kanten pro Suchschritt.
- `quest_chain` hat `direction` (`prev`, `next`, `both`). Die Bot-Route bleibt bei den Vorquests.
- Das SDK ist eine optionale Abhängigkeit (`pip install -e ".[mcp]"`). Das Bot-Image bleibt ohne, die MCP-Tests überspringen sich ohne SDK mit Hinweis.

**Warum Version 2:** Version 2 setzt auf die Protokollrevision 2026-07-28 und bedient ältere Clients weiter. Version 1 bekommt nur noch kritische Fehlerbehebungen, ein Umstieg später hätte `FastMCP` in `MCPServer` umbenennen müssen. Eine schlankere Variante ohne starlette und uvicorn gibt es nicht, `MCPServer` lädt sie schon beim Import.

**Windows:** psycopg async läuft nicht auf der Proactor-Loop, deshalb startet `main` mit der Selector-Loop. Geprüft mit dem SDK-Client als eigenem Prozess über stdio.

**Grenzen:** Die Tool-Annotationen sind Hinweise, die Sicherheit kommt aus Rolle und Transaktion. `find_path` liefert bei `truncated` einen Weg, der nicht der kürzeste sein muss.

Code: [[mcp_server.py]], [[kg_queries.py]]

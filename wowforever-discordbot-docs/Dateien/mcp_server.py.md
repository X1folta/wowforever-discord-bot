---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/graph
  - thema/sicherheit
  - meilenstein/m5
code: "src/wowbot/mcp_server.py"
---

# mcp_server.py

Der [[Knowledge-MCP-Server]]. Entscheidung: [[ADR-023 Knowledge-MCP-Server per stdio]].

- `GraphStore`: Schnittstelle mit `search`, `nodes`, `edges`, `edge_counts` und `chain`, siehe [[Protocol-Schnittstellen]]. Die Tests nutzen einen Speicher im Arbeitsspeicher.
- `PgGraphStore`: SQL auf die Graph-Views, jede Abfrage in einer eigenen Sitzung aus `read_only` ([[kg_queries.py]]). Eine Kante zwischen zwei gesuchten Knoten kommt dank `UNION` nur einmal.
- `shortest_path`: Breitensuche von beiden Enden, erweitert jeweils die kleinere Seite, bricht bei 5000 Kanten pro Schritt mit `truncated` ab.
- `NodeOut`, `EdgeOut`: übernehmen `owner` aus `props`, siehe [[ADR-033 Owner bestätigter Fakten]]
- `build_server`: registriert die fünf Tools mit pydantic-Ergebnissen, das SDK leitet daraus das Ausgabeschema ab. Ungültige IDs und Werte ergeben `ToolError` oder einen Prüffehler des SDK.
- `main`: Selector-Loop unter Windows, Logs nur nach stderr, weil stdout dem Protokoll gehört.

Starten: `python -m wowbot.mcp_server`, braucht `pip install -e ".[mcp]"` und `DATABASE_URL`.

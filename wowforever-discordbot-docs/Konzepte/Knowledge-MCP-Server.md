---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/graph
  - thema/sicherheit
  - meilenstein/m5
---

# Knowledge-MCP-Server

Stellt den [[Wissensgraph]] über das Model Context Protocol bereit, lokal per stdio. Entscheidung: [[ADR-023 Knowledge-MCP-Server per stdio]], Code: [[mcp_server.py]].

| Tool | Ergebnis |
|---|---|
| `search_entities(text, type?)` | Knoten nach Namen, Apostrophe egal, exakte Treffer zuerst |
| `get_entity(id)` | Knoten mit Eigenschaften und Kanten pro Beziehung und Richtung |
| `neighbors(id, rel?, direction?)` | Kanten mit den Knoten am anderen Ende |
| `find_path(from_id, to_id, max_hops)` | kürzester Weg, höchstens 4 Schritte |
| `quest_chain(quest_id, direction?)` | Vor- und Folgequests mit Kanten |

Jeder Knoten und jede Kante nennt die Herkunft mit `source`, `source_version`, `updated_at`, `trust` und `owner`. `owner` ist nur bei bestätigten Fakten gesetzt, siehe [[ADR-033 Owner bestätigter Fakten]].

## Sicherheit
Die Tools sind als nur lesend markiert, verlassen sich aber nicht darauf: Jede Abfrage läuft mit der Leserolle in einer `READ ONLY`-Transaktion mit Zeitlimit. Ein Test prüft, dass ein `UPDATE` scheitert.

## Einbinden
```bash
pip install -e ".[mcp]"
claude mcp add wowbot-knowledge -- .venv/Scripts/python -m wowbot.mcp_server
```
Der Server liest `DATABASE_URL` aus der `.env` im Startverzeichnis.

## Messung
Gegen die lokale Datenbank über stdio: 16 bis 62 ms pro Aufruf, `find_path` von Rak'shiri zu Leinenstoff 453 ms mit Abbruch an der Kantengrenze.

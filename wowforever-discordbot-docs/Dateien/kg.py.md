---
tags:
  - typ/datei
  - schicht/daten
  - thema/graph
  - meilenstein/m5
code: "src/wowbot/kg.py"
---

# kg.py

Feste Listen und Bausteine des [[Wissensgraph]].

- `NodeType`, `Relation`, `Source`, `Trust` als `StrEnum`. Ein Test hält sie gleich mit den CHECK-Regeln in [[schema.sql]].
- `SOURCE_PRIORITY`: bestätigt, Client, Questie, CMaNGOS, Wiki, abgeleitet, siehe [[ADR-020 Quellenvorrang und Herkunft pro Zeile]].
- `node_id` und `parse_id`: IDs wie `npc:10200`, ungültige IDs lösen `ValueError` aus.
- `Node` und `Edge`: unveränderliche Datenklassen mit `trust` aus der Quelle und `source_version`. Die Version gehört nicht zum Schlüssel einer Kante.

Genutzt von: [[ingest-graph.py]], [[kg_queries.py]], [[mcp_server.py]], [[commands.py]]

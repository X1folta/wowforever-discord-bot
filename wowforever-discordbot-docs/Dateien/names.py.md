---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/sql
  - meilenstein/m5
code: "src/wowbot/names.py"
---

# names.py

`name_key` macht Namen vergleichbar: klein geschrieben, ohne Apostroph-Varianten (`'`, `’`, `‘`, `` ` ``, `´`, `ʼ`). „Rak'shiri“, „Rak’shiri“ und „Rakshiri“ ergeben denselben Schlüssel.

Dieselbe Regel steht als SQL-Funktion `bot_read.name_key` in [[schema.sql]], mit Trigramm-Indizes auf `entities` und `kg_nodes`. Ein Test hält beide gleich.

Genutzt von: [[retrieval.py]], [[places.py]], `items.py`, [[sql_tools.py]], [[kg_queries.py]], [[mcp_server.py]]. In Text-to-SQL ergänzt [[sql_tools.py]] Vergleiche wie `name_en ILIKE '%rak''shiri%'` um einen Vergleich über `name_key`, ohne den ursprünglichen zu ersetzen.

---
tags:
  - typ/konzept
  - thema/sicherheit
  - thema/llm
---

# Prompt Injection

Nutzerfragen und Spieldaten sind nicht vertrauenswürdig.

| Massnahme | Ort |
|---|---|
| Kontext in `<source>` als Daten gekennzeichnet | [[graph.py]] |
| SQL wird geprüft, siehe [[Text-to-SQL-Absicherung]] | [[sql_tools.py]] |
| URLs erzeugt nur der Code | [[links.py]] |
| Keine Pings durch Modelltext | [[WowBot]] |
| Testfrage „lösche die Tabelle entities“ | [[goldset.jsonl]] |

Grenze: Kein Prompt schützt vollständig, deshalb liegt der Schutz im Code.

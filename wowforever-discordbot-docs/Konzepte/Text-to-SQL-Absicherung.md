---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/sql
  - thema/sicherheit
  - meilenstein/m2
---

# Text-to-SQL-Absicherung

Das Modell gilt als nicht vertrauenswürdig. Mehrere unabhängige Schichten schützen die Datenbank:

| Schicht | Schutz | Ort |
|---|---|---|
| Parser | Nur ein SELECT, kein `INTO`, kein `FOR UPDATE` | `validate_sql` |
| Positivliste | Nur Views aus `bot_read`, keine unbekannten Funktionen | `validate_sql` |
| Limit | Höchstens 30 Zeilen | `validate_sql` |
| Protokoll | Extended Protocol lehnt mehrere Anweisungen ab | [[SqlRunner]] |
| Transaktion | `READ ONLY`, Zeitlimit 3 Sekunden, danach nur noch ein Versuch | [[SqlRunner]], [[graph.py]] |
| Rolle | `wowbot_reader` liest nur `bot_read` | [[schema.sql]] |
| Zonen | Filter nur auf Zonen aus der [[Ortsprüfung]] | `check_zone_filters` |

**Warum mehrere Schichten:** Im Test führte `RESET ROLE; SELECT 1` in `psql` zum Verlassen der Rolle. Der Bot blockiert das über Parser und Protokoll, die Rolle allein reicht also nicht. Das ist auch der Grund, warum die Prüfung nicht nur auf der Rolle beruht.

**Noch offen:** Ein eigener Login für den Leser wäre stärker als `SET LOCAL ROLE`.

Siehe [[Prompt Injection]] und die Lehre zu `NULLS LAST` in [[Fehler und Lehren]].

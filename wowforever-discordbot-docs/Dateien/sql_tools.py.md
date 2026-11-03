---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/sql
  - thema/sicherheit
  - meilenstein/m2
code: "src/wowbot/sql_tools.py"
---

# sql_tools.py

Prüft und führt vom Modell erzeugtes SQL aus. Siehe [[Text-to-SQL-Absicherung]].

- `validate_sql`: parst mit sqlglot, erlaubt nur ein SELECT auf freigegebene Views, sperrt unbekannte Funktionen, setzt ein Limit und `NULLS LAST`
- `check_zone_filters`: lässt nur Zonen aus der [[Ortsprüfung]] als Filter zu
- `uses_column`: entscheidet, welche Hinweise zur Antwort gehören
- Klassen: [[SqlRunner]], [[UnsafeSql]]
- `SCHEMA_DESCRIPTION`: der Teil des Schemas, den das Modell sieht, inklusive `weapon_type`

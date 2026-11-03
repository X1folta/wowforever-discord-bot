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
- Klassen: [[SqlRunner]], [[UnsafeSql]]
- `SCHEMA_DESCRIPTION`: der Teil des Schemas, den das Modell sieht

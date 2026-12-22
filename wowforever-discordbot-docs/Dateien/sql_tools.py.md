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

- `validate_sql`: parst mit sqlglot, erlaubt nur ein SELECT auf freigegebene Views (seit [[ADR-029 Vorkommen als Spawnpunkte pro Zone]] auch `object_spawns`), sperrt unbekannte Funktionen, setzt ein Limit und `NULLS LAST`
- `_compare_names_by_key`: ergänzt `ILIKE` und `LIKE` auf Namensspalten um einen Vergleich über `name_key`, behält den ursprünglichen und behandelt `NOT` und `ESCAPE` richtig, siehe [[names.py]]
- erlaubte Funktionen: `similarity` und `name_key`. `unaccent` ist entfernt, die Erweiterung ist nicht installiert. [[SqlRunner]] setzt `search_path = bot_read, public`, damit die pg_trgm-Funktionen gefunden werden. Ein Datenbanktest ruft jede erlaubte Funktion einmal mit der Leserolle auf.
- `check_zone_filters`: lässt nur Zonen aus der [[Ortsprüfung]] als Filter zu
- `check_category_filters`: lehnt ein LIKE-Muster ab, das ohne `%` genau ein Gattungswort wie gem, Edelstein oder ore ist, auch in der Mehrzahl (Edelsteine, Erze, gems, ores). Namen, die es nur enthalten, etwa Linen Cloth oder Core, bleiben erlaubt.
- `uses_column`: entscheidet, welche Hinweise zur Antwort gehören
- `filters_column`: Spalte in WHERE, GROUP BY, HAVING oder einer Join-Bedingung. Der Hinweis „Ausgewertet nach den Zonen in QuestieDB“ kommt nur dann, eine Zone nur in der Ausgabe reicht nicht (real-15)
- Klassen: [[SqlRunner]], [[UnsafeSql]]
- `SCHEMA_DESCRIPTION`: der Teil des Schemas, den das Modell sieht, inklusive `weapon_type`

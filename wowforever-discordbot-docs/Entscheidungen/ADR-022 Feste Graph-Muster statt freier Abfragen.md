---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/graph
  - thema/llm
  - thema/sicherheit
  - meilenstein/m5
---

# ADR-022 Feste Graph-Muster statt freier Abfragen

**Kontext:** Der Bot soll Fragen über mehrere Schritte aus dem [[Wissensgraph]] beantworten. Ein Modell, das selbst rekursives SQL oder Graphabfragen schreibt, ist schwer zu prüfen und kann sehr teure Abfragen erzeugen.

**Entscheidung:** Neue Route `graph` mit fünf festen Mustern in [[kg_queries.py]]: `entity_details`, `quest_chain`, `material_sources`, `zone_quests`, `compare_to_family`.
- Das Modell wählt nur Muster und Werte ([[GraphQuery]]). Das SQL schreibt nie das Modell.
- `check_query` prüft vor der Ausführung Tiefe, Stufen, Namenslänge und Zonen. Zonen kommen nur aus der [[Ortsprüfung]].
- Ausführung über [[GraphRunner]] mit Leserolle, `READ ONLY` und 2 s Zeitlimit.
- Leeres Ergebnis, ungültige Werte oder ein Fehler führen zurück auf die bisherigen Routen, die Antwort fällt nie ganz aus.
- Jede Antwort aus dem Graphen nennt die Quellen der benutzten Kanten.
- `compare_to_family` vergleicht nur mit wilden Tieren derselben Familie und sagt das in der Antwort.
- `material_sources` gewichtet Farmorte nach Ertrag: erwartete Stückzahl pro Kill (Chance mal mittlere Menge) mal Spawns in der Zone. Abgelöst durch Stück pro 100 Kills, siehe [[ADR-028 Farmzonen nach Stück pro 100 Kills]]. NPCs mit nur einem Spawn stehen getrennt als einzelne NPCs mit hoher Chance. Wer welchen NPC angreifen kann, regelt [[ADR-024 Angreifbarkeit aus Fraktionsdaten]].

**Folgen:** Das Risiko bleibt so klein wie bei [[Text-to-SQL-Absicherung]], die Abfragen sind getestet und gegen echtes Postgres geprüft (Tests mit `@pytest.mark.db`). Neue Fragetypen brauchen ein neues Muster im Code.

**Grenzen:** Der Analyse-Prompt muss die Muster klar abgrenzen. Rezeptmaterialien ohne Herkunft bleiben bei SQL. Ob die neue Route das Goldset verbessert, zeigt erst Goldset Version 3.

Code: [[kg_queries.py]], [[graph.py]], [[llm.py]]

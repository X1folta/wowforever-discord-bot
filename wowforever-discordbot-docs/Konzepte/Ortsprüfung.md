---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/sql
  - thema/llm
  - meilenstein/m2
---

# Ortsprüfung

Das Modell nennt einen Ort nur wörtlich. Welche Zone gemeint ist, entscheidet der Code in [[PlaceResolver]], Grund: [[ADR-007 Orte im Code auflösen]].

1. Exakter Name in `zones`
2. Englischer oder einer der beiden deutschen Namen in `areas`, bei Teilgebieten weiter bis zur Hauptzone
3. Eindeutiges Präfix unter Zonen mit Quests, etwa Stormwind für Stormwind City
4. Tippfehler per Trigramm: Korrektur nur ab Wert 0.55 und mit 0.20 Abstand zur nächsten Zone, die Antwort nennt die Korrektur
5. Sonst Absage mit Vorschlägen

Die Schwellen sind an 24 Beispielen gemessen, also nicht statistisch belegt. Winterfell (0.53) darf nicht zu Winterspring werden.

Auch die Suchroute löst Orte auf. Eine genannte Zone wird dort zu einer eigenen Quelle `place:`, weil Zonen sonst nicht suchbar sind.

Danach prüft `check_zone_filters` in [[sql_tools.py]], dass das SQL nur diese Zonen nutzt. [[graph.py]] lehnt ausserdem SQL ab, das ein Teilgebiet in Namen sucht, denn das ergäbe fälschlich 0 Treffer. Bei einem Teilgebiet nennt die Antwort das Ergebnis der Hauptzone und sagt das auch.

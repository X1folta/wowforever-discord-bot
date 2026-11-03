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
2. Englischer oder deutscher Name in `areas`, bei Teilgebieten weiter bis zur Hauptzone
3. Eindeutiges Präfix unter Zonen mit Quests, etwa Stormwind für Stormwind City
4. Sonst Absage mit Vorschlägen per Trigramm

Danach prüft `check_zone_filters` in [[sql_tools.py]], dass das SQL nur diese Zonen nutzt. Bei einem Teilgebiet nennt die Antwort das Ergebnis der Hauptzone und sagt das auch.

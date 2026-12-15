---
tags:
  - typ/konzept
  - schicht/daten
  - thema/graph
  - meilenstein/m5
---

# Herkunft und Vertrauen

Jeder Knoten und jede Kante im [[Wissensgraph]] trägt vier Angaben. Regeln: [[ADR-020 Quellenvorrang und Herkunft pro Zeile]].

| Feld | Bedeutung |
|---|---|
| `source` | `confirmed`, `client`, `questie`, `cmangos`, `wiki`, `derived` |
| `trust` | folgt aus der Quelle: `confirmed`, `game_data` (Client, Questie, CMaNGOS), `wiki`, `derived` |
| `updated_at` | wann der Ingest die Zeile zuletzt geändert hat |
| `source_version` | Questie-Commit, Commit des CMaNGOS-Dumps, sonst leer |

## Doppelte Kanten
Liefern Questie und CMaNGOS dieselbe Kante, etwa einen Drop, stehen beide da. Questie sagt, dass es den Drop gibt, CMaNGOS liefert die Chancen. So bleibt sichtbar, wer was behauptet.

## Übersprungene Kanten
Fehlt ein Endpunkt, landet die Kante mit Grund `missing_node` in `kg_skipped`. Beim ersten Lauf waren es 1610, etwa Lehrerzauber ohne Namen im Client.

## Unterschied zum [[Quellenstatus]]
Der Quellenstatus beschreibt eine ganze Antwort für Nutzer. Herkunft und Vertrauen gelten pro Zeile und sind für Prüfungen und Werkzeuge gedacht.

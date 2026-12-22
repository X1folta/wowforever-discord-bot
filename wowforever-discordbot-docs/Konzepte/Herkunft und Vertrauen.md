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
Fehlt ein Endpunkt, landet die Kante in `kg_skipped`. Der Grund `nameless_node` heisst, jeder fehlende Endpunkt steht im Questie-Export nur ohne Namen oder als interner Platzhalter wie „(Only GM can see it)“. Diese Zeilen verwirft schon [[documents.py]], es ist keine Lücke in unseren Daten. `missing_node` bleibt für echte Lücken. Beim ersten Lauf waren es 1610 Kanten, etwa Lehrerzauber ohne Namen im Client. Am 2026-12-22 waren von 2585 übersprungenen Kanten 1331 `nameless_node`.

## Unterschied zum [[Quellenstatus]]
Der Quellenstatus beschreibt eine ganze Antwort für Nutzer. Herkunft und Vertrauen gelten pro Zeile und sind für Prüfungen und Werkzeuge gedacht.

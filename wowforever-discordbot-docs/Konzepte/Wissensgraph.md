---
tags:
  - typ/konzept
  - schicht/daten
  - schicht/abfrage
  - thema/graph
  - meilenstein/m5
---

# Wissensgraph

Knoten sind Spielobjekte, Kanten ihre Beziehungen. Beides liegt in Postgres, siehe [[ADR-021 Wissensgraph in Postgres]].

| Knotentyp | Beispiel |
|---|---|
| `npc`, `quest`, `item`, `object` | `npc:10200` Rak'shiri |
| `zone`, `family`, `spell` | `family:2` Katze |
| `fact` | bestätigte Angabe mit Bezug, siehe [[Bestätigte Fakten]] |

| Beziehung | Richtung |
|---|---|
| `starts_quest`, `ends_quest`, `objective_of` | NPC, Objekt oder Item zur Quest |
| `requires_quest`, `next_quest` | Quest zur Vorquest, Quest zur Folgequest |
| `rewards_item`, `drops`, `sold_by` | Quest zum Item, Quelle zum Item, Item zum Händler |
| `reagent_of`, `creates`, `teaches` | Material zum Zauber, Zauber zum Item, Lehrer oder Rezept zum Zauber |
| `spawns_in`, `part_of_zone`, `pet_family` | NPC zur Zone, Gebiet zur Zone, Tier zur Familie |
| `describes` | Fakt zur Entität |

## Herkunft
Jede Zeile trägt Quelle, Vertrauen, Zeitpunkt und Version, siehe [[Herkunft und Vertrauen]].

## Nutzung
- Bot: Route `graph` mit festen Mustern, siehe [[ADR-022 Feste Graph-Muster statt freier Abfragen]] und [[kg_queries.py]].
- Werkzeuge: [[Knowledge-MCP-Server]].

## Aufbau
[[ingest-graph.py]] liest `entities`, Client- und CMaNGOS-Tabellen und baut den Graphen im Speicher und schreibt nur Unterschiede. Faktknoten kommen erst auf dem Server dazu, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]]. Typen und IDs: [[kg.py]].

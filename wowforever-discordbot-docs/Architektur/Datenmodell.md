---
tags:
  - typ/ablauf
  - schicht/daten
  - thema/sql
---

# Datenmodell

Definiert in [[schema.sql]].

| Tabelle | Zweck |
|---|---|
| `entities` | Quest, NPC, Item, Objekt mit Rohdaten `data`, Fakten `facts` und `content_hash` |
| `chunks` | Ein Text pro Entität und Sprache mit `embedding` (1024 Dimensionen) und `fts` |
| `wiki_links` | Geprüfte Wiki-Seiten, `url` ist `NULL`, wenn keine passt |
| `zones` | Zonen-ID und lesbarer Name |
| `areas` | Gebiete aus dem Spielclient mit deutschem Namen und Hauptzone, nur für die [[Ortsprüfung]] |
| `bot_read.zone_family` | View: Zone und ihre Questie-Teilzonen ohne Eintrag in `areas`, siehe [[Ortsprüfung]] |
| `answers` | Frage, Antwort, Sprache, Quellen, Tokens, Latenz, `run_id` auf den Run, `graph_result` für Nachfragen |
| `agent_runs` | Ein Eintrag pro Anfrage: Art, Status, Auftraggeber, Freigeber, Aktion mit Umkehrung, Tokens, Kosten, Fehlversuche, Spur mit Route und SQL (`trace`), siehe [[Agent-Läufe und Budget]] |
| `checkpoint*` | Zustand des Verwalter-Graphen, angelegt von `langgraph-checkpoint-postgres`, siehe [[Freigabe mit Interrupt]] |
| `feedback` | 👍 und 👎 pro Antwort und Nutzer |
| `reports`, `report_votes` | Meldungen und wer sie gemeldet hat, siehe [[Bestätigte Fakten]] |
| `confirmed_facts` | Von Admins bestätigte Aussagen, optional mit `entity_id` auf einen Graph-Knoten und dem Anzeigenamen des Admins in `author_name` |
| `kg_nodes`, `kg_edges` | [[Wissensgraph]] mit `source`, `trust`, `updated_at`, `source_version` pro Zeile, siehe [[Herkunft und Vertrauen]] |
| `kg_skipped` | Kanten mit fehlendem Endpunkt, mit Grund (`missing_node` oder `nameless_node`) und Lauf |
| `kg_next`, `kg_prev`, `bot_next` | Schemas für Graph-Updates: neuer Stand, Stand vor dem letzten Tausch, Views auf den neuen Stand für die Leserolle, siehe [[ADR-034 Schattentabellen und Tausch per SQL]] |
| `kg_drift` | Pro Lauf und Fakt: `changed`, `missing` oder `unchanged`, dazu Entscheidung `keep` oder `withdraw` mit Admin und Zeitpunkt, siehe [[ADR-035 Drift bestätigter Fakten]] |
| `source_versions` | Lokaler Stand jeder Quelle: QuestieDB-Commit, CMaNGOS-Commit, Hash der CSVs von wago.tools mit Abrufdatum, siehe [[versions.py]] |
| `ingest_runs` | Ein Eintrag pro Graph-Update mit Status, Quellversionen vorher und nachher, Zeilen und Differenzen, Goldset-Ergebnis, Kosten, Freigeber, Zeitpunkt des Berichts und wer zurückgenommen hat, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]] |
| `cm_class_armor` | Rüstungstypen pro Klasse ab Stufe aus CMaNGOS, als View `bot_read.class_armor`, siehe [[cmangos_world.py]] |
| `client_faction_templates`, `client_factions` | Fraktionen des Forever-Clients für die [[Angreifbarkeit nach Fraktion]] |

## Views in `bot_read`
`quests`, `npcs`, `items`, `objects`, `object_spawns` (Spawnpunkte pro Objekt und Zone, siehe [[ADR-029 Vorkommen als Spawnpunkte pro Zone]]), `quest_givers`, `quest_rewards`, `item_drops`, `quest_classes`, `quest_professions`, `quest_reward_details`. Nur diese sieht Text-to-SQL, Grund: [[Text-to-SQL-Absicherung]].

`kg_nodes` und `kg_edges` liegen ebenfalls in `bot_read`, aber nur für den [[GraphRunner]] und den [[Knowledge-MCP-Server]]. Text-to-SQL ist für sie gesperrt. Die Funktion `bot_read.name_key` gleicht Apostrophe aus, siehe [[names.py]].

## Indizes
- HNSW auf `embedding` für Vektorsuche
- GIN auf `fts` für Volltext
- GIN mit Trigrammen auf den Namen für Tippfehler, auch über `name_key`
- Primärschlüssel `(src, rel, dst, source)` und `kg_edges_dst (dst, rel)` für Kanten in beide Richtungen, siehe [[ADR-021 Wissensgraph in Postgres]]
- `agent_runs (requested_by, created_at)` für das Tagesbudget, Teilindex auf offene Vorschläge

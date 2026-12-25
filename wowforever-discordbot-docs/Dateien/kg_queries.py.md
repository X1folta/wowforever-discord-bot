---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/graph
  - thema/sql
  - thema/sicherheit
  - meilenstein/m5
code: "src/wowbot/kg_queries.py"
---

# kg_queries.py

Feste, geprüfte Abfragemuster im [[Wissensgraph]]. Das Modell wählt nur Muster und Werte, siehe [[ADR-022 Feste Graph-Muster statt freier Abfragen]].

| Muster | Ergebnis |
|---|---|
| `entity_details` | Knoten mit den wichtigsten Nachbarn pro Beziehung, Drops nach Chance |
| `quest_chain` | Vorquests, früheste zuerst, `truncated` über der Tiefe, `cycle_in_data` bei Zyklen |
| `material_sources` | Materialien eines Rezepts mit Händlern, Herstellung, Farmzonen nach Stück pro 100 Kills mit Stufenbereich und einzelnen NPCs mit hoher Chance |
| `item_sources` | Dasselbe für den genannten Gegenstand selbst, etwa einen Rohstoff ohne Rezept, siehe [[ADR-025 Farmorte eines Gegenstands als eigenes Muster]]. Dazu Zonen mit Spawnpunkten von Vorkommen, siehe [[ADR-029 Vorkommen als Spawnpunkte pro Zone]] |
| `zone_quests` | Quests einer geprüften Zone nach Stufe, optional nur mit Gegenstand |
| `compare_to_family` | Werte eines zähmbaren Tiers gegen wilde Tiere derselben Familie, leer bei NPCs ohne Tierwerte, Rang als Wort statt Questie-Zahl |
| `instance_gear` | Rüstung, Schilde, Umhänge und Schmuck einer geprüften Zone samt Teilzonen für Klasse und Stufe, Haupttyp zuerst, andere Typen mit `deviates_from`, Drops unter 1 % nur gezählt, ohne Itemwerte, siehe [[ADR-042 Ausrüstung einer Instanz als festes Muster]] und [[ADR-044 Itemkarten ohne Classic-Werte]] |

## Bausteine
- `check_query`: prüft alle Werte vor der Ausführung, wirft `InvalidGraphQuery`. Muster in `ZONE_PATTERNS` (`zone_quests`, `instance_gear`) brauchen genau eine geprüfte Zone.
- `resolve`: exakte Treffer vor ähnlichen, Apostrophe egal über `name_key`, siehe [[names.py]].
- `read_only`: Transaktion mit Leserolle, `READ ONLY`, `search_path` aus `READ_PATH` (`bot_read, public`) und 2 s Zeitlimit. Mit `SHADOW_PATH` liest der [[GraphRunner]] zuerst den Schattengraphen `bot_next`, siehe [[ADR-034 Schattentabellen und Tausch per SQL]]. Genutzt vom [[GraphRunner]] und vom [[Knowledge-MCP-Server]].
- `GraphResult`: Daten, gezählte Kantenquellen und Hinweise wie `classic`. `stored_result` macht daraus JSON für `answers.graph_result`, höchstens `MAX_STORED_BYTES` (32 KB), `GraphResult.from_stored` liest es zurück.
- `_sources`: Händler, Herstellung und Farmorte pro Item, gemeinsam für `material_sources` und `item_sources`.
- `gather_spots`: Spawnpunkte von Vorkommen wie Erzadern pro Zone, Truhen unter 10 % ausgenommen. Eine Zone zählt erst ab zusammen 20 Spawnpunkten (`MIN_FARM_SPAWNS`), wie bei `farm_spots`.
- `rank_zones`: ordnet Farmzonen streng nach Stück pro 100 Kills, Spawns nur bei gleichem Wert. Jede gezeigte Zone bekommt danach ihren Platz als `rank`, ab 1. Beim Abzählen der Liste nannte das Modell bei einer Rangfrage zu Magiestoff in 2 von 5 Läufen Platz 5 statt 4. `with_close_zones` nimmt Zonen nah an der letzten gezeigten mit, siehe [[ADR-028 Farmzonen nach Stück pro 100 Kills]].

## Farmorte
Pro Drop zählt der ergiebigste Weg: Chance mal mittlere Menge ergibt die Stückzahl pro Kill. Pro Zone werden die Stückzahlen über alle Spawns summiert, die drei besten Zonen kommen mit ihren drei besten Mobs. NPCs mit nur einem Spawn stehen ab 25 % getrennt. NPCs, die niemand angreifen kann, fehlen, mit Fraktion nur die für sie angreifbaren, siehe [[Angreifbarkeit nach Fraktion]]. Unsichtbare NPCs (`invisible`) fehlen immer, etwa die Lordaeron Citizens in Undercity.

Tests: `test_kg_queries.py` mit Attrappen, `test_kg_queries_db.py` und `test_instance_gear_db.py` gegen Postgres, siehe [[Testsuite]].

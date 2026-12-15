---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/graph
  - thema/sql
  - meilenstein/m5
---

# ADR-029 Vorkommen als Spawnpunkte pro Zone

**Kontext:** „Wo farme ich am besten Mithril?“ nannte im Live-Test keine Zonen. Die Vorkommen standen im [[Wissensgraph]]: `object:2040` Mithril Deposit mit Drop aus CMaNGOS und Spawns pro Zone aus Questie. `farm_spots` liess aber nur NPCs zu, das Ergebnis war leer und die Route fiel auf die Suche zurück. Die Nachfrage „welche Zone hat am meisten Mithrilnodes“ zählte über die View `objects`, die pro Objekt nur seine Hauptzone kennt. Sie ergab sieben Zonen mit je einem Treffer, ohne Hinterland. Belegt mit der [[ADR-027 Spur pro Frage in agent_runs|Spur]] im lokalen Nachlauf.

**Entscheidung:**
- Neue Abfrage `gather_spots` in [[kg_queries.py]]: Spawnpunkte pro Zone, summiert über alle Objekte, die den Gegenstand mit mindestens 10 % liefern (`GATHER_MIN_CHANCE`). Truhen mit kleiner Chance fallen so weg. Wie bei den Farmzonen nach [[ADR-028 Farmzonen nach Stück pro 100 Kills]] zählt eine Zone nur, wenn diese Objekte dort zusammen mindestens 20 Spawnpunkte haben (`MIN_FARM_SPAWNS`). Einzelne Behälter wie Knot Thimblejacks Behälter in Düsterbruch fallen so weg. Die fünf Zonen mit den meisten Spawnpunkten (`GATHER_ZONES`) und jede weitere, die weniger als 5 % von der fünften abweicht, kommen als `gather_zones` zu `item_sources` und zu den Materialien von `material_sources`.
- Neue View `bot_read.object_spawns(object_id, name_en, name_de, zone, spawn_points)` für Text-to-SQL. Der SQL-Prompt zählt Vorkommen damit per `SUM(spawn_points)` und sagt, dass `objects` nur die Hauptzone kennt.
- Kopftext und Antwort-Prompt nennen die Zahl Spawnpunkte, nicht gleichzeitig vorhandene Vorkommen.

**Ergebnis mit echten Daten:** Mithril: Arathihochland 331, Brennende Steppe 246, Schlingendorntal 179, Ödland 155, Verwüstete Lande 118 und Hinterland 117, das weniger als 5 % hinter Platz 5 liegt.

**Grenzen:**
- Spawnpunkte sind mögliche Orte. Wie viele gleichzeitig aktiv sind, steht in CMaNGOS `pool_template`, das noch nicht eingelesen ist. Ebenso fehlen Koordinaten und Wege.
- Truhen mit mindestens 10 % zählen mit, etwa Battered Chest bei Leinenstoff. Ob ein Objekt Bergbau oder Kräuterkunde braucht, steht im Schloss des Objekts, das ebenfalls nicht eingelesen ist.
- Nächster Schritt: den Schloss-Typ aus dem Client (Lock mit Bergbau oder Kräuterkunde) einlesen und Vorkommen darüber von Truhen und Behältern trennen. Die Grenze von 20 Spawnpunkten ist bis dahin eine Näherung.
- Objekte nur mit Questie-Drop ohne Chance fehlen.

Code: `src/wowbot/kg_queries.py`, `src/wowbot/db/schema.sql`, `src/wowbot/sql_tools.py`, `src/wowbot/graph.py`, Tests in `tests/test_kg_queries.py`, `tests/test_kg_queries_db.py`, `tests/test_sql_tools.py`, `tests/test_sql_tools_db.py`, `tests/test_graph.py`, `tests/test_graph_route.py`

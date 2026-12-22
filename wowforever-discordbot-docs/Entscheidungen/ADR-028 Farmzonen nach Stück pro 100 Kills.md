---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/graph
  - meilenstein/m5
---

# ADR-028 Farmzonen nach Stück pro 100 Kills

**Kontext:** [[ADR-022 Feste Graph-Muster statt freier Abfragen]] ordnete Farmzonen nach dem Ertrag einer Runde: erwartete Stück pro Kill mal Spawns, summiert über alle Mobs der Zone. Das wächst mit der Grösse der Zone. Im Live-Test stand das Brachland mit 591 bei Leinenstoff vorn, obwohl die Mobs dort pro Kill nicht mehr bringen als anderswo. Für Spieler zählt, wie viel ein Kill bringt und ob genug Mobs da sind.

**Entscheidung:**
- Kennzahl `per_100_kills`: Stück pro 100 Kills an den ergiebigsten Mobs einer Zone, nach Spawns gewichtet. Gezählt werden die Mobs, bis sie zusammen mindestens 20 Spawns haben (`MIN_FARM_SPAWNS`). Zonen darunter fallen weg.
- Liegen Zonen weniger als 5 % auseinander (`FARM_TIE_SHARE`), entscheiden die Spawns. Eine Gruppe beginnt immer bei ihrer stärksten Zone, damit eine Kette kleiner Abstände nicht weit schwächere Zonen nach vorn zieht. Das ordnet `rank_zones` in [[kg_queries.py]], das SQL liefert alle Zonen mit ihren Kennzahlen.
- Pro Zone kommen `spawns` und der Stufenbereich der Mobs (`mob_levels`) mit. Der Kopftext gibt den Erklärsatz vor: „Die Zahl sagt, wie viele Stück du im Schnitt pro 100 Kills an diesen Mobs bekommst. Zonen, in denen sie zusammen seltener als 20-mal stehen, zählen nicht.“
- Gezeigt werden drei Zonen und jede weitere, die weniger als 5 % von der dritten abweicht (`with_close_zones`).
- Nur angezeigte Zonen und Mobs zählen als Kantenquellen.

**Ergebnis mit echten Daten:**

| Gegenstand | vorher | jetzt |
|---|---|---|
| Felcloth | Verwüstete Lande 4,4, Teufelswald 3,4, Azshara 2,1 | Verwüstete Lande 7,7, Winterspring 5,0, Azshara 4,5 |
| Leinenstoff | Brachland 591, Westfall 363, Loch Modan 266 | Silberwald 112, Westfall 110, Loch Modan 78 (60 Spawns, vor Brachland 79 mit 22) |

**Folgen:** Kleine Zonen mit starken Mobs kommen nach vorn, grosse Zonen mit vielen schwachen Mobs fallen zurück. graph-02 im Goldset erwartet für die Horde jetzt den Silberwald statt des Brachlands.

**Nachtrag 22.12.2026:** Die Gleichstandsregel ist entfallen. Bei Mageweave stand Teufelswald mit 70,5 vor dem Hinterland mit 73,1, weil es 34 statt 27 Spawns hatte, und Blasted Lands mit 74,9 vor der Searing Gorge mit 77,2. Auf die Frage nach dem Rang einer Zone passte die Liste dann nicht zu den Zahlen daneben. Jetzt gilt streng absteigend nach `per_100_kills`, die Spawns entscheiden nur bei gleichem Wert. Der Kopftext verlangt die Zonen in dieser Reihenfolge mit ihrem Wert. `with_close_zones` bleibt: Zonen, die weniger als 5 % von der dritten abweichen, kommen mit.

**Grenzen:**
- Keine Dichte: Zonengrössen in Yards fehlen in der Datenbank.
- Respawn-Zeiten und Wege zwischen den Spawns zählen nicht.
- Mobs, die nur mit Hilfsmitteln sichtbar sind, zählten bis zum 22.12.2026 mit, etwa die Lordaeron Citizens in Undercity mit 78 pro 100 Kills. Seitdem fehlen NPCs mit einer Unsichtbarkeitsaura in `creature_template_addon` (25 Templates). Auren einzelner Spawns aus `creature_addon` sind nicht ausgewertet.

Code: `src/wowbot/kg_queries.py`, `src/wowbot/graph.py`, Tests in `tests/test_kg_queries.py`, `tests/test_kg_queries_db.py`, `tests/test_graph_route.py`

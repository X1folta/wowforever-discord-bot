---
tags:
  - typ/entscheidung
  - schicht/eval
  - thema/tests
  - meilenstein/m5
---

# ADR-031 Goldset Version 4 mit Farm- und Itemfällen

**Kontext:** Der Live-Test nach [[ADR-026 Goldset Version 3 mit Graph-Fällen]] zeigte drei Schwächen, die das Goldset nicht abdeckte: Farmzonen nach Zonengrösse, fehlende Vorkommen und Schmuckstücke für die falsche Stufe. Dazu ändert [[ADR-028 Farmzonen nach Stück pro 100 Kills]] die erwartete Zone für Leinenstoff.

**Entscheidung:**

| Fall | Frage | Erwartung |
|---|---|---|
| graph-02 (geändert) | Wo farme ich Leinenstoff als Horde? | Silberwald statt Brachland, Kogan Forgestone bleibt |
| graph-09 | Wo farme ich am besten Leinenstoff? | `item_sources`, „100 Kills“, Silberwald oder Westfall, nicht 591 |
| graph-10 | Wo farme ich am besten Mithril? | `item_sources`, Arathi, Spawnpunkte |
| graph-11 | Welche Zone hat die meisten Mithrilvorkommen? | sql mit `object_spawns`, Arathi |
| item-01 | Was wäre ein gutes Trinket für einen lvl 55 Warrior? | `required_level` im SQL, „Itemlevel“ und „benötigt Stufe“, „benötigt keine Stufe“ oder „Quest ab Stufe“, weder Arena Master noch Mal des Helden (Quest ab 60) |
| item-02 | Welche Trinkets gibt es bis Stufe 40? | `required_level` im SQL, „benötigt Stufe“, „benötigt keine Stufe“ oder „Quest ab Stufe“ |

- `GOLDSET_VERSION` steigt auf 4. Vergleiche mit der Baseline von Version 3 laufen mit Warnung.
- Für Rückschritte gilt die Regel aus ADR-026: Ein einzelner Rückschritt zählt erst, wenn er sich in einer Nachprüfung mit je 5 Läufen auf main und auf dem Branch bestätigt. Bestätigt ist er, wenn der Branch in den 5 Läufen mindestens 2 Fehlschläge mehr hat als main. Darunter gilt er als Schwankung und steht mit beiden Zählungen im Bericht.

„Quest ab Stufe X“ gilt als gleichwertig zu „benötigt keine Stufe“, weil es die Begrenzung bei Stufe 0 genauer nennt.

**Baseline:** `eval/baselines/baseline_v4_20261215T233841Z.json`, Lauf vom 15.12.2026 auf dem Stand mit Baum `a4c79fa`. 80 von 85 Fällen bestanden, alle fünf neuen, rund 3,6 Sekunden pro Frage, 10,3 Cent für den Lauf. Gegenüber Version 3 bestanden 75 statt 73 der 80 gemeinsamen Fälle.

**Nachprüfungen vor der Baseline:**
- graph-01 nannte Knot Thimblejacks Behälter, bis Vorkommen-Zonen 20 Spawnpunkte brauchten, siehe [[ADR-029 Vorkommen als Spawnpunkte pro Zone]]. Danach 5 von 5 auf Branch und main.
- pack-14 fiel mit der Items-Regel aus [[ADR-030 Benötigte Stufe und Itemlevel getrennt nennen]] in 3 von 5 Läufen durch, auf main in keinem. Mit der Sperre für Gattungswörter 5 von 5.
- pack-02 bestand auf dem Branch 4 von 5, auf main 5 von 5, eine Schwankung.
- real-15 fiel auf main und auf dem Branch je 5 von 5 durch. Die Antwort nennt die Zonen-Fusszeile, weil das SQL `zone` aufnimmt.

**Grenzen:** Die Prüfungen sind Teilstrings. „benötigt Stufe“ und „Itemlevel“ prüfen nur die deutsche Antwort.

Code: `eval/goldset.jsonl`, `eval/run_eval.py`

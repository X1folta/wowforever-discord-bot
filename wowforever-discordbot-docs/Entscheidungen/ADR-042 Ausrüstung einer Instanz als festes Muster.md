---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/graph
  - thema/sql
---

# ADR-042 Ausrüstung einer Instanz als festes Muster

**Kontext:** Gearfragen wie „Gear für Krieger in BRD“ liefen als Text-to-SQL. Das Modell erfand eine Spalte `zone` in `drop_chances`, filterte Klassen über eine nicht korrelierte Unterabfrage, die jedes Ergebnis leerte, und kannte nur die Hauptzone Blackrock Depths ohne die Questie-Teilzone mit allen Bossen. Welche Rüstungstypen eine Klasse tragen darf, stand nirgends in den Daten.

**Entscheidung:**
- Neues Graph-Muster `instance_gear` in [[kg_queries.py]] mit Klasse, Stufe (sonst 60) und Slot. Die Zone kommt aus der Ortsprüfung, die Teilzonen über `bot_read.zone_family`, siehe [[Ortsprüfung]].
- Tragbare Typen aus `bot_read.class_armor`, siehe [[cmangos_world.py]]. Haupttyp ist der schwerste tragbare Typ auf der Stufe, er steht zuerst. Danach die anderen tragbaren Typen, dann Schilde, dann Umhänge und Schmuck.
- Ein Teil in einem anderen Typ als dem Haupttyp trägt `deviates_from`. Umhänge, Schilde und Schmuck nie, Umhänge sind für alle Klassen Stoff.
- Pro Item der NPC mit der besten Chance in der Zone. Questdrops fehlen, Klassenitems nur für ihre Klasse, ab Qualität ungewöhnlich und nur bis zur Stufe des Charakters.
- Drops unter 1 % (`MIN_GEAR_CHANCE`), meist Weltdrops, zählt das Ergebnis nur als `below_min_chance`.
- Höchstens 10 Items im Haupttyp und 5 in jeder anderen Gruppe, `total` nennt die volle Zahl. Sortiert nach Itemlevel, nicht nach einer Wertung.
- Ohne Klasse stehen alle Typen nebeneinander, ohne Haupttyp und ohne Klassenitems.
- Das Muster steht nicht im Analyse-Prompt. Jeder Satz dort verschob andere Fälle im Goldset: die Musterzeile graph-04, ein abgrenzender Satz pack-11 und syn-07. Die Wahl trifft der Code, siehe [[ADR-045 Gearfragen im Code erkennen]].
- Waffen, Nebenhandgegenstände und Relikte fehlen. Ihre Fertigkeiten stehen nicht in den Daten.

**Folgen:**
- Der LLM-SQL-Weg für Gearfragen entfällt. Itemwerte liefert das Muster nicht mehr, siehe [[ADR-044 Itemkarten ohne Classic-Werte]]. Effekte wie Anlegen und Set-Boni fehlen.
- Der Kopftext verbietet Wertungen wie Best in Slot, Meta oder „das beste“. Die Daten enthalten keine Ranglisten, die Wertung macht der Spieler.
- Krieger in BRD auf Stufe 60 ergibt rund 16 KB JSON, unter der Grenze von 32 KB für `answers.graph_result`, siehe [[ADR-041 Nachfragen aus dem gespeicherten Graph-Ergebnis]].
- Ohne gefüllte Tabelle `cm_class_armor` lehnt das Muster Fragen mit Klasse ab.

Code: `src/wowbot/kg_queries.py`, `src/wowbot/llm.py`, `src/wowbot/graph.py`, Tests in `tests/test_kg_queries.py`, `tests/test_instance_gear_db.py`, `tests/test_graph_route.py`

---
tags:
  - typ/datei
  - schicht/ingest
  - thema/lizenz
  - thema/sql
  - meilenstein/m3
code: "src/wowbot/ingest/cmangos_loot.py"
---

# cmangos_loot.py

Berechnet Dropchancen aus dem Voll-Dump der CMaNGOS-Classic-Datenbank und schreibt sie in `drop_chances`. Kein Embedding, deshalb läuft es auch auf dem VPS. Text-to-SQL liest die Tabelle über die View `bot_read.drop_chances`.

Der Dump ist MySQL-SQL. Statt einen MySQL-Container zu starten, zerlegt ein Regex-Tokenizer die `INSERT`-Zeilen direkt in Python.

## Rechenregeln
- `ChanceOrQuestChance` positiv: unabhängige Chance. Negativ: Questdrop, nur mit passender Quest.
- `groupid` grösser 0: Die Gruppe liefert höchstens ein Item. Einträge mit Chance 0 teilen sich den Rest gleichmässig.
- `mincountOrRef` negativ: Verweis auf `reference_loot_template`, `maxcount`-mal ausgewürfelt. Das Item zählt, wenn es mindestens einmal kommt.
- Mehrere Wege zum selben Item werden als „mindestens einer greift“ kombiniert.
- Quellen: NPCs (`LootId`), Taschendiebstahl, Kürschnern, Objekte vom Typ 3 und 25 über `data1`, Behälter-Items, Entzaubern (`DisenchantID`, Quelle ist das entzauberte Item) und Angeln (Quelle ist das Gebiet).
- Chancen unter 0,01 % fallen weg, sonst hängen Weltdrops als Rauschen an tausenden NPCs.

## Grenzen
- Classic-Schätzungen der Emulator-Community, keine offiziellen Zahlen. Forever kann abweichen, neue Forever-Items fehlen ganz.
- Bedingungen (`condition_id`) werden nur markiert, nicht ausgewertet.
- Der Dump ist auf einen Commit von 2024 festgelegt, spätere Update-Dateien sind nicht eingespielt.

Laden: `python -m wowbot.ingest.cmangos_loot`, rund eine Minute, Spitze etwa 450 MB RAM.

Siehe [[ADR-011 Dropchancen aus CMaNGOS]], [[sql_tools.py]], [[graph.py]], [[schema.sql]]

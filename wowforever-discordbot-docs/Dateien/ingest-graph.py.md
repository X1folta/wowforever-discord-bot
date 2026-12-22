---
tags:
  - typ/datei
  - schicht/ingest
  - thema/graph
  - thema/sql
  - meilenstein/m5
code: "src/wowbot/ingest/graph.py"
---

# ingest/graph.py

Baut den [[Wissensgraph]] aus den vorhandenen Tabellen und schreibt nur, was sich geändert hat. Nicht zu verwechseln mit [[graph.py]], dem Abfragegraphen.

## Ablauf
1. `read_sources`: liest `entities`, Client-Tabellen inklusive Fraktionen, CMaNGOS-Tabellen und aus dem CMaNGOS-Dump die Werte zähmbarer Tiere, die `UnitFlags` aller NPCs und mit `invisible_npcs` die NPCs, deren Grundauren in `creature_template_addon` eine Unsichtbarkeit enthalten (Auratyp 18, etwa Greater Invisibility 16380). Diese Knoten tragen `invisible: true`. `read_nameless` liest aus `data/questiedb/forever/forever_*.jsonl` die Zeilen ohne Namen oder mit internem Namen.
2. `build`: leitet Knoten und Kanten ab. Namen nach `SOURCE_PRIORITY`, Pet-Werte mit Classic-Hinweis, `attackable_by` über [[factions.py]], Quellversion pro Zeile. Faktknoten baut der Ingest nicht, sie entstehen auf dem Server, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]].
3. `plan_changes`: vergleicht mit dem Bestand aus `read_graph` und erzeugt nur Einfügen, Ändern und Löschen.
4. `write_plan`: schreibt alles in einer Transaktion, `kg_skipped` mit dem Zeitpunkt des Laufs.

## Besonderheiten aus den Daten
- `preQuestSingle` heisst „eine davon“, `preQuestGroup` „alle“. Negative IDs in `preQuestGroup` sind laut Questie ebenfalls Pflicht, nur ohne Prüfung von `exclusiveTo`.
- Questziele an Position 0 bis 2, Kill-Credit an Position 4.
- Dropchancen pro Weg (Beute, Kürschnern, Taschendiebstahl) als Liste in `props.chances`.
- Zeilen ohne Quellversion zählt `unversioned` getrennt nach Quelle.
- Übersprungene Kanten bekommen den Grund `nameless_node`, wenn alle fehlenden Endpunkte namenlose Questie-Zeilen sind, sonst `missing_node`, siehe [[Herkunft und Vertrauen]].

Laden: `python -m wowbot.ingest.graph`, rund 55 s beim ersten Lauf, rund 20 s ohne Änderung. Schreibt nur `kg_nodes`, `kg_edges` und `kg_skipped`. Läuft lokal aus dem Repo-Ordner, weil der CMaNGOS-Dump fest aus `data/cmangos/` gelesen wird und der bot-Container dieses Verzeichnis nicht hat.

Siehe [[ADR-021 Wissensgraph in Postgres]], [[Herkunft und Vertrauen]], [[Ingest-Ablauf]]

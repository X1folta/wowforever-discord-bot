---
tags:
  - typ/uebersicht
---

# Projektstand

| Meilenstein | Inhalt | Stand |
|---|---|---|
| M0 | QuestieDB analysieren, Export ohne Wowhead | fertig |
| M1 | Ingest, Hybrid-Suche, `/frag`, Karte, Wiki-Links | fertig, läuft auf dem Entwicklungs-PC |
| M2 | Goldset, Routing, Text-to-SQL | begonnen |
| M2 | Nachfragen im Thread, Reranking, Tracing, Faithfulness | offen |
| M3 | CMaNGOS-Dropchancen, Wiki-Texte, Spielwerte, LLM-Extraktion | Dropchancen, Wiki-Texte und Spielwerte (Rezepte, Lehrer, Itemwerte, Zähmbarkeit, Ruf, Mounts, Instanzen) fertig, Extraktion offen |
| M4 | Datensammel-Addon und Begleitprogramm | offen |
| M5 | Fakten mit Konfidenz, Widersprüche | [[Wissensgraph]] mit Herkunft pro Zeile, Route `graph`, [[Knowledge-MCP-Server]] fertig, Goldset Version 4 mit Baseline, Abgleich der Widersprüche offen |
| M6 | Portfolio-Aufbereitung | offen |

## Offen, aber bewusst verschoben
- VPS-Wahl nach M2. Bis dahin läuft der Bot nur, wenn der PC an ist.
- Fester Ort für die QuestieDB-Kopie, sie liegt noch in einem temporären Ordner.
- Neuer QuestieDB-Export: Der aktuelle stammt aus Commit `31cc4af` vom 2026-11-02, seither gab es 509 Commits, 327 davon in den Forever-Korrekturen.
- Build-Nummer des Clients mitspeichern, damit auch Client-Zeilen eine `source_version` bekommen.
- Itemwerte für Forever fehlen. Die Client-Tabellen bei wago (`ItemSparse`, Branch `wowf`) decken nur 2 von 88 BRD-Rüstungsteilen ab und gleichen sonst zu 88 % den CMaNGOS-Werten. Forever verteilt Itemänderungen vermutlich als Server-Hotfixes, belegt ist das nicht. Die Karten zeigen deshalb keine Werte, siehe [[ADR-044 Itemkarten ohne Classic-Werte]].
- Datensammel-Addon (M4) soll Itemwerte im Spiel lesen (`C_Item.GetItemStats` oder Tooltip), dort sind Hotfixes enthalten. Alternative ist die Blizzard-API im eigenen Branch.
- Graph-IDs wie `npc:10200` oder `item:3858` als Zitat von `graph:result` werten, sonst Absage. Betrifft graph-02, graph-10 und graph-04, nächster kleiner Branch vor der Blizzard-API.
- Karten nur aus `item_ids`: Nennt das Modell ein Item im Text ohne ID, fehlt die Karte (gear-01 in der Baseline v7). Möglich wäre, im Text genannte Items aus dem Ergebnis dazuzunehmen.
- Begriff für Mail im deutschen Client prüfen („Kette“ oder „Schwere Rüstung“), Karten und Antworten einheitlich machen.
- Wertungsregel weiter beobachten, item-01 darf nicht wieder absagen.
- Deutscher Name von „Emperor's Seal of Intellect“ in den Quelldaten falsch („Imperatorsiegel des Frostwiderstands“).
- Herkunft der Teilzonen „Blackrock Depths Forever“ und „Blackrock Spire Forever“ ohne NPCs klären.

Siehe auch [[Fehler und Lehren]].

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

Siehe auch [[Fehler und Lehren]].

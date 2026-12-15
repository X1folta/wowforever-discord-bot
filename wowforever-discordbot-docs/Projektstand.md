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
| M5 | Fakten mit Konfidenz, Widersprüche | [[Wissensgraph]] mit Herkunft pro Zeile, Route `graph`, [[Knowledge-MCP-Server]] fertig, Goldset Version 3 angelegt, aber noch nicht gelaufen, Abgleich der Widersprüche offen |
| M6 | Portfolio-Aufbereitung | offen |

## Offen, aber bewusst verschoben
- VPS-Wahl nach M2. Bis dahin läuft der Bot nur, wenn der PC an ist.
- GPU-Ingest auf der AMD 7900 XTX, vor dem nächsten grossen Embedding-Lauf.
- Fester Ort für die QuestieDB-Kopie, sie liegt noch in einem temporären Ordner.
- Neuer QuestieDB-Export: Der aktuelle stammt aus Commit `31cc4af` vom 2026-11-02, seither gab es 509 Commits, 327 davon in den Forever-Korrekturen.
- Build-Nummer des Clients mitspeichern, damit auch Client-Zeilen eine `source_version` bekommen.

Siehe auch [[Fehler und Lehren]].

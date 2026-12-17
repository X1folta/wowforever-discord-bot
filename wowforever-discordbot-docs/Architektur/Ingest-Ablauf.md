---
tags:
  - typ/ablauf
  - schicht/ingest
  - meilenstein/m0
  - meilenstein/m1
---

# Ingest-Ablauf

| Schritt | Werkzeug | Ergebnis | Dauer und Last |
|---|---|---|---|
| 1. Export | [[export_questiedb.sh]], [[questiedb_export.lua]] | JSONL, Zonen, Support-Daten | Sekunden, offline im Container |
| 2. Embedding | [[run.py]], [[documents.py]] | `entities`, `chunks` | lang, CPU-intensiv |
| 3. Fakten | [[facts.py]] | `entities.facts`, `zones` | Sekunden, kein Embedding |
| 4. Wiki | [[wiki_links.py]] | `wiki_links`, Wiki-Werte in `facts` | rund 30 bis 45 Minuten, vor allem Wartezeit |
| 5. Gebiete | [[areas.py]] | `areas` | Sekunden, kein Embedding |
| 6. Wiki-Text | [[wiki_text.py]] | `entities` und `chunks` mit Art `wiki`, mit `--rare-pets` nur Seiten seltener zähmbarer Tiere | Download rund 1 Stunde, Einbetten wenige Minuten auf der GPU |
| 7. Fraktionen | [[client_factions.py]] | `client_faction_templates`, `client_factions` | Sekunden, kein Embedding |
| 8. Wissensgraph | [[ingest-graph.py]] | `kg_nodes`, `kg_edges`, `kg_skipped` | rund 55 s, ohne Änderung rund 20 s |

Der Graph-Ingest liest die Ergebnisse der übrigen Schritte, dazu Client-Tabellen aus [[client_world.py]] und CMaNGOS aus [[cmangos_world.py]] und [[cmangos_loot.py]]. Er läuft deshalb zuletzt und schreibt nur, was sich geändert hat, siehe [[ADR-021 Wissensgraph in Postgres]].

Für ein Graph-Update macht [[local_update.sh]] alle Schritte ausser den Wiki-Schritten in einem Lauf und legt neben jeden Dump ein Manifest mit den Quellversionen aus [[versions.py]].

Nur Schritt 2 embeddet. Das folgt aus [[ADR-003 Suchtext und Fakten trennen]]. Durch [[Hash-basierter Ingest]] verarbeitet er nur Geändertes.

## Figuren auf dem Stand von Classic
`src/wowbot/ingest/wiki_lore.py` lädt Figurenseiten nach, die sonst fehlen. Das Wiki hat keine Classic-Kategorie für Lore, die Auswahl nutzt deshalb lange Wiki-Seiten unserer NPCs, Bosse und eine kurze feste Liste. Jede Seite wird bis zur ersten Überschrift einer späteren Erweiterung gekürzt und mit der Version `lore` gespeichert. Vorhandene Seiten bleiben unberührt.

Der Schnitt arbeitet mit Überschriften und ist nicht perfekt, einzelne Comic-Abschnitte spielen zeitlich später.

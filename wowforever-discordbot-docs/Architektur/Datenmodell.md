---
tags:
  - typ/ablauf
  - schicht/daten
  - thema/sql
---

# Datenmodell

Definiert in [[schema.sql]].

| Tabelle | Zweck |
|---|---|
| `entities` | Quest, NPC, Item, Objekt mit Rohdaten `data`, Fakten `facts` und `content_hash` |
| `chunks` | Ein Text pro Entität und Sprache mit `embedding` (1024 Dimensionen) und `fts` |
| `wiki_links` | Geprüfte Wiki-Seiten, `url` ist `NULL`, wenn keine passt |
| `zones` | Zonen-ID und lesbarer Name |
| `areas` | Gebiete aus dem Spielclient mit deutschem Namen und Hauptzone, nur für die [[Ortsprüfung]] |
| `answers` | Frage, Antwort, Sprache, Quellen, Tokens, Latenz |
| `feedback` | 👍 und 👎 pro Antwort und Nutzer |

## Views in `bot_read`
`quests`, `npcs`, `items`, `objects`, `quest_givers`, `quest_rewards`, `item_drops`. Nur diese sieht Text-to-SQL, Grund: [[Text-to-SQL-Absicherung]].

## Indizes
- HNSW auf `embedding` für Vektorsuche
- GIN auf `fts` für Volltext
- GIN mit Trigrammen auf den Namen für Tippfehler

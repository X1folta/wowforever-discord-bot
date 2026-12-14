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
| `answers` | Frage, Antwort, Sprache, Quellen, Tokens, Latenz, `run_id` auf den Run |
| `agent_runs` | Ein Eintrag pro Anfrage: Art, Status, Auftraggeber, Freigeber, Aktion mit Umkehrung, Tokens, Kosten, Fehlversuche, siehe [[Agent-Läufe und Budget]] |
| `checkpoint*` | Zustand des Verwalter-Graphen, angelegt von `langgraph-checkpoint-postgres`, siehe [[Freigabe mit Interrupt]] |
| `feedback` | 👍 und 👎 pro Antwort und Nutzer |
| `reports`, `report_votes` | Meldungen und wer sie gemeldet hat, siehe [[Bestätigte Fakten]] |
| `confirmed_facts` | Von Admins bestätigte Aussagen |

## Views in `bot_read`
`quests`, `npcs`, `items`, `objects`, `quest_givers`, `quest_rewards`, `item_drops`, `quest_classes`, `quest_professions`, `quest_reward_details`. Nur diese sieht Text-to-SQL, Grund: [[Text-to-SQL-Absicherung]].

## Indizes
- HNSW auf `embedding` für Vektorsuche
- GIN auf `fts` für Volltext
- GIN mit Trigrammen auf den Namen für Tippfehler
- `agent_runs (requested_by, created_at)` für das Tagesbudget, Teilindex auf offene Vorschläge

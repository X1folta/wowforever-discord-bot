---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/sicherheit
code: "src/wowbot/item_cards.py"
---

# item_cards.py

Itemkarten nur aus der Datenbank. Das Modell nennt in [[GeneratedAnswer]] nur `item_ids`, Namen und Werte liest der Code, siehe [[ADR-043 Itemkarten aus IDs statt aus dem Antworttext]].

- Klassen: [[ItemCard]], `ItemDrop`, `ItemCardBuilder`
- `allowed_items`: Items aus dem benutzten Kontext, also IDs im Graph-Ergebnis, `item_id` in `sql:result` und zitierte Suchtreffer vom Typ Item. Zu Items aus dem Graph gehört ihr Eintrag dort, etwa NPC, Chance und `deviates_from`.
- `chosen_items`: die vom Modell genannten IDs in seiner Reihenfolge, nur erlaubte, ohne Doppelte, höchstens `MAX_ITEM_CARDS` (10).
- `ItemCardBuilder.build`: liest `bot_read.items`, `bot_read.item_stats` und `wiki_links` in der gewünschten Reihenfolge. Unbekannte IDs fehlen.
- `card_from_row`: Name in der Antwortsprache, sonst englisch. Werte nur, wenn `item_stats` eine Zeile hat, dann `stats_source` gleich `cmangos`.

Aufgerufen in `generate` von [[graph.py]], das Ergebnis steht in `item_cards` im [[QueryState]]. Die Darstellung in Discord folgt.

Tests: `test_item_cards.py`, `test_graph_route.py` mit Attrappe, `test_instance_gear_db.py` gegen Postgres, siehe [[Testsuite]].

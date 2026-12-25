---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/sicherheit
code: "src/wowbot/item_cards.py"
---

# item_cards.py

Itemkarten nur aus der Datenbank. Das Modell nennt in [[GeneratedAnswer]] nur `item_ids`, Namen und Drops liest der Code, siehe [[ADR-043 Itemkarten aus IDs statt aus dem Antworttext]].

- Klassen: [[ItemCard]], `ItemDrop`, `ItemCardBuilder`
- `allowed_items`: Items aus dem benutzten Kontext, also IDs im Graph-Ergebnis, `item_id` in `sql:result` und zitierte Suchtreffer vom Typ Item. Zu Items aus dem Graph gehört ihr Eintrag dort, etwa NPC, Chance und `deviates_from`.
- `chosen_items`: die vom Modell genannten IDs in seiner Reihenfolge, nur erlaubte, ohne Doppelte, höchstens `MAX_ITEM_CARDS` (10). Sind es mehr, gehen die im Antworttext genannten Items vor, reihum je Rüstungstyp, die Reihenfolge des Modells bleibt. Sonst schnitt die Grenze bei einer Gearantwort mit 32 IDs die Kettenkarte ab.
- `ItemCardBuilder.build`: liest `bot_read.items` und `wiki_links` in der gewünschten Reihenfolge. Unbekannte IDs fehlen.
- `card_from_row`: Name in der Antwortsprache, sonst englisch. Werte bleiben leer, weil die Classic-Werte in Forever meist abweichen, siehe [[ADR-044 Itemkarten ohne Classic-Werte]].

Aufgerufen in `generate` von [[graph.py]], das Ergebnis steht in `item_cards` im [[QueryState]]. Die Darstellung in Discord baut [[item_view.py]].

Tests: `test_item_cards.py`, `test_graph_route.py` mit Attrappe, `test_instance_gear_db.py` gegen Postgres, siehe [[Testsuite]].

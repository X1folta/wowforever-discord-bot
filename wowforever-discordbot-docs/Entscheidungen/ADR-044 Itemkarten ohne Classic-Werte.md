---
tags:
  - typ/entscheidung
  - schicht/discord
  - schicht/abfrage
  - thema/daten
---

# ADR-044 Itemkarten ohne Classic-Werte

**Kontext:** In Forever sind beim Leveln fast alle Itemwerte gegenüber Classic angepasst. Die Werte in `item_stats` stammen aus CMaNGOS (Classic) und wären meist falsch. Eine Fusszeile mit der Quelle würde daran nichts ändern, die Zahlen wirken trotzdem wie Fakten. Die Client-Tabellen bei wago (`ItemSparse`, Branch `wowf`) helfen nicht: Sie kennen nur 2 von 88 BRD-Rüstungsteilen und gleichen sonst zu 88 % den CMaNGOS-Werten, siehe [[Projektstand]].

**Entscheidung:**
- Karten zeigen Name mit Wiki-Link, Qualität, Slot, Rüstungstyp, die Zeile zum abweichenden Typ und Dropper mit Chance, gekennzeichnet als „Dropchance aus Classic (CMaNGOS)“.
- Statt der Werte steht „Werte: Forever-Werte folgen, Classic-Daten weichen ab“.
- Das Muster `instance_gear` liefert keine Itemwerte mehr, damit sie auch im Antworttext fehlen.
- Die Felder für Werte in [[ItemCard]] bleiben, eine Forever-Quelle muss sie nur füllen.
- Der Antwort-Prompt verlangt `item_ids` für genannte Gegenstände, nennt keine Effekte oder Set-Boni und verbietet Wertungen wie Best in Slot, Meta oder „das beste“.
- Gearantworten nennen pro Gruppe nur die Zahl und wenige Namen. Slot, Dropper, Chance und die Zeile zum abweichenden Typ stehen in den Karten. Mit allen Angaben im Text lief eine Antwort für Krieger in BRD über die Längengrenze, das JSON brach ab. Ein Name pro Gruppe, beim Haupttyp drei, hält die Karten unter der Grenze von zehn. Mit zwei Namen pro Gruppe fiel die Kettengruppe teils ganz weg.
- Karten kommen als Components V2 nach dem Antworttext. Der Name ist ein Link statt eines Knopfs, so passen zehn Karten und die Zahl der Weltdrops unter 1 % in eine Nachricht.

**Folgen:**
- Gearantworten nennen keine Werte, bis Blizzard-API oder Datensammel-Addon Forever-Werte liefern.
- Die Feedback-Reaktionen bleiben an der letzten Textnachricht, sie gehört zur gespeicherten Antwort.
- Scheitern die Karten bei Discord, bleibt die Antwort stehen, der Fehler landet im Log.

Code: `src/wowbot/bot/item_view.py`, `src/wowbot/bot/main.py`, `src/wowbot/item_cards.py`, `src/wowbot/kg_queries.py`, `src/wowbot/graph.py`, `scripts/components_v2_check.py`, Tests in `tests/test_item_view.py`, `tests/test_item_cards.py`, `tests/test_graph_route.py`, `tests/test_kg_queries.py`, `tests/test_instance_gear_db.py`

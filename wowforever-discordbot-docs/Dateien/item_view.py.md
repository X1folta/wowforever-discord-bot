---
tags:
  - typ/datei
  - schicht/discord
code: "src/wowbot/bot/item_view.py"
---

# bot/item_view.py

Itemkarten als Components V2, siehe [[ADR-044 Itemkarten ohne Classic-Werte]].

- `card_text`: Name als Wiki-Link, Qualität, Slot und Rüstungstyp, die Zeile zum abweichenden Typ, Dropper mit Chance und Kennzeichnung „Dropchance aus Classic (CMaNGOS)“, dazu die Zeile zu den fehlenden Forever-Werten. Deutsch oder Englisch, Markdown im Namen wird maskiert.
- `card_container`: eine Karte als Container mit der Farbe der Qualität.
- `card_views`: verteilt die Karten auf möglichst wenige Nachrichten, höchstens 40 Komponenten und 4000 Zeichen pro Nachricht. Am Ende steht die Zahl der Weltdrops unter 1 %.

Die Daten kommen aus [[ItemCard]], gesendet wird in `send_item_cards` von [[bot-main.py]].

Tests: `test_item_view.py`, siehe [[Testsuite]].

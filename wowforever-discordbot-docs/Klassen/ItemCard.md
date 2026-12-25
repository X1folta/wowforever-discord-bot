---
tags:
  - typ/klasse
  - schicht/abfrage
  - schicht/discord
---

# ItemCard

Daten einer Itemkarte: Name, Qualität, Slot, Rüstungs- oder Waffentyp, Itemlevel, benötigte Stufe, Werte, Schaden und DPS bei Waffen, Set, Wiki-Link, `stats_source`, Drop aus dem Graph-Ergebnis und `deviates_from`. Wie [[QuestCard]] frei von Discord-Typen.

Werte, Schaden, DPS, Set und `stats_source` bleiben vorerst leer, bis eine Quelle Forever-Werte liefert, siehe [[ADR-044 Itemkarten ohne Classic-Werte]]. Angezeigt wird die Karte von [[item_view.py]].

Definiert in [[item_cards.py]].

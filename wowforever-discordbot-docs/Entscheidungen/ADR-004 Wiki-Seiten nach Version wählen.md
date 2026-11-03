---
tags:
  - typ/entscheidung
  - schicht/ingest
  - thema/lizenz
  - meilenstein/m2
---

# ADR-004 Wiki-Seiten nach Version wählen

**Kontext:** Für Quest 2 zeigt die neutrale Wiki-Seite Cataclysm-Werte (1850 Erfahrung), die Classic-Seite passt zu Forever-Daten (2450).

**Entscheidung:** Reihenfolge Forever, Classic, neutral. Werte nur von gekennzeichneten Seiten. Links mit fremder Quest-ID werden verworfen.

**Korrektur nach Messung:** Zuerst hatte das Wiki Vorrang bei Werten. Der Vergleich zeigte Abweichungen bei 540 von 968 Erfahrungswerten und 388 von 624 Reputationswerten. Mehrfach nennt das Wiki 9550, wo QuestieDB 6600 hat und 9550 ausdrücklich als TBC-Wert führt. Deshalb bleibt QuestieDB der Hauptwert, das Wiki füllt nur Lücken, und ein Widerspruch wird angezeigt. Welcher Reputationswert in Forever stimmt, ist offen.

**Offen:** Neutrale Seiten bleiben als Link erhalten, können aber eine spätere Version zeigen. Die Anzeige weist darauf hin, siehe [[Quellenstatus]].

**Lizenz:** Wiki-Inhalte stehen unter CC BY-SA 4.0, deshalb die Nennung auf der Karte.

Code: [[wiki_links.py]]

---
tags:
  - typ/datei
  - schicht/abfrage
  - schicht/discord
  - meilenstein/m2
code: "src/wowbot/cards.py"
---

# cards.py

Quest-Karte direkt aus den Daten.

- Klassen: [[QuestCard]], [[CardBuilder]]
- `effective_facts`: QuestieDB als Hauptwert, Wiki nur für Lücken, Widersprüche werden markiert
- `facts_text`: dieselben Fakten als Kontext für das Modell
- `format_money`, `format_reputation`: Anzeige
- `_footer`: Quellenstatus und Hinweise auf unbestätigte Werte, siehe [[Quellenstatus]]

Die Darstellung als Discord-Embed liegt in [[bot-messages.py]].

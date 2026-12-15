---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/sql
  - meilenstein/m2
code: "src/wowbot/places.py"
---

# places.py

Löst Ortsnamen aus Fragen gegen die Daten auf, siehe [[Ortsprüfung]].

- Klassen: [[PlaceResolver]], [[PlaceMatch]]
- Alle Vergleiche über `name_key`, siehe [[names.py]]
- Genutzt von: [[graph.py]], [[bot-main.py]], [[run_eval.py]]

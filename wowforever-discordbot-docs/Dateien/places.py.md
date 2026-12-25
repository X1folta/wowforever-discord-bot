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
- `INSTANCE_ALIASES`: Kürzel für Instanzen, `FAMILY_SQL` liest `bot_read.zone_family`
- Genutzt von: [[graph.py]], [[bot-main.py]], [[run_eval.py]]

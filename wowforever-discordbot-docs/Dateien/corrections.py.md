---
tags:
  - typ/datei
  - schicht/abfrage
  - schicht/daten
  - thema/sicherheit
  - meilenstein/m2
code: "src/wowbot/corrections.py"
---

# corrections.py

Speichert Meldungen und bestätigte Fakten, siehe [[Bestätigte Fakten]].

- `report`: fasst ähnliche Meldungen ab Kosinus 0.80 zusammen, jeder Nutzer zählt einmal
- `confirm`, `reject`: nur offene Meldungen, doppelte Entscheidungen haben keine Wirkung
- `relevant`: liefert die passendsten aktiven Fakten als Quelle für das Modell
- `confirm`, `add_fact`: speichern optional `entity_id`, `node_exists` prüft sie gegen den [[Wissensgraph]]
- `remove_fact`: deaktiviert nur, damit nachvollziehbar bleibt, was einmal galt

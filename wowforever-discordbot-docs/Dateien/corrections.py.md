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
- `confirm`, `add_fact`: speichern den Anzeigenamen des Admins als `author_name`. Mit Bezug legen sie in derselben Transaktion Faktknoten und Kante im laufenden Graphen an, siehe [[ADR-034 Schattentabellen und Tausch per SQL]]
- `backfill_owners`: trägt fehlende Namen über eine Suchfunktion nach und zählt, was leer blieb, siehe [[ADR-033 Owner bestätigter Fakten]]
- `remove_fact`: deaktiviert nur, damit nachvollziehbar bleibt, was einmal galt. Schliesst offene Prüfaufgaben mit `withdraw` und löscht den Faktknoten aus dem laufenden Graphen.
- `open_drift`, `keep_fact`: offene Prüfaufgaben aus `kg_drift` lesen und mit `keep` schliessen, siehe [[ADR-035 Drift bestätigter Fakten]]

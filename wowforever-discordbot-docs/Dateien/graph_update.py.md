---
tags:
  - typ/datei
  - schicht/betrieb
  - thema/graph
  - thema/sql
code: "src/wowbot/graph_update.py"
---

# graph_update.py

Protokoll und Ablauf der Graph-Updates nach [[ADR-032 Graph lokal bauen und auf dem Server freigeben]]. Alles läuft als SQL, der Graph wird nie als Ganzes in Python geladen.

- `Status` und `TRANSITIONS`: erlaubte Statuswechsel, dieselbe Liste wie der Trigger `ingest_runs_check_status` in [[schema.sql]]
- `start_run`: legt einen Lauf mit den Quellversionen aus dem Manifest an, `versions_before` kommt aus dem zuletzt angewendeten Lauf. Ist schon ein Lauf offen, meldet es `RunInProgress`
- `transition`: wechselt den Status nur von einem erlaubten Ausgangsstatus, setzt Entscheider, Zeitpunkte und Ende
- `SCHEMA_MARKER`: Beginn des Abschnitts in [[schema.sql]], den die Datenbanktests einzeln ausführen

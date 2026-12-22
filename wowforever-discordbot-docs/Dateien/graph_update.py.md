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
- `GRAPH_TABLES`: alle Tabellen im Graph-Dump, darunter `CLIENT_TABLES` nach [[ADR-037 Client-Tabellen im Graph-Dump]]. `REQUIRED_TABLES` dürfen im Schattengraphen nicht leer sein
- `Schemas`: Namen für live, `kg_next`, `kg_prev` und `bot_next`, siehe [[ADR-034 Schattentabellen und Tausch per SQL]]
- `prepare`: legt `kg_next` mit Tabellen wie live und `bot_next` mit Views für die Leserolle an
- `add_fact_nodes`: Faktknoten und Kanten `describes` aus `confirmed_facts` mit `owner`, fehlende Ziele nach `kg_skipped`. Zählt ausserdem aktive Fakten ohne `entity_id` als `unlinked`, sie bekommen keinen Knoten und werden nicht automatisch verknüpft
- `compare`: Zeilen, neu, gelöscht und geändert pro Tabelle ohne Faktknoten, markiert mehr als 5 % gelöschte Zeilen, bei Tabellen ohne Zeilenvergleich aus der Zahl der Zeilen
- `fact_graph_statements`: dieselben Befehle für einen einzelnen Fakt, für den sofortigen Eintrag beim Bestätigen
- `check_run`: Faktknoten, Vergleich, Drift, `counts` speichern, dann `held` oder `failed`, wenn eine Tabelle aus `REQUIRED_TABLES` leer ist. Die CLI endet dann mit Fehler
- `Drift`, `FactState`, `drift_kind`: Einordnung eines Fakts als `changed`, `missing` oder `unchanged`
- `record_drift`: schreibt pro aktivem Fakt mit Bezug eine Zeile in `kg_drift`, siehe [[ADR-035 Drift bestätigter Fakten]]
- `apply_run`: Freigabe und Tausch in einer Transaktion, bei einem Fehler `failed` mit unverändertem live
- `reject_run`, `fail_run`: beenden den Lauf und löschen `kg_next`
- `rollback_run`: nur der zuletzt angewendete Lauf, kopiert `kg_prev` zurück und speichert `rolled_back_by`
- `vacuum`: `VACUUM (ANALYZE)` der getauschten Tabellen

- `month_cost`, `record_goldset`: Goldset-Kosten im Monat und Ergebnis pro Lauf
- `pending_reports`, `mark_reported`, `data_status`: für Bericht und `/datenstand` in [[graph_review.py]]
- `versions_from_manifest`: Quellversionen nur, wenn Name und SHA-256 zum Dump passen
- `main`: `start`, `check` und `fail` für `scripts/db_update_graph.sh`. `DB_NAME` wählt wie in den Shell-Skripten eine andere Datenbank (`with_db_name`)

Die Funktionen erwarten eine Verbindung mit autocommit, jede Transaktion steht im Code.
- `SCHEMA_MARKER`: Beginn des Abschnitts in [[schema.sql]], den die Datenbanktests einzeln ausführen

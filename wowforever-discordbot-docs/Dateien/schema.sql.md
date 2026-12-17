---
tags:
  - typ/datei
  - schicht/daten
  - thema/sql
  - thema/sicherheit
  - meilenstein/m1
  - meilenstein/m2
code: "src/wowbot/db/schema.sql"
---

# schema.sql

Tabellen, Indizes, Views und die Rolle `wowbot_reader`. Details im [[Datenmodell]].

Die Datei ist idempotent: `IF NOT EXISTS`, `CREATE OR REPLACE VIEW`, `ADD COLUMN IF NOT EXISTS`. [[bot-main.py]] und die Ingest-Werkzeuge wenden sie beim Start an.

Der [[Wissensgraph]] steht am Ende der Datei: `kg_nodes`, `kg_edges`, `kg_skipped`, `source_version` und die Views `bot_read.kg_nodes` und `bot_read.kg_edges`. Die CHECK-Regeln stehen getrennt als `DROP CONSTRAINT IF EXISTS` und `ADD CONSTRAINT`, damit bestehende Tabellen neue Werte bekommen. `bot_read.name_key` gleicht Apostrophe aus, siehe [[names.py]]. `client_faction_templates` und `client_factions` liefern [[client_factions.py]].

`bot_read.items` nimmt die grössere benötigte Stufe aus Questie und Client und ergänzt `quest_required_level` aus den Belohnungsquests. `bot_read.object_spawns` zerlegt die Spawns eines Objekts aus Questie in Zeilen pro Zone.

Die Views in `bot_read` sind die Angriffsfläche für [[Text-to-SQL-Absicherung]]. Feedback und Nutzer-IDs sind dort bewusst nicht enthalten. Die Graph-Views sind für Text-to-SQL gesperrt.

Der Abschnitt `-- Graph-Updates (ADR-032)` steht ganz am Ende: `ingest_runs` mit dem Trigger `ingest_runs_check_status` für erlaubte Statuswechsel und dem Teilindex `ingest_runs_one_open`. Dazu `source_versions` mit der Funktion `dump_manifest` für das Manifest der Dumps ([[versions.py]]) `kg_drift` ([[ADR-035 Drift bestätigter Fakten]]), die Spalte `ingest_runs.rolled_back_by` und die Spalte `confirmed_facts.author_name` ([[ADR-033 Owner bestätigter Fakten]]). Die Datenbanktests führen nur diesen Abschnitt aus, siehe [[graph_update.py]].

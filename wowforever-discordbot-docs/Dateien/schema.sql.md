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

Die Views in `bot_read` sind die Angriffsfläche für [[Text-to-SQL-Absicherung]]. Feedback und Nutzer-IDs sind dort bewusst nicht enthalten.

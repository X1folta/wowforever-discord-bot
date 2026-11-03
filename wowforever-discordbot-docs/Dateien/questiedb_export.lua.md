---
tags:
  - typ/datei
  - schicht/ingest
  - thema/sicherheit
  - thema/lizenz
  - meilenstein/m0
code: "src/wowbot/ingest/sources/questiedb_export.lua"
---

# questiedb_export.lua

Läuft in der QuestieDB-Kopie und schreibt JSONL, Zonen, Support-Daten und ein Manifest.

- Nutzt die Original-Logik von QuestieDB, damit Korrekturen genauso gelten wie im Addon.
- `WOWHEAD_DERIVED` schliesst markierte Schichten aus, siehe [[ADR-001 Wowhead-Daten ausschliessen]].
- `--include-wowhead` schaltet sie nach einer Lizenzklärung zu.
- Eigene Encoder halten Zonen-IDs als Schlüssel und Löcher in Positionsfeldern als `null`.

Ausführung nur über [[export_questiedb.sh]], siehe [[ADR-005 Ausführung im isolierten Container]].

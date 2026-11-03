---
tags:
  - typ/datei
  - schicht/betrieb
  - thema/sicherheit
  - meilenstein/m0
code: "scripts/export_questiedb.sh"
---

# scripts/export_questiedb.sh

Baut die Lua-Laufzeit und startet [[questiedb_export.lua]] mit `--network none`, schreibgeschütztem Dateisystem, ohne Capabilities und mit nur lesend eingebundener Quelle. Geschrieben wird nur nach `data/questiedb/forever`.

Siehe [[ADR-005 Ausführung im isolierten Container]].

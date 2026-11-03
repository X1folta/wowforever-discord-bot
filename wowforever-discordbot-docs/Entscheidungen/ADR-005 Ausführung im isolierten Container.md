---
tags:
  - typ/entscheidung
  - thema/sicherheit
  - schicht/betrieb
  - meilenstein/m0
---

# ADR-005 Ausführung im isolierten Container

**Kontext:** Der Export führt fremden Lua-Code aus einem Repo aus.

**Entscheidung:** Container ohne Netzwerk, schreibgeschütztes Dateisystem, keine Capabilities, Quelle nur lesend. Nicht die mitgelieferte `lua.exe`.

**Kompromiss:** Der Container läuft als root, weil sonst das Schreiben in den Windows-Mount scheitert.

Code: [[export_questiedb.sh]]

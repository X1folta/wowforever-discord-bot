---
tags:
  - typ/entscheidung
  - thema/lizenz
  - schicht/ingest
  - meilenstein/m0
---

# ADR-001 Wowhead-Daten ausschliessen

**Kontext:** Die Forever-Delta-Basis von QuestieDB verweist auf Wowhead. Eine Erlaubnis ist dort nicht dokumentiert, und die Bedingungen von Wowhead verbieten Crawler und Datenweitergabe.

**Entscheidung:** `Forever/generated/` und `legacy/itemStartFixes.lua` bleiben draussen, abschaltbar über `--include-wowhead`.

**Folgen:** Viele neue Forever-Einträge fehlen, und nur noch 8 Items starten eine Quest. Wiki und Addon werden wichtiger.

**Grenze:** Ausgeschlossen ist nur, was Wowhead ausdrücklich nennt. Die Einschätzung ist keine Rechtsberatung.

Code: [[questiedb_export.lua]]

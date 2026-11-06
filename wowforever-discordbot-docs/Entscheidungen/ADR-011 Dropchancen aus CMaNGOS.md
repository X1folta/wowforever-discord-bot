---
tags:
  - typ/entscheidung
  - schicht/ingest
  - thema/lizenz
  - meilenstein/m3
---

# ADR-011 Dropchancen aus CMaNGOS

**Kontext:** Freunde fragen, wie selten etwas droppt. QuestieDB nennt nur, wer ein Item fallen lässt, keine Chance. Wowhead ist ausgeschlossen ([[ADR-001 Wowhead-Daten ausschliessen]]).

**Entscheidung:** Dropchancen kommen aus CMaNGOS classic-db (GPL-3.0) als eigene Tabelle, vorberechnet pro Item und Quelle. Jede Antwort darauf nennt die Herkunft als Classic-Werte.

**Folgen:** Classic-Items haben belastbare Schätzungen. Neue Forever-Items wie Pyrite fehlen, dafür sind bestätigte Fakten und später das Sammel-Addon gedacht. Die Daten liegen nie im Repo.

**Lizenz:** GPL-3.0 für die Datenbank, die Spielinhalte gehören laut COPYRIGHT.md Blizzard und sind nur nicht-kommerziell genutzt. Die Einschätzung ist keine Rechtsberatung.

Code: [[cmangos_loot.py]]

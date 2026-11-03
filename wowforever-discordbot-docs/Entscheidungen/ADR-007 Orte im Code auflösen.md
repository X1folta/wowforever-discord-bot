---
tags:
  - typ/entscheidung
  - thema/sql
  - thema/llm
  - schicht/abfrage
  - meilenstein/m2
---

# ADR-007 Orte im Code auflösen

**Kontext:** Das Modell sollte deutsche Zonen selbst übersetzen. Bei der Späherkuppe wählte es in 4 von 4 Tests falsche Zonen, jedes Mal plausibel und oft anders.

**Geprüfte Wege:** Zuordnung über Quest-Texte war unzuverlässig, Schlingendorntal ergab Zul'Gurub. Die Sprachlinks des Warcraft Wiki lieferten keine deutschen Namen.

**Entscheidung:** Das Modell liefert nur den wörtlichen Ort. Der Code löst ihn gegen `zones` und `areas` auf und prüft das SQL dagegen. Unbekannte Orte werden abgesagt.

**Quelle:** Die AreaTable über wago.tools, vom Nutzer am 2026-11-03 freigegeben. wago.tools ist ein Drittanbieter, der Client-Daten spiegelt. Die Nutzungsbedingungen sind nicht geprüft.

**Offen:** Einen eigenen Forever-Build gab es dort nicht, neue Forever-Zonen können fehlen.

Code: [[places.py]], [[areas.py]], [[sql_tools.py]]

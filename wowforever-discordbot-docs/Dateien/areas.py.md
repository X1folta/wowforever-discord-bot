---
tags:
  - typ/datei
  - schicht/ingest
  - thema/lizenz
  - meilenstein/m2
code: "src/wowbot/ingest/areas.py"
---

# areas.py

Lädt die AreaTable des Spielclients über wago.tools in die Tabelle `areas`, auf Englisch und Deutsch. Kein Embedding.

Der Era-Client führt `Stormwind` und `Ashenvale`, der neuere Classic-Client `Sturmwind` und `Eschental`. Welche Namen Forever nutzt, ist offen, deshalb gelten beide (`name_de`, `name_de_alt`).

Die IDs entsprechen denen in `zones`, `ParentAreaID` verbindet ein Teilgebiet mit seiner Hauptzone. Beispiel: Späherkuppe (108) gehört zu Westfall (40).

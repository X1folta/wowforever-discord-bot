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

Die IDs entsprechen denen in `zones`, `ParentAreaID` verbindet ein Teilgebiet mit seiner Hauptzone. Beispiel: Späherkuppe (108) gehört zu Westfall (40).

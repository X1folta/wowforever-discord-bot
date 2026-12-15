---
tags:
  - typ/datei
  - schicht/ingest
  - thema/graph
  - meilenstein/m5
code: "src/wowbot/ingest/client_factions.py"
---

# client_factions.py

Lädt `FactionTemplate` und `Faction` des Forever-Clients von wago.tools (Branch `wowf`) und schreibt nur `client_faction_templates` und `client_factions`. Nutzt `fetch` und `store` aus [[client_world.py]], läuft aber getrennt, damit die übrigen Client-Tabellen unberührt bleiben.

wago liefert 64-Bit-Rassenmasken als zwei vorzeichenbehaftete Hälften. Gespeichert wird nur die untere, dort liegen alle Classic-Rassen. `-1` bleibt `-1` und heisst alle Rassen.

Laden: `python -m wowbot.ingest.client_factions`, vor dem Graph-Ingest.

Siehe [[factions.py]], [[ADR-024 Angreifbarkeit aus Fraktionsdaten]]

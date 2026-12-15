---
tags:
  - typ/datei
  - schicht/ingest
  - thema/graph
  - meilenstein/m5
code: "src/wowbot/factions.py"
---

# factions.py

Berechnet, wer einen NPC angreifen kann, siehe [[Angreifbarkeit nach Fraktion]] und [[ADR-024 Angreifbarkeit aus Fraktionsdaten]].

- `Template`, `Faction`: die benötigten Felder aus `FactionTemplate` und `Faction` des Forever-Clients.
- `reaction(this, other)`: `GetFactionReaction` aus CMaNGOS in derselben Reihenfolge.
- `attackable_by`: `alliance`, `horde`, `both`, `none` oder `None` für unbekannt. Prüft zuerst die Sperrflags, dann pro Rasse jeder Seite Ruf und Template.
- `PLAYER_RACES`: Rassenbit und Template der acht spielbaren Rassen laut `ChrRaces`.
- `NOT_ATTACKABLE_FLAGS`: die Sperrmaske aus `Unit::CanAttack`.

Genutzt von: [[ingest-graph.py]]. Daten aus [[client_factions.py]].

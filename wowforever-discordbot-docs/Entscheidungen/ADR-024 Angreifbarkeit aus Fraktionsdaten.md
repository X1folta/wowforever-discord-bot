---
tags:
  - typ/entscheidung
  - schicht/ingest
  - schicht/abfrage
  - thema/graph
  - meilenstein/m5
---

# ADR-024 Angreifbarkeit aus Fraktionsdaten

**Kontext:** Unter den Farmorten für Leinenstoff standen Kogan Forgestone und Lisan Pierce, Stadtbewohner der Allianz. Für die Allianz sind sie kein Farmziel, für die Horde schon. Der erste Filter nutzte Questies Feld `friendlyToFaction` und war falsch: Laut QuestieDB-Schema heisst `nil` „feindlich zu beiden“, neutrale Tiere wie Zhevra Courser und Great Goretusk stehen dort aber als `AH`. Das Feld beschreibt nicht, wer angreifen kann.

**Entscheidung:** Angreifbarkeit nach den Regeln des Spiels, berechnet in [[factions.py]], siehe [[Angreifbarkeit nach Fraktion]].
- Daten: `FactionTemplate` und `Faction` aus dem Forever-Client über [[client_factions.py]], das Fraktions-Template pro NPC aus Questie (`factionID`), Sperrflags aus CMaNGOS (`UnitFlags`).
- Regeln aus CMaNGOS: `GetFactionReaction` aus Sicht des Spielers, bei Fraktionen mit Ruf der Kriegszustand aus `Faction.ReputationFlags` für die Rasse, die Sperrmaske aus `Unit::CanAttack`.
- Pro NPC `attackable_by`: `alliance`, `horde`, `both`, `none` für niemanden, leer bei unbekannt.
- `material_sources` lässt NPCs mit `none` immer weg. Nennt die Frage eine Fraktion, bleiben nur die für sie angreifbaren und die unbekannten. Sonst kommen beide Seiten mit Kennzeichnung.

**Folgen:** Kogan Forgestone erscheint bei der Horde, nicht bei der Allianz. Über alle Questie-NPCs, allein nach den Templates und ohne Sperrflags: 4762 für beide angreifbar, 2051 nur für die Horde, 1443 nur für die Allianz, 1800 für niemanden, 1178 ohne Template im Client.

**Grenzen:**
- Ruf zählt im Ausgangszustand. Wer im Ruffenster selbst den Krieg erklärt, kann etwa Wachen der Beutebucht angreifen, im Graphen stehen sie als `none`.
- Klassenabhängiger Ruf und Rassen einer Seite, die sich uneinig sind, ergeben „unbekannt“.
- Sperrflags gibt es nur für Classic-NPCs. Neue Forever-NPCs werden allein nach dem Template beurteilt.

Code: [[factions.py]], [[client_factions.py]], [[ingest-graph.py]], [[kg_queries.py]]

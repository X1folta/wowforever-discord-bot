---
tags:
  - typ/konzept
  - schicht/ingest
  - thema/graph
  - meilenstein/m5
---

# Angreifbarkeit nach Fraktion

Wer einen NPC angreifen darf, folgt im Spiel aus drei Dingen. Umgesetzt in [[factions.py]], Entscheidung: [[ADR-024 Angreifbarkeit aus Fraktionsdaten]].

1. **Sperrflags** (CMaNGOS `UnitFlags`): `SPAWNING`, `NOT_ATTACKABLE_1`, `IMMUNE_TO_PLAYER`, `UNTARGETABLE`, `TAXI_FLIGHT`, `UNINTERACTIBLE`. Eines davon reicht, dann kann niemand angreifen.
2. **Fraktion mit Ruf** (`Faction.ReputationIndex` ab 0): feindlich nur im Krieg. Ob ein Spieler zu Beginn im Krieg ist, steht pro Rasse im Flag `AT_WAR` (0x02) von `Faction.ReputationFlags`. Sonst gilt die Fraktion als freundlich.
3. **Fraktion ohne Ruf**: Masken und Listen im `FactionTemplate` entscheiden, aus Sicht des Spielers. Freundlich heisst nicht angreifbar, neutral und feindlich schon.

## Beispiele
| NPC | Ergebnis | Grund |
|---|---|---|
| Kogan Forgestone | `horde` | Eisenschmiede, Horde-Rassen sind von Beginn an im Krieg |
| Bluffwatcher | `alliance` | Donnerfels, umgekehrt |
| Zhevra Courser | `both` | neutrales Tier ohne Ruf |
| Booty Bay Bruiser | `none` | Beutebucht mit Ruf, niemand ist zu Beginn im Krieg |
| Dalaran Wizard | `horde` | Template ohne Ruf, freundlich zur Allianz |

## Richtung zählt
`GetFactionReaction(Spieler, NPC)` und die Gegenrichtung können sich unterscheiden. Dalaran führt die Horde als Feind, aus Sicht eines Orcs ist Dalaran aber nur neutral. Angreifen darf er trotzdem, denn neutral ist angreifbar.

---
tags:
  - typ/datei
  - schicht/ingest
  - thema/sql
  - meilenstein/m3
code: "src/wowbot/ingest/client_world.py"
---

# client_world.py

Lädt Tabellen des Forever-Clients von wago.tools (Branch `wowf`) und schreibt sie in eigene Tabellen mit Präfix `client_`. Kein Embedding, läuft auch auf dem VPS. Weil es der Forever-Client ist, sind neue Forever-Inhalte wie neue Rezepte enthalten.

## Inhalt
- `client_names`: englische und deutsche Namen für Zauber, Berufe, Itemsets, Fraktionen, Tierfamilien und Karten.
- `client_recipes` und `client_recipe_reagents`: Berufszauber mit Reagenzien aus `SkillLineAbility`, `SpellEffect` (Effekt 24 erzeugt ein Item) und `SpellReagents`. Forever führt Unterlinien wie 2937 unter Alchemie, die dem Elternberuf zugeordnet werden.
- `client_mounts`: Reittiere mit Herkunftstext, `client_maps`: Instanzen mit Spielerzahl.

## Grenzen
- Der Client nennt pro Rezept nur, ab wann es gelb und grau wird. Den Mindestwert liefern Lehrer und Rezept-Items aus [[cmangos_world.py]].
- `ItemSparse` ist auf wago unvollständig, rund 4800 Classic-Items fehlen. Itemwerte stehen dort nur als Budgetprozente, deshalb kommen Werte aus CMaNGOS.
- `ItemDisenchantLoot` hat für alle Regeln Skill 0 und wird nicht genutzt.
- Die Herstellmenge ist ein Mittelwert, Grobes Dynamit ergibt in Classic 1 bis 3.

Laden: `python -m wowbot.ingest.client_world`, unter einer Minute. Fraktionen für die Angreifbarkeit lädt getrennt [[client_factions.py]].

Siehe [[ADR-012 Spielwerte aus Client und CMaNGOS]], [[schema.sql]], [[sql_tools.py]]

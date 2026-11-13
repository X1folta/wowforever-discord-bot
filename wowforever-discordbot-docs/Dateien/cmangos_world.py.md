---
tags:
  - typ/datei
  - schicht/ingest
  - thema/lizenz
  - thema/sql
  - meilenstein/m3
code: "src/wowbot/ingest/cmangos_world.py"
---

# cmangos_world.py

Liest weitere Tabellen aus demselben CMaNGOS-Dump wie [[cmangos_loot.py]] und schreibt Classic-Werte in Tabellen mit Präfix `cm_`.

## Inhalt
- `cm_npcs`: Tierfamilie und Zähmbarkeit (`CreatureTypeFlags` Bit 1).
- `cm_kill_reputation`: Ruf pro Kill mit höchstem erreichbaren Rang.
- `cm_trainer_spells`: was Lehrer beibringen, mit Preis, Mindestskill, Stufe und Klasse des Lehrers. Lehrerzauber lehren über Effekt 36, der eigentliche Zauber steht im Trigger. Lehrervorlagen (`TrainerTemplateId`) werden aufgelöst.
- `cm_items`: Rüstung, Primärwerte, Schaden, Tempo, Widerstände, Klassen- und Volksbeschränkung, Set, Berufsvoraussetzung, Entzauberbarkeit, Preis, Reittier (Aura 78, Tempo aus Aura 32) und das Rezept, das ein Item lehrt.
- `cm_instances`: Mindest- und Höchststufe von Instanzen.

GM-Items (Qualität Artefakt) und Platzhalter wie `[PH]` werden übersprungen, sonst nennt der Bot etwa die Zwillingsklingen von Azzinoth als bestes Schwert.

Entzaubern und Angeln laufen als neue Quellenarten über [[cmangos_loot.py]] in `drop_chances`.

Laden: `python -m wowbot.ingest.cmangos_world`, rund eine Minute.

Siehe [[ADR-012 Spielwerte aus Client und CMaNGOS]], [[schema.sql]]

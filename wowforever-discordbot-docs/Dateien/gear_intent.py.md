---
tags:
  - typ/datei
  - schicht/abfrage
code: "src/wowbot/gear_intent.py"
---

# gear_intent.py

Wählt das Graph-Muster `instance_gear` im Code statt im Analyse-Prompt, siehe [[ADR-045 Gearfragen im Code erkennen]].

- `gear_query`: Treffer bei genau einer Klasse, genau einem Ort in `places` und einem Gear- oder Rüstungswort oder einem Slot. Liefert die [[GraphQuery]] und die Orte dafür, sonst `None`.
- `CLASS_WORDS`: die neun Klassen auf Deutsch und Englisch mit Mehrzahl und Kurzformen wie Warri, Pala, Hexer, Schami, Dudu.
- `GEAR_WORDS`: Gear, Ausrüstung, Rüstung, Loot, Beute, Drops, Items, Platte, Kette. Stoff und Leder fehlen, das sind meist Farmfragen.
- `SLOT_WORDS` und `LEVEL`: Slot und Stufe aus dem Text, sonst `any` und die Stufe 60 des Musters.
- Nachfrage ohne Ort wie „und für einen Magier?“: War der letzte Lauf im Thread `instance_gear`, kommen Ort, Stufe und Slot von dort. Längere Nachfragen brauchen dafür ein Gearwort (`FOLLOWUP_WORDS`).

Aufgerufen in `analyze` von [[graph.py]]. Den letzten Lauf liefern [[bot-main.py]] und [[goldset.py]] als `last_graph`. Tests in `tests/test_gear_intent.py` und `tests/test_graph_route.py`.

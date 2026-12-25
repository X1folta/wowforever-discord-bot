---
tags:
  - typ/entscheidung
  - schicht/abfrage
---

# ADR-045 Gearfragen im Code erkennen

**Kontext:** Für [[ADR-042 Ausrüstung einer Instanz als festes Muster]] stand zuerst eine Zeile zu `instance_gear` im Analyse-Prompt. Sie schickte graph-04 („Was sind seine Stats“ nach einer Frage zum Jäger-Pet in Winterspring) 5 von 5 an die Suche. Ein abgrenzender Satz behob das, verschob aber pack-11 („Welche Werte hat der Helm der Macht?“) an die Suche und syn-07 an `zone_quests`. Jeder Satz im Analyse-Prompt wirkt auf alle Fragen.

**Entscheidung:**
- Der Analyse-Prompt nennt `instance_gear` nicht. [[gear_intent.py]] wählt das Muster, wenn die Frage genau eine Klasse, genau einen Ort und ein Gear- oder Rüstungswort oder einen Slot enthält.
- Wählt das Modell `instance_gear` trotzdem über das Schema, ohne dass die Regel greift, geht die Frage an sql.
- Eine Nachfrage, die nur eine Klasse nennt, übernimmt Ort, Stufe und Slot aus dem letzten `instance_gear`-Lauf im Thread (`answers.graph_result`, im Graphen `last_graph`).

**Folgen:**
- Die Wahl ist deterministisch und mit Unit-Tests für Treffer und Nicht-Treffer prüfbar, ohne weiteren Modellaufruf.
- Neue Kurzformen oder Wörter müssen in die Wortlisten. Stoff und Leder fehlen dort mit Absicht.
- Gearfragen ohne Klasse oder mit zwei Orten bleiben bei sql.

Code: `src/wowbot/gear_intent.py`, `src/wowbot/graph.py`, `src/wowbot/bot/main.py`, `src/wowbot/goldset.py`, Tests in `tests/test_gear_intent.py`, `tests/test_graph_route.py`, `tests/test_followup_previous.py`, `tests/test_eval_score.py`

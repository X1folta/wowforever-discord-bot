---
tags:
  - typ/entscheidung
  - schicht/eval
  - thema/graph
  - thema/tests
  - meilenstein/m5
---

# ADR-036 Goldset vor der Freigabe eines Graph-Updates

**Kontext:** Ein Graph-Update soll vor dem Tausch zeigen, ob der Bot mit dem neuen Stand noch richtig antwortet, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]]. Ein voller Goldset-Lauf kostet rund 0,10 USD und prüft vor allem Dinge, die der Graph nicht berührt. `eval/run_eval.py` läuft lokal und lädt ein eigenes Embedding-Modell, auf dem Server passt neben dem Bot kein zweites.

**Entscheidung:**
- Geprüft werden nur die Fälle mit `graph` in `route`. In Version 4 sind das sechs Fälle, die in der Baseline zusammen rund 0,006 USD kosteten.
- Der Lauf geschieht im Bot-Prozess mit dessen Modell und Pool. Der [[GraphRunner]] liest dabei mit `SHADOW_PATH` zuerst `bot_next`, also den neuen Stand in `kg_next`, siehe [[ADR-034 Schattentabellen und Tausch per SQL]].
- Bewertung wie in `run_eval.py`: die Funktionen liegen jetzt in [[goldset.py]], `run_eval.py` nutzt sie von dort.
- Jeder Graph-Fall muss bestehen, unabhängig von der Baseline. Scheitert ein Fall, läuft er einmal neu. Scheitert er auch dann, meldet der Bericht einen Rückschritt. Besteht er in der Wiederholung, nennt der Bericht ihn trotzdem. Die neueste Baseline derselben Goldset-Version in `eval/baselines/` liefert nur die Kostenschätzung pro Fall.
- Kostengrenzen: `UPDATE_GOLDSET_RUN_USD` pro Lauf (Standard 0,02 USD) und `UPDATE_GOLDSET_MONTH_USD` pro Monat (Standard 0,20 USD) über alle Läufe in `ingest_runs`. Ein Fall und seine Wiederholung starten nur, wenn seine Kosten aus der Baseline noch ins Limit passen. Übersprungene Fälle und Fehlschläge ohne Wiederholung stehen im Ergebnis.
- Ein Fehler in einem Fall beendet den Lauf nicht, der Fall gilt als gescheitert und nennt den Fehler.

**Folgen:**
- Das Image enthält `eval/` ohne `eval/results/`.
- Fälle, die über SQL oder die Suche laufen, prüft ein Graph-Update nicht.

Code: `src/wowbot/goldset.py`, `src/wowbot/graph_update.py`, Tests in `tests/test_goldset.py`, `tests/test_graph_update_db.py`

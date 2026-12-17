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

**Nachprüfung nach den Graph-Updates:** Der volle Lauf vom 16.12.2026 auf dem Endstand, gegen die Datenbank nach dem ersten lokalen Update mit neueren Clientdaten, bestand 75 von 85 Fällen, rund 4,0 Sekunden pro Frage, 10,1 Cent. Gegenüber der Baseline v4 vom 15.12.2026 fielen wiki-02, wiki-07, pack-02, graph-02 und item-02 durch. Nachprüfung mit je 5 Läufen auf main und auf dem Branch gegen dieselbe Datenbank, Fehlschläge main zu Branch: wiki-02 4 zu 1, wiki-07 2 zu 3, pack-02 1 zu 0, graph-02 0 zu 1, item-02 0 zu 0. Kein Fall erreicht die Schwelle aus [[ADR-026 Goldset Version 3 mit Graph-Fällen]], alle gelten als Schwankung. Bei graph-02 bekam der Antwortschritt auf beiden Seiten in allen Läufen dieselben Graph-Daten: Muster `item_sources`, 7 Farmzonen, 11 Mobs, 3 einzelne NPCs, 4 Sammelzonen, gelesen mit `search_path = bot_read, public` und der Leserolle, `kg_nodes` damit die View in `bot_read`. Der eine Fehlschlag auf dem Branch ist eine Absage des Modells trotz vollständiger Daten. Die Baseline bleibt `eval/baselines/baseline_v4_20261215T233841Z.json`.

Code: `src/wowbot/goldset.py`, `src/wowbot/graph_update.py`, Tests in `tests/test_goldset.py`, `tests/test_graph_update_db.py`

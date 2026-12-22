---
name: goldset
description: Goldset-Evaluation von Findus laufen lassen und mit dem letzten Stand vergleichen. Nutzen nach jeder Änderung an Prompts in graph.py, an SQL-Views oder an der Suche, bevor die Änderung als besser gilt. Kostet echtes Geld (Claude-API), deshalb immer zuerst die Freigabe einholen.
---

# Goldset laufen lassen und vergleichen

Das Goldset (`eval/goldset.jsonl`) enthält echte Fragen der Freunde und gezielte Testfälle. `eval/run_eval.py` schickt jede Frage durch den echten Graphen mit Datenbank und Modell und prüft Route, Recall, Absagen, erwartete und verbotene Textstellen sowie das erzeugte SQL.

## Ablauf

1. **Voraussetzung prüfen.** `docker compose ps db` muss den Datenbank-Container als `healthy` zeigen. Läuft er nicht, den Nutzer fragen, statt ihn selbst zu starten.
2. **Kosten nennen und Freigabe einholen.** Aus dem neuesten Lauf in `eval/results/` `summary.cost_total_usd` lesen und mit der Zahl der Fälle in `eval/goldset.jsonl` hochrechnen. Dem Nutzer Betrag und Dauer (etwa 3 bis 4 s pro Fall) nennen und erst nach seinem Ja weitermachen.
3. **Lauf starten**, im Hintergrund, weil er mehrere Minuten dauert:
   ```bash
   PYTHONPATH=src .venv/Scripts/python.exe eval/run_eval.py
   ```
   Das Skript schreibt das Ergebnis nach `eval/results/<Zeitstempel>.json`.
4. **Vergleichen** mit dem letzten Lauf vor der Änderung:
   ```bash
   .venv/Scripts/python.exe eval/compare.py
   ```
   Ohne Argumente vergleicht es die zwei neuesten Läufe. Ist der neueste Vergleichsstand ein anderer Lauf, beide Dateien angeben. Exit-Code 1 heisst, mindestens ein Fall wurde schlechter.
5. **Bewerten und berichten.**
   - Massgeblich sind die gemeinsamen Fälle, nicht der Gesamtwert. Ein steigender Mittelwert kann Rückschritte verdecken.
   - Jeden Rückschritt einzeln ansehen: echte Verschlechterung oder Schwankung des Modells? Ein einzelner Rückschritt gegenüber der Baseline zählt erst, wenn er sich in einer Nachprüfung mit je 5 Läufen auf main und auf dem Branch bestätigt. Bestätigt ist er, wenn der Branch in den 5 Läufen mindestens 2 Fehlschläge mehr hat als main. Darunter gilt er als Schwankung und steht mit beiden Zählungen im Bericht. Die Nachprüfung kostet Geld und braucht wie der Lauf eine Freigabe.
   - Verschlechtert eine Änderung das Goldset, die Änderung zurücknehmen oder dem Nutzer die Abwägung vorlegen. Nicht als Erfolg melden.
   - Bericht an den Nutzer: Kennzahlen vorher und jetzt, Rückschritte und Verbesserungen mit Ursache, Kosten des Laufs.
6. **Neue Fälle.** Kommt mit der Änderung ein neuer Fragetyp dazu, vor dem Lauf passende Fälle in `eval/goldset.jsonl` ergänzen. Felder: `route`, `expected`, `contains`, `contains_any`, `not_contains`, `sql_contains`, `must_refuse`, `refusal_open`, für Nachfragen `history` und `previous` (gespeichertes Graph-Ergebnis). Ein Graph-Fall, der nicht in 5 von 5 Läufen besteht, bekommt `graph_update: false`, sonst meldet das Graph-Update Fehlalarme. Ein Eintrag in `contains` darf eine Liste gleichwertiger Schreibweisen sein (DE und EN), `contains_any` verlangt mindestens einen von mehreren Fakten, als `{"min": n, "facts": [...]}` mindestens n. Bei jeder Änderung an Fällen oder Prüfregeln `GOLDSET_VERSION` in `eval/run_eval.py` erhöhen.

Zwischenstände, die nicht als Vergleichsbasis dienen, nicht löschen, sondern dem Nutzer nennen. Er entscheidet selbst darüber.

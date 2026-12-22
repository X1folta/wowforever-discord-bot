---
tags:
  - typ/datei
  - schicht/eval
  - thema/tests
  - meilenstein/m2
code: "eval/run_eval.py"
---

# eval/run_eval.py

Lässt [[goldset.jsonl]] durch den echten Graphen laufen und misst Routing, Recall, Absagen, Inhalte, Latenz und Kosten. Fälle mit `history` schreibt `case_state` aus [[goldset.py]] erst wie im Bot über [[Discord-Server|die Nachfrage-Umschreibung]] um, die neue Frage steht als `rewritten` im Ergebnis. Fälle mit `previous` bekommen das gespeicherte Graph-Ergebnis mit, wenn die Umschreibung es verlangt. Für die Route `graph` prüft `score` das gewählte Muster, die Fraktion, ob das Graph-Ergebnis zitiert wurde und mit `contains_entry` Einträge an beliebiger Stelle im Ergebnis. Ergebnisse landen in `eval/results/` mit `goldset_version`. Der Ordner ist nicht versioniert, nur die Baselines in `eval/baselines/`. Die Prüfregeln liegen in [[goldset.py]], der Bot nutzt sie für Graph-Updates. Kosten und Wiederholungen kommen aus derselben Hülle `MeteredLLM` wie im Bot. Belegläufe für ADRs liegen in `eval/baselines/`, die `compare.py` nur als Argument liest.

Siehe [[Evaluation mit Goldset]].

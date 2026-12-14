---
tags:
  - typ/datei
  - schicht/eval
  - thema/tests
  - meilenstein/m2
code: "eval/run_eval.py"
---

# eval/run_eval.py

Lässt [[goldset.jsonl]] durch den echten Graphen laufen und misst Routing, Recall, Absagen, Inhalte, Latenz und Kosten. Ergebnisse landen in `eval/results/` mit `goldset_version`. Kosten und Wiederholungen kommen aus derselben Hülle `MeteredLLM` wie im Bot. Belegläufe für ADRs liegen in `eval/baselines/`, die `compare.py` nur als Argument liest.

Siehe [[Evaluation mit Goldset]].

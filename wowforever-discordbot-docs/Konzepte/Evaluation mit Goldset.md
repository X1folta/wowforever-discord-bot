---
tags:
  - typ/konzept
  - schicht/eval
  - thema/tests
  - meilenstein/m2
---

# Evaluation mit Goldset

[[run_eval.py]] führt [[goldset.jsonl]] durch den echten Graphen.

| Metrik | Bedeutung |
|---|---|
| route | Richtige Route |
| recall | Erwartete Entität unter den Treffern |
| refusal | Absage genau dann, wenn sie erwartet ist |
| contains, sql, count | Inhalte und Zählwert aus der Datenbank |

**Stand 2026-11-03:** alle Prüfungen bestanden, im Schnitt rund 4 Sekunden, rund 0.9 Cent für 20 Fragen.

**Grenzen:** Kleines, selbst geschriebenes Set. Faithfulness per LLM-as-Judge und echte Fragen der Freunde fehlen noch.

Das Goldset fand den `NULLS LAST`-Fehler, siehe [[Fehler und Lehren]].

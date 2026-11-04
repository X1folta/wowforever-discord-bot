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
| not_contains, not_sql | Dinge, die nicht vorkommen dürfen, etwa eine falsche Zone |

**Stand 2026-11-04:** 47 von 51 Fragen bestanden, im Schnitt rund 4 Sekunden, rund 3.3 Cent. Offen sind allgemeine Wissensfragen mit Retail-Text und eine schwankende Route.

**Grenzen:** Kleines, selbst geschriebenes Set. Faithfulness per LLM-as-Judge und echte Fragen der Freunde fehlen noch.

Das Goldset fand den `NULLS LAST`-Fehler, übersah aber die Fehler zur Späherkuppe und zum Max-Level, siehe [[Fehler und Lehren]].

---
tags:
  - typ/entscheidung
  - schicht/eval
  - thema/tests
---

# ADR-014 Goldset-Prüfungen mit Alternativen

**Kontext:** Die Stichwort-Prüfung `contains` verlangte genau ein Wort. Der Bot antwortet auf Deutsch, die Quellen sind oft englisch, und für viele Namen gibt es zwei deutsche Fassungen (Clientname „Der Blackrock“, neuere Übersetzung „Schwarzfels“). Eine richtige Antwort mit „Schwarzfelsvulkan“ fiel deshalb durch, ebenso Lore-Antworten, die Thrall korrekt beschreiben, aber Durotan nicht erwähnen. In der Historie wechselten lore-02 und lore-03 mehrfach zwischen bestanden und nicht bestanden, ohne dass sich Code oder Daten änderten. Solche Fälle messen die Wortwahl des Modells, nicht die Qualität der Antwort.

**Entscheidung:**
- Ein Eintrag in `contains` ist ein Wort oder eine Liste gleichwertiger Schreibweisen in DE und EN. Jeder Eintrag bleibt Pflicht, innerhalb eines Eintrags genügt eine Schreibweise.
- Neue Prüfung `contains_any`: Liste von Fakten, von denen mindestens `min` in der Antwort stehen müssen (Standard 1). Schreibweisen eines Fakts zählen zusammen nur einmal. Die Lore-Fälle lore-02, lore-03 und lore-04 verlangen zwei Fakten, damit ein einzelnes Allerweltswort nicht reicht. Die Prüfung gilt für offene Lore-Fragen („Wer ist …?“), deren Antwort viele richtige Formen hat. Fragen mit genau einer richtigen Antwort (lore-01, „Varian“) behalten `contains`.
- Alternativen stammen aus der Datenbank (`entities`, `areas`, `client_names`), nicht aus dem Gedächtnis. Eine Schreibweise, die dort fehlt, kommt nur dazu, wenn sie gesichert ist.
- `not_contains` bleibt unverändert. Verbotene Begriffe wie „Lichkönig“ bei Bolvar sind keine erlaubten Fakten.
- Goldset-Version 2. `run_eval.py` schreibt `goldset_version` in die Zusammenfassung, Läufe ohne Feld gelten als Version 1. Ältere Läufe werden nicht neu bewertet. `compare.py` zeigt beide Versionen und warnt, wenn sie verschieden sind.

**Anlass und Beleg:** lore-02 und lore-03 fielen im Lauf vom 14.12.2026 durch. Derselbe Lauf mit dem vorherigen Commit `f8f1a9e` auf derselben Datenbank (`eval/baselines/baseline_f8f1a9e_20261214T130436Z.json`) bestand ebenfalls 66 von 72 Fällen, nur andere. Die Unterschiede kamen also von der Wortwahl des Modells, nicht vom Code. `compare.py` liest `eval/baselines` nicht automatisch, die Datei wird nur ausdrücklich als Argument verglichen.

**Folgen:** Ein Fall fällt nur noch durch, wenn die Antwort inhaltlich etwas vermissen lässt. Der erste Vergleich zwischen Version 1 und 2 ist nur für unveränderte Fälle aussagekräftig. Der erste Lauf mit Version 2 dient als neue Vergleichsbasis.

**Grenzen:**
- Die Prüfung bleibt ein Teilstring-Vergleich. Eine Antwort, die einen Fakt nennt und ihn falsch einordnet, besteht trotzdem. Das deckt erst eine Faithfulness-Bewertung per LLM-as-Judge ab.
- Gebeugte Formen treffen nicht: „Geschmolzener Kern“ findet „im Geschmolzenen Kern“ nicht. Bei `min` 2 fällt das meist nicht ins Gewicht, weil andere Fakten tragen.
- Mehr Alternativen machen Fälle leichter. Jede Alternative muss deshalb dieselbe Sache bezeichnen, nicht nur ein verwandtes Thema.

Geänderte Fälle: real-01, real-02, syn-01, syn-05, wiki-04, pack-04, pack-05, pack-08, pack-12, pack-14 (Alternativen), lore-02, lore-03, lore-04 (`contains_any`).

Code: `eval/baselines/`, `eval/run_eval.py`, `eval/compare.py`, `eval/goldset.jsonl`, `tests/test_eval_score.py`, `tests/test_eval_compare.py`

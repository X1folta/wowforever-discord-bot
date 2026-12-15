---
tags:
  - typ/entscheidung
  - schicht/eval
  - thema/tests
  - thema/graph
  - meilenstein/m5
---

# ADR-026 Goldset Version 3 mit Graph-Fällen

**Kontext:** Die Route `graph` war nur mit Attrappen getestet, die die Route vorgeben. Kein Fall im [[goldset.jsonl]] verlangte sie, und `run_eval.py` konnte weder Muster noch Fraktion prüfen. Im Live-Test nach dem Deploy liefen drei Farm- und Pet-Fragen an der Route vorbei, siehe [[ADR-025 Farmorte eines Gegenstands als eigenes Muster]]. Eine davon war eine Nachfrage im Thread, die das Goldset gar nicht abbilden konnte.

**Entscheidung:**
- Neue Prüfungen in [[run_eval.py]]: `graph_pattern` und `graph_faction` vergleichen die [[GraphQuery]] der Analyse, `graph_used` prüft, ob das Graph-Ergebnis zitiert wurde, `graph_contains` sucht Teilobjekte an beliebiger Stelle im Ergebnis.
- Neues Feld `history`: Der Fall wird wie im Bot erst mit dem Verlauf umgeschrieben, `followup` prüft, dass daraus eine Frage wurde.
- Sechs neue Fälle aus dem Live-Test und zwei Grenzfälle aus dem ersten Lauf, die erwarteten Werte direkt in der Datenbank nachgeschlagen:

| Fall | Frage | Erwartung |
|---|---|---|
| graph-01 | Wo farme ich am besten Felcloth? | `item_sources`, Wortstamm „Verwüstete“, kein Behälter |
| graph-02 | Wo farme ich Leinenstoff als Horde? | `item_sources` mit `horde`, Brachland, Kogan Forgestone mit `horde` im Ergebnis |
| graph-03 | Seltenes Pet für den Jäger in Winterspring? | bleibt sql, Rak'shiri |
| graph-04 | Nachfrage „Was sind seine Stats wie Angriffsgeschwindigkeit“ mit Verlauf | `compare_to_family`, 1,5 s |
| graph-05 | Dieselbe Frage mit Namen | `compare_to_family`, 1,5 s |
| graph-06 | Welche Mobs droppen Felcloth mit welcher Chance? | bleibt sql mit `drop_chances` |
| graph-07 | Wo farme ich Ruf für die Argentumdämmerung? | bleibt sql mit `npc_kill_reputation` |
| graph-08 | Welches seltene Pet im Schlingendorntal hat die besten Werte für den Jäger? | bleibt sql ohne Namen, Kurmokk |

- graph-03, graph-06, graph-07 und graph-08 sichern die Grenze: Listen, Dropchancen, Ruf farmen und Pet-Fragen ohne Namen sollen nicht in den Graphen rutschen. graph-07 und graph-08 kamen dazu, nachdem im ersten Lauf pack-07 (Ruf farmen) an die Suche und real-25 (Bären-Pet ohne Namen) an `compare_to_family` ging.
- Die offenen Punkte aus Version 2 gleich mit, nach den Regeln aus [[ADR-014 Goldset-Prüfungen mit Alternativen]]: wiki-01 akzeptiert neben „Skyborne“ den Wortstamm „Himmelsgeboren“, belegt in `client_names` (Fraktionen 2794 und 2795, Skill 2980), damit auch gebeugte Formen treffen. lore-02 zählt „Frostwolf“ als weiteren Fakt, die Schreibweise ist im Deutschen gleich.
- graph-01 prüft wie wiki-01 nur den Wortstamm „Verwüstete“, damit auch gebeugte Formen wie „in den Verwüsteten Landen“ treffen, siehe [[ADR-014 Goldset-Prüfungen mit Alternativen]].
- `GOLDSET_VERSION` steigt auf 3. Ältere Läufe werden nicht neu bewertet, `compare.py` warnt beim Vergleich über Versionen.

Geänderte Fälle: wiki-01, lore-02.

**Folgen:** Ein Lauf zeigt jetzt, ob das echte Modell die Route `graph` wählt, nicht nur, ob der Ablauf danach funktioniert. `compare.py` listet die neuen Kennzahlen mit.

**Grenzen:**
- `graph_contains` prüft das Ergebnis, nicht die Antwort. Ob Kogan Forgestone im Text steht, entscheidet das Modell.
- Die Fälle stammen aus einem einzigen Live-Test, ein bestandener Lauf ist kein Beweis für andere Formulierungen.
- `history` bildet nur die Umschreibung ab, nicht die Erkennung, ob eine Nachricht an den Bot gerichtet ist.

**Baseline:** `eval/baselines/baseline_v3_20261215T202534Z.json`, Lauf vom 15.12.2026 auf dem Stand mit Baum `cd1613e`. 73 von 80 Fällen bestanden, graph-01 bis graph-08 alle, rund 3,8 Sekunden pro Frage, 8,8 Cent für den Lauf. Gegenüber Version 2 bestanden 65 statt 63 der 72 gemeinsamen Fälle.

**Regel für Rückschritte:** Ein einzelner Rückschritt gegenüber der Baseline zählt erst, wenn er sich in einer Nachprüfung mit je 5 Läufen auf main und auf dem Branch bestätigt. Bestätigt ist er, wenn der Branch in den 5 Läufen mindestens 2 Fehlschläge mehr hat als main. Darunter gilt er als Schwankung und steht mit beiden Zählungen im Bericht. Die Schwelle kam mit [[ADR-031 Goldset Version 4 mit Farm- und Itemfällen]] dazu. Anlass waren zwei Fälle:
- real-04 sagte in je 15 Läufen auf main 7-mal und auf dem Branch 1-mal ab, jedes Mal wegen eines Namensfilters auf „Silverwind“.
- pack-11 fiel in der Baseline durch, bestand aber in je 5 Läufen auf main und auf dem Branch jedes Mal. Die Absage kam vom Antwortschritt, der Branch ändert ihn nicht.

Code: `eval/run_eval.py`, `eval/compare.py`, `eval/goldset.jsonl`, `eval/baselines/`, `tests/test_eval_score.py`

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
| contains_any | Mindestens `min` von mehreren Fakten, für offene Lore-Fragen |
| not_contains, not_sql | Dinge, die nicht vorkommen dürfen, etwa eine falsche Zone |
| graph_pattern, graph_faction | Muster und Fraktion, die die Analyse für die Route `graph` gewählt hat |
| graph_used, graph_contains | Graph-Ergebnis zitiert, bestimmte Einträge darin vorhanden |
| followup | Eine Nachfrage mit `history` wurde zu einer eigenständigen Frage umgeschrieben |

**Stand 2026-12-14, Version 2:** 63 von 72 Fragen bestanden, im Schnitt rund 4 Sekunden, rund 6.8 Cent für den ganzen Lauf. Offen sind vor allem Wiki-Fragen, deren Antwort je nach Lauf andere Details nennt.

**Stand 2026-12-15, Version 3:** Fälle für die Route `graph` und Nachfragen mit Verlauf. 73 von 80 Fragen bestanden, alle acht Graph-Fälle, im Schnitt rund 3,8 Sekunden, rund 8,8 Cent für den ganzen Lauf. Der Lauf ist die Baseline `eval/baselines/baseline_v3_20261215T202534Z.json`, siehe [[ADR-026 Goldset Version 3 mit Graph-Fällen]].

**Stand 2026-12-15, Version 4:** 85 Fälle, dazu Farmzonen, Vorkommen und Schmuckstücke nach Stufe. 80 von 85 Fragen bestanden, alle fünf neuen, im Schnitt rund 3,6 Sekunden, rund 10,3 Cent für den ganzen Lauf. Der Lauf ist die Baseline `eval/baselines/baseline_v4_20261215T233841Z.json`, siehe [[ADR-031 Goldset Version 4 mit Farm- und Itemfällen]].

**Stand 2026-12-16, Version 4:** Lauf nach den Graph-Updates gegen die aktualisierte Datenbank. 75 von 85 Fragen bestanden, rund 4,0 Sekunden, rund 10,1 Cent. Die fünf Fälle, die gegenüber der Baseline durchfielen, waren in der Nachprüfung Schwankung: Fehlschläge main zu Branch wiki-02 4 zu 1, wiki-07 2 zu 3, pack-02 1 zu 0, graph-02 0 zu 1, item-02 0 zu 0. Die Baseline vom 15.12.2026 bleibt, Einzelheiten und die Spur von graph-02 in [[ADR-036 Goldset vor der Freigabe eines Graph-Updates]].

**Stand 2026-12-20, Encoder-Wechsel:** 18 Fälle mit Vektorsuche, je 5 Läufe auf main und Branch, Fehlschläge zusammen 23 zu 22, kein bestätigter Rückschritt. Die Suchtreffer aller 85 Fragen waren auf beiden Seiten gleich. Einzelheiten in [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]].

**Rückschritte:** Ein einzelner Rückschritt gegenüber der Baseline zählt erst, wenn er sich in einer Nachprüfung mit je 5 Läufen auf main und auf dem Branch bestätigt. Bestätigt ist er, wenn der Branch in den 5 Läufen mindestens 2 Fehlschläge mehr hat als main. Darunter gilt er als Schwankung und steht mit beiden Zählungen im Bericht.

**Version 5, Branch fix/small-fixes:** graph-01 verlangt den Zonennamen ungebeugt („Verwüstete Lande“) und verbietet „Verwüsteten Landen“. pack-15 fragt nach dem Hyjalbär (Hyjal Bear, NPC 244525), einem Forever-Tier ohne `tameable` mit eindeutigem Namen. Der zuerst gewählte Eisklauenbär taugte nicht, ihn gibt es auch als zähmbares Classic-Tier in Dun Morogh: Die Antwort darf ihn nicht zähmbar nennen, Absage erlaubt.

**Stand 2026-12-22, Version 5:** Lauf auf main nach dem Merge von fix/small-fixes. 81 von 86 Fragen bestanden, im Schnitt rund 3,2 Sekunden, rund 10,5 Cent für den ganzen Lauf. Der Lauf ist die Baseline `eval/baselines/baseline_v5_20261222T135311Z.json`. Gegenüber Version 4 bestehen von 85 gemeinsamen Fällen weiterhin 80: real-15 und wiki-06 jetzt, wiki-07 und pack-13 nicht mehr. wiki-07 wechselte schon früher, pack-13 schrieb „100 Prozent“ statt „100 %“.

**Version 6:** graph-12 fragt im Thread nach einer Farmantwort zu Magiestoff „Welchen Rang hat Hinterland dabei?“. Das gespeicherte Ergebnis ist ein echter Lauf von `item_sources` vom 22.12.2026 auf der lokalen Datenbank, mit dem Feld `rank`. Verlangt sind „Platz 4“ oder „Rang 4“ und ein Ergebnis ohne neue Abfrage, „Platz 5“ und „Rang 5“ sind verboten. Ohne `rank` nannte das Modell in 2 von 5 Läufen Platz 5. Mit `rank` nannten 5 von 5 Läufen Rang 4, die Prüfung bestand 4 von 5, weil eine Antwort „den Rang **4**“ schrieb. Seit die Prüfungen ohne Markdown-Zeichen vergleichen, bestand graph-12 in 5 von 5 Läufen und gehört mit `graph_update: true` zu den Graph-Fällen des Update-Goldsets. Eine Wertfrage („Welche Stufe haben die Mobs dort in Azshara?“) setzte `from_previous` nur in 1 von 5 Läufen, weil die Umschreibung nur den Antworttext sieht. pack-13 lässt „100 %“ und „100 Prozent“ gelten.

**Version 7:** syn-07 („Zeig mir 5 Quests auf Stufe 30 in Ashenvale“) verlangt statt Route sql und `Ashenvale` im SQL mindestens 3 der 16 Questnamen auf Stufe 30 in Ashenvale. Auch `zone_quests` liefert die richtigen Quests, die alte Prüfung wertete das als Fehler. gear-01 fragt „Welches Gear bekommt ein Krieger in BRD?“ und verlangt das Muster `instance_gear` mit einem Kettenteil, das `deviates_from` plate trägt, in der Antwort mindestens ein Plattenteil aus der Gruppe des Haupttyps und die Zeile „Kette, nicht Platte“. Verboten sind Best in Slot, BiS, Meta und „das beste“. Meta zählt nur mit folgendem Leer- oder Satzzeichen, weil die Prüfung Teilstrings vergleicht. Die Textprüfungen lesen ab Version 7 Antwort und Itemkarten zusammen, die Zeile zum abweichenden Typ steht in der Karte. gear-01 bestand am 23.12.2026 5 von 5 Läufen und gehört mit `graph_update: true` zum Update-Goldset. Im Vergleich nach [[ADR-026 Goldset Version 3 mit Graph-Fällen]] liefen 14 Fälle zu Items, Farmorten und Drops je 5-mal auf main und Branch, ohne bestätigten Rückschritt. item-01 scheiterte auf dem Branch 2-mal, auf main einmal, darunter eine Absage mit Verweis auf fehlende Ranglisten. Siehe [[ADR-042 Ausrüstung einer Instanz als festes Muster]] und [[ADR-044 Itemkarten ohne Classic-Werte]].

**Stand 2026-12-22, Version 6:** Lauf mit `rank` und Prüfungen ohne Markdown-Zeichen. 82 von 87 Fragen bestanden, im Schnitt rund 3,1 Sekunden, rund 10,6 Cent für den ganzen Lauf. Der Lauf ist die Baseline `eval/baselines/baseline_v6_20261222T143256Z.json`. Gegenüber Version 5 bestehen von 86 gemeinsamen Fällen weiterhin 81: pack-13 jetzt, wiki-02 nicht mehr. wiki-02 wechselte schon früher, siehe [[ADR-014 Goldset-Prüfungen mit Alternativen]]. graph-12 bestand. Ein erster Lauf mit Version 6 vor der Normalisierung hatte syn-01 und lore-02 als Rückschritte, syn-01 bestand in der Nachprüfung auf main und Branch je 5 von 5.

**Stand 2026-12-25, Version 7:** 83 von 88 Fragen bestanden, im Schnitt rund 3,2 Sekunden, rund 11,5 Cent für den ganzen Lauf. Der Lauf ist die Baseline `eval/baselines/baseline_v7_20261225T025914Z.json`. Von 87 gemeinsamen Fällen mit Version 6 bestehen 83 statt 82, ohne Rückschritt, wiki-02 besteht wieder. gear-01 scheiterte in diesem Lauf: Das Modell nannte zwei Kettenteile im Text, trug sie aber nicht in `item_ids` ein, die Karte mit „Kette, nicht Platte“ fehlte. In der Nachprüfung davor bestand gear-01 5 von 5. Vor dieser Baseline zeigten volle Läufe drei echte Rückschritte, alle durch Sätze im Analyse-Prompt zu `instance_gear`: graph-04, pack-11 und die Route von syn-07. Die Wahl trifft jetzt der Code, siehe [[ADR-045 Gearfragen im Code erkennen]]. In der Nachprüfung je 5 auf main und Branch scheiterte graph-04 auf dem Branch 2-mal, auf main nie, beide Male mit IDs aus dem Graph-Ergebnis statt `graph:result` als Zitat. Stand 6 vor dem Antwort-Prompt für Itemkarten scheiterte schon 1 von 5 so. Der Fall kommt mit dem nächsten Branch „Graph-IDs als Zitat“.

**Versionen:** Jede Änderung an Fällen oder Prüfregeln erhöht `GOLDSET_VERSION`. Läufe verschiedener Versionen vergleicht `compare.py` mit Warnung. Liegt ein Rückschritt nahe, läuft derselbe Goldset mit dem vorherigen Commit in einem separaten Worktree auf derselben Datenbank, um Daten- und Codeänderung zu trennen, siehe [[ADR-014 Goldset-Prüfungen mit Alternativen]].

**Graph-Updates:** Vor der Freigabe eines neuen Graphen laufen nur die Graph-Fälle im Bot gegen den Schattengraphen, mit Kostengrenzen pro Lauf und Monat, siehe [[ADR-036 Goldset vor der Freigabe eines Graph-Updates]].

**Grenzen:** Kleines, selbst geschriebenes Set. Faithfulness per LLM-as-Judge und echte Fragen der Freunde fehlen noch.

Das Goldset fand den `NULLS LAST`-Fehler, übersah aber die Fehler zur Späherkuppe und zum Max-Level, siehe [[Fehler und Lehren]].

---
tags:
  - typ/lehre
  - typ/interview
---

# Fehler und Lehren

Echte Fehler aus der Entwicklung. Gut geeignet für Interviewantworten nach dem Muster Situation, Ursache, Lösung, Lehre.

| Fehler | Ursache | Lösung | Lehre |
|---|---|---|---|
| Bot antwortet nur mit der Frage | `followup.send` liefert eine Nachricht ohne Serverbezug, `create_thread` warf `ValueError`, abgefangen war nur `HTTPException` | Thread über den Kanal erstellen, Zustellung komplett absichern, siehe [[bot-main.py]] | Unit-Tests mit Attrappen ersetzen keinen echten Ablauf |
| Quest wird „von sich selbst gegeben“ | Gegenstand als Starter landete unter „Questgeber“, siehe [[documents.py]] | Starter nach Art trennen, Beutequelle ergänzen | Datentexte sind Teil des Modells, schlechte Texte ergeben schlechte Antworten |
| Rangfragen meldeten fehlende Daten | `ORDER BY x DESC` setzt in Postgres `NULL` nach vorn | `NULLS LAST` im SQL-Prüfer erzwingen, siehe [[sql_tools.py]] | Das [[Evaluation mit Goldset|Goldset]] fand, was Unit-Tests nicht fanden |
| Wiki-Werte passten nicht zu Forever | Neutrale Wiki-Seite beschreibt Cataclysm | [[ADR-004 Wiki-Seiten nach Version wählen]] | Quellen haben Versionen, auch wenn der Name gleich ist |
| Regel „Wiki hat Vorrang“ war falsch | Annahme statt Messung, 540 von 968 Erfahrungswerten wichen ab, teils mit TBC-Werten | QuestieDB bleibt Hauptwert, Widersprüche werden angezeigt, siehe [[cards.py]] | Quellenregeln messen, bevor sie gelten |
| Wiki-Lauf brach nach 300 Quests ab | Reputationsmuster akzeptierte ein einzelnes Komma als Zahl | Muster korrigiert, Test ergänzt, siehe [[wiki_links.py]] | Fremde Daten zuerst breit durchlaufen lassen |
| Deploy-Skript hing | `logs -f` endet nach `sed q` erst bei der nächsten Zeile | Abfrage-Schleife mit Zeitlimit in [[deploy.sh]] | Pipes enden nicht sofort mit dem letzten Prozess |
| Exportdaten trotz Sperre mit Wowhead | Zweite Datei `itemStartFixes` wies Wowhead aus | Liste in [[questiedb_export.lua]] ergänzt, siehe [[ADR-001 Wowhead-Daten ausschliessen]] | Herkunft jeder Schicht prüfen |
| Scheinantwort auf Lore-Fragen | Modell fasste Quests als Lore zusammen | Klare Regel im Prompt und `missing`-Feld | Plausibel ist nicht beantwortet |
| Mögliche Antwort „0 Quests“ | Unbekannter Ort ergibt `count = 0` | Regel: 0 heisst kein Treffer, nicht nichts | Fehlende Daten nie als Fakt ausgeben |
| Interne Klammern in Antworten | Suchtext-Format wurde wörtlich übernommen | Umformatieren beim Kontextaufbau, kein Neu-Embedding | Trenne Speicherformat und Anzeige |

## Prozessfehler
Claude führte einmal Rebuilds ohne Rückfrage aus. Seitdem gilt: Deploys macht der Nutzer, Änderungen an Containern nur nach Freigabe.

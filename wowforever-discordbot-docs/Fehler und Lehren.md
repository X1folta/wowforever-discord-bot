---
tags:
  - typ/lehre
  - typ/interview
---

# Fehler und Lehren

Echte Fehler aus der Entwicklung. Jeweils nach dem Muster Situation, Ursache, Lösung, Lehre.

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
| 98 Quests bei der Späherkuppe | Prompt verlangte, Zonen zu übersetzen. Das Modell riet bei einem Teilgebiet 4 von 4 Mal falsch, der Prüfer kontrollierte nur die Sicherheit | [[Ortsprüfung]] im Code, Zonen im SQL werden geprüft, siehe [[ADR-007 Orte im Code auflösen]] | Sicheres SQL ist nicht richtiges SQL |
| Goldset meldete 100 %, trotzdem falsche Antworten | Das Set enthielt nur Fragen, die ich mir selbst ausgedacht hatte | Echte Fragen aufgenommen, siehe [[Evaluation mit Goldset]] | Echte Nutzerfragen finden andere Fehler |
| Falsche Stufe bei einer Max-Level-Frage | `level` und `required_level` waren im Prompt nicht erklärt, der Zufallsfilter fehlte in 1 von 4 Läufen | Felder und Maximallevel im Prompt definiert, siehe [[graph.py]] | Spaltennamen sind für das Modell keine Definition |
| Link führte auf NPC statt Quest | 778 deutsche Questnamen teilen sich den Namen mit einem anderen Eintrag, die Reihenfolge war zufällig | `prioritize` in [[links.py]] | Ungeordnete Mengen sind eine Fehlerquelle bei Namenskollisionen |
| Zählungen wirkten wie Forever-Zahlen | Quellenstatus fehlte bei reinen SQL-Antworten, nur 5 von 742 neuen Quests haben eine Zone | Status auch ohne Einzelquelle, siehe [[Quellenstatus]] | Eine Zahl ohne Herkunft wirkt sicherer, als sie ist |
| „Höchstes Schwert“ war falsch | `items` hatte keine Waffenart, das Modell filterte auf „schwert“ im Namen und übersah etwa Die zehrende Kälte | `weapon_type` in der View, Regel gegen Ableitung aus Namen | Fehlt eine Spalte, baut das Modell einen plausiblen Ersatz |
| 1468 Quests ohne Erfahrung | `NULL` wurde wie 0 gezählt, wirklich 0 haben nur 3, bei 1465 ist es unbekannt | Regel im Prompt und Goldset-Prüfung | Unbekannt ist nicht null |
| Zonen-Hinweis bei jeder Frage | Regel „Zählungen sind Untergrenzen“ stand fest im Prompt | Hinweise nur noch aus Code, abhängig vom SQL | Was immer gilt, gehört nicht in den Prompt, sondern an die passende Stelle |
| Schlingendorntal nicht gefunden | Zonen sind keine Entitäten, die Ortsprüfung lief nur für SQL | Ortsprüfung auf allen Routen, Zone als eigene Quelle | Eine Lösung pro Route lässt die andere offen |
| Bot behauptete, Klassenangaben fehlten | 870 Klassen- und 232 Berufsquests lagen in `data`, die Views zeigten sie nicht | Eigene Views, fertiger Join für Belohnungen | Was das Modell nicht sieht, gilt für den Nutzer als nicht vorhanden |
| Absturz bei manchen Zufallsquests | 176 Reputationswerte sind Kommazahlen wie 12.5, das Format erwartete ganze Zahlen | Format korrigiert, Test ergänzt, siehe [[cards.py]] | Der Fehler trat nur zufällig auf und zeigte sich erst im Goldset-Lauf |
| Nackte Zahl im Kontext | Das Modell sah nur `quest_count: 86` und lehnte ab | Abfrage steht jetzt mit im Kontext | Ein Ergebnis ohne Frage hat keine Bedeutung |
| 13 Klassen in einem Spiel mit Stufe 60 | Neutrale Wiki-Seiten beschreiben Retail, das Modell übernahm sie trotz Prompt-Regel | Versionsgewicht in der Suche, weiter offen: bestätigte Grundfakten | Eine Prompt-Regel ersetzt keine passende Quelle |
| GPU langsamer als CPU gemessen | Ungleiche Textmengen im Test, vermutlich auch die Grafik im Prozessor statt der 7900 XTX | Gleiche Texte, `device_id` fest | Benchmarks nur mit gleicher Last vergleichen |
| DirectML brach mit „The parameter is incorrect“ ab | Vier Texte mit je 8192 Token in einem Batch, die Aufmerksamkeit allein braucht rund 17 GB | Höchstens 16.384 aufgefüllte Token pro Batch, siehe [[encoder.py]] | Grenzen am teuersten Fall messen, nicht an der Stichprobe |
| Ingest brach scheinbar ein | Nicht die GPU, sondern die ersten Schreibvorgänge in die Datenbank | Zeiten getrennt protokolliert | Erst messen, dann die Ursache benennen |
| Interne Klammern in Antworten | Suchtext-Format wurde wörtlich übernommen | Umformatieren beim Kontextaufbau, kein Neu-Embedding | Trenne Speicherformat und Anzeige |
| „Rakshiri“ nicht gefunden | Namen mit Apostroph passten nur mit genau demselben Zeichen, betroffen waren Text-to-SQL, Orte, Items und Volltext | `name_key` in Python und SQL, siehe [[names.py]] | Schreibweisen sind Daten, keine Tippfehler |
| `NOT ILIKE` wurde beim Umschreiben positiv | sqlglot speichert die Verneinung als Eigenschaft am Vergleich | Verneinung um den ganzen neuen Ausdruck, Test ergänzt | Beim Umschreiben von SQL jede Form einzeln testen |
| `similarity` fehlte im Text-to-SQL | `search_path` nur auf `bot_read`, pg_trgm liegt in `public`, `unaccent` war gar nicht installiert | `search_path = bot_read, public`, `unaccent` aus der Liste, Datenbanktest für jede erlaubte Funktion | Eine Erlaubnisliste ohne Test gegen die echte Datenbank ist eine Behauptung |
| Absturz bei negativen Vorquest-IDs | Questie kennzeichnet in `preQuestGroup` Pflichtquests ohne `exclusiveTo`-Prüfung mit negativem Vorzeichen | `abs()` und Merkmal an der Kante, siehe [[ingest-graph.py]] | Feldbedeutung im Quellcode der Quelle nachlesen |
| Erste Frage nach dem Deploy lief zweimal ins Zeitlimit | Volle Abfrage über 605.000 Dropchancen direkt nach dem Einspielen, vermutlich kalter Cache und Autovacuum, nicht belegt. Drei Versuche hätten bis zu 9 Sekunden gekostet | Nach einem Zeitlimit nur noch ein Versuch, siehe [[graph.py]]. `VACUUM (ANALYZE)` in beiden Update-Skripten, siehe [[Betrieb und Deployment]] | Wiederholungen sind nur bei Fehlern sinnvoll, die sich durch Umschreiben beheben lassen |
| Farmfragen liefen am Wissensgraphen vorbei | Der Analyse-Prompt ordnete Farmfragen sql zu, `material_sources` brauchte ein Rezept, und die Tests gaben die Route `graph` per Attrappe vor. Kein Goldset-Fall verlangte sie | Muster `item_sources`, jedes Muster im Prompt mit Test, Goldset Version 3, siehe [[ADR-025 Farmorte eines Gegenstands als eigenes Muster]] | Eine Route, die kein echter Lauf wählt, ist nicht getestet |
| Stadtbewohner als Farmziel | Erster Filter las Questies `friendlyToFaction` als „freundlich“, dort stehen aber auch neutrale Tiere als `AH` | Regeln aus CMaNGOS mit Fraktionen des Clients, siehe [[ADR-024 Angreifbarkeit aus Fraktionsdaten]] | Ein Feldname ist keine Definition, Spielmechanik im Code des Servers prüfen |
| Bot stürzte beim Deploy mit ONNX ab | Im Hub-Cache sind die Modelldateien unter Linux Symlinks in verschiedene Blob-Ordner, onnxruntime 1.24 lehnt externe Daten ausserhalb des Modellordners ab. Unter Windows legt der Cache Kopien an | Modell als echte Dateien, Test mit Symlinks in der CI, siehe [[ADR-040 Modell als echte Dateien statt Hub-Cache]] | Was nur unter Windows geprüft ist, ist für den Linux-Server nicht geprüft |
| Gearfrage für Krieger in BRD brach ab | `instance_gear` brauchte rund 3 Sekunden bei 2 Sekunden Limit: Postgres baute `drop_chances` ganz auf und rechnete `item_stats` samt FULL JOIN pro Zeile. Die Proben liefen ohne Zeitlimit, die Datenbanktests mit wenigen Zeilen | Erst die NPCs der Zone, `item_stats` einmal als CTE, rund 0,3 Sekunden bei gleichen Zeilen, siehe [[kg_queries.py]] | Neue Abfragen auf den echten Daten mit dem Zeitlimit des Bots messen |
| Trinket-Frage ohne Ort endete in einer Absage | Das Analysemodell wählte `instance_gear` auch ohne Instanz, das Muster braucht genau eine Zone. Goldset item-01 scheiterte auf dem Branch 5 von 5, auf main 1 von 5 | Zonenmuster ohne Ort gehen im Code an SQL, siehe [[graph.py]]. Ein zusätzlicher Satz im Analyse-Prompt schickte pack-13 in 3 von 5 Läufen an die Suche, er ist wieder entfernt | Ein neues Muster mit den bestehenden Goldset-Fällen seines Themas prüfen, nicht nur mit dem eigenen |
| Gearantwort für Krieger in BRD galt als unbelegt | Das Modell zitierte `sql:result` statt `graph:result`, obwohl kein SQL lief. Goldset gear-01 scheiterte 2 von 5 | Ohne SQL-Lauf zählt `sql:result` als Graph-Ergebnis, siehe [[graph.py]] | Bei Absagen zuerst die zitierten Quellen-IDs im Lauf ansehen |
| Neue Prompt-Sätze verschoben fremde Fälle | Die Zeile zu `instance_gear` im Analyse-Prompt schickte graph-04 an die Suche, der Satz zur Abgrenzung danach pack-11 an die Suche und syn-07 an `zone_quests` | `instance_gear` wählt der Code, der Analyse-Prompt ist wieder wie vorher, siehe [[ADR-045 Gearfragen im Code erkennen]] | Was der Code sicher erkennen kann, nicht in den gemeinsamen Prompt schreiben, und vor jedem Prompt-Satz die Fälle der Nachbarmuster prüfen |

## Prozessfehler
Claude führte einmal Rebuilds ohne Rückfrage aus. Seitdem gilt: Deploys macht der Nutzer, Änderungen an Containern nur nach Freigabe.

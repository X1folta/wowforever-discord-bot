---
tags:
  - typ/ablauf
  - schicht/betrieb
---

# Betrieb und Deployment

Deploy aus dem Projektordner in PowerShell:

```powershell
& "C:\Program Files\Git\bin\bash.exe" scripts/deploy.sh
```

Ablauf in [[deploy.sh]]: Pflichtwerte in `.env` prüfen, Datenbank starten, Image bauen, Modell im Volume prüfen, Bot neu erstellen, auf den Login warten, danach eine Warnung, wenn `cm_class_armor` leer ist. Dann `cmangos_world` im Bot-Container laufen lassen, die `cm_`-Tabellen kommen nicht mit dem Graph-Dump. Das Modell lädt vorher [[fetch_model.sh]].

- **Lokal:** [[docker-compose.yml]] startet `db` und `bot`, `ingest` nur im Profil `tools`.
- **Schnelle Deploys:** [[Dockerfile]] hält Abhängigkeiten in einer eigenen Schicht. Eine reine Code-Änderung dauerte im Test 23 Sekunden.
- **Neue Abhängigkeit:** Baut die Schicht neu, das dauert einige Minuten.
- **Logs:** `docker compose logs --tail 50 bot`, auf 3 Dateien mit je 20 MB begrenzt
- **Letzte Fragen mit Route und SQL:** [[recent_runs.sh]], nur lesend

## Umzug und Updates
Die Schritte stehen in `DEPLOY.md`. Die Daten wandern über vier Wege:

| Skript | Zweck |
|---|---|
| `db_dump.sh voll` und `db_restore.sh` | Erster Umzug, ersetzt alles. `db_dump.sh voll` sichert auch den Server vor jedem Einspielen |
| `db_dump.sh wissen` und `db_update_knowledge.sh` | Neue Spieldaten, Meldungen und Fakten bleiben |
| `local_update.sh` | Ganzer lokaler Lauf mit Dumps und Manifest, siehe [[local_update.sh]] |
| `db_dump.sh graph` und `db_update_graph.sh` | [[Wissensgraph]], Fraktions- und Client-Tabellen in Schattentabellen, Tausch nach Freigabe im Discord, siehe [[ADR-037 Client-Tabellen im Graph-Dump]] |
| `db_dump.sh nutzer` | Tägliche Sicherung der Nutzerdaten |

Eingebettet wird immer auf dem PC mit GPU, der Server bekommt nur das Ergebnis. Fragen bettet der Bot mit demselben ONNX-Modell auf der CPU ein, siehe [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]]. Grund: [[ADR-010 Wissen und Nutzerdaten trennen]]. Der Graph entsteht ebenfalls auf dem PC, weil [[ingest-graph.py]] den CMaNGOS-Dump lokal liest.

`db_update_graph.sh` prüft Manifest und SHA-256 des Dumps, legt über `python -m wowbot.graph_update start` einen Lauf in `ingest_runs` an und leere Schattentabellen in `kg_next`. Es prüft, dass der Dump nur die Tabellen aus `GRAPH_TABLES` enthält, und spielt ihn in einer Transaktion nach `kg_next` ein. Dabei zeigen nur die `COPY`-Kopfzeilen auf das neue Schema. `check` ergänzt die Faktknoten, vergleicht mit dem laufenden Graphen und schreibt die Drift. Den Bericht mit Goldset und Freigabe-Knopf schickt der Bot, siehe [[graph_review.py]] und [[ADR-034 Schattentabellen und Tausch per SQL]]. Die Python-Schritte laufen mit `docker compose run` im gebauten Image. Der neue Bot läuft dabei schon: Er trägt beim Start die Owner älterer Fakten nach, und die Faktknoten in `kg_next` übernehmen sie beim Einspielen, siehe [[ADR-033 Owner bestätigter Fakten]]. Ein eigener Schritt für das Schema entfällt, der Bot spielt es beim Start ein. Rolle und Datenbank lesen die Skripte aus der Umgebung des db-Containers.

Nach dem Einspielen führt `db_update_knowledge.sh` `VACUUM (ANALYZE)` auf den ausgetauschten Tabellen aus und gibt die Dauer aus, beim Graphen geschieht das nach der Freigabe. Das setzt Statistiken, Hint-Bits und die Sichtbarkeitskarte, bevor der Bot Anfragen bekommt. VACUUM geht nicht in einer Transaktion und läuft deshalb als eigener Aufruf. Anlass: Nach dem ersten Deploy des Graphen lief die erste Frage zweimal ins Zeitlimit von 3 Sekunden, siehe [[Fehler und Lehren]].

## CI und Deployment über GitHub
[[ci.yml]] prüft jeden Push und Pull Request: Tests, DB-Tests gegen ein leeres Schema mit Mindestdaten und den Image-Build. [[deploy.yml]] deployt von Hand, nur `main` nach grüner CI und nach Bestätigung im Environment `production`. Auf dem Server darf der Schlüssel nur [[ci_deploy.sh]] starten. Begründung: [[ADR-038 CI und manuelles Deployment mit GitHub Actions]]. Seit `/opt/wowbot` dem Deploy-Benutzer gehört, braucht git als root einmal `safe.directory`, siehe `DEPLOY.md`. Der Bot belegt gemessen 1,75 GB RAM.

## Discord-Server
Kanäle, Rollen und Profilbild richtet `scripts/setup_discord.py` ein. Details: [[Discord-Server]].

## Regeln im Projekt
- Der Nutzer committet und deployt selbst.
- Container, Images und laufende Prozesse werden nur nach Freigabe geändert.

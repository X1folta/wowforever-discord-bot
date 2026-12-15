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

Ablauf in [[deploy.sh]]: Pflichtwerte in `.env` prüfen, Datenbank starten, Image bauen, Bot neu erstellen, auf den Login warten.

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
| `db_dump.sh graph` und `db_update_graph.sh` | [[Wissensgraph]] und Fraktionstabellen, nur Daten |
| `db_dump.sh nutzer` | Tägliche Sicherung der Nutzerdaten |

Eingebettet wird immer auf dem PC mit GPU, der Server bekommt nur das Ergebnis. Grund: [[ADR-010 Wissen und Nutzerdaten trennen]]. Der Graph entsteht ebenfalls auf dem PC, weil [[ingest-graph.py]] den CMaNGOS-Dump lokal liest.

`db_update_graph.sh` prüft vorher, dass das Schema die Tabellen schon angelegt hat und der Dump nur diese fünf Tabellen enthält. Danach leert es sie und spielt den Dump in einer Transaktion ein, sodass der Bot nie leere Tabellen sieht. Am Ende zählt es die Zeilen mit `scripts/graph_counts.sql`, derselben Abfrage wie `db_dump.sh graph`. Damit der neue Bot erst mit Daten startet, kommt das Schema vorher über `docker compose run` mit dem neuen Image, während der alte Bot weiterläuft. Rolle und Datenbank lesen die Skripte aus der Umgebung des db-Containers.

Nach dem Einspielen führen `db_update_knowledge.sh` und `db_update_graph.sh` `VACUUM (ANALYZE)` auf den ausgetauschten Tabellen aus und geben die Dauer aus. Das setzt Statistiken, Hint-Bits und die Sichtbarkeitskarte, bevor der Bot Anfragen bekommt. VACUUM geht nicht in einer Transaktion und läuft deshalb als eigener Aufruf. Anlass: Nach dem ersten Deploy des Graphen lief die erste Frage zweimal ins Zeitlimit von 3 Sekunden, siehe [[Fehler und Lehren]].

## Discord-Server
Kanäle, Rollen und Profilbild richtet `scripts/setup_discord.py` ein. Details: [[Discord-Server]].

## Regeln im Projekt
- Der Nutzer committet und deployt selbst.
- Container, Images und laufende Prozesse werden nur nach Freigabe geändert.

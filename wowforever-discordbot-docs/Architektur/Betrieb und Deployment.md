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

## Umzug und Updates
Die Schritte stehen in `DEPLOY.md`. Die Daten wandern über drei Wege:

| Skript | Zweck |
|---|---|
| `db_dump.sh voll` und `db_restore.sh` | Erster Umzug, ersetzt alles |
| `db_dump.sh wissen` und `db_update_knowledge.sh` | Neue Spieldaten, Meldungen und Fakten bleiben |
| `db_dump.sh nutzer` | Tägliche Sicherung der Nutzerdaten |

Eingebettet wird immer auf dem PC mit GPU, der Server bekommt nur das Ergebnis. Grund: [[ADR-010 Wissen und Nutzerdaten trennen]].

## Discord-Server
Kanäle, Rollen und Profilbild richtet `scripts/setup_discord.py` ein. Details: [[Discord-Server]].

## Regeln im Projekt
- Der Nutzer committet und deployt selbst.
- Container, Images und laufende Prozesse werden nur nach Freigabe geändert.

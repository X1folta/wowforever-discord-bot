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
- **Logs:** `docker compose logs --tail 50 bot`

## Regeln im Projekt
- Der Nutzer committet und deployt selbst.
- Container, Images und laufende Prozesse werden nur nach Freigabe geändert.

---
tags:
  - typ/datei
  - schicht/betrieb
  - meilenstein/m1
code: "scripts/deploy.sh"
---

# scripts/deploy.sh

Prüft die `.env`, startet die Datenbank, baut und erstellt den Bot neu und wartet mit Zeitlimit auf den Login. `--force-recreate` stellt sicher, dass der gefundene Login vom aktuellen Stand stammt.

Siehe [[Betrieb und Deployment]] und [[Fehler und Lehren]].

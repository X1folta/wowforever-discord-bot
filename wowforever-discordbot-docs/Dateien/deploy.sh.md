---
tags:
  - typ/datei
  - schicht/betrieb
  - meilenstein/m1
code: "scripts/deploy.sh"
---

# scripts/deploy.sh

Prüft die `.env`, startet die Datenbank, baut das Image, prüft mit `python -m wowbot.encoder --check`, ob bge-m3 im Volume liegt, erstellt den Bot neu und wartet mit Zeitlimit auf den Login. Fehlt das Modell, bricht es vor dem Neustart ab und verweist auf [[fetch_model.sh]], der alte Bot läuft weiter. `--force-recreate` stellt sicher, dass der gefundene Login vom aktuellen Stand stammt. Nach dem Login warnt es, wenn `cm_class_armor` leer ist: Die `cm_`-Tabellen kommen nicht mit dem Graph-Dump, sondern aus `python -m wowbot.ingest.cmangos_world` auf dem Server, siehe [[cmangos_world.py]].

Siehe [[Betrieb und Deployment]] und [[Fehler und Lehren]].

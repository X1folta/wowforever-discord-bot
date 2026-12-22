---
tags:
  - typ/datei
  - schicht/betrieb
  - meilenstein/m5
code: "scripts/fetch_model.sh"
---

# scripts/fetch_model.sh

Baut das Image und lädt mit `python -m wowbot.encoder` die gepinnte Revision von bge-m3 ins Volume `model_cache`, nach `/models/bge-m3/<Revision>`, mit Prüfung der Hashes. Läuft vor [[deploy.sh]], der laufende Bot bleibt unberührt. Grund: Der Bot lädt beim Start nur von dort, siehe [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]].

Mit `--local` lädt es auf dem PC mit der venv, Wahl des Interpreters wie in [[local_update.sh]]. Echte Dateien statt Hub-Cache: [[ADR-040 Modell als echte Dateien statt Hub-Cache]].

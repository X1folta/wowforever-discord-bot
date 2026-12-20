---
tags:
  - typ/datei
  - schicht/betrieb
  - meilenstein/m5
code: "scripts/fetch_model.sh"
---

# scripts/fetch_model.sh

Baut das Image und lädt mit `python -m wowbot.encoder` die gepinnte Revision von bge-m3 ins Volume `model_cache`, mit Prüfung der Hashes. Läuft vor [[deploy.sh]], der laufende Bot bleibt unberührt. Grund: Der Bot lädt beim Start nur aus dem Cache, siehe [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]].

---
tags:
  - typ/datei
  - schicht/betrieb
  - meilenstein/m1
code: "Dockerfile"
---

# Dockerfile

Python 3.12 ohne torch, eingebettet wird mit ONNX Runtime ([[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]]). Abhängigkeiten liegen vor dem Quellcode in einer eigenen Schicht, damit Code-Deploys schnell sind. Läuft als `nobody`, `/models` gehört diesem Nutzer, dort liegt das Volume `model_cache` mit bge-m3.

`eval/` liegt mit Goldset und Baselines im Image, ohne `eval/results/`, für [[ADR-036 Goldset vor der Freigabe eines Graph-Updates]].

Siehe [[Betrieb und Deployment]]. Die Lua-Laufzeit steht getrennt in `docker/lua51.Dockerfile`.

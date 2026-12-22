---
tags:
  - typ/entscheidung
  - schicht/betrieb
  - thema/rag
---

# ADR-040 Modell als echte Dateien statt Hub-Cache

**Kontext:** Nach [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]] lud [[fetch_model.sh]] bge-m3 in den Hugging-Face-Cache. Unter Linux liegen dort im Snapshot nur Symlinks, jede Datei zeigt auf einen eigenen Eintrag in `blobs/`. onnxruntime 1.24.4 prüft, ob die externen Daten im Ordner des Modells liegen, und vergleicht dabei die aufgelösten Pfade. `model.onnx_data` führte damit aus dem Modellordner hinaus, der Bot brach beim Deploy mit "External data path validation failed" ab. Unter Windows legt der Cache Kopien an, deshalb fiel es lokal nicht auf. Eine Korrektur für den Hub-Cache gibt es erst in einer späteren Version von onnxruntime.

**Entscheidung:**
- Das Modell liegt in `HF_HOME/bge-m3/<Revision>` als echte Dateien. `snapshot_download` schreibt mit `local_dir` direkt dorthin.
- Beim Start prüft [[encoder.py]] nur das Dateisystem: Fehlt eine Datei oder ist sie ein Symlink, bricht der Start mit einer klaren Meldung ab. Der Hub wird dabei nicht gefragt.
- [[fetch_model.sh]] lädt auf dem Server ins Volume `model_cache`, mit `--local` auf dem PC in die venv-Umgebung.
- Ein Test baut ein winziges ONNX-Modell mit externen Daten von Hand und lädt es aus einem nachgebildeten Hub-Cache mit Symlinks. Er braucht Symlinks und läuft deshalb in der CI unter Linux, unter Windows ohne Adminrechte wird er übersprungen.

**Folgen:**
- Server und PC laden das Modell einmal neu, rund 2,3 GB, siehe `DEPLOY.md`. Die Vektoren bleiben gültig, die Revision ist dieselbe.
- Der alte Hub-Cache wird nicht mehr gelesen und nur von Hand entfernt.

Code: `src/wowbot/encoder.py`, `scripts/fetch_model.sh`, Tests in `tests/test_encoder.py` und `tests/test_deploy_scripts.py`

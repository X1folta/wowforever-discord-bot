---
tags:
  - typ/datei
  - schicht/abfrage
  - schicht/ingest
  - thema/rag
  - thema/async
  - meilenstein/m5
code: "src/wowbot/encoder.py"
---

# encoder.py

bge-m3 als ONNX-Modell für Ingest und Suche, siehe [[Embeddings mit bge-m3]] und [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]].

- `REVISION`, `FILES`: fester Stand des Hugging-Face-Repos und SHA-256 der benötigten Dateien
- `providers(device_id)`: DirectML, wenn vorhanden, sonst CPU
- `batches(lengths)`: nach Tokenzahl sortiert, höchstens 32 Texte und 16.384 aufgefüllte Token pro Batch
- `Encoder.encode(texts)`: rechts aufgefüllt, CLS-Token, L2-Norm, Rückgabe in der Reihenfolge der Eingabe. Ein Lock lässt nur einen Lauf pro Session zu, DirectML erlaubt keine parallelen
- `model_home()`, `model_dir(local_only)`: Ordner `HF_HOME/bge-m3/<Revision>` mit echten Dateien, `local_only` prüft nur das Dateisystem und lehnt Symlinks ab, siehe [[ADR-040 Modell als echte Dateien statt Hub-Cache]]
- `load(device_id, local_only)`: eine Instanz pro Prozess, der Bot lädt nur aus diesem Ordner
- `revision_warning`: Hinweis, wenn `source_versions` eine andere Revision nennt
- `python -m wowbot.encoder`: lädt die Revision in diesen Ordner und prüft die Hashes, `--check` prüft nur die Dateien

Das Rechnen blockiert, deshalb rufen [[Retriever]] und [[corrections.py]] es mit `asyncio.to_thread` auf.

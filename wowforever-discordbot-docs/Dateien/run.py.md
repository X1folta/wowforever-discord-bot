---
tags:
  - typ/datei
  - schicht/ingest
  - thema/rag
  - meilenstein/m1
code: "src/wowbot/ingest/run.py"
---

# ingest/run.py

Synchronisiert Dokumente und Vektoren mit der Datenbank.

| Funktion | Zweck |
|---|---|
| `content_hash` | SHA-256 über Texte und `mixed_de` |
| `chunks_of` | Ein Chunk, wenn beide Sprachen gleich sind, sonst zwei |
| `store_batch` | Embeddet mit [[encoder.py]] und schreibt eine Charge in einer Transaktion |
| `sync_kind` | Vergleicht Hashes, schreibt Geändertes, löscht Entferntes |

Vor dem ersten Schreiben prüft `check_index` aus [[reembed.py]] die Modellrevision des Index. `--device-id` wählt die GPU. Siehe [[Hash-basierter Ingest]]. Ein Lauf mit `--limit` löscht nichts, weil ein Teillauf kein vollständiges Bild hat.

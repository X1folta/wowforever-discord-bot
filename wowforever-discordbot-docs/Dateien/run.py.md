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
| `store_batch` | Embeddet und schreibt eine Charge in einer Transaktion |
| `sync_kind` | Vergleicht Hashes, schreibt Geändertes, löscht Entferntes |

Siehe [[Hash-basierter Ingest]]. Ein Lauf mit `--limit` löscht nichts, weil ein Teillauf kein vollständiges Bild hat.

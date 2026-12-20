---
tags:
  - typ/datei
  - schicht/ingest
  - thema/rag
  - meilenstein/m5
code: "src/wowbot/ingest/reembed.py"
---

# ingest/reembed.py

Bettet alle gespeicherten Vektoren mit [[encoder.py]] neu ein, einmal pro Modellwechsel, siehe [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]].

- `reembed(conn, table, model)`: liest Schlüssel und Text, bettet in Teilen zu 2048 ein und schreibt per `UPDATE`
- `main`: alles in einer Transaktion. Für `chunks` fällt der HNSW-Index vorher weg und entsteht danach am Stück, danach steht die Revision in `source_versions`
- `check_index(conn)`: von [[run.py]] und [[wiki_text.py]] vor dem Schreiben aufgerufen. Ein Index mit anderer oder unbekannter Revision stoppt den Ingest, ein leerer übernimmt die Revision
- `--tables` wählt Tabellen, auf dem Server `reports,confirmed_facts`, weil diese dort entstehen

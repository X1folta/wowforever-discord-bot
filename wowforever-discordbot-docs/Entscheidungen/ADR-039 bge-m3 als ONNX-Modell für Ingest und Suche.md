---
tags:
  - typ/entscheidung
  - schicht/ingest
  - schicht/abfrage
  - schicht/betrieb
  - thema/rag
---

# ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche

**Kontext:** Zwei Wege betteten mit bge-m3 ein. Entitäten, Suche und Meldungen liefen über sentence-transformers mit CPU-Torch, Wiki-Texte über ONNX Runtime mit DirectML in einer zweiten venv. Beide luden ungepinnte Stände aus dem Hugging-Face-Repo: Torch die safetensors aus einem Konvertierungs-PR, ONNX den Ordner `onnx/` aus `main`. Torch belegte rund 560 MB im Bot-Image und wurde nur für die Vektoren gebraucht.

**Messung vor dem Wechsel:** 200 zufällige Chunks aus allen Arten und 50 echte Fragen aus `answers` und `agent_runs`, lokal mit 16 Threads.

| Vergleich | Kosinus Minimum | Median |
|---|---|---|
| Torch zu ONNX-DirectML | 0.9999999 | 1.0000000 |
| Torch zu ONNX-CPU | 0.9999999 | 1.0000000 |
| gespeicherte Vektoren zu ONNX-CPU | 0.9999999 | 1.0000000 |

Die zehn besten Chunks pro Frage waren auf allen Wegen dieselben. Durchsatz: Torch auf der CPU 8,4 Entitäten pro Sekunde, ONNX auf der CPU 9,0, ONNX mit DirectML 142. Der Speicher in der Spitze lag bei 2,5 GB mit Torch und 2,2 GB mit ONNX auf der CPU.

**Entscheidung:**
- Ein Modul [[encoder.py]] für alles: Ingest ([[run.py]], [[wiki_text.py]], Lore), Suche ([[retrieval.py]]) und Meldungen ([[corrections.py]]). DirectML, wenn ONNX Runtime es anbietet, sonst die CPU. `--device-id` wählt die GPU.
- Die Revision des Hugging-Face-Repos steht fest im Code (`5617a9f`), dazu der SHA-256 von `model.onnx`, `model.onnx_data`, der externen Konstante und `tokenizer.json`.
- Der Tokenizer kommt direkt aus `tokenizer.json` über `tokenizers`, ohne transformers. Kürzung auf 8192 Token, rechts aufgefüllt mit `<pad>`, CLS-Token, L2-Norm. Auf 253 Texten lieferte er dieselben IDs und Masken wie der AutoTokenizer. Referenz-IDs und Referenzvektoren aus dem Torch-Weg liegen als Fixture in `tests/fixtures/bge_m3.json`.
- Batches nach Tokenzahl sortiert, höchstens 32 Texte und 16.384 aufgefüllte Token. Vier Texte mit je 8192 Token liessen DirectML scheitern, zwei liefen.
- Abhängigkeiten: `onnxruntime` ausser unter Windows, `onnxruntime-directml` unter Windows, beide 1.24.4, dazu `tokenizers`, `huggingface_hub` und `numpy` direkt. torch und sentence-transformers entfallen. Eine venv `.venv` reicht für alles.
- Die Revision der Vektoren steht in `source_versions` als `model:bge-m3`. Ein Ingest schreibt neue Vektoren nur in einen Index derselben Revision, ein leerer Index übernimmt sie. Sonst bricht er mit einem Hinweis auf [[reembed.py]] ab.
- [[reembed.py]] bettet `chunks`, `reports` und `confirmed_facts` in einer Transaktion neu ein und baut den HNSW-Index danach am Stück.
- Der Wissens-Dump trägt `source_versions` mit. Der Bot vergleicht beim Start die Revision und warnt im Log und im Kanal aus `REPORT_CHANNEL_ID`, ohne abzubrechen.
- Das Modell kommt mit [[fetch_model.sh]] vor dem Deploy ins Volume `model_cache`, mit Prüfung der Hashes. Der Bot lädt nur aus dem Cache, [[deploy.sh]] prüft das vor dem Neustart.

**Prüfung am 20.12.2026:**
- Suchtreffer ohne LLM für alle 85 Goldset-Fragen: auf main und Branch dieselben Treffer in derselben Reihenfolge, der Score weicht höchstens um 0,00017 ab.
- Goldset nach der Regel aus [[ADR-026 Goldset Version 3 mit Graph-Fällen]] mit den 18 Fällen, deren Antwort von der Vektorsuche abhängt (Recall, Absage ohne Kontext, Wiki, Lore), je 5 Läufe auf main und Branch gegen dieselbe Datenbank. Ein voller Lauf kostet rund 0,10 USD, die Grenze lag bei 0,02 USD pro Lauf.
- Fehlschläge main zu Branch: syn-01 2 zu 1, wiki-02 3 zu 4, wiki-04 5 zu 4, wiki-07 3 zu 3, wiki-05 und wiki-06 je 5 zu 5, alle übrigen 0 zu 0. Zusammen 23 zu 22, kein bestätigter Rückschritt. Kosten 0,16 USD, höchstens 0,017 USD pro Lauf.

**Folgen:**
- Index und Fragen nutzen dasselbe Modell aus derselben Datei. Ein neuer Modellstand heisst: Revision und Hashes ändern, Fixture neu erzeugen, alles neu einbetten.
- Das Image kommt ohne torch aus, geschätzt rund 1,1 statt 2,3 GB. Der RAM-Bedarf sinkt kaum, ihn bestimmt das fp32-Modell mit 2,27 GB.
- `reports` und `confirmed_facts` entstehen auf dem Server und werden dort einmal mit `--tables reports,confirmed_facts` neu eingebettet.
- Wissens-Dump und Code gehören zusammen und werden direkt nacheinander eingespielt, siehe `DEPLOY.md`.
- Die Modelltests brauchen bge-m3 im Cache, die CI überspringt sie. Dort prüfen Tests mit einer Attrappe der Session Pooling, Reihenfolge und Auffüllen.
- Die alten Torch-Gewichte bleiben im Volume, bis jemand sie von Hand entfernt.
- Nachtrag: Der Hub-Cache brach auf dem Server das Laden ab, das Modell liegt seit [[ADR-040 Modell als echte Dateien statt Hub-Cache]] als echte Dateien in einem eigenen Ordner.

Code: `src/wowbot/encoder.py`, `src/wowbot/ingest/reembed.py`, `scripts/fetch_model.sh`, Tests in `tests/test_encoder.py`, `tests/test_reembed.py`, `tests/test_deploy_scripts.py`

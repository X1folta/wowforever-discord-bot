---
tags:
  - typ/datei
  - schicht/ingest
  - thema/rag
  - thema/lizenz
  - meilenstein/m2
code: "src/wowbot/ingest/wiki_text.py"
---

# wiki_text.py

Lädt Fliesstext über die MediaWiki-API, zerlegt ihn in Abschnitte und bettet ihn per DirectML auf der GPU ein. Grund: [[ADR-008 Wiki-Text mit Versionsgewicht]].

- `collect_titles`: Forever-Kategorien rekursiv, Erwähnungen von Forever und ausgewählte allgemeine Kategorien
- `split_page`: teilt nach Abschnitten, lässt Quellen und Galerien weg
- `category_pages`: macht Kategorien als Listen suchbar, weil der Seitentext keine Tabellen enthält
- `GpuEncoder`: nutzt ONNX Runtime direkt, `optimum-onnx` passt nicht zu sentence-transformers 6
- `embed_and_store`: überspringt unveränderte Revisionen und läuft nach einem Abbruch weiter

`--rare-pets` lädt nur die Wiki-Seiten seltener zähmbarer Tiere (zähmbar laut CMaNGOS, Rang selten oder selten Elite), etwa Rak'shiri. Erster Lauf: 65 Seiten, 185 Abschnitte.

Wiki-Abschnitte liegen als Art `wiki` in `entities` und `chunks`, damit Suche und Links unverändert funktionieren.

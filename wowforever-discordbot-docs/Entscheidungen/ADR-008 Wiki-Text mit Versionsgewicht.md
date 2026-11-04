---
tags:
  - typ/entscheidung
  - thema/rag
  - schicht/ingest
  - schicht/abfrage
  - meilenstein/m2
---

# ADR-008 Wiki-Text mit Versionsgewicht

**Kontext:** QuestieDB liefert kurze Spieldaten. Lore, Raids und Klassen fehlten, der Bot war faktisch ein Quest-Bot. Der Nutzer erlaubte zusätzlich Classic-Inhalte, weil Forever-Text allein nicht reicht.

**Entscheidung:** Wiki-Text kommt als eigene Art in dieselbe Hybrid-Suche. Forever-Abschnitte zählen 1.5, Classic 1.25, neutrale 0.8. Eine Seite belegt höchstens 3 von 8 Plätzen. Die Antwort nennt den Quellenstatus.

**Messung:** GPU und CPU liefern identische Vektoren, die GPU ist rund 24-mal schneller.

**Offen:** Das Gewicht reicht nicht: Fragen wie „Welche Klassen gibt es?“ ziehen weiter Retail-Text. Geplant sind bestätigte Grundfakten über `/korrektur`. Die Gewichte sind von Hand gesetzt und nicht kalibriert.

Code: [[wiki_text.py]], [[retrieval.py]], [[provenance.py]]

---
tags:
  - typ/entscheidung
  - schicht/discord
  - thema/graph
  - thema/sql
---

# ADR-041 Nachfragen aus dem gespeicherten Graph-Ergebnis

**Kontext:** Nach einer Farm-Antwort fragte ein Nutzer im Thread „welchen Rang hat Hinterlands“. Der Bot schrieb die Nachricht mit dem Verlauf zu einer eigenständigen Frage um und liess sie komplett neu laufen. Dabei kannte er nur Fragen und Antworttexte, gekürzt auf 600 Zeichen. Das Ergebnis aus dem [[Wissensgraph]], auf dem die erste Antwort beruhte, war nirgends gespeichert. Die neue Analyse wählte oft eine andere Route und fand den Rang nicht.

**Entscheidung:**
- `answers.graph_result` (jsonb) speichert pro Antwort das Graph-Ergebnis: Muster, Daten, Kantenquellen und Hinweise. Die Spalte kommt per `ADD COLUMN IF NOT EXISTS`, alte Antworten bleiben ohne.
- Grenze 32 KB. Gemessen waren es höchstens rund 12,5 KB (zone_quests mit 50 Quests), grössere Ergebnisse speichert die Antwort nicht.
- `FollowUp` bekommt `from_previous`. Das Modell setzt es nur, wenn die Nachfrage etwas zum letzten Ergebnis wissen will, etwa Rang, Wert oder Position eines dort genannten Eintrags.
- Ist es gesetzt und hat die letzte Antwort im Thread ein gespeichertes Ergebnis, bekommt der Graph es als `previous`. Nach `analyze` (Sprache und bestätigte Fakten) geht es über `use_previous` direkt zu `generate`, ohne neue Graph-Abfrage und ohne Suche.
- Die Folgeantwort speichert dasselbe Ergebnis wieder, eine zweite Nachfrage findet es also auch.

**Folgen:**
- Nachfragen auf ein Ergebnis kosten keinen weiteren Datenbankzugriff im Graphen, die Antwort beruht auf denselben Zahlen wie die erste.
- Steht der gefragte Eintrag nicht im gespeicherten Ergebnis, sagt die Antwort das, statt neu zu suchen. Eine neue Frage ohne `from_previous` läuft wie bisher.
- `run_trace` markiert solche Antworten mit dem Status `vorherig`.
- Das Goldset prüft Nachfragen weiter nur mit Verlauf als Text, ein Fall mit gespeichertem Ergebnis fehlt noch.

Code: `src/wowbot/kg_queries.py` (`stored_result`, `GraphResult.from_stored`), `src/wowbot/graph.py`, `src/wowbot/followup.py`, `src/wowbot/llm.py`, `src/wowbot/bot/main.py`, Tests in `tests/test_followup_previous.py`

---
tags:
  - typ/datei
  - schicht/eval
  - thema/tests
---

# Testsuite

111 Unit-Tests unter `tests/`. Ausführen mit `.venv/Scripts/python -m pytest -q`.

| Datei | Prüft |
|---|---|
| `test_documents.py` | Texte, Sprachen, Mischmarkierung |
| `test_graph.py` | Routen, Absagen, Karte, Quellenstatus, SQL-Rückfall, mit Attrappen |
| `test_sql_tools.py` | 21 abgelehnte Angriffe, erlaubte Abfragen, Limit, `NULLS LAST` |
| `test_links.py` | Verlinkung, Kandidaten, Weiterleitungen |
| `test_cards.py` | Questbox, Fakten, Geld, Quellenstatus |
| `test_messages.py`, `test_bot.py` | Aufteilung, Thread-Rückfall |

Grenze: Keine Tests gegen das echte Discord. Das ergänzt [[run_eval.py]] für den echten Graphen.

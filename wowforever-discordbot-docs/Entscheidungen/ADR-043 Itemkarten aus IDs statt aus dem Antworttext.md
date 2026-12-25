---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/llm
  - thema/sicherheit
---

# ADR-043 Itemkarten aus IDs statt aus dem Antworttext

**Kontext:** Antworten mit Items sollen in Discord als Karten erscheinen, mit Werten, Slot und Quelle. Schreibt das Modell die Werte selbst, kann es Zahlen verwechseln oder erfinden, und niemand sieht es der Karte an.

**Entscheidung:**
- [[GeneratedAnswer]] bekommt `item_ids`: die Items, die die Antwort nennt, in ihrer Reihenfolge.
- Der Code lässt nur IDs zu, die im benutzten Kontext stehen: Graph-Ergebnis, `sql:result` oder zitierte Suchtreffer. Andere IDs fallen still weg.
- Name, Werte, Stufe und Set liest [[item_cards.py]] aus der Datenbank. Wer das Item droppt und ob der Rüstungstyp abweicht, stammt aus dem Graph-Ergebnis, also ebenfalls aus der Datenbank.
- Höchstens 10 Karten pro Antwort.

**Folgen:**
- Keine Zahl aus dem Antworttext landet in einer Karte.
- Pro Antwort mit Items eine zusätzliche Abfrage über höchstens 10 IDs.
- Werte stehen nur für Items mit CMaNGOS-Zeile, `stats_source` sagt das. Neue Forever-Items haben deshalb Karten ohne Werte.

Code: `src/wowbot/item_cards.py`, `src/wowbot/llm.py`, `src/wowbot/graph.py`, `src/wowbot/bot/main.py`, `eval/run_eval.py`, Tests in `tests/test_item_cards.py`, `tests/test_graph_route.py`, `tests/test_instance_gear_db.py`

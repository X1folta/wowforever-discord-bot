---
tags:
  - typ/entscheidung
  - schicht/daten
  - schicht/betrieb
  - thema/sql
  - meilenstein/m2
---

# ADR-027 Spur pro Frage in agent_runs

**Kontext:** Nach dem Live-Test nach [[ADR-026 Goldset Version 3 mit Graph-Fällen]] liess sich für drei schwache Antworten nicht mehr feststellen, welches SQL lief. `answers.sources` enthält das SQL nur, wenn die Antwort es zitiert, das Log nur die Route. Graph-Muster, Parameter, abgelehnte Versuche und Zeilenzahlen fehlten ganz. Die Ursache liess sich nur durch einen bezahlten Nachlauf auf dem PC belegen.

**Entscheidung:**
- Neue Spalte `agent_runs.trace` (jsonb), gefüllt von `run_trace` in [[graph.py]]: Frage nach dem Umschreiben, Route, Graph-Muster mit allen Parametern und Status (`ok`, `leer`, `abgelehnt`, `fehler`), jeder SQL-Versuch mit Zeilenzahl oder Fehlerart und gekürzter Meldung, beantwortet oder nicht.
- Gesetzt an einer Stelle, in `WowBot.ask` in [[bot-main.py]]. Das deckt `/frag`, Erwähnungen und Nachfragen im Thread ab.
- `agent_runs` statt `answers`: Dort steht genau ein Eintrag pro Frage, auch bei Fehlern, Nachfragen ohne Antwort und abgelehnten Versuchen, und die Kosten stehen daneben. `answers` bekommt nur einen Eintrag, wenn eine Antwort in Discord ankam, und verweist über `run_id` auf den Run.
- Keine neuen personenbezogenen Daten: Die Spur enthält keine Discord-IDs, `requested_by` stand schon vorher im Run.
- [[recent_runs.sh]] zeigt auf dem Server die letzten N Fragen, nur lesend.

**Folgen:** Eine schwache Antwort lässt sich direkt auf dem Server einordnen: falsche Route, leeres Graph-Ergebnis oder ungeeignetes SQL. Läufe vor dieser Änderung haben keine Spur.

**Grenzen:**
- Fehlermeldungen sind auf 300 Zeichen gekürzt.
- Die Spur enthält das SQL, nicht dessen Zeilen. Die Antwort zeigt, was das Modell daraus machte.
- Wiederholungen der Suche und gefundene Treffer stehen nicht darin.

Code: `src/wowbot/graph.py`, `src/wowbot/agent_runs.py`, `src/wowbot/bot/main.py`, `src/wowbot/db/schema.sql`, `scripts/recent_runs.sh`, Tests in `tests/test_graph.py`, `tests/test_graph_route.py`, `tests/test_agent_runs.py`

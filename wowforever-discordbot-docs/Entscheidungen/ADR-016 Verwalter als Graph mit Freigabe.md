---
tags:
  - typ/entscheidung
  - schicht/discord
  - thema/llm
  - thema/sicherheit
---

# ADR-016 Verwalter als Graph mit Freigabe

**Kontext:** Der Verwalter fragte über eine `ConfirmView` mit Timeout nach. Nach einem Neustart des Bots waren offene Buttons tot, es gab keine Spur, wer was freigegeben hatte, und nichts liess sich zurücknehmen. Freigeben durfte nur die Person, die den Auftrag gab.

**Entscheidung:**
- LangGraph-Graph `plan → await_approval → execute → record`. `await_approval` hält mit `interrupt()` an, ein Klick setzt mit `Command(resume=…)` fort. Der Zustand liegt im Postgres-Checkpointer (`langgraph-checkpoint-postgres`), `thread_id` ist die Run-ID aus `agent_runs`.
- Persistente Buttons als `DynamicItem` mit der Run-ID im `custom_id` (`steward:ok:<id>`). Sie funktionieren auch nach einem Neustart.
- Freigeben oder ablehnen dürfen die auftraggebende Person **oder ein Admin**. Das ist eine bewusste Änderung: Ein Admin kann einen vergessenen Auftrag erledigen oder einen falschen stoppen. Der Zustandswechsel `proposed → approved` ist ein atomares UPDATE, zwei gleichzeitige Klicks führen nur einmal aus.
- Ein Vorschlag läuft nach 300 Sekunden ab. Die Views haben keinen Timeout, die Hintergrundaufgabe `finish_timed_actions` setzt abgelaufene Runs auf `expired` und ändert die Nachricht auf „Abgelaufen“.
- Die Vorschau zeigt Kanal, Zeit, Text und betroffene Personen. `Action` speichert nur die User-ID. Beim Ausführen wird das Mitglied neu geladen. Hat die Person den Server verlassen, endet der Run als `failed` mit klarer Meldung.
- Rückgängig: Die Ausführung speichert die Umkehrung im Run. Event, Ankündigung und laufende Umfrage werden gelöscht, eine noch nicht gesendete Erinnerung als erledigt markiert, Verlies, Schaf und Murloc sofort aufgehoben. Freilassen hat keine Umkehrung. Der Button gilt 30 Minuten, für die auftraggebende Person oder einen Admin, und erscheint nur, wenn es eine Umkehrung gibt.

**Folgen:** Jeder Auftrag ist mit Planer, Freigeber, Zeitpunkten und Ergebnis nachvollziehbar. Ein Neustart verliert keine offenen Aufträge.

**Grenzen:**
- `AsyncPostgresSaver.setup()` legt Indizes mit `CREATE INDEX CONCURRENTLY` an und läuft deshalb nur beim Start des Bots, nicht in einer Testtransaktion. Er braucht einen eigenen Pool mit Autocommit.
- Eine beendete Umfrage lässt sich nicht mehr löschen, die Rücknahme meldet das.

Code: `src/wowbot/bot/steward_flow.py`, `src/wowbot/bot/steward.py`, [[bot-main.py]], [[schema.sql]]
Siehe [[ADR-015 Agent-Läufe mit Protokoll und Tagesbudget]], [[LangGraph-Zustandsgraph]].

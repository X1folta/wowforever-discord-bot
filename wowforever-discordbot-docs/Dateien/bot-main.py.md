---
tags:
  - typ/datei
  - schicht/discord
  - thema/async
  - meilenstein/m1
code: "src/wowbot/bot/main.py"
---

# bot/main.py

Discord-Anbindung.

- Klasse: [[WowBot]]
- `ask_command`: Slash-Command `/frag` mit Defer, Schrittanzeige, Thread, Antwort, Speicherung und Reaktionen
- `ask`: Budget, Run und Fehlermeldung für `/frag`, Erwähnungen und Nachfragen, siehe [[agent_runs.py]]. Hängt die Spur aus `run_trace` an den Zustand.
- `_answer_followup`: liest Verlauf und gespeichertes Graph-Ergebnis der letzten Antwort, gibt es bei `from_previous` als `previous` an den Graphen, siehe [[ADR-041 Nachfragen aus dem gespeicherten Graph-Ergebnis]]. Sonst kommt es als `last_graph` mit, für Gear-Nachfragen wie „und für einen Magier?“, siehe [[gear_intent.py]]
- `post_answer`: speichert die Antwort mit `graph_result` aus `stored_result`, sendet nach dem Text die Itemkarten
- `send_item_cards`: Karten aus [[item_view.py]] als eigene Nachrichten, ein Discord-Fehler bricht die Antwort nicht ab
- `rare_world_drops`: Zahl der Weltdrops unter 1 %, nur bei Karten aus `instance_gear`
- `finish_timed_actions`: beendet Strafen und lässt Verwalter-Vorschläge ablaufen
- `open_answer_thread`: Thread über den Kanal, mit Rückfall in den Kanal
- `review_graph_updates`: Schleife alle zwei Minuten, meldet wartende Graph-Updates über [[graph_review.py]]. Das Goldset läuft auf `shadow_graph`, demselben Graphen mit `SHADOW_PATH`, siehe [[ADR-036 Goldset vor der Freigabe eines Graph-Updates]].
- `member_names`: Anzeigename eines Guild-Mitglieds, leer wenn es die Guild verlassen hat. `on_ready` nutzt es einmal pro Start für `backfill_owners` ([[corrections.py]]).
- `main`: Logging und Start

Nutzt [[progress.py]] und [[steward_flow.py]]. Siehe [[Discord-Interaktionen]] und [[Fehler und Lehren]].

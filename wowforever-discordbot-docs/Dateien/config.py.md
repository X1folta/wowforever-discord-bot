---
tags:
  - typ/datei
  - schicht/betrieb
  - meilenstein/m1
code: "src/wowbot/config.py"
---

# config.py

Zentrale Einstellungen aus Umgebungsvariablen und `.env`.

- Klasse: [[Settings]]
- Genutzt von: [[bot-main.py]], [[run.py]], [[facts.py]], [[wiki_links.py]], [[run_eval.py]]

`env_ignore_empty=True` behandelt leere Werte wie fehlende. Ohne das scheiterte der Start an einer leeren `DISCORD_GUILD_ID`.

`PRICES` enthält die Preise pro Modell mit Quelle und Abrufdatum, `DAILY_BUDGET_USD` das Tagesbudget pro Person, `UPDATE_GOLDSET_RUN_USD` und `UPDATE_GOLDSET_MONTH_USD` die Grenzen für das Goldset vor einem Graph-Update ([[ADR-036 Goldset vor der Freigabe eines Graph-Updates]]). Siehe [[ADR-015 Agent-Läufe mit Protokoll und Tagesbudget]].

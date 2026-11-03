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

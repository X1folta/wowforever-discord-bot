---
tags:
  - typ/datei
  - schicht/discord
  - meilenstein/m1
code: "src/wowbot/bot/messages.py"
---

# bot/messages.py

- `split_message`: teilt an Absätzen, Zeilen und Wörtern, nie innerhalb eines Links
- `card_embed`: macht aus [[QuestCard]] ein Discord-Embed und kürzt am letzten vollständigen Eintrag
- `_outside_link`: schiebt einen Schnitt vor den Link

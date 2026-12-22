---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/sql
  - meilenstein/m5
code: "src/wowbot/items.py"
---

# items.py

Itemnamen im Chat und in Fragen.

- `find_mentions`, `without_mentions`: `[Itemname]` im Chat, daraus baut der Bot Itemkarten
- `ItemLookup.exact`, `ItemLookup.suggestion`: Item aus `client_items` per [[names.py]], sonst ein „Meinst du“
- `ItemLookup.translations(text)`: deutsche Itemnamen aus `bot_read.items`, die als ganze Wörter in der Frage stehen, mit ihrem englischen Namen, längste zuerst, höchstens fünf. Mindestens sechs Zeichen, gleiche Namen in beiden Sprachen zählen nicht. `whole_words` verwirft Treffer in längeren Wörtern, etwa Helm der Macht in Championhelm der Macht.

[[graph.py]] gibt die Übersetzungen im SQL-Prompt als Zeile „Gegenstände aus der Frage mit englischem Namen“ mit. Vorher riet das Modell den englischen Namen, etwa Helm of Power statt Helm of Might, und fand den Helm nur über den deutschen Filter.

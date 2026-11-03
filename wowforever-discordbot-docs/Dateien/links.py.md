---
tags:
  - typ/datei
  - schicht/abfrage
  - meilenstein/m1
code: "src/wowbot/links.py"
---

# links.py

Verlinkt genannte Entitäten deterministisch, das Modell erzeugt nie eine URL.

- Klassen: [[LinkTarget]], [[LinkResolver]]
- `references`: sammelt Verweise aus Rohdaten
- `apply_links`: längster Name zuerst, nur die erste Nennung, keine Treffer innerhalb von Wörtern
- `format_wiki_list`: Linkliste für Antworten ohne Karte

Bekannte Schwäche: Gleichnamige Einträge können falsch verlinken, etwa ein Titel und eine Quest namens „Die Volksmiliz“.

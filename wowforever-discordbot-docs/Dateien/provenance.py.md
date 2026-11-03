---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/lizenz
  - meilenstein/m2
code: "src/wowbot/provenance.py"
---

# provenance.py

Sagt, ob eine Angabe aus einer Forever-Quelle stammt oder ein Fallback ist. Siehe [[Quellenstatus]].

- `source_status(is_new, wiki_title)`: Forever-Seite, Forever-Daten oder Fallback
- `weakest_status`: die schwächste Quelle bestimmt den Hinweis
- `is_forever_page`, `STATUS_TEXT`, `OTHER_VERSION_LINK`

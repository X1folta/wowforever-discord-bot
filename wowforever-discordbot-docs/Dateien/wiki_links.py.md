---
tags:
  - typ/datei
  - schicht/ingest
  - thema/lizenz
  - meilenstein/m1
  - meilenstein/m2
code: "src/wowbot/ingest/wiki_links.py"
---

# ingest/wiki_links.py

Prüft über die MediaWiki-API, welche Seite zu einer Entität passt, und liest Questboxen.

| Funktion | Zweck |
|---|---|
| `candidate_titles` | Reihenfolge: Forever, Classic, dann neutral |
| `map_titles` | Folgt Normalisierungen und Weiterleitungen, verwirft Begriffsklärungen |
| `resolve` | Prüft Kandidaten in Runden zu 50 Titeln mit Pause |
| `parse_questbox` | Liest ID, Erfahrung, Reputation, Geld |
| `is_classic_page` | Nur solche Seiten liefern Werte |
| `enrich_quests` | Verwirft Links mit fremder Quest-ID, schreibt Wiki-Werte |

Fortschritt wird alle 2000 Einträge gespeichert. `RESOLVER_VERSION` sorgt dafür, dass nach Regeländerungen neu geprüft wird. Siehe [[ADR-004 Wiki-Seiten nach Version wählen]].

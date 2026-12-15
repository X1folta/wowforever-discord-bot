---
tags:
  - typ/uebersicht
---

# Tag-System

Jede Notiz trägt Tags aus diesen Gruppen. In Obsidian lassen sie sich in der Tag-Ansicht oder mit einer Suche wie `tag:#thema/sicherheit` kombinieren.

| Gruppe | Werte | Bedeutung |
|---|---|---|
| `typ/` | `datei`, `klasse`, `konzept`, `entscheidung`, `ablauf`, `lehre`, `uebersicht`, `interview` | Art der Notiz |
| `schicht/` | `ingest`, `abfrage`, `discord`, `daten`, `betrieb`, `eval` | Bereich im System |
| `thema/` | `rag`, `llm`, `sql`, `sicherheit`, `async`, `tests`, `lizenz`, `graph` | Technisches Thema |
| `meilenstein/` | `m0` bis `m5` | Wann der Baustein entstand |

## Beispiele
- Alles zur Sicherheit: `tag:#thema/sicherheit`
- Alle Klassen der Abfrage: `tag:#typ/klasse tag:#schicht/abfrage`

Pfeile im Graph zeigen Verlinkungen. Dateien, Klassen und Konzepte verlinken sich gegenseitig.

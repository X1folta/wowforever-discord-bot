---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/lizenz
  - meilenstein/m2
---

# Quellenstatus

Zeigt, wie gut eine Angabe für Forever belegt ist, und begründet einen Rückfall.

| Status | Bedingung | Anzeige sinngemäss |
|---|---|---|
| Forever-Seite | Wiki-Titel endet auf `(Forever)` | Quelle: Forever-Seite und QuestieDB |
| Forever-Daten | Eintrag fehlt in der Era-Basis | Forever-Daten, keine Forever-Seite gefunden |
| Fallback | Sonst | Keine bestätigte Forever-Quelle, deshalb Classic-Daten |

Die schwächste genutzte Quelle bestimmt den Hinweis. Abfragen auf `drop_chances` zeigen statt des Status einen eigenen Hinweis auf CMaNGOS und Classic-Werte.

**Grenze:** Einträge aus der Era-Basis können durch Forever-Spuren korrigiert sein. Der Status pro Feld ist noch nicht bekannt, sie gelten deshalb vorsichtig als Fallback. Ausserdem ist „nicht in der Era-Basis“ kein Beweis für neuen Forever-Inhalt.

Code: [[provenance.py]], Anzeige: [[cards.py]], [[graph.py]]

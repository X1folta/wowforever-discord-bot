---
tags:
  - typ/klasse
  - schicht/abfrage
  - thema/llm
---

# GeneratedAnswer

Antwort des Modells: `answerable`, `answer`, `source_ids`, `item_ids`, `missing`. `item_ids` nennt die Items der Antwort für Karten, immer als `item:<Zahl>` aus Graph-Ergebnis, `sql:result` oder Quellen-ID, siehe [[ADR-043 Itemkarten aus IDs statt aus dem Antworttext]]. `missing` begründet Absagen. `confidence` (`high` oder `low`) und `uncertain_about` erzeugen einen Unsicherheitshinweis, siehe [[ADR-019 Unsicherheit in der Antwort ausweisen]].

Definiert in [[llm.py]].

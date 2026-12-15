---
tags:
  - typ/klasse
  - schicht/abfrage
  - thema/llm
---

# QuestionAnalysis

Ausgabeformat des ersten LLM-Schritts: `language`, `route` (`search`, `sql`, `both` oder `graph`), `search_queries`, `places` und bei `graph` eine [[GraphQuery]]. Orte kommen wörtlich und unübersetzt, auflösen darf sie nur [[PlaceResolver]].

Definiert in [[llm.py]].

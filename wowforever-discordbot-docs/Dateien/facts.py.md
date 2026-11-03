---
tags:
  - typ/datei
  - schicht/ingest
  - meilenstein/m2
code: "src/wowbot/ingest/facts.py"
---

# ingest/facts.py

Schreibt Erfahrung, Reputation, Belohnungen und Zonen, ganz ohne Embedding. Grund: [[ADR-003 Suchtext und Fakten trennen]].

- `build_quest_facts`: kehrt `questRewards` der Items um und ergänzt Support-Daten
- `main`: schreibt `zones` und führt `facts` per `||` zusammen, damit Wiki-Werte erhalten bleiben

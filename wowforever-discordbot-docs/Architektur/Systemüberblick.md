---
tags:
  - typ/ablauf
  - schicht/abfrage
  - schicht/ingest
  - thema/rag
---

# Systemüberblick

```mermaid
flowchart LR
  Q[QuestieDB] --> E[Export im Container]
  E --> I[Ingest und Fakten]
  W[Warcraft Wiki API] --> L[Wiki-Lauf]
  I --> DB[(Postgres mit pgvector)]
  L --> DB
  U[Discord /frag] --> B[Bot]
  B --> G[LangGraph]
  G --> DB
  G --> H[Haiku]
  G --> B
```

- **Offline:** [[Ingest-Ablauf]] bereitet Daten vor.
- **Online:** [[Abfrage-Ablauf]] beantwortet Fragen.
- **Speicher:** [[Datenmodell]] hält Entitäten, Vektoren, Fakten und Antworten.

Der Bot baut nur ausgehende Verbindungen auf und braucht keine offenen Ports, siehe [[Betrieb und Deployment]].

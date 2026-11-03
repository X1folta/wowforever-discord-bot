---
tags:
  - typ/datei
  - schicht/betrieb
  - meilenstein/m1
code: "docker-compose.yml"
---

# docker-compose.yml

- `db`: pgvector auf `127.0.0.1:5432`, Daten im Volume
- `bot`: Bot, Modell im Volume `model_cache`
- `ingest`: nur im Profil `tools`

`environment` überschreibt die `DATABASE_URL` aus `.env`, im Container gilt also der Host `db`.

Siehe [[Betrieb und Deployment]].

---
tags:
  - typ/datei
  - schicht/betrieb
  - thema/tests
code: ".github/workflows/ci.yml"
---

# .github/workflows/ci.yml

CI bei jedem Push und Pull Request, siehe [[ADR-038 CI und manuelles Deployment mit GitHub Actions]]:

- `tests`: `pytest -m "not db"` mit Python 3.11 und pip-Cache
- `db-tests`: Service-Container `pgvector/pgvector:0.8.7-pg17` mit Digest, Schema per `apply_schema`, Mindestdaten aus `tests/ci_seed.sql`, dann `pytest -m "db and not gamedata"`
- `image`: `docker build` ohne Push, damit ein kaputter [[Dockerfile]] auffällt

Ohne Secrets und ohne Goldset. Die Regeln prüft [[Testsuite]] in `test_workflows.py`.

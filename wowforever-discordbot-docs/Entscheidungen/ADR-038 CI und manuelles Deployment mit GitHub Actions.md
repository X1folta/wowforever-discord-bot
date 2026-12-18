---
tags:
  - typ/entscheidung
  - schicht/betrieb
  - thema/tests
  - thema/sicherheit
---

# ADR-038 CI und manuelles Deployment mit GitHub Actions

**Kontext:** Tests liefen bisher nur lokal, ein kaputter Dockerfile fiel erst beim Deploy auf dem Server auf. Die DB-Tests liefen gegen die lokale Datenbank mit allen Spieldaten, in einer leeren Datenbank scheiterten vier davon.

**Entscheidung CI:**
- [[ci.yml]] läuft bei jedem Push und Pull Request mit drei Jobs: Tests ohne Datenbank, DB-Tests gegen einen Service-Container und ein Image-Build ohne Push.
- Python 3.11 wie lokal, Torch als CPU-Variante aus derselben Quelle und Version wie im [[Dockerfile]]. Die Standardvariante zieht mehrere GB CUDA-Pakete.
- Datenbank ist `pgvector/pgvector:0.8.7-pg17` wie in [[docker-compose.yml]], zusätzlich auf den Digest gepinnt. Die CI spielt das Schema mit `apply_schema` ein und danach `tests/ci_seed.sql` mit einem NPC für die Funktionsprüfung der Leserolle.
- Zwei DB-Tests prüfen Views gegen echte Spieldaten (Vorkommen von Mithril, Stufen bestimmter Items). Sie tragen die Markierung `gamedata` und laufen nur lokal, die CI wählt `db and not gamedata`.
- Keine Secrets, kein API-Key, kein Goldset in der CI. Das Goldset kostet Geld und bleibt eine Entscheidung mit Freigabe, siehe [[Evaluation mit Goldset]].
- Actions auf Commit-SHA gepinnt, nicht auf Tags, weil ein Tag umgehängt werden kann. `permissions: contents: read`, `persist-credentials: false` beim Checkout. Runner fest auf `ubuntu-24.04`.
- `tests/test_workflows.py` prüft diese Regeln als Text, ohne YAML-Parser als neue Abhängigkeit.

**Folgen:**
- Läuft die CI grün, sind Tests, DB-Tests gegen ein leeres Schema und der Image-Build geprüft. Nicht geprüft sind die Views gegen echte Daten und das Goldset.
- Eine neue Action oder ein neues Image braucht den Commit-SHA beziehungsweise den Digest, sonst scheitert der Test.

Code: `.github/workflows/ci.yml`, `tests/ci_seed.sql`, Tests in `tests/test_workflows.py`

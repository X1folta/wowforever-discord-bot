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
- Python 3.11 wie lokal, Torch als CPU-Variante aus derselben Quelle und Version wie im [[Dockerfile]]. Die Standardvariante zieht mehrere GB CUDA-Pakete. Seit [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]] entfällt Torch in CI und Image.
- Datenbank ist `pgvector/pgvector:0.8.7-pg17` wie in [[docker-compose.yml]], zusätzlich auf den Digest gepinnt. Die CI spielt das Schema mit `apply_schema` ein und danach `tests/ci_seed.sql` mit einem NPC für die Funktionsprüfung der Leserolle.
- Zwei DB-Tests prüfen Views gegen echte Spieldaten (Vorkommen von Mithril, Stufen bestimmter Items). Sie tragen die Markierung `gamedata` und laufen nur lokal, die CI wählt `db and not gamedata`.
- Keine Secrets, kein API-Key, kein Goldset in der CI. Das Goldset kostet Geld und bleibt eine Entscheidung mit Freigabe, siehe [[Evaluation mit Goldset]].
- Actions auf Commit-SHA gepinnt, nicht auf Tags, weil ein Tag umgehängt werden kann. `permissions: contents: read`, `persist-credentials: false` beim Checkout. Runner fest auf `ubuntu-24.04`.
- `tests/test_workflows.py` prüft diese Regeln als Text, ohne YAML-Parser als neue Abhängigkeit.

**Entscheidung CD:**
- [[deploy.yml]] startet nur über `workflow_dispatch`. Ein erster Job ohne Secrets prüft, dass der Lauf auf `main` gestartet wurde und der neueste CI-Lauf für genau diesen Commit `completed` und `success` ist. Erst danach startet der Job mit `environment: production`, für den GitHub eine Bestätigung verlangt. So fragt GitHub nie nach einer Freigabe für einen Stand, der ohnehin scheitern würde.
- Der Runner meldet sich per SSH mit einem eigenen Schlüssel an. Host, Benutzer, Schlüssel, `known_hosts` und optional der Port stehen nur in den Secrets des Environments, `StrictHostKeyChecking=yes` lässt nur den hinterlegten Hostschlüssel zu.
- Auf dem Server steht der Schlüssel in `authorized_keys` mit `restrict` und `command=` auf [[ci_deploy.sh]]. Er öffnet keine Shell und gibt nur die SHA weiter. Das Skript nimmt nur 40 Hex-Zeichen an, holt mit `git pull --ff-only` und deployt nur, wenn `HEAD` danach genau dieser Commit ist. Ein Push zwischen Freigabe und Pull führt so nicht zu einem ungeprüften Deploy.
- Ein eigener Deploy-Benutzer in der Gruppe `docker` besitzt `/opt/wowbot`. Die Gruppe `docker` kommt Root-Rechten gleich, die Grenze ist der eingeschränkte Schlüssel. Der Passwort-Login per SSH wird als Empfehlung abgeschaltet, nicht automatisch, siehe `DEPLOY.md`.
- `concurrency` verhindert zwei Deploys gleichzeitig.

**Folgen:**
- Läuft die CI grün, sind Tests, DB-Tests gegen ein leeres Schema und der Image-Build geprüft. Nicht geprüft sind die Views gegen echte Daten und das Goldset.
- Eine neue Action oder ein neues Image braucht den Commit-SHA beziehungsweise den Digest, sonst scheitert der Test.
- Deployt wird weiterhin bewusst und von Hand, nur ohne Anmeldung auf dem Server. Graph- und Wissens-Updates bleiben Schritte auf dem Server, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]].
- Wer das GitHub-Konto übernimmt, kann deployen, aber nur Commits von `main`, die die CI bestanden haben. Die Bestätigung im Environment hängt am selben Konto.

Code: `.github/workflows/ci.yml`, `.github/workflows/deploy.yml`, `scripts/ci_deploy.sh`, `tests/ci_seed.sql`, Tests in `tests/test_workflows.py`, `tests/test_ci_deploy.py`

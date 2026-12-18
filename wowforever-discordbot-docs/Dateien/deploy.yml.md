---
tags:
  - typ/datei
  - schicht/betrieb
  - thema/sicherheit
code: ".github/workflows/deploy.yml"
---

# .github/workflows/deploy.yml

Manuelles Deployment, siehe [[ADR-038 CI und manuelles Deployment mit GitHub Actions]]:

- `check`: ohne Secrets. Bricht ab, wenn der Lauf nicht auf `main` gestartet wurde oder der neueste Lauf von [[ci.yml]] für diesen Commit nicht `completed success` ist. Liest das über `gh api` mit `actions: read`.
- `deploy`: `needs: check`, `environment: production` mit Bestätigung. Schreibt Schlüssel und `known_hosts` aus den Secrets, ruft `ssh` mit `StrictHostKeyChecking=yes` und der Commit-SHA als einzigem Argument auf. Auf dem Server übernimmt [[ci_deploy.sh]].

Secrets im Environment: `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, optional `DEPLOY_PORT` mit Standard 22. Einrichtung in `DEPLOY.md`.

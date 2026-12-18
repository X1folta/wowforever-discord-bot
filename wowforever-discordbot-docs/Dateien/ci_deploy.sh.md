---
tags:
  - typ/datei
  - schicht/betrieb
  - thema/sicherheit
code: "scripts/ci_deploy.sh"
---

# scripts/ci_deploy.sh

Erzwungener Befehl für den Schlüssel, mit dem [[deploy.yml]] auf den Server kommt, siehe [[ADR-038 CI und manuelles Deployment mit GitHub Actions]]. In `authorized_keys` steht er mit `restrict,command="bash /opt/wowbot/scripts/ci_deploy.sh"`, der Schlüssel öffnet damit keine Shell.

1. Die SHA kommt als Argument oder über `SSH_ORIGINAL_COMMAND`. Alles ausser genau 40 kleinen Hex-Zeichen lehnt das Skript mit Exit-Code 2 ab, noch vor `git pull`.
2. `git pull --ff-only` im Projektordner.
3. Ist `HEAD` danach nicht die freigegebene SHA, etwa weil inzwischen jemand gepusht hat, endet es mit Exit-Code 3 ohne Deploy.
4. Sonst übernimmt [[deploy.sh]].

Der Ablauf steht in einer Funktion, die erst nach dem Lesen der ganzen Datei startet. `git pull` kann das Skript selbst ändern, bash würde eine geänderte Datei sonst mitten im Lauf weiterlesen.

Getestet in `test_ci_deploy.py` mit echten Git-Repos und einer Attrappe für `deploy.sh`, siehe [[Testsuite]].

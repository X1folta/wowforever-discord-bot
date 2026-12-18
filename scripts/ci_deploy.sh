#!/usr/bin/env bash
# Erzwungener Befehl für den CI-Schlüssel (ADR-038): holt genau den freigegebenen Commit und deployt ihn.
# In authorized_keys: restrict,command="bash /opt/wowbot/scripts/ci_deploy.sh" ssh-ed25519 ...
# Die SHA kommt als Argument oder über SSH_ORIGINAL_COMMAND, etwas anderes nimmt das Skript nicht an.
set -euo pipefail

# Alles in einer Funktion: git pull kann diese Datei ändern, bash liest sie sonst während des Laufs weiter.
main() {
  local sha=${1:-${SSH_ORIGINAL_COMMAND:-}}
  if [[ ! $sha =~ ^[0-9a-f]{40}$ ]]; then
    echo "Erwartet genau eine Commit-SHA aus 40 Hex-Zeichen." >&2
    exit 2
  fi
  cd "$(dirname "$0")/.."
  git pull --ff-only
  local head
  head=$(git rev-parse HEAD)
  if [ "$head" != "$sha" ]; then
    echo "HEAD ist $head, freigegeben war $sha. Kein Deploy." >&2
    exit 3
  fi
  exec bash scripts/deploy.sh
}

main "$@"; exit

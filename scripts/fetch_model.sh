#!/usr/bin/env bash
# Lädt bge-m3 in der gepinnten Revision nach HF_HOME/bge-m3/<Revision> und prüft die Hashes (ADR-039, ADR-040).
# Server: ins Volume model_cache, vor scripts/deploy.sh, der laufende Bot bleibt unberührt. PC: --local mit der venv.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "${1:-}" = "--local" ]; then
  # Gleiche Reihenfolge wie in local_update.sh.
  if [ -n "${PYTHON:-}" ]; then python=$PYTHON
  elif [ -n "${VIRTUAL_ENV:-}" ] && [ -x "$VIRTUAL_ENV/Scripts/python.exe" ]; then python=$VIRTUAL_ENV/Scripts/python.exe
  elif [ -n "${VIRTUAL_ENV:-}" ]; then python=$VIRTUAL_ENV/bin/python
  elif [ -x .venv/Scripts/python.exe ]; then python=.venv/Scripts/python.exe
  else python=.venv/bin/python
  fi
  "$python" -m wowbot.encoder
  exit 0
fi

docker compose build bot
docker compose run --rm --no-deps -T bot python -m wowbot.encoder

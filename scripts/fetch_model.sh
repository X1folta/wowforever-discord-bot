#!/usr/bin/env bash
# Lädt bge-m3 in der gepinnten Revision ins Volume model_cache und prüft die Hashes (ADR-039).
# Vor scripts/deploy.sh, der Bot lädt beim Start nichts nach. Der laufende Bot bleibt unberührt.
set -euo pipefail
cd "$(dirname "$0")/.."

docker compose build bot
docker compose run --rm --no-deps -T bot python -m wowbot.encoder

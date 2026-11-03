#!/usr/bin/env bash
# Baut den aktuellen Stand, startet den Bot neu und zeigt seinen Start.
set -euo pipefail
cd "$(dirname "$0")/.."

for key in DISCORD_TOKEN DISCORD_GUILD_ID ANTHROPIC_API_KEY POSTGRES_PASSWORD; do
  if ! grep -Eq "^$key=.+" .env; then
    echo "$key fehlt in .env" >&2
    exit 1
  fi
done

docker compose up -d --build --wait db
docker compose build bot
started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
# Immer neu starten, damit der Login unten sicher vom aktuellen Stand stammt.
docker compose up -d --force-recreate --no-deps bot

echo "Warte auf den Login, das erste Mal lädt der Bot das Modell (etwa 2.3 GB)."
for _ in $(seq 1 180); do
  if docker compose logs --since "$started" bot 2>&1 | grep -q "Eingeloggt als"; then
    docker compose logs --no-log-prefix --since "$started" bot 2>&1 | grep -E "Slash-Commands|Eingeloggt als"
    echo "Deploy fertig, du kannst jetzt testen."
    exit 0
  fi
  sleep 5
done

echo "Kein Login nach 15 Minuten, letzte Logs:" >&2
docker compose logs --no-log-prefix --tail 30 bot >&2
exit 1

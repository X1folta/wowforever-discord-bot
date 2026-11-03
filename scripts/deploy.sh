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
docker compose up -d --build bot
echo "Warte auf den Login, das erste Mal lädt der Bot das Modell (etwa 2.3 GB)."
# sed beendet die Pipe beim Login, das ist hier kein Fehler.
docker compose logs -f --since 1m bot | sed '/Eingeloggt als/q' || true

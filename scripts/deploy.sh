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
# Ohne Modell im Volume käme der neue Bot nicht hoch, so läuft der alte weiter (ADR-039).
if ! docker compose run --rm --no-deps -T bot python -m wowbot.encoder --check; then
  echo "bge-m3 fehlt im Volume model_cache, zuerst scripts/fetch_model.sh ausführen." >&2
  exit 1
fi
started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
# Immer neu starten, damit der Login unten sicher vom aktuellen Stand stammt.
docker compose up -d --force-recreate --no-deps bot

echo "Warte auf den Login."
for _ in $(seq 1 180); do
  if docker compose logs --since "$started" bot 2>&1 | grep -q "Eingeloggt als"; then
    docker compose logs --no-log-prefix --since "$started" bot 2>&1 | grep -E "Slash-Commands|Eingeloggt als"
    # cm_-Tabellen kommen nicht mit dem Graph-Dump. Leer lehnt instance_gear jede Gearfrage mit Klasse ab.
    armor=$(docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "SELECT count(*) FROM cm_class_armor"' 2>/dev/null || true)
    if [ "${armor:-0}" = "0" ]; then
      echo "Warnung: cm_class_armor ist leer. Ausführen: docker compose exec bot python -m wowbot.ingest.cmangos_world" >&2
    fi
    echo "Deploy fertig, du kannst jetzt testen."
    exit 0
  fi
  sleep 5
done

echo "Kein Login nach 15 Minuten, letzte Logs:" >&2
docker compose logs --no-log-prefix --tail 30 bot >&2
exit 1

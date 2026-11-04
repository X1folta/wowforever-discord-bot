#!/usr/bin/env bash
# Spielt einen vollen Dump ein und ERSETZT dabei alle Daten. Nur für den ersten Umzug gedacht.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1

file=${1:?Aufruf: scripts/db_restore.sh backups/wowbot-voll-....dump --ersetzen}
if [ "${2:-}" != "--ersetzen" ]; then
  echo "Das ersetzt alle Daten dieser Datenbank, auch Antworten, Meldungen und Fakten." >&2
  echo "Zum Bestätigen hinten --ersetzen anhängen." >&2
  exit 1
fi
db=${DB_NAME:-wowbot}

docker compose up -d --wait db
# Der Bot darf während des Einspielens nicht schreiben. Das Testen auf einer Kopie braucht das nicht.
if [ "$db" = "wowbot" ]; then
  docker compose stop bot
fi
docker compose cp "$file" db:/tmp/restore.dump
# Rechte kommen nicht mit, der Bot legt Rolle und Rechte beim Start selbst an.
docker compose exec -T db pg_restore -U wowbot -d "$db" --clean --if-exists --no-owner --no-privileges \
  --single-transaction --exit-on-error /tmp/restore.dump
docker compose exec -T db rm /tmp/restore.dump
echo "Eingespielt. Danach scripts/deploy.sh ausführen, das startet den Bot wieder."

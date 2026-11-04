#!/usr/bin/env bash
# Sichert die Datenbank nach backups/. Modi: voll, wissen (Spieldaten), nutzer (Antworten, Meldungen, Fakten).
set -euo pipefail
cd "$(dirname "$0")/.."
# Git Bash würde Container-Pfade sonst in Windows-Pfade umschreiben.
export MSYS_NO_PATHCONV=1

mode=${1:-voll}
db=${DB_NAME:-wowbot}
case "$mode" in
  voll) args=() ;;
  wissen) args=(--data-only -t entities -t chunks -t wiki_links -t zones -t areas) ;;
  nutzer) args=(--data-only -t answers -t feedback -t reports -t report_votes -t confirmed_facts) ;;
  *) echo "Unbekannter Modus: $mode (voll, wissen, nutzer)" >&2; exit 1 ;;
esac

name="wowbot-$mode-$(date +%Y%m%d-%H%M%S).dump"
mkdir -p backups
docker compose exec -T db pg_dump -U wowbot -d "$db" -Fc -f "/tmp/$name" "${args[@]}"
docker compose cp "db:/tmp/$name" "backups/$name"
docker compose exec -T db rm "/tmp/$name"
echo "backups/$name"

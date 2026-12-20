#!/usr/bin/env bash
# Sichert die Datenbank nach backups/. Modi: voll, wissen (Spieldaten), graph (Wissensgraph, Fraktionen und
# Client-Tabellen, ADR-037),
# nutzer (Antworten, Meldungen, Fakten).
set -euo pipefail
cd "$(dirname "$0")/.."
# Git Bash würde Container-Pfade sonst in Windows-Pfade umschreiben.
export MSYS_NO_PATHCONV=1

mode=${1:-voll}
# Gleiche Liste wie GRAPH_TABLES in graph_update.py, ein Test prüft das.
graph_tables=(public.kg_nodes public.kg_edges public.kg_skipped public.client_faction_templates public.client_factions public.client_items public.client_names public.client_recipes public.client_recipe_reagents public.client_mounts public.client_maps)
case "$mode" in
  voll) args=() ;;
  # source_versions nennt dem Bot auf dem Server die Modellrevision der Vektoren (ADR-039).
  wissen) args=(--data-only -t entities -t chunks -t wiki_links -t zones -t areas -t source_versions) ;;
  # Mit Schema qualifiziert, weil bot_read gleichnamige Views hat. Die Tabellen legt schema.sql an.
  graph) args=(--data-only); for table in "${graph_tables[@]}"; do args+=(-t "$table"); done ;;
  nutzer) args=(--data-only -t answers -t feedback -t reports -t report_votes -t confirmed_facts) ;;
  *) echo "Unbekannter Modus: $mode (voll, wissen, graph, nutzer)" >&2; exit 1 ;;
esac

name="wowbot-$mode-$(date +%Y%m%d-%H%M%S).dump"
mkdir -p backups
# Rolle und Datenbank aus der Umgebung des db-Containers, DB_NAME wählt eine andere Datenbank.
docker compose exec -T -e DB_NAME="${DB_NAME:-}" db sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "${DB_NAME:-$POSTGRES_DB}" -Fc -f "$0" "$@"' "/tmp/$name" "${args[@]}"
docker compose cp "db:/tmp/$name" "backups/$name"
docker compose exec -T db rm "/tmp/$name"
echo "backups/$name"

# Manifest mit den Quellversionen aus source_versions und dem Hash des Dumps, siehe ADR-032.
manifest="backups/${name%.dump}.manifest.json"
sha=$(sha256sum "backups/$name" | cut -d' ' -f1)
docker compose exec -T -e DB_NAME="${DB_NAME:-}" db sh -c \
  'psql -U "$POSTGRES_USER" -d "${DB_NAME:-$POSTGRES_DB}" -tA -v ON_ERROR_STOP=1 -v dump="$0" -v sha="$1"' \
  "$name" "$sha" > "$manifest" <<'SQL'
SELECT jsonb_pretty(dump_manifest(:'dump', :'sha'));
SQL
echo "$manifest"

if [ "$mode" = graph ]; then
  # Zum Vergleich mit der Ausgabe von db_update_graph.sh auf dem Server.
  docker compose exec -T -e DB_NAME="${DB_NAME:-}" db sh -c 'psql -U "$POSTGRES_USER" -d "${DB_NAME:-$POSTGRES_DB}"' \
    < scripts/graph_counts.sql
fi

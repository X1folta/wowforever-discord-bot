#!/usr/bin/env bash
# Spielt einen lokal gebauten Graph-Dump in die Schattentabellen kg_next ein und prüft ihn (ADR-032, ADR-034).
# Der laufende Graph bleibt unberührt, bis ein Admin im Discord freigibt. Antworten, Meldungen und Fakten auch.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1

file=${1:?Aufruf: scripts/db_update_graph.sh wowbot-graph-....dump}
manifest="${file%.dump}.manifest.json"
if [ ! -f "$manifest" ]; then
  echo "Manifest $manifest fehlt, es entsteht mit scripts/db_dump.sh graph." >&2
  exit 1
fi
# Gleiche Liste wie GRAPH_TABLES in graph_update.py, ein Test prüft das.
tables="public.kg_nodes public.kg_edges public.kg_skipped public.client_faction_templates public.client_factions public.client_items public.client_names public.client_recipes public.client_recipe_reagents public.client_mounts public.client_maps"
name=$(basename "$file")
sha=$(sha256sum "$file" | cut -d' ' -f1)
# Mit dem gebauten Image, der laufende Bot muss dafür nicht neu starten. DB_NAME gilt auch hier.
update() {
  docker compose run --rm --no-deps -T -e DB_NAME="${DB_NAME:-}" bot python -m wowbot.graph_update "$@"
}

# Prüft Manifest und SHA-256, sperrt gegen parallele Läufe und legt kg_next leer an.
run=$(update start "$name" "$sha" < "$manifest")
trap 'update fail "$run" "Einspielen in kg_next fehlgeschlagen, siehe Ausgabe von db_update_graph.sh" || true' ERR

docker compose cp "$file" db:/tmp/graph.dump
# Schützt davor, versehentlich einen anderen Dump einzuspielen.
contained=$(docker compose exec -T db pg_restore -l /tmp/graph.dump | awk '$4 == "TABLE" && $5 == "DATA" { print $6 "." $7 }')
for table in $contained; do
  case " $tables " in
    *" $table "*) ;;
    *) docker compose exec -T db rm /tmp/graph.dump
       echo "Der Dump enthält $table, abgebrochen." >&2
       false ;;
  esac
done

# Nur die COPY-Kopfzeilen zeigen auf kg_next, Datenzeilen bleiben unverändert. Eine Transaktion, pipefail
# meldet auch einen Fehler von pg_restore. Das awk-Programm kommt als Variable, das spart Quoting.
to_next='!data && /^COPY public\./ { sub(/^COPY public\./, "COPY kg_next."); data = 1; print; next }
data && $0 == "\\." { data = 0 }
{ print }'
docker compose exec -T -e DB_NAME="${DB_NAME:-}" -e TO_NEXT="$to_next" db bash -c '
  set -euo pipefail
  db="${DB_NAME:-$POSTGRES_DB}"
  pg_restore -f - /tmp/graph.dump | awk "$TO_NEXT" \
    | psql -U "$POSTGRES_USER" -d "$db" --single-transaction -v ON_ERROR_STOP=1 -q -o /dev/null
  psql -U "$POSTGRES_USER" -d "$db" -v ON_ERROR_STOP=1 -q -c "ANALYZE kg_next.kg_nodes, kg_next.kg_edges"'
docker compose exec -T db rm /tmp/graph.dump
trap - ERR

# Faktknoten aus confirmed_facts, Vergleich mit dem laufenden Graphen, Drift. Danach wartet der Lauf.
# Ist eine Pflichttabelle leer, steht der Lauf auf failed und das Skript endet mit Fehler.
update check "$run"
echo "Lauf $run ist eingespielt. Der Bot meldet ihn mit Goldset im Admin-Kanal, freigeben dort per Knopf."

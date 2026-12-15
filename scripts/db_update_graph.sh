#!/usr/bin/env bash
# Tauscht nur Wissensgraph und Fraktionstabellen aus. Antworten, Meldungen, Fakten und Spieldaten bleiben unberührt.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1

file=${1:?Aufruf: scripts/db_update_graph.sh wowbot-graph-....dump}
tables="public.kg_nodes public.kg_edges public.kg_skipped public.client_faction_templates public.client_factions"
# Rolle und Datenbank aus der Umgebung des db-Containers, DB_NAME wählt eine andere Datenbank.
psql_db() {
  docker compose exec -T -e DB_NAME="${DB_NAME:-}" db sh -c 'psql -U "$POSTGRES_USER" -d "${DB_NAME:-$POSTGRES_DB}" "$@"' psql "$@"
}

# Der Dump enthält nur Daten, die Tabellen legt schema.sql an (Bot-Start oder Schema-Befehl in DEPLOY.md).
missing=$(psql_db -tA -v tables="$tables" <<'SQL'
SELECT string_agg(t, ' ') FROM unnest(string_to_array(:'tables', ' ')) AS t WHERE to_regclass(t) IS NULL;
SQL
)
if [ -n "$missing" ]; then
  echo "Tabellen fehlen, zuerst das Schema einspielen (DEPLOY.md): $missing" >&2
  exit 1
fi

docker compose cp "$file" db:/tmp/graph.dump
# Schützt davor, versehentlich einen anderen Dump einzuspielen.
contained=$(docker compose exec -T db pg_restore -l /tmp/graph.dump | awk '$4 == "TABLE" && $5 == "DATA" { print $6 "." $7 }')
for table in $contained; do
  case " $tables " in
    *" $table "*) ;;
    *) docker compose exec -T db rm /tmp/graph.dump
       echo "Der Dump enthält $table, abgebrochen." >&2
       exit 1 ;;
  esac
done

# Leeren und Einspielen in einer Transaktion: Ein Fehler lässt den alten Stand stehen, der Bot sieht nie
# leere Tabellen. Ohne TRUNCATE scheitert COPY an den Primärschlüsseln, --clean geht nicht mit --data-only.
docker compose exec -T -e DB_NAME="${DB_NAME:-}" -e TRUNCATE_LIST="${tables// /, }" db sh -c '{
  echo "TRUNCATE $TRUNCATE_LIST;"
  pg_restore -f - /tmp/graph.dump
} | psql -U "$POSTGRES_USER" -d "${DB_NAME:-$POSTGRES_DB}" --single-transaction -v ON_ERROR_STOP=1 -q'
docker compose exec -T db rm /tmp/graph.dump
echo "Wissensgraph ausgetauscht."

# Wie bei den Spieldaten: Statistiken und Hint-Bits vor der ersten Bot-Abfrage setzen, ausserhalb der Transaktion.
start=$SECONDS
psql_db -v ON_ERROR_STOP=1 -q -c "VACUUM (ANALYZE) ${tables// /, };"
echo "VACUUM (ANALYZE) in $((SECONDS - start)) s."
echo "Zeilen, zum Vergleich mit der Ausgabe von db_dump.sh graph:"
psql_db < scripts/graph_counts.sql

#!/usr/bin/env bash
# Tauscht nur die Spieldaten aus. Antworten, Feedback, Meldungen und Fakten bleiben unberührt.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1

file=${1:?Aufruf: scripts/db_update_knowledge.sh backups/wowbot-wissen-....dump}
# chunks leert TRUNCATE über den Fremdschlüssel auf entities mit.
# source_versions kommt mit, der Bot vergleicht daraus die Modellrevision (ADR-039).
tables="public.entities public.chunks public.wiki_links public.zones public.areas public.source_versions"
# Rolle und Datenbank aus der Umgebung des db-Containers, DB_NAME wählt eine andere Datenbank.
psql_db() {
  docker compose exec -T -e DB_NAME="${DB_NAME:-}" db sh -c 'psql -U "$POSTGRES_USER" -d "${DB_NAME:-$POSTGRES_DB}" "$@"' psql "$@"
}

docker compose cp "$file" db:/tmp/knowledge.dump
# Alles in einer Transaktion, ein Fehler lässt den alten Stand stehen. Der Index wird am Stück neu
# gebaut, einzelnes Einfügen wäre viel langsamer. Bis zum Ende warten Bot-Anfragen auf die Sperre.
docker compose exec -T -e DB_NAME="${DB_NAME:-}" db sh -c '{
  echo "DROP INDEX IF EXISTS chunks_embedding;"
  echo "TRUNCATE entities, wiki_links, zones, areas, source_versions CASCADE;"
  pg_restore -f - /tmp/knowledge.dump
  # Der Dump leert den search_path, deshalb stehen hier volle Namen.
  echo "CREATE INDEX chunks_embedding ON public.chunks USING hnsw (embedding public.vector_cosine_ops);"
} | psql -U "$POSTGRES_USER" -d "${DB_NAME:-$POSTGRES_DB}" --single-transaction -v ON_ERROR_STOP=1 -q'
docker compose exec -T db rm /tmp/knowledge.dump
echo "Spieldaten ausgetauscht."

# Statistiken, Hint-Bits und Sichtbarkeitskarte vor der ersten Bot-Abfrage setzen, sonst trifft sie
# kalte, ungeprüfte Seiten. VACUUM geht nicht in einer Transaktion, deshalb ein eigener Aufruf.
start=$SECONDS
psql_db -v ON_ERROR_STOP=1 -q -c "VACUUM (ANALYZE) ${tables// /, };"
echo "VACUUM (ANALYZE) in $((SECONDS - start)) s."

#!/usr/bin/env bash
# Tauscht nur die Spieldaten aus. Antworten, Feedback, Meldungen und Fakten bleiben unberührt.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1

file=${1:?Aufruf: scripts/db_update_knowledge.sh backups/wowbot-wissen-....dump}
db=${DB_NAME:-wowbot}

docker compose cp "$file" db:/tmp/knowledge.dump
# Alles in einer Transaktion, ein Fehler lässt den alten Stand stehen. Der Index wird am Stück neu
# gebaut, einzelnes Einfügen wäre viel langsamer. Bis zum Ende warten Bot-Anfragen auf die Sperre.
docker compose exec -T db sh -c "{
  echo 'DROP INDEX IF EXISTS chunks_embedding;'
  echo 'TRUNCATE entities, wiki_links, zones, areas CASCADE;'
  pg_restore -f - /tmp/knowledge.dump
  # Der Dump leert den search_path, deshalb stehen hier volle Namen.
  echo 'CREATE INDEX chunks_embedding ON public.chunks USING hnsw (embedding public.vector_cosine_ops);'
} | psql -U wowbot -d '$db' --single-transaction -v ON_ERROR_STOP=1 -q"
docker compose exec -T db rm /tmp/knowledge.dump
echo "Spieldaten ausgetauscht."

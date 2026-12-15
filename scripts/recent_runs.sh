#!/usr/bin/env bash
# Zeigt die letzten N Fragen mit Route, Graph-Muster und jedem SQL samt Zeilenzahl. Liest nur.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1

n=${1:-10}
[[ "$n" =~ ^[0-9]+$ ]] || { echo "Aufruf: scripts/recent_runs.sh [Anzahl]" >&2; exit 1; }
# Rolle und Datenbank aus der Umgebung des db-Containers, DB_NAME wählt eine andere Datenbank.
docker compose exec -T -e DB_NAME="${DB_NAME:-}" db sh -c \
  'psql -U "$POSTGRES_USER" -d "${DB_NAME:-$POSTGRES_DB}" -X -x -v ON_ERROR_STOP=1 -v n="$1"' psql "$n" <<'SQL'
SET default_transaction_read_only = on;
SELECT r.id, r.created_at, r.status, r.cost_usd,
       coalesce(r.trace->>'question', r.action->>'question') AS question,
       r.trace->>'route' AS route,
       r.trace->'graph'->'query'->>'pattern' AS graph_pattern,
       r.trace->'graph'->'query' AS graph_params,
       r.trace->'graph'->>'status' AS graph_status,
       (SELECT string_agg(coalesce(a->>'rows' || ' Zeilen', a->>'error' || ': ' || (a->>'detail'))
                          || E'\n' || (a->>'sql'), E'\n\n' ORDER BY ord)
        FROM jsonb_array_elements(coalesce(r.trace->'sql', '[]')) WITH ORDINALITY AS t(a, ord)) AS sql,
       left(r.result, 300) AS answer
FROM agent_runs r
WHERE r.kind = 'question'
ORDER BY r.id DESC
LIMIT :n;
SQL

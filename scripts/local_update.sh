#!/usr/bin/env bash
# Lokaler Gesamtlauf für ein Graph-Update (ADR-032): QuestieDB holen und exportieren, Ingest mit Embeddings,
# Client- und CMaNGOS-Daten, Graph, dann die Dumps wissen und graph mit Manifest. Wiki-Schritte laufen getrennt.
# Aufruf: scripts/local_update.sh [questiedb_dir], ohne Argument gilt QUESTIEDB_DIR aus der .env.
set -euo pipefail
# Ein relatives Argument gilt ab dem Aufrufort, deshalb vor dem Wechsel in den Projektordner.
if [ -n "${1:-}" ]; then questiedb=$(cd "$1" && pwd); fi
cd "$(dirname "$0")/.."
if [ -z "${questiedb:-}" ]; then
  # Nur diese Zeile lesen, die .env nicht sourcen, sie enthält Zugangsdaten.
  dir=$(grep -s '^QUESTIEDB_DIR=' .env | tail -n 1 | cut -d= -f2- | tr -d '\r"' || true)
  if [ -z "$dir" ]; then
    echo "QuestieDB fehlt: Pfad als Argument angeben oder QUESTIEDB_DIR in .env setzen." >&2
    exit 1
  fi
  questiedb=$(cd "$dir" && pwd)
fi

if [ -n "${PYTHON:-}" ]; then python=$PYTHON
elif [ -x .venv/Scripts/python.exe ]; then python=.venv/Scripts/python.exe
else python=.venv/bin/python
fi

# CMaNGOS bleibt auf dem festen Commit aus cmangos_loot.COMMIT, der Graph liest den Dump von hier.
cmangos=$("$python" -c "from wowbot.ingest.cmangos_loot import DUMP_NAME; print(DUMP_NAME)")
if [ ! -f "data/cmangos/$cmangos" ]; then
  echo "data/cmangos/$cmangos fehlt, siehe README (Ingest, Schritt 11)." >&2
  exit 1
fi

step() {
  echo "== $*"
  "$python" -m "$@"
}

git -C "$questiedb" pull --ff-only
bash scripts/export_questiedb.sh "$questiedb"
step wowbot.ingest.run data/questiedb/forever
step wowbot.ingest.facts data/questiedb/forever
# Gebiete vor den Drops, cmangos_loot liest ihre Namen.
step wowbot.ingest.areas
step wowbot.ingest.client_world
step wowbot.ingest.client_items
step wowbot.ingest.client_factions
step wowbot.ingest.cmangos_world
step wowbot.ingest.cmangos_loot
step wowbot.ingest.graph

bash scripts/db_dump.sh wissen
bash scripts/db_dump.sh graph

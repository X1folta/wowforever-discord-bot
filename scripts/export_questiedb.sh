#!/usr/bin/env bash
# Exportiert Forever-Daten aus einer QuestieDB-Kopie nach data/questiedb/forever.
# Aufruf: scripts/export_questiedb.sh <questiedb_dir> [--include-wowhead]
set -euo pipefail

# Docker unter Windows braucht Windows-Pfade, pwd -W gibt es nur in Git Bash.
abs_path() {
  (cd "$1" && { pwd -W 2>/dev/null || pwd; })
}

source_dir=$(abs_path "$1")
repo_dir=$(abs_path "$(dirname "$0")/..")
out_dir="$repo_dir/data/questiedb/forever"
commit=$(git -C "$source_dir" rev-parse HEAD)

mkdir -p "$out_dir"
docker build -q -t wowbot-lua51 -f "$repo_dir/docker/lua51.Dockerfile" "$repo_dir/docker" >/dev/null

# Root nur fürs Schreiben in den Mount, ohne Capabilities, Netzwerk und Schreibzugriff auf die Quelle.
MSYS_NO_PATHCONV=1 docker run --rm --network none --read-only --tmpfs /tmp \
  --cap-drop ALL --security-opt no-new-privileges --memory 4g \
  -v "$source_dir:/repo:ro" \
  -v "$repo_dir/src/wowbot/ingest/sources:/tool:ro" \
  -v "$out_dir:/out" \
  -w /repo wowbot-lua51 lua /tool/questiedb_export.lua /out "$commit" "${2:-}"

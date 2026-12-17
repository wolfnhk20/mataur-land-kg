#!/usr/bin/env bash
# Run the full Heuro pipeline end-to-end (fetch -> normalize -> load -> export -> answers).
# Steps 01-04 fetch remote data (network required; raw responses are saved under data/raw).
# Step 06 needs the PostgreSQL/PostGIS database named by PGDATABASE (default: heuro) to exist.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ -x ".venv/bin/python" ]; then
  PY=".venv/bin/python"
elif [ -x ".venv/Scripts/python.exe" ]; then
  PY=".venv/Scripts/python.exe"
else
  PY="python3"
fi

for step in \
  01_fetch_nasa_power.py \
  02_fetch_osm.py \
  03_fetch_gibs.py \
  04_probe_portals.py \
  05_normalize.py \
  06_load_db.py \
  07_export_graph.py \
  08_answer_questions.py
do
  echo "=== $step ==="
  "$PY" "scripts/$step"
done

echo "=== unit tests ==="
"$PY" -m unittest discover -s tests -v

echo "Pipeline finished. See outputs/answers.md and outputs/kg_parcel_798.png."

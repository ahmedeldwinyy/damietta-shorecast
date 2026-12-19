#!/usr/bin/env bash
# Rebuild everything. Uses the cached raw responses unless --refresh is passed.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=src
REFRESH="${1:-}"

if [ "$REFRESH" = "--refresh" ]; then
  echo "== collect (refreshing cache)"
  python3 -m shorecast collect --refresh
elif [ ! -f data/raw/manifest.json ]; then
  echo "== collect (cold cache)"
  python3 -m shorecast collect
else
  echo "== collect (cache present, nothing to download)"
fi

echo "== build"
python3 -m shorecast build
echo "== validate"
python3 -m shorecast validate
echo "== report"
python3 -m shorecast report
echo "== charts"
python3 -m shorecast charts
echo "== tests"
python3 -m pytest -q
echo
echo "done: REPORT.md, results/*.png, db/shorecast.sqlite"

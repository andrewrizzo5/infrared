#!/bin/sh
# Collect whatever is due, then publish it if this folder is connected to GitHub.
cd "$(dirname "$0")" || exit 1
mkdir "${TMPDIR:-/tmp}/sneaker-index.lock" 2>/dev/null || { echo "Another update is running."; exit 0; }
trap 'rmdir "${TMPDIR:-/tmp}/sneaker-index.lock"' EXIT INT TERM
echo "== $(date)"
python3 -u collector/collect.py --minutes 170
git remote get-url origin >/dev/null 2>&1 || { echo "Not connected to GitHub yet, so nothing was published."; exit 0; }
git add data site/data
git diff --cached --quiet || git commit -q -m "Update search data"
git push -q

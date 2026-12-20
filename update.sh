#!/bin/sh
# Collect whatever is due right now, then publish it if this folder is connected to GitHub.
cd "$(dirname "$0")" || exit 1
. ./lock.sh
echo "== $(date)"
python3 -u collector/collect.py --minutes 170
publish

#!/bin/bash
# Collect overnight, then publish everything together so the site is fresh by 8:00 AM.
# auto-update.sh starts this every evening. Google only answers so many requests in a row, so it works in rounds.
# Collecting stops an hour early, which leaves room for a slow last request and for retrying the upload.
cd "$(dirname "$0")" || exit 1
. ./lock.sh
LATER="30d,rising,scan,US,12m,CA,GB,AU,FR,DE,IT,ES,JP,BR,MX,PH,IN,NL,ZA"
at() { date -j -f "%Y-%m-%d %H:%M:%S" "$(date $1 +%Y-%m-%d) ${FINISH:-07:00}:00" +%s; }
end=$(at); [ "$(date +%s)" -lt "$end" ] || end=$(at -v+1d)
midnight=${MIDNIGHT:-$(date -j -f "%Y-%m-%d %H:%M:%S" "$(date -r "$end" +%Y-%m-%d) 00:00:00" +%s)}
echo "== $(date): collecting until $(date -r "$end")"
# Wait by the clock, because a plain long sleep stands still while the Mac sleeps.
wait_until() { while [ "$(date +%s)" -lt "$1" ]; do sleep "${TICK:-20}"; done; }
while now=$(date +%s); [ "$now" -lt "$end" ]; do
  # The 24-hour and 7-day charts wait until midnight, so they are as recent as possible in the morning.
  # From then on they go first, so a round begun in the evening has to stop at midnight.
  if [ "$now" -lt "$midnight" ]; then jobs=$LATER; until=$midnight; else jobs="7d,$LATER"; until=$end; fi
  left=$(( (until - now + 59) / 60 ))
  ${COLLECT:-python3 -u collector/collect.py} --only "$jobs" --minutes "$left"; code=$?
  rest=${REST:-900}; [ $code = 3 ] && rest=${REST:-5400}   # Google said stop: leave it alone for 90 minutes
  next=$(( $(date +%s) + rest ))
  [ $code = 3 ] || [ "$now" -ge "$midnight" ] || [ "$next" -lt "$midnight" ] || next=$midnight
  [ "$next" -lt "$end" ] || next=$end
  wait_until "$next"
done
publish

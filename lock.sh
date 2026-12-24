# Shared by update.sh and nightly.sh: only one of them may run at a time.
lock="${TMPDIR:-/tmp}/sneaker-index.lock"
if ! mkdir "$lock" 2>/dev/null; then
  # A lock left behind by a crash or restart must not stop updates for good.
  if [ -f "$lock/pid" ] && kill -0 "$(cat "$lock/pid")" 2>/dev/null; then echo "Another update is running."; exit 0; fi
  rm -f "$lock/pid"
fi
echo $$ > "$lock/pid"
trap 'rm -f "$lock/pid"; rmdir "$lock"' EXIT
trap 'exit 1' INT TERM

# An upload can hang even after it has gone through, so it gets two minutes. Trying again is harmless.
push() {
  git -c http.lowSpeedLimit=1 -c http.lowSpeedTime=60 push -q &
  job=$!; limit=$(( $(date +%s) + ${PUSH_LIMIT:-120} ))
  while kill -0 "$job" 2>/dev/null; do
    [ "$(date +%s)" -lt "$limit" ] || { echo "The upload hung, trying again."; kill "$job"; break; }
    sleep 1
  done
  wait "$job"
}

publish() {
  git remote get-url origin >/dev/null 2>&1 || { echo "Not connected to GitHub yet, so nothing was published."; return 0; }
  git add data site/data
  git diff --cached --quiet || git commit -q -m "Update search data"
  for try in 1 2 3 4 5 6; do  # the connection may be down for a moment
    push && { echo "Published $(date)"; return 0; }
    sleep "${PUSH_WAIT:-30}"
  done
  echo "Could not publish. The next run tries again."; return 1
}

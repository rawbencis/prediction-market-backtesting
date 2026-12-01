#!/bin/bash
# R3T holdout (frozen/R3T_pick.json). Run ONCE, on or after 2026-12-14, outside 00:12-01:10 UTC. Does not touch ~/rd3-res.
set -eu
[[ "$(date -u +%F)" < "2026-12-14" ]] && { echo "not before 2026-12-14"; exit 1; }
cd "$(dirname "$0")/.."
CAP="systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19"; PY=~/shadow-venv/bin/python
DAYS=(); d=2026-11-30; today=$(date -u +%F)
while [ ${#DAYS[@]} -lt 14 ] && [[ "$d" < "$today" ]]; do
  h=$(ls ~/shadow-rec/$d/pm-*.bin 2>/dev/null | wc -l)
  if [ "$h" -ge 23 ]; then DAYS+=("$d"); else echo "skip $d: $h pm hours"; fi
  d=$(date -u -d "$d + 1 day" +%F)
done
[ ${#DAYS[@]} -lt 14 ] && { echo "only ${#DAYS[@]} fully recorded days: wait"; exit 2; }
for D in "${DAYS[@]}"; do
  [ "$(free -m | awk '/Mem/{print $7}')" -lt 800 ] && { echo "low memory before $D: stop"; exit 3; }
  [ -f ~/r3t-out/r3t-$D.csv ] || PYTHONPATH=$PWD PYTHONDONTWRITEBYTECODE=1 $CAP $PY r3t/rd3_eval.py --day $D
done
IFS=,; $CAP $PY r3t/p3_report.py --days "${DAYS[*]}" --pick frozen/R3T_pick.json --out ~/r3t-out/holdout.md

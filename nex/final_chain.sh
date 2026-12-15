#!/bin/bash
# Final reads on 2026-12-15 hours (C11 forward read, R3TN second part). One job at a time, each under the cap.
cd /home/ubuntu/overnight-1214 || exit 1
PY=~/shadow-venv/bin/python
CAP="systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19"
export PYTHONDONTWRITEBYTECODE=1
L=cache/final.log
say() { echo "$(date -u +%H:%M:%S) $*" >> $L; }
say "start | $(free -m | awk 'NR==2{print $7}') MB avail | load $(cut -d' ' -f1 /proc/loadavg) | $(df -h ~ | awk 'END{print $4}') free"
$PY nex/winners.py --days 2026-12-15..2026-12-15 >> $L 2>&1; say "winners rc=$?"
$CAP $PY nex/decay_all.py --days 2026-12-15..2026-12-15 --out cache/decay11 >> $L 2>&1; say "decay11 rc=$?"
$CAP $PY nex/c3b_maker.py --days 2026-12-15..2026-12-15 --assets xrp --tfs 5 --imp 1 --out cache/c11c >> $L 2>&1; say "c11c rc=$?"
nex/r3tn_hours.sh 2026-12-15 00 "$1" >> $L 2>&1; say "r3tn rc=$?"
say "FINAL-END"

#!/bin/bash
# Heavy jobs of the 12-14 overnight, strictly one at a time, not before 01:10 UTC. Run inside tmux -L research.
cd ~/overnight-1214 || exit 1
CAP="systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19"; PY=~/shadow-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1
L=cache/chain.log
say() { echo "$(date -u +%T) $*" >> $L; }
gate() { while [ "$(free -m | awk '/Mem/{print $7}')" -lt 650 ]; do say "low memory, waiting"; sleep 30; done; say "start $* | avail $(free -m | awk '/Mem/{print $7}') MB load $(cut -d' ' -f1 /proc/loadavg) free $(df -BG --output=avail ~ | tail -1)"; }
while [ "$(date -u +%H%M)" -ge 0012 ] && [ "$(date -u +%H%M)" -lt 0110 ]; do sleep 15; done
P0_END=$(( $(date -u +%s) + 1800 ))
# ---- Part 0: R3T holdout, the 10 fully recorded legacy days inside 11-30..12-13
DAYS="2026-11-30 2026-12-01 2026-12-02 2026-12-03 2026-12-09 2026-12-10 2026-12-11 2026-12-12 2026-12-13"
for D in $DAYS; do
  gate "r3t $D"
  [ "$(date -u +%s)" -gt "$P0_END" ] && { say "PART0 over its 30 min cap: chain stops"; exit 4; }
  if [ ! -f ~/r3t-out/r3t-$D.csv ]; then
    systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19 $PY nex/r3t_run.py $D >> cache/r3t.log 2>&1; rc=$?
    if [ $rc -eq 137 ]; then say "r3t $D killed at the 800M cap: day left out"; echo $D >> cache/r3t_skipped.txt
    elif [ $rc -ne 0 ]; then say "r3t $D FAILED rc=$rc: chain stops (no later job may run before Part 0)"; exit 3; fi
  fi
done
gate "r3t report"
HAVE=$(for D in $DAYS; do [ -f ~/r3t-out/r3t-$D.csv ] && echo -n "$D,"; done); HAVE=${HAVE%,}
say "r3t days evaluated: $HAVE"
$CAP $PY ~/rd3-tail/r3t/p3_report.py --days "$HAVE" --pick ~/rd3-tail/frozen/R3T_pick.json --out ~/r3t-out/holdout.md > cache/r3t_holdout.txt 2>&1 || { say "r3t report FAILED: chain stops"; exit 3; }
say "PART0 DONE"
gate c3b;     $CAP $PY nex/c3b_maker.py --days 2026-12-14..2026-12-14 --assets eth,sol,xrp,doge >> cache/chain.out 2>&1
gate c3bbtc;  $CAP $PY nex/c3b_maker.py --days 2026-12-14..2026-12-14 --assets btc --hours 09,13,17,21 --tag -btc >> cache/chain.out 2>&1
say "C3B DONE"
gate decay;   $CAP $PY nex/decay_all.py --days 2026-12-09..2026-12-13 >> cache/chain.out 2>&1
gate prints;  $CAP $PY nex/prints.py --days 2026-12-09..2026-12-13 >> cache/chain.out 2>&1
say "DECAY PRINTS DONE"
gate scan;    $CAP $PY nex/scan.py --days 2026-12-09..2026-12-14 >> cache/chain.out 2>&1
say "SCAN DONE"
gate takers;  $CAP $PY nex/takers.py wallets --days 2026-12-09..2026-12-14 >> cache/chain.out 2>&1
gate fast;    $CAP $PY nex/takers.py fast --days 2026-12-11..2026-12-11 >> cache/chain.out 2>&1
gate fast2;   $CAP $PY nex/takers.py fast --days 2026-12-14..2026-12-14 >> cache/chain.out 2>&1
say "TAKERS DONE"
gate c3bleg;  $CAP $PY nex/c3b_maker.py --days 2026-12-11..2026-12-11 --assets eth,sol,xrp,doge --tag -legacy >> cache/chain.out 2>&1
gate c2leg;   $CAP $PY nex/c2_pm_signal.py --days 2026-12-10..2026-12-11 --out cache/c2_legacy.csv > cache/c2_legacy.txt 2>&1
say "CHAIN DONE"

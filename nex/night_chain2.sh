#!/bin/bash
# Second chain of the 12-14 overnight: starts when the first chain has finished; one capped job at a time.
cd ~/overnight-1214 || exit 1
CAP="systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19"; PY=~/shadow-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1
L=cache/chain.log
say() { echo "$(date -u +%T) $*" >> $L; }
gate() { while [ "$(free -m | awk '/Mem/{print $7}')" -lt 650 ]; do say "low memory, waiting"; sleep 30; done; [ "$(df -BG --output=avail ~ | tail -1 | tr -dc 0-9)" -lt 13 ] && { say "disk below 13G: stop"; exit 5; }; say "start $* | avail $(free -m | awk '/Mem/{print $7}') MB load $(cut -d' ' -f1 /proc/loadavg) free $(df -BG --output=avail ~ | tail -1)"; }
until grep -q "CHAIN DONE" $L; do sleep 20; done
gate scan14;  $CAP $PY nex/scan.py --days 2026-12-14..2026-12-14 >> cache/chain.out 2>&1 || say "scan14 FAILED rc=$?"
gate winners; $PY nex/winners.py --days 2026-12-14..2026-12-15 >> cache/chain.out 2>&1
gate c7;      $CAP $PY nex/c7_sigmaker.py --days 2026-12-13..2026-12-15 >> cache/chain.out 2>&1
say "C7 DONE"
gate c3bbtc;  $CAP $PY nex/c3b_maker.py --days 2026-12-14..2026-12-14 --assets btc --hours 09,13,17,21 --tag=-btc >> cache/chain.out 2>&1
gate scan15;  $CAP $PY nex/scan.py --days 2026-12-15..2026-12-15 >> cache/chain.out 2>&1
gate decay15; $CAP $PY nex/decay_all.py --days 2026-12-15..2026-12-15 >> cache/chain.out 2>&1
gate print15; $CAP $PY nex/prints.py --days 2026-12-15..2026-12-15 >> cache/chain.out 2>&1
gate tak15;   $CAP $PY nex/takers.py wallets --days 2026-12-15..2026-12-15 >> cache/chain.out 2>&1
gate fast15;  $CAP $PY nex/takers.py fast --days 2026-12-15..2026-12-15 >> cache/chain.out 2>&1
gate c2;      $CAP $PY nex/c2_pm_signal.py --days 2026-12-14..2026-12-15 --out cache/c2_all.csv > cache/c2_all.txt 2>&1
gate c5;      $CAP $PY nex/c5_final.py --days 2026-12-14..2026-12-15 --out cache/c5_all.csv > cache/c5_all.txt 2>&1
gate c3b15;   $CAP $PY nex/c3b_maker.py --days 2026-12-15..2026-12-15 --assets eth >> cache/chain.out 2>&1
gate c3c;     $CAP $PY nex/c3b_maker.py --days 2026-12-14..2026-12-14 --assets eth,sol,xrp,doge --imp 1 >> cache/chain.out 2>&1 || say "c3c FAILED rc=$?"
say "CHAIN2 DONE"

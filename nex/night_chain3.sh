#!/bin/bash
# Third chain: after chain 2. Wallet census for the remaining days; per-signal rows with the match-time ask (C8).
cd ~/overnight-1214 || exit 1
CAP="systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19"; PY=~/shadow-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1
L=cache/chain.log
say() { echo "$(date -u +%T) $*" >> $L; }
gate() { while [ "$(free -m | awk '/Mem/{print $7}')" -lt 650 ]; do say "low memory, waiting"; sleep 30; done; [ "$(df -BG --output=avail ~ | tail -1 | tr -dc 0-9)" -lt 13 ] && { say "disk below 13G: stop"; exit 5; }; say "start $* | avail $(free -m | awk '/Mem/{print $7}') MB load $(cut -d' ' -f1 /proc/loadavg) free $(df -BG --output=avail ~ | tail -1)"; }
until grep -q "CHAIN2 DONE" $L; do sleep 20; done
gate wallets; $CAP $PY nex/takers.py wallets --days 2026-12-10..2026-12-15 >> cache/chain.out 2>&1 || say "wallets FAILED rc=$?"
gate decay8;  $CAP $PY nex/decay_all.py --days 2026-12-09..2026-12-15 --out cache/decay8 >> cache/chain.out 2>&1 || say "decay8 FAILED rc=$?"
say "CHAIN3 DONE"

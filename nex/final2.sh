#!/bin/bash
# After final_chain.sh: the remaining forward reads on 2026-12-15 00:00-07:00 (C17h, C20 NEX part) and the lag scan.
cd /home/ubuntu/overnight-1214 || exit 1
PY=~/shadow-venv/bin/python
CAP="systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19"
export PYTHONDONTWRITEBYTECODE=1
L=cache/final.log
say() { echo "$(date -u +%H:%M:%S) $*" >> $L; }
$CAP $PY nex/c15_deepmaker.py --fair 1 --tf 15 --day 2026-12-15 --hours 00-06 --out cache/c17h >> $L 2>&1; say "c17h rc=$?"
$CAP $PY nex/c20_prestart.py cache/c20/nex15.csv 2026-12-15 >> $L 2>&1; say "c20 rc=$?"
$CAP $PY nex/c23_prestart_bn.py cache/c23/nex15.csv 2026-12-15 >> $L 2>&1; say "c23 rc=$?"
$CAP $PY nex/scan.py --days 2026-12-15..2026-12-15 --out cache/scan15 >> $L 2>&1; say "scan15 rc=$?"
say "FINAL2-END"

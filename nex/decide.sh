#!/bin/bash
# The deciding numbers of the 2026-12-14 overnight report, on later NEX days. Paper only, public data, one capped job at a time.
# Usage (from the worktree, inside tmux -L research):   nex/decide.sh 2026-12-15 2026-12-24
# Days must be complete. Output: cache/decide/*.txt. Nothing is written outside the worktree.
cd /home/ubuntu/overnight-1214 || exit 1
A=$1; B=$2; PY=~/shadow-venv/bin/python; O=cache/decide
CAP="systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p $O
$PY nex/winners.py --days $A..$B
$CAP $PY nex/decay_all.py --days $A..$B --out $O/sig                       # C8, C13 signal files (skips days already there)
( cd nex && $PY c8_report.py ../$O/sig > ../$O/c8.txt && $PY c13_report.py ../$O/sig > ../$O/c13.txt )
$CAP $PY nex/c3b_maker.py --days $A..$B --assets xrp --tfs 5 --imp 1 --out $O/c3c   # candidate 2 (large output: ~15 MB a day)
$CAP $PY nex/c3b_maker.py --report $O/c3c > $O/c3c.txt
d=$A; while [ "$d" \< "$B" ] || [ "$d" = "$B" ]; do nex/r3tn_hours.sh $d 00 23; d=$(date -u -d "$d + 1 day" +%F); done
$PY nex/r3tn_report.py > $O/r3tn.txt
echo "candidate 1: grep '| btc 5m | 4 | 10 ' $O/c8.txt      (bar: >= +1.0c, low > 0, >= 1,500 fills)"
echo "candidate 2: grep '| nex | xrp | 5 | no pull | 10 ' $O/c3c.txt   (bar: print-fill 1 s markout > 0 and net >= +0.5c)"
echo "candidate 3: grep ' | 8 | 10 ' $O/c8.txt ; grep '| nex | .* | 8 |' $O/c13.txt   (expect about 0; a profit that does not decay to T+30 s is outcomes)"
echo "R3T on NEX:  cat $O/r3tn.txt"

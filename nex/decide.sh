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
# Later-book reads (added 2026-12-15 05:50 UTC): far less noisy than settlement. One table per day and per hold.
d=$A; while [ "$d" \< "$B" ] || [ "$d" = "$B" ]; do
  [ -f $O/sig/sig-$d.csv ] && { $PY nex/c8_markout.py $O/sig/sig-$d.csv > $O/markout150-$d.txt; $PY nex/c8_markout.py $O/sig/sig-$d.csv 100 > $O/markout100-$d.txt; $CAP $PY nex/c8_hold100_forecast.py $O/sig/sig-$d.csv > $O/forecast100-$d.txt; }
  d=$(date -u -d "$d + 1 day" +%F)
done
$CAP $PY nex/c23_prestart_bn.py $O/c23.csv $(d=$A; while [ "$d" \< "$B" ] || [ "$d" = "$B" ]; do echo $d; d=$(date -u -d "$d + 1 day" +%F); done)
$PY nex/c23_prestart_bn.py --report $O/c23.csv > $O/c23.txt
echo "candidate 1 (BTC 5m 4 bp chase): grep '| btc | 5 | 4 | 10 ' $O/markout1*-*.txt   (use the 100 files for days after 2026-12-18 16:00 UTC; need >= +1.0c at T+5 s with the low above 0)"
echo "candidate 2 (ETH chase): grep -E '\\| eth \\| (5|15) \\| (4|8) \\| 10 ' $O/markout1*-*.txt"
echo "candidate 3 (pre-start 4 bp taker): cat $O/c23.txt   (settlement >= +1.0c low > 0 and the mid at the start above the price paid by more than the 1.25c fee)"
echo "older reads kept: $O/c8.txt (settlement), $O/c13.txt, $O/c3c.txt (XRP improve-maker, row '| nex | xrp | 5 | no pull | 10 ')"
echo "R3T on NEX:  cat $O/r3tn.txt"

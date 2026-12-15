#!/bin/bash
# R3TN: run the frozen R3T evaluator one hour at a time (the whole NEX day does not fit 700 MB).
# Each hour gets a root of symlinks to the recorder's files (nothing is copied or changed).
# Usage: nex/r3tn_hours.sh 2026-12-14 08 23
cd /home/ubuntu/overnight-1214 || exit 1
DAY=$1
for h in $(seq -w "$2" "$3"); do
  R=cache/r3t_root/$DAY-$h
  [ -f cache/r3t_nex/$DAY-$h/r3t-$DAY.csv ] && continue
  mkdir -p "$R/$DAY"
  for f in ~/shadow-rec/*.csv; do ln -sf "$f" "$R/"; done
  for f in ~/shadow-rec/$DAY/*-$h.*; do ln -sf "$f" "$R/$DAY/"; done
  PYTHONDONTWRITEBYTECODE=1 timeout 600 systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19 \
    ~/shadow-venv/bin/python - "$DAY" "$R" "cache/r3t_nex/$DAY-$h" <<'P'
import sys
from pathlib import Path
HERE = Path("/home/ubuntu/overnight-1214/nex")
sys.path.insert(0, str(Path.home() / "rd3-tail" / "r3t")); sys.path.insert(1, str(HERE)); sys.path.append(str(Path.home() / "rd3-tail"))
import dsim as d, rd3_eval
from winners import load
W = dict(d.winners()); W.update(load(HERE.parent / "cache" / "winners.csv"))
out = Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
sys.exit(rd3_eval.run(sys.argv[1], root=Path(sys.argv[2]), out=out, winners=W))
P
  echo "$DAY $h exit $?"
done
echo R3TNH-END

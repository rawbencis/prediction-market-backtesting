"""Forward day selection (frozen/LF1_plan.json, frozen/HP1_plan.json). Reads only file presence and row timestamps.

python3 lf1/fullday.py lf1          -> the first 14 full 15m days from 2026-12-05 (LF1 holdout), one per line
python3 lf1/fullday.py hp1-dev      -> the first 8 days from 2026-12-05 on which BOTH recorders are full
python3 lf1/fullday.py hp1-hold     -> the next 8 such days
Exits 2 (and prints what is missing) if the needed days are not all recorded yet (a day counts only once it has ended).
"""
import sys, time
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pair import fullday, DATA15, DATA1H  # noqa: E402
from common import d0  # noqa: E402


def scan(need, both, skip=0):
    d, got, log = date(2026, 12, 5), [], []
    while len(got) < need + skip:
        ds = d.isoformat()
        if d0(ds) + 86400 > time.time():
            for l in log:
                print(l, file=sys.stderr)
            print(f"not enough full days yet: have {len(got)} of {need + skip} (next {ds} has not ended)", file=sys.stderr)
            sys.exit(2)
        ok15, why15 = fullday(ds, DATA15, 15)
        ok1, why1 = fullday(ds, DATA1H, 60) if both else (True, "")
        log.append(f"{ds} 15m:{why15}" + (f" 1h:{why1}" if both else ""))
        if ok15 and ok1:
            got.append(ds)
        d += timedelta(days=1)
    for l in log:
        print(l, file=sys.stderr)
    return got[skip:]


if __name__ == "__main__":
    k = sys.argv[1]
    days = {"lf1": lambda: scan(14, False), "hp1-dev": lambda: scan(8, True), "hp1-hold": lambda: scan(8, True, skip=8)}[k]()
    print(" ".join(days))

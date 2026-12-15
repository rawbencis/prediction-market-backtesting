"""R3TN read: the two frozen R3T cells from hourly evaluator outputs (cache/r3t_nex/<day>-<hh>/r3t-<day>.csv), NEX rows only.
Uses the frozen report's own functions (~/rd3-tail/r3t/p3_report.py), unchanged.
Usage: PYTHONDONTWRITEBYTECODE=1 python nex/r3tn_report.py [T0_MS]
"""

import glob
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path.home() / "rd3-tail" / "r3t"))
sys.path.append(str(Path.home() / "rd3-tail"))
import p3_report as P  # noqa: E402

NEX_MS = 1797235500000
t0 = int(sys.argv[1]) if len(sys.argv) > 1 else NEX_MS
fr = []
for f in sorted(glob.glob("cache/r3t_nex/*-*/r3t-*.csv")):
    x = pd.read_csv(f)
    x["day"] = re.search(r"r3t-(\d{4}-\d\d-\d\d)\.csv", f).group(1)
    fr.append(x)
x = pd.concat(fr, ignore_index=True)
x = x[x["T"] >= t0]
tmp = Path("cache/r3t_nex/all")
tmp.mkdir(exist_ok=True)
dd = sorted(x.day.unique())
for dday, g in x.groupby("day"):
    g.drop(columns="day").to_csv(tmp / f"r3t-{dday}.csv", index=False)
P.OUT = tmp
y = P.load(dd)
print(f"days {dd}; rows {len(y)}; hours {(y['T'].max() - y['T'].min()) / 3.6e6:.1f}")
print("| cell | hold | attempts | fills | fill share | paid - seen c | net c/share [90% window boot] | pess net (n) | 2 s markout |")
print("|---|---|---|---|---|---|---|---|---|")
for (t0_, t1), (a0, a1) in (((60, 120), (20, 30)), ((60, 120), (10, 20))):
    ti, ai = P.TB.index([t0_, t1]), P.AB.index([a0, a1])
    for h in (150, 250):
        s = P.cell_stats(y[(y.hold == h) & (y.tb == ti) & (y.ab == ai)], set())
        print(f"| {t0_}-{t1} s x {a0}-{a1}c | {h} | {s['att']} | {s['fills']} | {s['fr']:.0%} | {s['slip']:+.2f} | {s['net']:+.2f} [{s['lo']:+.2f}, {s['hi']:+.2f}] | {s['pess_net']:+.2f} ({s['pess_n']}) | {s['mo2']:+.2f} |")
a = y[(y.hold == 150) & (y.left_s >= 30) & (y.seen_ask >= 1000) & (y.seen_ask <= 9000)]
s = P.cell_stats(a, set())
print(f"R-D3 domain (30-300 s, 10-90c), hold 150: attempts {s['att']}, fills {s['fills']} ({s['fr']:.0%}), net {s['net']:+.2f} [{s['lo']:+.2f}, {s['hi']:+.2f}]")

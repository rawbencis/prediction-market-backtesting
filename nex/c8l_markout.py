"""C8L low-noise re-read (not pre-registered): the C8L fills valued at the book a few seconds later instead of at settlement.
Value later = the favoured token's exchange ask at T + H minus half a tick (BTC 5m is one tick wide). Selection as c8l_report.py.
Usage: python nex/c8l_markout.py cache/decay13"""

import glob
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{sys.argv[1]}/sig-*.csv"))], ignore_index=True)
d = d[(d.reg != "pause") & (d.left >= 30) & (d.tf == 5) & (d.asset == "btc") & d.bp.isin([4, 8])].sort_values("T")
d["regime"] = np.where(d.reg == "legacy", "legacy", "NEX")
d["k"] = d.groupby(["bp", "e"]).cumcount()
d = d[(d.k < 2) & d.win.notna()].copy()
a0 = pd.to_numeric(d.ex_ask0, errors="coerce")
d = d[(a0 >= 1000) & (a0 <= 9000)].assign(a0=a0)
print("| regime | BP | match at T + X ms | fills | fill share | settlement c [90% CI] | value 1 s later c [90% CI] | 5 s later | 30 s later |")
print("|---|---|---|---|---|---|---|---|---|")
for (reg, bp), h in d.groupby(["regime", "bp"]):
    for X in (110, 160, 210, 260, 310, 360, 560):
        am, sz = pd.to_numeric(h[f"at_{X}"], errors="coerce"), h[f"st_{X}"]
        f = h[(am > 0) & (am <= h.a0 + 1000) & (am <= 9500) & (sz >= 5)].assign(px=am)
        if len(f) < 20:
            continue
        p = f.px / 1e4
        fee = 0.05 * p * (1 - p)
        v = ((f.win - p - fee) * 100).values
        lo, hi = boot(v, f.e.values)
        cells = []
        for H in (1000, 5000, 30000):
            a = pd.to_numeric(f[f"at_{H}"], errors="coerce")
            ok = (a > 0).values
            mo = (((a - 50) / 1e4 - p - fee) * 100).values[ok]
            l2, h2 = boot(mo, f.e.values[ok])
            cells.append(f"{mo.mean():+.2f} [{l2:+.2f}, {h2:+.2f}]")
        print(f"| {reg} | {bp} | {X} | {len(f)} | {len(f) / len(h):.0%} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | " + " | ".join(cells) + " |")

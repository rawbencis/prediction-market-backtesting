"""Low-noise re-read (not pre-registered) of the chase taker on ETH and SOL/XRP/DOGE 5m: fills valued at the later book.
Value later = favoured token's ask at T + H minus the asset's mean half-spread (A4), minus price paid, minus the fee (0.01 p(1-p)).
Usage: python nex/c8l_markout_alts.py cache/decay13"""

import glob
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

HS = {("NEX", "eth"): 53.5, ("NEX", "sol"): 75, ("NEX", "xrp"): 107.5, ("NEX", "doge"): 167,
      ("legacy", "eth"): 69, ("legacy", "sol"): 93.5, ("legacy", "xrp"): 109.5, ("legacy", "doge"): 152.5}  # fmt: skip
d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{sys.argv[1]}/sig-*.csv"))], ignore_index=True)
d = d[(d.reg != "pause") & (d.left >= 30) & (d.tf == 5) & (d.asset != "btc") & d.bp.isin([4, 8])].sort_values("T")
d["regime"] = np.where(d.reg == "legacy", "legacy", "NEX")
d["k"] = d.groupby(["asset", "bp", "e"]).cumcount()
d = d[(d.k < 2) & d.win.notna()].copy()
a0 = pd.to_numeric(d.ex_ask0, errors="coerce")
d = d[(a0 >= 1000) & (a0 <= 9000)].assign(a0=a0)
d["grp"] = np.where(d.asset == "eth", "ETH", "SOL/XRP/DOGE")
d["hs"] = [HS[(r, a)] for r, a in zip(d.regime, d.asset)]
print("| regime | group | BP | match at T + X ms | fills | settlement c [90% CI] | value 1 s later c [90% CI] | 5 s later | 30 s later |")
print("|---|---|---|---|---|---|---|---|---|")
for (reg, grp, bp), h in d.groupby(["regime", "grp", "bp"]):
    for X in (110, 160, 260, 360, 560):
        am, sz = pd.to_numeric(h[f"at_{X}"], errors="coerce"), h[f"st_{X}"]
        f = h[(am > 0) & (am <= h.a0 + 1000) & (am <= 9500) & (sz >= 5)].assign(px=am)
        if len(f) < 20:
            continue
        p = f.px / 1e4
        fee = 0.01 * p * (1 - p)
        v = ((f.win - p - fee) * 100).values
        lo, hi = boot(v, f.e.values)
        cells = []
        for H in (1000, 5000, 30000):
            a = pd.to_numeric(f[f"at_{H}"], errors="coerce")
            ok = (a > 0).values
            mo = (((a - f.hs) / 1e4 - p - fee) * 100).values[ok]
            l2, h2 = boot(mo, f.e.values[ok])
            cells.append(f"{mo.mean():+.2f} [{l2:+.2f}, {h2:+.2f}]")
        print(f"| {reg} | {grp} | {bp} | {X} | {len(f)} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | " + " | ".join(cells) + " |")

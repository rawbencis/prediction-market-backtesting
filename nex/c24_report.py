"""C24 read (frozen/C24_plan.json): the chase taker at this box's own match time, settlement and later-book value.
Usage: python nex/c24_report.py cache/decay24 [cache/decay13]"""

import glob
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

HS = {"btc": 50, "eth": 53.5}
print("| signal | asset | BP | signals | Binance lag at this box p50 ms | fills | fill share | paid - ask at T c | settlement c [90% CI] | value at T+1 s c [90% CI] | T+5 s | T+30 s |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
ok, n = [], 0
for k, dirn in enumerate(sys.argv[1:]):
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{dirn}/sig-2026-12-14.csv"))], ignore_index=True)
    d = d[(d.reg != "legacy") & (d.reg != "pause") & (d.stale == 0) & (d.left >= 30) & (d.tf == 5) & d.asset.isin(["btc", "eth"]) & d.bp.isin([4, 8])].sort_values("lrx")
    d["k"] = d.groupby(["asset", "bp", "e"]).cumcount()
    d = d[(d.k < 2) & d.win.notna()].copy()
    a0 = pd.to_numeric(d.ex_ask0, errors="coerce")
    d = d[(a0 >= 1000) & (a0 <= 9000)].assign(a0=a0)
    for (asset, bp), h in d.groupby(["asset", "bp"]):
        am, sz = pd.to_numeric(h.am150, errors="coerce"), pd.to_numeric(h.as150, errors="coerce")
        f = h[(am > 0) & (am <= h.a0 + 1000) & (am <= 9500) & (sz >= 5)].assign(px=am)
        if len(f) < 10:
            continue
        p = f.px / 1e4
        fee = (0.05 if asset == "btc" else 0.01) * p * (1 - p)
        v = ((f.win - p - fee) * 100).values
        lo, hi = boot(v, f.e.values)
        cells, good = [], False
        for H in (1000, 5000, 30000):
            a = pd.to_numeric(f[f"at_{H}"], errors="coerce")
            okk = (a > 0).values
            mo = (((a - HS[asset]) / 1e4 - p - fee) * 100).values[okk]
            l2, h2 = boot(mo, f.e.values[okk])
            cells.append(f"{mo.mean():+.2f} [{l2:+.2f}, {h2:+.2f}]")
            if H == 5000:
                good = mo.mean() >= 1.0 and l2 > 0
        if k == 0:
            n += 1
            if len(f) >= 100 and v.mean() >= 1.0 and lo > 0 and good:
                ok.append((asset, bp))
        print(f"| {'either feed' if k == 0 else 'one feed (C8)'} | {asset} | {bp} | {len(h)} | {h.bn_lag.median():.0f} | {len(f)} | {len(f) / len(h):.0%} | {((f.px - f.a0) / 100).mean():+.2f} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | " + " | ".join(cells) + " |")
print(f"\nC24 cells: {n}; clearing both requirements: {len(ok)} {ok}; expected by chance: 0.2")

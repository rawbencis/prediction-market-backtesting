"""C18 read (frozen/C18_plan.json). Usage: python nex/c18_report.py"""

import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

print("| tf | R | X ms | fills | 1 s markout c | 5 s | 30 s | settlement c/share [90% CI] |")
print("|---|---|---|---|---|---|---|---|")
ok, n = [], 0
for tf in (5, 15):
    x = pd.read_csv(f"cache/c18-{tf}/fills-2026-12-14.csv")
    for c in ("mo1", "mo5", "mo30", "set"):
        x[c] = pd.to_numeric(x[c], errors="coerce")
    for (R, X), g in x.groupby(["K", "X"]):
        z = g.dropna(subset=["set"])
        lo, hi = boot(z["set"].values, z.e.values) if len(z) >= 20 else (np.nan, np.nan)
        if X == 175:
            n += 1
            if len(z) >= 100 and z["set"].mean() >= 0.5 and g.mo1.mean() > 0 and lo > 0:
                ok.append((tf, R))
        print(f"| {tf} | {R} | {X} | {len(g)} | {g.mo1.mean():+.2f} | {g.mo5.mean():+.2f} | {g.mo30.mean():+.2f} | {z['set'].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")
print(f"\nX = 175 cells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.2")

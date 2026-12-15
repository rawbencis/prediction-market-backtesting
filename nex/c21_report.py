"""C21 read (frozen/C21_plan.json). Usage: python nex/c21_report.py"""

import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

print("| tf | TH c | TTL s | orders sent | fills | fills per order | queue ahead at go-live (median) | 1 s markout c | 5 s | 30 s | settlement c/share [90% CI] |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
ok, n = [], 0
for tf in (5, 15):
    x = pd.read_csv(f"cache/c21-{tf}/fills-2026-12-14.csv")
    sent = pd.read_csv(f"cache/c21-{tf}/sent-2026-12-14.csv").sent.sum() / 4
    for c in ("mo1", "mo5", "mo30", "set"):
        x[c] = pd.to_numeric(x[c], errors="coerce")
    for (th, ttl), g in x.groupby(["K", "ttl"]):
        z = g.dropna(subset=["set"])
        lo, hi = boot(z["set"].values, z.e.values) if len(z) >= 20 else (np.nan, np.nan)
        n += 1
        if len(z) >= 100 and z["set"].mean() >= 0.5 and g.mo1.mean() > 0 and lo > 0:
            ok.append((tf, th, ttl))
        print(f"| {tf} | {th} | {ttl} | ~{sent:.0f} (mean of 4 cells) | {len(g)} | {len(g) / sent:.0%} | {g.q0.median():.0f} | {g.mo1.mean():+.2f} | {g.mo5.mean():+.2f} | {g.mo30.mean():+.2f} | {z['set'].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")
print(f"\ncells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.4")

"""C16 read (frozen/C16_plan.json). Usage: python nex/c16_report.py cache/c16"""

import glob
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

fr, sent = [], {}
for f in sorted(glob.glob(f"{sys.argv[1]}/fills-*-*.csv")):
    a = re.search(r"-([a-z]+)\.csv$", f).group(1)
    x = pd.read_csv(f)
    x["asset"] = a
    fr.append(x)
    sent[a] = pd.read_csv(f.replace("fills-", "sent-")).sent.sum()
x = pd.concat(fr, ignore_index=True)
for c in ("mo1", "mo5", "mo30", "set"):
    x[c] = pd.to_numeric(x[c], errors="coerce")
print("| asset | mode | TH bp | X ms | fills | fills per order sent | 1 s markout c | 5 s | 30 s | settlement c/share [90% CI] |")
print("|---|---|---|---|---|---|---|---|---|---|")
ok, n = [], 0
for (a, D, th, X), g in x.groupby(["asset", "D", "pb", "X"]):
    z = g.dropna(subset=["set"])
    lo, hi = boot(z["set"].values, z.e.values) if len(z) >= 20 else (np.nan, np.nan)
    per = sent[a] / x[x.asset == a].groupby(["D", "pb", "X"]).ngroups
    if X == 175:
        n += 1
        if len(z) >= 100 and z["set"].mean() >= 0.5 and g.mo1.mean() > 0 and lo > 0:
            ok.append((a, D, th))
    print(f"| {a} | {'improve' if D < 0 else 'join'} | {th} | {X} | {len(g)} | {len(g) / per:.1%} | {g.mo1.mean():+.2f} | {g.mo5.mean():+.2f} | {g.mo30.mean():+.2f} | {z['set'].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")
print(f"\nX = 175 cells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.8")

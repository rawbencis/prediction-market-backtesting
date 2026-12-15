"""C16c read (frozen/C16c_plan.json). Usage: python nex/c16c_report.py cache/c16c"""

import glob
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

print("| asset | DL ms | orders sent | fills | fills per order | 1 s markout c | 5 s | 30 s | settlement c/share [90% CI] |")
print("|---|---|---|---|---|---|---|---|---|")
ok, n = [], 0
for f in sorted(glob.glob(f"{sys.argv[1]}/fills-*-*.csv")):
    a = re.search(r"-([a-z]+)\.csv$", f).group(1)
    x = pd.read_csv(f)
    sent = pd.read_csv(f.replace("fills-", "sent-")).sent.sum() / 2
    for c in ("mo1", "mo5", "mo30", "set"):
        x[c] = pd.to_numeric(x[c], errors="coerce")
    for dl, g in x.groupby("dl"):
        z = g.dropna(subset=["set"])
        lo, hi = boot(z["set"].values, z.e.values) if len(z) >= 20 else (np.nan, np.nan)
        n += 1
        if len(z) >= 100 and z["set"].mean() >= 0.5 and g.mo1.mean() > 0 and lo > 0:
            ok.append((a, dl))
        print(f"| {a} | {dl} | {sent:.0f} | {len(g)} | {len(g) / sent:.1%} | {g.mo1.mean():+.2f} | {g.mo5.mean():+.2f} | {g.mo30.mean():+.2f} | {z['set'].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")
print(f"\ncells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.4")

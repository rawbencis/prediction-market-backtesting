"""C26 (frozen/C26_plan.json): the 4 bp chase split by time left and by price. Usage: python nex/c26_report.py SIG.csv [T0_MS]"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nex.c1_report import boot

HS = {"btc": 50, "eth": 53.5}
d = pd.read_csv(sys.argv[1])
t0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
d = d[d.reg.astype(str).str.startswith("nex") & (d["T"] >= t0) & (d.stale == 0) & (d.left >= 30) & (d.tf == 5) & (d.bp == 4) & d.asset.isin(["btc", "eth"])].sort_values("lrx")
d["k"] = d.groupby(["asset", "e"]).cumcount()
d = d[(d.k < 2) & d.win.notna()].copy()
d["a0"] = pd.to_numeric(d.ex_ask0, errors="coerce")
d = d[(d.a0 >= 1000) & (d.a0 <= 9000)]
d["late"] = np.where(d.left < 150, "< 150 s", ">= 150 s")
d["mid"] = np.where((d.a0 >= 3500) & (d.a0 <= 6500), "35-65c", "outside")
print("| asset | time left | ask at T | signals | fills | settlement c [90% CI] | value at T+1 s c [90% CI] | T+5 s | T+30 s |")
print("|---|---|---|---|---|---|---|---|---|")
for (asset, late, mid), h in d.groupby(["asset", "late", "mid"]):
    am, sz = pd.to_numeric(h.am150, errors="coerce"), pd.to_numeric(h.as150, errors="coerce")
    f = h[(am > 0) & (am <= h.a0 + 1000) & (am <= 9500) & (sz >= 5)].assign(px=am)
    if len(f) < 10:
        print(f"| {asset} | {late} | {mid} | {len(h)} | {len(f)} | too few | | | |")
        continue
    p = f.px / 1e4
    fee = (0.05 if asset == "btc" else 0.01) * p * (1 - p)
    v = ((f.win - p - fee) * 100).values
    lo, hi = boot(v, f.e.values)
    cells = []
    for H in (1000, 5000, 30000):
        a = pd.to_numeric(f[f"at_{H}"], errors="coerce")
        ok = (a > 0).values
        mo = (((a - HS[asset]) / 1e4 - p - fee) * 100).values[ok]
        l2, h2 = boot(mo, f.e.values[ok])
        cells.append(f"{mo.mean():+.2f} [{l2:+.2f}, {h2:+.2f}]")
    print(f"| {asset} | {late} | {mid} | {len(h)} | {len(f)} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | " + " | ".join(cells) + " |")

"""C28 (frozen/C28_plan.json): the ETH chase at one threshold, 5m, 15m and together. Usage: python nex/c28_report.py SIG.csv BP"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nex.c1_report import boot

d = pd.read_csv(sys.argv[1])
bp = int(sys.argv[2])
d = d[d.reg.astype(str).str.startswith("nex") & (d.stale == 0) & (d.left >= 30) & (d.asset == "eth") & (d.bp == bp)].sort_values("lrx")
d["k"] = d.groupby(["tf", "e"]).cumcount()
d = d[(d.k < 2) & d.win.notna()].copy()
d["a0"] = pd.to_numeric(d.ex_ask0, errors="coerce")
d = d[(d.a0 >= 1000) & (d.a0 <= 9000)]
d["cl"] = d.tf.astype(str) + "_" + d.e.astype(str)
d["hs"] = np.where(d.tf == 5, 53.5, 42.8)
print("| market | BP | signals | fills | settlement c [90% CI] | value at T+1 s c [90% CI] | T+5 s | T+30 s |")
print("|---|---|---|---|---|---|---|---|")
for name, h in (("ETH 5m", d[d.tf == 5]), ("ETH 15m", d[d.tf == 15]), ("ETH 5m + 15m", d)):
    am, sz = pd.to_numeric(h.am150, errors="coerce"), pd.to_numeric(h.as150, errors="coerce")
    f = h[(am > 0) & (am <= h.a0 + 1000) & (am <= 9500) & (sz >= 5)].assign(px=am)
    p = f.px / 1e4
    fee = 0.01 * p * (1 - p)
    v = ((f.win - p - fee) * 100).values
    lo, hi = boot(v, f.cl.values)
    cells = []
    for H in (1000, 5000, 30000):
        a = pd.to_numeric(f[f"at_{H}"], errors="coerce")
        ok = (a > 0).values
        mo = (((a - f.hs) / 1e4 - p - fee) * 100).values[ok]
        l2, h2 = boot(mo, f.cl.values[ok])
        cells.append(f"{mo.mean():+.2f} [{l2:+.2f}, {h2:+.2f}]")
    print(f"| {name} | {bp} | {len(h)} | {len(f)} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | " + " | ".join(cells) + " |")

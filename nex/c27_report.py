"""C27 (frozen/C27_plan.json): the chase on late signals only. Usage: python nex/c27_report.py SIG.csv [T0_MS]"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nex.c1_report import boot

HS = {"btc": 50, "eth": 53.5}
d = pd.read_csv(sys.argv[1])
t0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
d = d[d.reg.astype(str).str.startswith("nex") & (d["T"] >= t0) & (d.stale == 0) & (d.left >= 30) & (d.left < 150)]
d = d[(d.tf == 5) & d.bp.isin([2, 4]) & d.asset.isin(["btc", "eth"])].sort_values("lrx")
d["k"] = d.groupby(["asset", "bp", "e"]).cumcount()
d = d[(d.k < 2) & d.win.notna()].copy()
d["a0"] = pd.to_numeric(d.ex_ask0, errors="coerce")
d = d[(d.a0 >= 1000) & (d.a0 <= 9000)]
print("| asset | BP | signals | alive at 250 ms | fills | paid - ask at T c | settlement c [90% CI] | value at T+1 s c [90% CI] | T+5 s | T+30 s |")
print("|---|---|---|---|---|---|---|---|---|---|")
for (asset, bp), h in d.groupby(["asset", "bp"]):
    am, sz = pd.to_numeric(h.am150, errors="coerce"), pd.to_numeric(h.as150, errors="coerce")
    f = h[(am > 0) & (am <= h.a0 + 1000) & (am <= 9500) & (sz >= 5)].assign(px=am)
    if len(f) < 10:
        print(f"| {asset} | {bp} | {len(h)} | {h.al_250.mean():.0%} | {len(f)} | too few | | | | |")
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
        cells.append(f"{mo.mean():+.2f} [{l2:+.2f}, {h2:+.2f}] ({ok.sum()})")
    print(f"| {asset} | {bp} | {len(h)} | {h.al_250.mean():.0%} | {len(f)} | {((f.px - f.a0) / 100).mean():+.2f} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | " + " | ".join(cells) + " |")

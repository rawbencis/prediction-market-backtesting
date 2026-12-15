"""Low-noise re-read (not pre-registered) of every C8 cell at this box's own match time: fills valued at the later book.
Later value = favoured token's exchange ask at T + H minus the asset's mean half-spread (A4; x0.8 on 15m), minus price, minus fee.
Usage: python nex/c8_markout.py cache/decay13/sig-2026-12-14.csv"""

import sys

import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

HS = {"btc": 50, "eth": 53.5, "sol": 75, "xrp": 107.5, "doge": 167}
d = pd.read_csv(sys.argv[1])
COLP, COLS_ = ("am100", "as100") if len(sys.argv) > 2 and sys.argv[2] == "100" else ("am150", "as150")  # hold of 100 or 150 ms
d = d[(d.reg != "legacy") & (d.reg != "pause") & (d.stale == 0) & (d.left >= 30)].sort_values("lrx")
d["k"] = d.groupby(["asset", "tf", "bp", "e"]).cumcount()
d = d[(d.k < 2) & d.win.notna()].copy()
a0 = pd.to_numeric(d.ex_ask0, errors="coerce")
d = d[(a0 >= 1000) & (a0 <= 9000)].assign(a0=a0)
print("| asset | tf | BP | limit c | signals | fills | value at T+1 s c [90% CI] | T+5 s | T+30 s |")
print("|---|---|---|---|---|---|---|---|---|")
for (asset, tf, bp), h in d.groupby(["asset", "tf", "bp"]):
    for L in (100, 300, 1000):
        am, sz = pd.to_numeric(h[COLP], errors="coerce"), pd.to_numeric(h[COLS_], errors="coerce")
        f = h[(am > 0) & (am <= h.a0 + L) & (am <= 9500) & (sz >= 5)].assign(px=am)
        if len(f) < 40:
            continue
        p = f.px / 1e4
        fee = (0.05 if asset == "btc" else 0.01) * p * (1 - p)
        out = []
        for H in (1000, 5000, 30000):
            a = pd.to_numeric(f[f"at_{H}"], errors="coerce")
            ok = (a > 0).values
            mo = (((a - HS[asset] * (1 if tf == 5 else 0.8)) / 1e4 - p - fee) * 100).values[ok]
            lo, hi = boot(mo, f.e.values[ok])
            out.append(f"{mo.mean():+.2f} [{lo:+.2f}, {hi:+.2f}]")
        print(f"| {asset} | {tf} | {bp} | {L // 100} | {len(h)} | {len(f)} | " + " | ".join(out) + " |")

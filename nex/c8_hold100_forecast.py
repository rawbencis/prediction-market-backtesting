"""Forecast for the 100 ms hold (not pre-registered): the chase taker at this box's match under a 100 ms hold (M = receipt + 103 ms),
but any taker flow that today prints in [M, M + 50 ms] is assumed to arrive before us once every hold is 50 ms shorter.
  loose   = pay the ask at M (cache/c8_markout_100.txt)
  shares  = if those prints total at least the ask size shown at M, pay the ask at M + 50 ms instead
  any     = if there is any such print, pay the ask at M + 50 ms
Usage: python nex/c8_hold100_forecast.py cache/decay13/sig-2026-12-14.csv"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d  # noqa: E402
from nex.c1_report import boot  # noqa: E402

HS = {"btc": 50, "eth": 53.5}
s = pd.read_csv(sys.argv[1])
s = s[(s.reg != "legacy") & (s.reg != "pause") & (s.stale == 0) & (s.left >= 30) & s.asset.isin(["btc", "eth"]) & s.bp.isin([2, 4, 8])].sort_values("lrx")
s["k"] = s.groupby(["asset", "tf", "bp", "e"]).cumcount()
s = s[(s.k < 2) & s.win.notna()].copy()
s["a0"] = pd.to_numeric(s.ex_ask0, errors="coerce")
s = s[(s.a0 >= 1000) & (s.a0 <= 9000)]
s["M"] = (s.lrx + 103).astype(np.int64)
s["hh"] = (s.M // 3_600_000) % 24
vol = np.zeros(len(s))
cnt = np.zeros(len(s), dtype=int)
pos = {ix: i for i, ix in enumerate(s.index)}
for (day, hh), g in s.groupby(["day", "hh"]):
    tr = np.fromfile(d.REC / day / f"tr-{int(hh):02d}.bin", d.TR_DT)
    for ix, r in g.iterrows():
        t = tr[(tr["a"] == d.ASSETS.index(r.asset)) & (tr["tf"] == r.tf) & (tr["e"] == r.e) & (tr["x"] >= r.M) & (tr["x"] <= r.M + 50)]
        lift = t[((t["tok"] == r.tok) & (t["sd"] == 0)) | ((t["tok"] != r.tok) & (t["sd"] == 1))]  # taker flow lifting the favoured ask
        vol[pos[ix]], cnt[pos[ix]] = float(lift["sz"].sum()), len(lift)
s["vol"], s["cnt"] = vol, cnt
print("| market | model | fills | signals with such prints | paid - ask at T c | settlement c [90% CI] | value at T+1 s c [90% CI] | T+5 s | T+30 s |")
print("|---|---|---|---|---|---|---|---|---|")
for (asset, tf, bp), h in s.groupby(["asset", "tf", "bp"]):
    a100, a150 = pd.to_numeric(h.am100, errors="coerce"), pd.to_numeric(h.am150, errors="coerce")
    z100 = pd.to_numeric(h.as100, errors="coerce")
    for name, late in (("loose", h.cnt < 0), ("shares", h.vol >= z100), ("any", h.cnt > 0)):
        px = a100.where(~late, a150)
        f = h[(px > 0) & (px <= h.a0 + 1000) & (px <= 9500)].assign(px=px)
        if len(f) < 25:
            continue
        p = f.px / 1e4
        fee = (0.05 if asset == "btc" else 0.01) * p * (1 - p)
        v = ((f.win - p - fee) * 100).values
        lo, hi = boot(v, f.e.values)
        cells = []
        for H in (1000, 5000, 30000):
            a = pd.to_numeric(f[f"at_{H}"], errors="coerce")
            ok = (a > 0).values
            mo = (((a - HS[asset] * (1 if tf == 5 else 0.8)) / 1e4 - p - fee) * 100).values[ok]
            l2, h2 = boot(mo, f.e.values[ok])
            cells.append(f"{mo.mean():+.2f} [{l2:+.2f}, {h2:+.2f}]")
        print(f"| {asset} {tf}m {bp} bp | {name} | {len(f)} | {late.mean():.0%} | {((f.px - f.a0) / 100).mean():+.2f} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | " + " | ".join(cells) + " |")

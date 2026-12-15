"""C2 (frozen/C2_plan.json): does a fast move of the BTC 5m up-mid predict the Binance USD-M return?
Trigger on this box's clock: up-mid moved >= X c within 500 ms, 2 s debounce, 30-270 s left, mid before the move 20-80c.
Entry: first Binance USD-M BTCUSDT trade received >= 1000 ms after the trigger (also 0 ms as a ceiling); exit: last trade
received by entry + H. Return in bp in the direction of the move; cost 9 bp round trip (Hyperliquid base taker).
Usage: python nex/c2_pm_signal.py --days 2026-12-14..2026-12-15 [--legacy 2026-12-10..2026-12-11]
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.scan import days, regime

XS, HS, COST_BP = (2, 4, 8), (5, 30, 60, 300), 9.0
RNG = np.random.default_rng(20261215)


def hour(rec, day, hh, carry):
    pmf, bnf = rec / day / f"pm-{hh}.bin", rec / day / f"bn-{hh}.bin"
    if not (pmf.exists() and bnf.exists()):
        return []
    pm, bn = np.fromfile(pmf, d.PM_DT), np.fromfile(bnf, d.BN_DT)
    pm = pm[(pm["a"] == 0) & (pm["tf"] == 5)]
    f = bn[(bn["src"] == 1) & (bn["a"] == 0)]
    bl, bp_ = f["l"] / 1000.0, f["p"]  # file order = receipt order
    out = []
    for e in np.unique(pm["e"]):
        m = pm[pm["e"] == e]
        l, b, k = m["l"] / 1000.0, m["b"].astype(float), m["k"].astype(float)
        ok = (b > 0) & (k > 0)
        l, mid = l[ok], (b[ok] + k[ok]) / 200.0  # cents
        if len(l) < 3:
            continue
        j = np.searchsorted(l, l - 500, "right") - 1
        mv = np.where(j >= 0, mid - mid[np.maximum(j, 0)], 0.0)
        ref = mid[np.maximum(j, 0)]
        left = e + 300 - l / 1000
        for X in XS:
            last = -1e18
            for i in np.flatnonzero((np.abs(mv) >= X) & (left >= 30) & (left <= 270) & (ref >= 20) & (ref <= 80) & (l / 1000 >= e)):
                if l[i] - last < 2000:
                    continue
                last = l[i]
                sgn = 1 if mv[i] > 0 else -1
                row = dict(day=day, reg=str(regime(np.array([int(l[i])]))[0]), e=int(e), X=X, t=l[i], sgn=sgn)
                for delay in (0, 1000):
                    i0 = int(np.searchsorted(bl, l[i] + delay, "left"))
                    if i0 >= len(bl):
                        continue
                    for H in HS:
                        i1 = int(np.searchsorted(bl, bl[i0] + H * 1000, "right")) - 1
                        if i1 >= len(bl) - 1 and H * 1000 > bl[-1] - bl[i0]:
                            continue  # runs past the hour file: skipped (small loss of the last H seconds of each hour)
                        row[f"r{delay}_{H}"] = sgn * (bp_[i1] / bp_[i0] - 1) * 1e4
                out.append(row)
    return out


def boot(v, cl, n=4000):
    s = pd.DataFrame({"v": v, "c": cl}).groupby("c").v.agg(["sum", "size"])
    idx = RNG.integers(0, len(s), (n, len(s)))
    m = s["sum"].values[idx].sum(1) / s["size"].values[idx].sum(1)
    return np.percentile(m, 5), np.percentile(m, 95)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", required=True)
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", default="cache/c2.csv")
    a = ap.parse_args()
    rows = []
    for day in days(a.days):
        for h in range(24):
            rows += hour(a.rec, day, f"{h:02d}", None)
    x = pd.DataFrame(rows)
    x = x[x.reg != "pause"]
    x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
    x.to_csv(a.out, index=False)
    print("| regime | X c | H s | trades | gross bp from trigger (0 ms) | gross bp at 1 s entry | net of 9 bp [90% CI] | win share |")
    print("|---|---|---|---|---|---|---|---|")
    for (rg, X), g in x.groupby(["regime", "X"]):
        for H in HS:
            v = g[f"r1000_{H}"].dropna()
            if len(v) < 20:
                continue
            lo, hi = boot(v.values - COST_BP, g.loc[v.index, "e"].values)
            print(f"| {rg} | {X} | {H} | {len(v)} | {g[f'r0_{H}'].mean():+.2f} | {v.mean():+.2f} ± {v.std() / len(v) ** 0.5:.2f} | {v.mean() - COST_BP:+.2f} [{lo:+.2f}, {hi:+.2f}] | {(v > 0).mean():.0%} |")


if __name__ == "__main__":
    main()

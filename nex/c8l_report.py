"""C8L (frozen/C8L_plan.json): the C8 chase taker at a hypothetical match time T + X after the Binance trade stamp.
Usage: cd nex && python c8l_report.py ../cache/decay8L
"""

import glob
import sys

import numpy as np
import pandas as pd

from c1_report import boot, net

TL = (110, 160, 210, 260, 310, 360, 460, 560)


def main():
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{sys.argv[1]}/sig-*.csv"))], ignore_index=True)
    d = d[(d.reg == "nex150") | (d.reg == "nex")]
    d = d[(d.left >= 30) & (d.tf == 5) & d.bp.isin([4, 8])].sort_values("T")
    d["k"] = d.groupby(["asset", "tf", "bp", "e"]).cumcount()
    d = d[(d.k < 2) & d.win.notna()].copy()
    a0 = pd.to_numeric(d.ex_ask0, errors="coerce")
    d = d[(a0 >= 1000) & (a0 <= 9000)].assign(a0=a0)
    d["grp"] = np.where(d.asset.isin(["btc", "eth"]), d.asset, "sol/xrp/doge")
    d["cl"] = d.asset + "_" + d.e.astype(str)
    print(f"days {sorted(d.day.unique())}; signals {len(d)}; this box: Binance feed lag p10/p50/p90 = "
          f"{d.bn_lag.quantile(.1):.0f}/{d.bn_lag.median():.0f}/{d.bn_lag.quantile(.9):.0f} ms, so own match at T + {d.bn_lag.median() + 153:.0f} ms (median)")  # fmt: skip
    print("| group | BP | signals | X ms | fills | fill share | paid - ask at T (c) | NET c/share [90% CI] |")
    print("|---|---|---|---|---|---|---|---|")
    for (g, bp), h in d.groupby(["grp", "bp"]):
        for X in TL:
            am, sz = pd.to_numeric(h[f"at_{X}"], errors="coerce"), h[f"st_{X}"]
            f = h[(am > 0) & (am <= h.a0 + 1000) & (am <= 9500) & (sz >= 5)].assign(px=am)
            if not len(f):
                continue
            v = np.concatenate([net(x.px, x.win, a).values for a, x in f.groupby("asset")])
            cl = np.concatenate([x.cl.values for a, x in f.groupby("asset")])
            lo, hi = boot(v, cl) if len(f) >= 20 else (np.nan, np.nan)
            print(f"| {g} | {bp} | {len(h)} | {X} | {len(f)} | {len(f) / len(h):.0%} | {((f.px - f.a0) / 100).mean():+.2f} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")


if __name__ == "__main__":
    main()

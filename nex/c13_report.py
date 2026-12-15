"""C13 (frozen/C13_plan.json): buy the favoured token X seconds after an 8 bp Binance move, at the exchange ask then.
Usage: cd nex && python c13_report.py ../cache/decay13
"""

import glob
import sys

import numpy as np
import pandas as pd

from c1_report import boot, net

XS = (260, 560, 1000, 2000, 5000, 10000, 30000)


def main():
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{sys.argv[1]}/sig-*.csv"))], ignore_index=True)
    d = d[(d.reg != "pause") & (d.tf == 5) & d.bp.isin([4, 8])].sort_values("T")
    d["regime"] = np.where(d.reg == "legacy", "legacy", "nex")
    d["k"] = d.groupby(["asset", "tf", "bp", "e"]).cumcount()
    d = d[(d.k < 2) & d.win.notna()].copy()
    a0 = pd.to_numeric(d.ex_ask0, errors="coerce")
    d = d[(a0 >= 1000) & (a0 <= 9000)].assign(a0=a0)
    d["grp"] = np.where(d.asset.isin(["btc", "eth"]), d.asset, "sol/xrp/doge")
    print("days per regime:", {r: sorted(g.day.unique()) for r, g in d.groupby("regime")})
    print("| regime | group | BP | signals | X ms | fills | ask at T+X - ask at T (c) | win share | NET c/share [90% CI, windows] |")
    print("|---|---|---|---|---|---|---|---|---|")
    cells, ok = {}, []
    for (rg, g, bp), h in d.groupby(["regime", "grp", "bp"]):
        for X in XS:
            am, sz = pd.to_numeric(h[f"at_{X}"], errors="coerce"), h[f"st_{X}"]
            f = h[(am > 0) & (am <= 9500) & (sz >= 5) & (h.left - X / 1000 >= 30)].assign(px=am)
            if not len(f):
                continue
            f = f.assign(v=np.concatenate([net(x.px, x.win, a).values for a, x in f.groupby("asset", sort=False)]) if f.asset.nunique() == 1 else
                         pd.concat([net(x.px, x.win, a) for a, x in f.groupby("asset")]).reindex(f.index).values)  # fmt: skip
            lo, hi = boot(f.v.values, f.e.values) if len(f) >= 20 else (np.nan, np.nan)
            if bp == 8 and X >= 1000:
                cells[rg] = cells.get(rg, 0) + 1
                if len(f) >= 100 and f.v.mean() >= 1 and lo > 0:
                    ok.append((rg, g, X))
            print(f"| {rg} | {g} | {bp} | {len(h)} | {X} | {len(f)} | {((f.px - f.a0) / 100).mean():+.2f} | {f.win.mean():.1%} | {f.v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")
    print(f"\ncells (BP 8, X >= 1 s) per regime: {cells}; clearing the bar: {ok}; expected by chance: 0.75 per regime")


if __name__ == "__main__":
    main()

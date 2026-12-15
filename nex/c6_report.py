"""C6 read (frozen/C6_plan.json): the C1 rule during publisher stalls (feedlag >= 2000 ms), decision from a fresh snapshot.
Usage: python nex/c6_report.py cache/decay
"""

import glob
import sys

import numpy as np
import pandas as pd

from c1_report import boot, net


def main():
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{sys.argv[1]}/sig-*.csv"))], ignore_index=True)
    d = d[(d.reg == "nex150") & (d.left >= 30) & (d.stale == 0)].sort_values("T")
    d["stall"] = d.feedlag >= 2000
    print(f"NEX signals {len(d)}; in a stall {int(d.stall.sum())} ({d.stall.mean():.2%}); days {sorted(d.day.unique())}")
    print("\nFirst look (microstructure): quotes alive in exchange time, stall vs no stall; 'fresh' = seen ask from a 20 ms old snapshot")
    print("| asset group | BP | stall | n | alive T+100 | T+200 | own match, stream ask | own match, fresh ask |")
    print("|---|---|---|---|---|---|---|---|")
    d["grp"] = np.where(d.asset == "btc", "btc", np.where(d.asset == "eth", "eth", "sol/xrp/doge"))
    for (g, bp, st), h in d.groupby(["grp", "bp", "stall"]):
        if len(h) >= 10:
            hf = h[h.askF.between(1000, 9000)]
            print(f"| {g} | {bp} | {'yes' if st else 'no'} | {len(h)} | {h.al_100.mean():.0%} | {h.al_200.mean():.0%} | {h.own150.mean():.0%} | {hf.ownF150.mean():.0%} |")
    s = d[d.stall & d.askF.between(1000, 9000)].copy()
    s["k"] = s.groupby(["asset", "tf", "bp", "e"]).cumcount()
    s = s[(s.k < 2) & s.win.notna()]
    s["cl"] = s.asset + s.tf.astype(str) + "_" + s.e.astype(str)
    print("\nRule cells (stall only, fresh ask, 2 per window)")
    print("| asset | tf | BP | signals | fills | NET c/share [90% CI] |")
    print("|---|---|---|---|---|---|")
    n = ok = 0
    cells = [((a, tf, bp), h) for (a, tf, bp), h in s.groupby(["asset", "tf", "bp"])] + [(("all", "all", ">=4"), s[s.bp >= 4])]
    for (a, tf, bp), h in cells:
        f = h[h.ownF150 == 1]
        n += 1
        if not len(f):
            print(f"| {a} | {tf} | {bp} | {len(h)} | 0 | |")
            continue
        v = np.concatenate([net(x.pxF150, x.win, aa).values for aa, x in f.groupby("asset")])
        cl = np.concatenate([x.cl.values for aa, x in f.groupby("asset")])
        lo, hi = boot(v, cl) if len(f) >= 20 else (np.nan, np.nan)
        ok += int(len(f) >= 100 and v.mean() >= 1 and lo > 0)
        print(f"| {a} | {tf} | {bp} | {len(h)} | {len(f)} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")
    print(f"\ncells looked at: {n}; clearing the bar: {ok}; expected by chance: {0.05 * n:.1f}")


if __name__ == "__main__":
    main()

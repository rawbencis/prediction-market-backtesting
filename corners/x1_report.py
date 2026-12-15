"""X1 / X1r report (frozen/X1_plan.json, frozen/X1r_plan.json).
Usage: python corners/x1_report.py cache/x1/dev [T0_S [T1_S]] [--only=eth:1.5:10-60,...]
"""

import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nex.c1_report import boot


def rate(asset):
    return np.where(asset == "btc", 0.05, 0.01)


def cell(v, cl):
    if len(v) < 20:
        return f"{np.mean(v):+.2f} [n/a]" if len(v) else "n/a"
    lo, hi = boot(np.asarray(v, float), np.asarray(cl))
    return f"{np.mean(v):+.2f} [{lo:+.2f}, {hi:+.2f}]"


def main():
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(sys.argv[1] + "/x1-*.csv"))], ignore_index=True)
    only = [a.split("=")[1] for a in sys.argv if a.startswith("--only=")]  # e.g. --only=eth:1.5:10-60,btc:0.5:10-60
    args = [a for a in sys.argv if not a.startswith("--only=")]
    if len(args) > 2:
        d = d[d.e >= int(args[2])]
    if len(args) > 3:
        d = d[d.e < int(args[3])]
    d = d[d.win.notna()]
    d["grp"] = np.where(d.asset.isin(["btc", "eth"]), d.asset, "alts")
    p, op = d.px / 1e4, d.o_px / 1e4
    d["net"] = (d.win - p - rate(d.asset) * p * (1 - p)) * 100
    d["m30"] = ((d.mid30 - d.px) / 1e4 - rate(d.asset) * p * (1 - p)) * 100
    d["onet"] = (d.o_win - op - rate(d.o_asset) * op * (1 - op)) * 100
    d["om30"] = ((d.o_mid30 - d.o_px) / 1e4 - rate(d.o_asset) * op * (1 - op)) * 100
    print(f"days {d.day.nunique()} ({d.day.min()}..{d.day.max()}), windows {d.e.nunique()}")
    print("| target | theta | t window s | attempts | fills | paid c | won | net c/share [90% CI] | value at +30 s c [90% CI] | pairs | 2nd leg not filled | pair net c per entry share [90% CI] | pair value at +30 s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (g, th, tw), h in sorted(d.groupby(["grp", "theta", "tw"]), key=lambda k: (("btc", "eth", "alts").index(k[0][0]), k[0][1], int(k[0][2].split("-")[0]))):
        f = h[h.fill == 1]
        if only and f"{g}:{th}:{tw}" not in only[0].split(","):
            continue
        if not len(f):
            continue
        pr = f[(f.o_fill == 1) & f.o_win.notna()]
        m = f[f.m30.notna()]
        pm = pr[pr.m30.notna() & pr.om30.notna()]
        print(f"| {g} | {th} | {tw} | {len(h)} | {len(f)} | {f.px.mean() / 100:.1f} | {f.win.mean():.1%} | {cell(f.net.values, f.e.values)} | {cell(m.m30.values, m.e.values)} | "
              f"{len(pr)} | {1 - len(pr) / len(f):.0%} | {cell((pr.net + pr.onet).values, pr.e.values)} | {cell((pm.m30 + pm.om30).values, pm.e.values)} |")  # fmt: skip


if __name__ == "__main__":
    main()

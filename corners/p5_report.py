"""Part 5 tables from cache/p5/fills-*.csv.gz (corners/p5_fills.py). Usage: python corners/p5_report.py cache/p5 [nex|legacy]"""

import glob
import sys

import numpy as np
import pandas as pd

NEX_MS = 1797235500000
TIERS = ("top10", "mid", "rest")


def wm(g, c):
    v, w = g[c].values.astype(float), g.sz.values
    ok = np.isfinite(v)
    return (v[ok] * w[ok]).sum() / w[ok].sum() if ok.any() and w[ok].sum() > 0 else np.nan


def load(root, which):
    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{root}/fills-*.csv.gz"))], ignore_index=True)
    x = x[x.x >= NEX_MS] if which == "nex" else x[x.x < NEX_MS]
    x = x[(x.upx >= 0.10) & (x.upx <= 0.90) & (x.left > 0) & (x.left <= 300)].copy()
    return x


def main(root, which="nex"):
    x = load(root, which)
    hours = x.groupby(["day", "hh"]).ngroups
    print(f"{which}: {len(x):,} maker fills at 10-90c inside the window, {x.sz.sum() / 1e6:.2f} M shares, {hours} hours ({x.day.min()} {x.hh.min():02d}h .. {x.day.max()}), exact ms time {x.exact.mean():.0%}")
    e = x[x.exact]
    print("\nA. Fills by tier (share-weighted; fills with an exact print time only; markouts against the UP mid, c per share)")
    print("| tier | wallets | fills | shares M | median fill size | edge vs mid just before | at the touch | behind the touch | inside the spread | shown at the level just before (median shares) | level 500 ms before / just before | s left (mean) | 1 s | 5 s | 30 s | settlement |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for t in TIERS:
        g = e[e.tier == t]
        d = g[g.dist.notna()]
        sh = lambda m: d.sz[m].sum() / d.sz.sum()  # noqa: E731
        r5 = (d.at500 / d["at"].replace(0, np.nan)).replace([np.inf, -np.inf], np.nan)
        print(f"| {t} | {g.w.nunique()} | {len(g):,} | {g.sz.sum() / 1e6:.2f} | {g.sz.median():.0f} | {wm(g, 'd_mid'):+.2f} | {sh(d.dist == 0):.0%} | {sh(d.dist > 0):.0%} | {sh(d.dist < 0):.0%} | {d['at'].median():.0f} | "
              f"{r5.median():.2f} | {wm(g, 'left'):.0f} | {wm(g, 'mo1'):+.2f} | {wm(g, 'mo5'):+.2f} | {wm(g, 'mo30'):+.2f} | {wm(g, 'set'):+.2f} |")  # fmt: skip
    print("\nB. The wallet's own window (maker and taker rows of the same wallet in the same 5m window)")
    print("| tier | maker shares from wallets filled on both sides in the window | other side already filled before this fill | abs(net) / gross of the wallet-window (share-weighted) | taker shares / all shares of the wallet-window | 5 s markout when the other side had filled before | when not |")
    print("|---|---|---|---|---|---|---|")
    for t in TIERS:
        g = e[e.tier == t]
        g = g.assign(flat=(g.w_net.abs() / g.w_gross), tk=g.w_taker_sh / g.w_gross)
        print(f"| {t} | {g.sz[g.opp_any].sum() / g.sz.sum():.0%} | {g.sz[g.opp_before].sum() / g.sz.sum():.0%} | {wm(g, 'flat'):.2f} | {wm(g, 'tk'):.0%} | {wm(g[g.opp_before], 'mo5'):+.2f} | {wm(g[~g.opp_before], 'mo5'):+.2f} |")
    print("\nC. Fill rate around Binance USD-M 4 bp moves against the maker (shares per second per move, as a multiple of the tier's own average one-sided rate)")
    bins = [(-5000, -2000), (-2000, -500), (-500, -100), (-100, 0), (0, 100), (100, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 5000)]
    print("| tier | " + " | ".join(f"{a}..{b} ms" for a, b in bins) + " | shares within +-500 ms of an adverse 4 bp move |")
    print("|---|" + "---|" * (len(bins) + 1))
    n4 = len(np.unique(np.round((e.x + e.next4).dropna().values / 100)))
    tot_s = hours * 3600.0
    for t in TIERS:
        g = e[e.tier == t]
        base = 0.5 * g.sz.sum() / tot_s
        cells = []
        for a, b in bins:
            if b <= 0:
                m = g.next4_adv & (-g.next4 >= a) & (-g.next4 < b)
            else:
                m = g.last4_adv & (g.since4 >= a) & (g.since4 < b)
            cells.append(f"{g.sz[m].sum() / (n4 * (b - a) / 1000.0) / base:.2f}")
        near = (g.next4_adv & (g.next4 < 500)) | (g.last4_adv & (g.since4 < 500))
        print(f"| {t} | " + " | ".join(cells) + f" | {g.sz[near].sum() / g.sz.sum():.1%} |")
    print(f"(4 bp moves in these hours: {n4}, {n4 / hours:.0f} an hour)")
    print("\nD. 5 s markout (c, share-weighted) and share of the tier's shares, by feature")
    cuts = {
        "position": [("at the touch", e.dist == 0), ("behind the touch", e.dist > 0), ("inside the spread", e.dist < 0)],
        "since the last 2 bp Binance move against the maker": [("< 250 ms", e.last2_adv & (e.since2 < 250)), ("250 ms - 1 s", e.last2_adv & (e.since2 >= 250) & (e.since2 < 1000)),
                                                                ("1 - 5 s", e.last2_adv & (e.since2 >= 1000) & (e.since2 < 5000)), ("> 5 s or last move in favour", ~(e.last2_adv & (e.since2 < 5000)))],
        "next 4 bp move against the maker": [("within 500 ms", e.next4_adv & (e.next4 < 500)), ("500 ms - 5 s", e.next4_adv & (e.next4 >= 500) & (e.next4 < 5000)), ("none within 5 s", ~(e.next4_adv & (e.next4 < 5000)))],
        "time left": [("> 240 s", e.left > 240), ("120-240 s", (e.left > 120) & (e.left <= 240)), ("30-120 s", (e.left > 30) & (e.left <= 120)), ("<= 30 s", e.left <= 30)],
        "fill size": [("< 20", e.sz < 20), ("20-100", (e.sz >= 20) & (e.sz < 100)), ("100-500", (e.sz >= 100) & (e.sz < 500)), (">= 500", e.sz >= 500)],
        "shown at the level just before": [("< 100", e["at"] < 100), ("100-500", (e["at"] >= 100) & (e["at"] < 500)), ("500-2000", (e["at"] >= 500) & (e["at"] < 2000)), (">= 2000", e["at"] >= 2000)],
        "level thinned in the 500 ms before (size now < half)": [("yes", e["at"] < 0.5 * e.at500), ("no", e["at"] >= 0.5 * e.at500)],
        "price zone": [("10-30c or 70-90c", (e.upx < 0.3) | (e.upx > 0.7)), ("30-70c", (e.upx >= 0.3) & (e.upx <= 0.7))],
    }  # fmt: skip
    print("| feature | value | " + " | ".join(f"{t}: share, 1 s, 5 s" for t in TIERS) + " |")
    print("|---|---|" + "---|" * len(TIERS))
    for name, opts in cuts.items():
        for lab, m in opts:
            cells = []
            for t in TIERS:
                tt = e.tier == t
                g = e[m & tt]
                cells.append(f"{g.sz.sum() / e.sz[tt].sum():.0%}, {wm(g, 'mo1'):+.2f}, {wm(g, 'mo5'):+.2f}")
            print(f"| {name} | {lab} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main(*sys.argv[1:])

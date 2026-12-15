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
    e = x[x.exact].copy()
    if "lvl_age" not in e.columns:
        e["lvl_age"] = e["lvl_traded"] = np.nan
    e["qfrac"] = e["at"] / (e.lvl_traded + e["at"]).replace(0, np.nan)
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
        "age of the price level when filled": [("< 100 ms", e.lvl_age < 100), ("100 ms - 1 s", (e.lvl_age >= 100) & (e.lvl_age < 1000)), ("1 - 10 s", (e.lvl_age >= 1000) & (e.lvl_age < 10000)),
                                               ("10 - 60 s", (e.lvl_age >= 10000) & (e.lvl_age < 60000)), (">= 60 s", e.lvl_age >= 60000), ("birth not seen", e.lvl_age.isna())],
        "maker shares filled at the level since its birth, before this fill": [("0 (first fill of the level)", e.lvl_traded <= 0), ("1-200", (e.lvl_traded > 0) & (e.lvl_traded < 200)),
                                                                               ("200-1000", (e.lvl_traded >= 200) & (e.lvl_traded < 1000)), (">= 1000", e.lvl_traded >= 1000)],
        "queue behind the fill: size still shown / (traded since birth + shown)": [("> 80% still shown", e.qfrac > 0.8), ("50-80%", (e.qfrac > 0.5) & (e.qfrac <= 0.8)), ("20-50%", (e.qfrac > 0.2) & (e.qfrac <= 0.5)), ("<= 20%", e.qfrac <= 0.2)],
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

def stability(root):
    """Per day: the same mid-tier wallets' markouts; shares a day; capital per window."""
    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{root}/fills-*.csv.gz"))], ignore_index=True)
    x = x[(x.upx >= 0.10) & (x.upx <= 0.90) & (x.left > 0) & (x.left <= 300) & x.exact].copy()
    x["dayreg"] = x.day + np.where(x.x >= NEX_MS, " NEX", "")
    hrs = x.groupby("dayreg").apply(lambda g: g.groupby(["day", "hh"]).ngroups)
    print("\nE. Stability by day (tiers fixed by NEX maker shares; hours read per day differ, see the hours column)")
    print("| day | hours read | " + " | ".join(f"{t}: shares k, 1 s, 5 s, 30 s, settlement" for t in TIERS) + " |")
    print("|---|---|" + "---|" * len(TIERS))
    for dr_, g in x.groupby("dayreg"):
        cells = []
        for t in TIERS:
            q = g[g.tier == t]
            cells.append(f"{q.sz.sum() / 1e3:.0f}, {wm(q, 'mo1'):+.2f}, {wm(q, 'mo5'):+.2f}, {wm(q, 'mo30'):+.2f}, {wm(q, 'set'):+.2f}")
        print(f"| {dr_} | {hrs[dr_]} | " + " | ".join(cells) + " |")
    m = x[x.tier == "mid"]
    top = m.groupby("w").sz.sum().sort_values(ascending=False).head(30).index
    rows = []
    for w in top:
        g = m[m.w == w]
        per = g.groupby("dayreg").apply(lambda q: pd.Series({"sh": q.sz.sum(), "mo5": wm(q, "mo5"), "mo1": wm(q, "mo1")}))
        per = per[per.sh >= 2000]
        cap = g.assign(cost=g.sz * np.where(g.dr > 0, g.upx, 1 - g.upx)).groupby(["dayreg", "e"]).agg(cost=("cost", "sum"), net=("w_net", "first"), gross=("w_gross", "first"))
        nexg = g[g.x >= NEX_MS]
        nh = max(nexg.groupby(["day", "hh"]).ngroups, 1)
        rows.append(dict(w=w[:8], rank=int(g["rank"].iloc[0]), days=len(per), pos5=int((per.mo5 > 0).sum()), pos1=int((per.mo1 > 0).sum()), mo5=wm(g, "mo5"), mo5_min=per.mo5.min() if len(per) else np.nan,
                         sh_day=nexg.sz.sum() / nh * 24, win_cost_med=cap.cost.median(), win_cost_p90=cap.cost.quantile(0.9), flat=1 - (cap.net.abs() / cap.gross).median(),
                         size_med=g.sz.median(), at_touch=g.sz[g.dist == 0].sum() / g.sz[g.dist.notna()].sum(), thick=g.sz[g["at"] >= 500].sum() / g.sz[g["at"].notna()].sum()))  # fmt: skip
    r = pd.DataFrame(rows)
    print(f"\nThe 30 largest mid-tier wallets (by maker shares in the hours read): day-regimes with >= 2,000 shares each; a wallet-day is positive if its share-weighted 5 s markout is > 0")
    print("| wallet | rank | days seen | days positive at 5 s | at 1 s | 5 s markout, all days c | worst day c | maker shares a day on NEX | $ bought per window: median | p90 | median share of a window's gross that is offset | median fill | shares at the touch | shares at a level showing >= 500 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for q in r.itertuples():
        print(f"| {q.w} | {q.rank} | {q.days} | {q.pos5} | {q.pos1} | {q.mo5:+.2f} | {q.mo5_min:+.2f} | {q.sh_day:,.0f} | {q.win_cost_med:,.0f} | {q.win_cost_p90:,.0f} | {q.flat:.0%} | {q.size_med:.0f} | {q.at_touch:.0%} | {q.thick:.0%} |")
    print(f"wallet-days: {int(r.days.sum())}, positive at 5 s: {int(r.pos5.sum())} ({r.pos5.sum() / max(r.days.sum(), 1):.0%}); wallets positive on every day seen (>= 3 days): {int(((r.pos5 == r.days) & (r.days >= 3)).sum())} of {int((r.days >= 3).sum())}; wallets with a positive all-day 5 s markout: {int((r.mo5 > 0).sum())} of {len(r)}")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] == "stability":
        stability(sys.argv[1])
    else:
        main(*sys.argv[1:])

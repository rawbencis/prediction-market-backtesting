"""B2 tables from cache/takers (nex/takers.py). Wallets are shown as the first 6 hex characters only.
Usage: python nex/takers_report.py cache/takers
"""

import glob
import sys

import numpy as np
import pandas as pd

HOURS = {"legacy": None, "nex": None}


def rd(dirn, k):
    fs = sorted(glob.glob(f"{dirn}/{k}-*.csv"))
    return pd.concat([pd.read_csv(f) for f in fs], ignore_index=True) if fs else pd.DataFrame()


def main(dirn):
    w = rd(dirn, "wal")
    w = w[w.reg != "pause"].assign(regime=lambda x: np.where(x.reg == "legacy", "legacy", "nex"))
    w["grp"] = np.where((w.asset == "btc") & (w.tf == 5), "btc 5m", np.where(w.asset == "btc", "btc 15m", "alts"))
    dayfrac = w.groupby("regime").day.nunique()
    print(f"census days per regime: {dayfrac.to_dict()} (12-14 is split: legacy 00:00-06:00, NEX from 08:05)")
    print("\nB2a. Wallets and concentration per market group and role (whole period per regime; P&L settled, takers after fee)")
    print("| regime | group | role | wallets | fills | shares | $ notional | top-10 wallets' share of shares | P&L $ | P&L c/share | wallets with P&L > 0 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for (rg, g, role), x in w.groupby(["regime", "grp", "role"]):
        a = x.groupby("w")[["fills", "sh", "usd", "pnl", "sh_set"]].sum()
        top = a.sh.nlargest(10).sum() / a.sh.sum()
        print(f"| {rg} | {g} | {role} | {len(a):,} | {int(a.fills.sum()):,} | {a.sh.sum():,.0f} | {a.usd.sum():,.0f} | {top:.0%} | {a.pnl.sum():+,.0f} | {100 * a.pnl.sum() / max(a.sh_set.sum(), 1):+.2f} | {(a.pnl > 0).mean():.0%} |")
    print("\nB2b. Takers by size class (shares taken in the regime, all markets): who pays")
    print("| regime | class | wallets | share of taker shares | P&L c/share | P&L $ |")
    print("|---|---|---|---|---|---|")
    t = w[w.role == "taker"].groupby(["regime", "w"])[["sh", "pnl", "sh_set"]].sum().reset_index()
    for rg, x in t.groupby("regime"):
        r = x.sh.rank(ascending=False)
        for lab, sel in (("top 10", r <= 10), ("11-100", (r > 10) & (r <= 100)), ("101-1000", (r > 100) & (r <= 1000)), ("rest", r > 1000)):
            y = x[sel]
            if len(y):
                print(f"| {rg} | {lab} | {len(y):,} | {y.sh.sum() / x.sh.sum():.0%} | {100 * y.pnl.sum() / max(y.sh_set.sum(), 1):+.2f} | {y.pnl.sum():+,.0f} |")
    print("\nB2c. Makers by size class (resting side; no rebate counted)")
    print("| regime | class | wallets | share of maker shares | P&L c/share | P&L $ |")
    print("|---|---|---|---|---|---|")
    m = w[w.role == "maker"].groupby(["regime", "w"])[["sh", "pnl", "sh_set"]].sum().reset_index()
    for rg, x in m.groupby("regime"):
        r = x.sh.rank(ascending=False)
        for lab, sel in (("top 3", r <= 3), ("4-10", (r > 3) & (r <= 10)), ("11-100", (r > 10) & (r <= 100)), ("rest", r > 100)):
            y = x[sel]
            if len(y):
                print(f"| {rg} | {lab} | {len(y):,} | {y.sh.sum() / x.sh.sum():.0%} | {100 * y.pnl.sum() / max(y.sh_set.sum(), 1):+.2f} | {y.pnl.sum():+,.0f} |")
    print("\nB2d. Did the large wallets change? Top 20 by shares in each regime and their rank in the other")
    for role, tab in (("taker", t), ("maker", m)):
        p = tab.pivot(index="w", columns="regime", values="sh").fillna(0)
        if not {"legacy", "nex"} <= set(p.columns):
            continue
        rk = p.rank(ascending=False)
        for rg, other in (("legacy", "nex"), ("nex", "legacy")):
            top = rk[rk[rg] <= 20].index
            still = int((rk.loc[top, other] <= 20).sum())
            gone = int((p.loc[top, other] == 0).sum())
            print(f"{role}: of the top 20 in {rg}, {still} are in the top 20 in {other}, {gone} have no fill there; their share of {rg} shares {p.loc[top, rg].sum() / p[rg].sum():.0%}, of {other} shares {p.loc[top, other].sum() / p[other].sum():.0%}")
    f = rd(dirn, "fast")
    if len(f):
        f["regime"] = np.where(f.sreg == "legacy", "legacy", "nex")
        f = f[f.sreg != "pause"]
        f["bucket"] = pd.cut(f.dt, [-201, -1, 150, 300, 500], labels=["-200..0 ms", "0-150", "150-300", "300-500"])
        f["btc"] = np.where(f.asset == "btc", "btc", "alts")
        print("\nB2e. Taker fills in the favoured token around a >= 4 bp Binance move (print time - Binance trade time); joined census rows only")
        print("| regime | group | print - T | fills | wallets | shares | top-3 wallets' share | paid - seen ask (c) | P&L c/share |")
        print("|---|---|---|---|---|---|---|---|---|")
        for (rg, g, b), x in f.groupby(["regime", "btc", "bucket"], observed=True):
            a = x.groupby("w").sz.sum()
            print(f"| {rg} | {g} | {b} | {len(x):,} | {len(a):,} | {x.sz.sum():,.0f} | {a.nlargest(3).sum() / a.sum():.0%} | {100 * ((x.tpx - x.seen) * x.sz).sum() / x.sz.sum():+.2f} | {100 * x.pnl.sum() / x.sz[x.pnl.notna()].sum():+.2f} |")
        print("\nTop fast wallets (0-300 ms), per regime: wallet prefix, fills, shares, P&L c/share")
        for rg, x in f[(f.dt >= 0) & (f.dt <= 300)].groupby("regime"):
            a = x.groupby("w").agg(fills=("sz", "size"), sh=("sz", "sum"), pnl=("pnl", "sum")).nlargest(8, "sh")
            print(rg + ": " + "; ".join(f"{i[:6]} {int(r.fills)} / {r.sh:,.0f} / {100 * r.pnl / r.sh:+.1f}" for i, r in a.iterrows()))


if __name__ == "__main__":
    main(sys.argv[1])

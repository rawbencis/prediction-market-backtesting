"""Aggregate cache/scan/*.csv (nex/scan.py) by regime: A2 lag tables, A4 book dynamics, B4 volume and depth.
Usage: python nex/scan_report.py cache/scan
"""

import glob
import sys

import numpy as np
import pandas as pd

LIFE = (10, 30, 100, 300, 1000, 3000, 10000)


def rd(dirn, k):
    return pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{dirn}/{k}-*.csv"))], ignore_index=True)


def main(dirn):
    lag, rate, book, tr = (rd(dirn, k) for k in ("lag", "rate", "book", "tr"))
    rate, book, tr = (t[t.reg != "pause"].assign(regime=lambda x: np.where(x.reg == "legacy", "legacy", "nex")) for t in (rate, book, tr))
    # lag rows have no regime: by day/hour
    hh = lag.day + " " + lag.hour.astype(str).str.zfill(2)
    lag["regime"] = np.where(hh < "2026-12-14 06", "legacy", np.where(hh >= "2026-12-14 09", "nex", "pause"))
    lag = lag[lag.regime != "pause"]
    print("A2a. Recorded feed lag per market-minute (local receipt - exchange ms), top-of-book rows. Each cell: median over minutes (p90 over minutes)")
    print("| regime | asset | tf | market-minutes | rows/min | p10 | p50 | p90 | p99 | minutes with p90 > 250 ms | p50 > 250 ms | p90 > 1 s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (rg, a, tf), g in lag.groupby(["regime", "asset", "tf"]):
        c = lambda col: f"{g[col].median():.0f} ({g[col].quantile(0.9):.0f})"  # noqa: E731
        print(f"| {rg} | {a} | {tf} | {len(g):,} | {g.n.median():.0f} | {c('p10')} | {c('p50')} | {c('p90')} | {c('p99')} | {(g.p90 > 250).mean():.1%} | {(g.p50 > 250).mean():.1%} | {(g.p90 > 1000).mean():.1%} |")
    print("\nA2b. NEX: share of market-minutes with p90 lag > 250 ms by UTC hour (all assets), and BTC 5m median p50")
    n = lag[lag.regime == "nex"]
    g = n.groupby(["day", "hour"])
    t = pd.DataFrame({"late": g.apply(lambda x: (x.p90 > 250).mean(), include_groups=False), "rows": g.n.sum() / 3600})
    b5 = n[(n.asset == "btc") & (n.tf == 5)].groupby(["day", "hour"]).p50.median()
    print("| day hour | minutes late | pm rows/s (all markets) | BTC 5m p50 lag |")
    print("|---|---|---|---|")
    for (dy, h), r in t.iterrows():
        print(f"| {dy[5:]} {h:02d} | {r.late:.0%} | {r.rows:.0f} | {b5.get((dy, h), np.nan):.0f} |")
    print("\nA2d. Stalled market-minutes (even the best 10% of rows > 1 s late), NEX, by market; and how long stalls last")
    n = n.sort_values(["asset", "tf", "day", "hour", "minute"]).copy()
    n["st"] = n.p10 > 1000
    print("| asset | tf | market-minutes | stalled | median p10 lag in a stall (ms) | p90 |")
    print("|---|---|---|---|---|---|")
    for (a, tf), g in n.groupby(["asset", "tf"]):
        print(f"| {a} | {tf} | {len(g):,} | {g.st.mean():.1%} | {g.p10[g.st].median():.0f} | {g.p10[g.st].quantile(0.9):.0f} |")
    h = n.groupby(["day", "hour"]).st.mean()
    print("stalled share by hour: " + " ".join(f"{dy[8:]}/{hh:02d}:{v:.0%}" for (dy, hh), v in h.items()))
    lg = lag[lag.regime == "legacy"]
    print(f"legacy: stalled market-minutes {(lg.p10 > 1000).mean():.3%} of {len(lg):,}")
    k = n.asset + n.tf.astype(str)
    run = (n.st != n.st.shift()) | (k != k.shift())
    rl = n.groupby(run.cumsum()).agg(st=("st", "first"), n=("st", "size"))
    rl = rl[rl.st].n
    if len(rl):
        print(f"stall episodes {len(rl)}; length in minutes p50 {rl.median():.0f}, p90 {rl.quantile(0.9):.0f}, max {rl.max()}")
    print("\nA2c. Lag by top-of-book rows in the same exchange second, same market (mean of per-second median lag, ms; seconds in brackets)")
    r = rate.copy()
    r["w"] = r.secs * r.lag50_mean
    for grp, sel in (("btc 5m", (r.asset == "btc") & (r.tf == 5)), ("all others", ~((r.asset == "btc") & (r.tf == 5)))):
        g = r[sel].groupby(["regime", "rb"])[["secs", "w"]].sum()
        g["lag"] = g.w / g.secs
        print(f"{grp}: " + " | ".join(f"{rg} >={rb}/s {v.lag:.0f} ({int(v.secs):,})" for (rg, rb), v in g.iterrows()))
    print("\nA4/B4. Book in exchange time (time-weighted over recorded windows; touch = best level only)")
    print("| regime | asset | tf | s left | hours covered | two-sided | one-sided | empty | spread c | bid size | ask size | best-price changes / min | rows / s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    cols = [c for c in book.columns if c not in ("day", "hour", "reg", "asset", "tf", "lb", "regime")]
    B = book.groupby(["regime", "asset", "tf", "lb"])[cols].sum()
    for (rg, a, tf, lb), v in B.iterrows():
        if v.T_ms <= 0:
            continue
        print(f"| {rg} | {a} | {tf} | {lb}+ | {v.T_ms / 3.6e6:.1f} | {v.two_ms / v.T_ms:.1%} | {v.one_ms / v.T_ms:.1%} | {v.none_ms / v.T_ms:.1%} |"
              f" {v.spread_ms / max(v.two_ms, 1) / 100:.2f} | {v.bs_ms / max(v.two_ms, 1):.0f} | {v.ks_ms / max(v.two_ms, 1):.0f} | {v.px_changes / v.T_ms * 60000:.1f} | {v.rows / v.T_ms * 1000:.1f} |")  # fmt: skip
    print("\nA4b. Lifetime of a best price (both sides, runs ended by a price change), share of runs by duration")
    lc = [c for c in B.columns if c.startswith("life_")]
    lab = ["<10 ms"] + [f"{LIFE[i]}-{LIFE[i + 1]}" for i in range(len(LIFE) - 1)] + [">=10 s"]
    print("| regime | asset | tf | runs | " + " | ".join(lab) + " |")
    print("|---|---|---|---|" + "---|" * len(lab))
    L = book.groupby(["regime", "asset", "tf"])[lc].sum()
    for (rg, a, tf), v in L.iterrows():
        tot = v.sum()
        if tot:
            print(f"| {rg} | {a} | {tf} | {int(tot):,} | " + " | ".join(f"{v.get(f'life_{i}', 0) / tot:.0%}" for i in range(len(lab))) + " |")
    print("\nB4. Prints per recorded hour, by regime")
    print("| regime | asset | tf | hours | prints/h | shares/h | $/h | fee field 0 | tx hash empty | print lag p50 (median of hours) | p90 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for (rg, a, tf), g in tr.groupby(["regime", "asset", "tf"]):
        h = g.groupby(["day", "hour"]).ngroups
        print(f"| {rg} | {a} | {tf} | {h} | {g.prints.sum() / h:,.0f} | {g.shares.sum() / h:,.0f} | {g.usd.sum() / h:,.0f} | {g.fee0.sum() / g.prints.sum():.1%} |"
              f" {g.tx_empty.sum() / g.prints.sum():.1%} | {g.lag50.median():.0f} | {g.lag90.median():.0f} |")  # fmt: skip


if __name__ == "__main__":
    main(sys.argv[1])

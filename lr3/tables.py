"""Part 1 / V3 tables from lr3/out/part1_signals.csv and v3_trades.csv (dev, descriptive)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"
D = (50, 100, 160, 300, 500, 1000)


def q3(v):
    v = np.asarray(v, float)
    v = v[~np.isnan(v)]
    return " / ".join(f"{np.quantile(v, q):.0f}" for q in (0.1, 0.5, 0.9)) if len(v) else "-"


def row(name, g):
    r = [name, f"{len(g):,}", f"{len(g) / g['day'].nunique():.0f}"]
    r += [f"{100 * g[f'o{d}'].mean():.0f}%" for d in D]
    r += [q3(g["first"])]
    return "| " + " | ".join(r) + " |"


def main():
    p = pd.read_csv(OUT / "part1_signals.csv")
    hdr = "| set | signals | per day | " + " | ".join(f"+{d}" for d in D) + " | first reprice ms p10 / p50 / p90 |"
    print(hdr)
    print("|" + "---|" * (4 + len(D)))
    print(row("all (30-900 s left)", p))
    for k in ("712772", "763239", "other", "none"):
        g = p[p["maker"].astype(str) == k]
        if len(g):
            print(row(f"maker on top (proxy): {k}", g))
    for k in ("<=2c", "3-4c", ">4c"):
        g = p[p["spb"] == k]
        if len(g):
            print(row(f"spread {k}", g))
    for k in ("900-300", "300-120", "120-30"):
        print(row(f"time left {k} s", p[p["tlb"] == k]))
    print(row("primary range (30-300 s left)", p[(p["tl"] >= 30) & (p["tl"] < 300)]))
    print()
    print("Polymarket R-D3 (Dublin, BTC 5m): still hittable 91% at +100 ms, 74% at +250, 51% at +500, 29% at +1,000.")
    print()
    v = pd.read_csv(OUT / "v3_trades.csv")
    print(f"V3 favoured-side taker trades within 500 ms after a primary signal: {len(v):,} trades, {v['q'].sum():,.0f} shares, "
          f"{v['e'].nunique()} windows")
    print(f"  c/share to settlement net of fee: {100 * v['pnl'].sum() / v['q'].sum():+.2f}; "
          f"time after seen (ms) p10/p50/p90: {q3(v['dt'])}")
    rng = np.random.default_rng(7)
    ue = v["e"].unique()
    g = v.groupby("e")[["pnl", "q"]].sum().loc[ue]
    bs = []
    for _ in range(2000):
        k = rng.integers(0, len(ue), len(ue))
        bs.append(g["pnl"].values[k].sum() / g["q"].values[k].sum())
    print(f"  90% CI (bootstrap by window): {100 * np.quantile(bs, .05):+.2f} .. {100 * np.quantile(bs, .95):+.2f}")
    for lo, hi in ((0, 160), (160, 500)):
        s = v[(v["dt"] > lo) & (v["dt"] <= hi)]
        print(f"  trades {lo}-{hi} ms after seen: {len(s):,}, {s['q'].sum():,.0f} sh, {100 * s['pnl'].sum() / max(s['q'].sum(), 1):+.2f} c/sh")
    top = v.groupby("taker")["q"].sum().sort_values(ascending=False).head(5)
    for t, q in top.items():
        s = v[v["taker"] == t]
        print(f"  taker {t}: {q:,.0f} sh ({100 * q / v['q'].sum():.0f}%), {100 * s['pnl'].sum() / s['q'].sum():+.2f} c/sh, "
              f"dt p50 {s['dt'].median():.0f} ms")
    mk = v.groupby("maker")["q"].sum().sort_values(ascending=False).head(3)
    print("  makers hit: " + ", ".join(f"{m} {100 * q / v['q'].sum():.0f}%" for m, q in mk.items()))


if __name__ == "__main__":
    main()

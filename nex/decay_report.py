"""Tables for nex/decay_all.py output. Usage: python nex/decay_report.py cache/decay [--value]"""

import glob
import sys

import numpy as np
import pandas as pd

TAKE_WIN = {"legacy": (-5, 80), "nex150": (-5, 80), "nex100": (-5, 80)}


def load(dirn):
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{dirn}/sig-*.csv"))], ignore_index=True)
    d = d[(d.reg != "pause") & (d.stale == 0)].copy()
    d["regime"] = np.where(d.reg == "legacy", "legacy", "nex")
    lo, hi = TAKE_WIN["legacy"]
    d["end"] = np.where(d.pull_ms.isna(), "stays", np.where(d.take_dt.between(lo, hi), "taken", "pulled"))
    return d


def se(p, n):
    return (p * (1 - p) / max(n, 1)) ** 0.5


def main():
    d = load(sys.argv[1])
    print("take_dt (print time - pull time, ms) for |dt| <= 300: quantiles by regime")
    for rg, h in d[d.take_dt.abs() <= 300].groupby("regime"):
        print(rg, len(h), np.percentile(h.take_dt, [5, 25, 50, 75, 95]).round(0))
    print("\n| asset | tf | bp | regime | n | alive at T+0 | +50 | +100 | +200 | +500 | at own match (150 ms) | (100 ms) | taken / pulled / stays | pull p50 ms | bn lag p50 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (a, tf, bp, rg), h in d[d.left >= 30].groupby(["asset", "tf", "bp", "regime"]):
        n = len(h)
        if n < 15:
            continue
        f = lambda c: f"{h[c].mean():.0%}±{se(h[c].mean(), n):.0%}"  # noqa: E731
        e = h.end.value_counts(normalize=True)
        print(f"| {a} | {tf} | {bp} | {rg} | {n} | {f('al_0')} | {f('al_50')} | {f('al_100')} | {f('al_200')} | {f('al_500')} | {f('own150')} | {f('own100')} |"
              f" {e.get('taken', 0):.0%} / {e.get('pulled', 0):.0%} / {e.get('stays', 0):.0%} | {h.pull_ms.median():.0f} | {h.bn_lag.median():.0f} |")  # fmt: skip
    if "--left" in sys.argv:
        d["lb"] = pd.cut(d.left, [5, 30, 60, 120, 300, 900])
        print("\nBy time left (bp 4 and 8 pooled per asset/tf): n, own150")
        for (a, tf, rg), h in d[d.bp >= 4].groupby(["asset", "tf", "regime"]):
            print(a, tf, rg, " ".join(f"{lb}: {len(x)}/{x.own150.mean():.0%}" for lb, x in h.groupby("lb", observed=True)))


if __name__ == "__main__":
    main()

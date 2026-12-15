"""B6: how do maker fills differ by wallet tier? Public census (act-*.bin, 1 s stamps) joined to the exchange-time book.
Per resting fill: UP-equivalent direction and price, book mid 1 s before and 2/5/30 s after the stamped second, spread,
time left. Tiers by NEX maker shares (cache/takers/wal-*.csv): top 10, 11-100, rest.
Usage: python nex/makers.py --days 2026-12-13..2026-12-15 --out cache/makers     |     --report cache/makers
"""

import argparse
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.scan import days
from nex.takers import ADT, act_frame
from nex.winners import load as load_winners

HS = (2, 5, 30)


def mid_at(xx, mid, t_ms):
    j = np.searchsorted(xx, t_ms, "right") - 1
    out = np.where(j >= 0, mid[np.maximum(j, 0)], np.nan)
    return out


def hour(rec, day, hh, W):
    af, pf = rec / day / f"act-{hh}.bin", rec / day / f"pm-{hh}.bin"
    if not (af.exists() and pf.exists()):
        return None
    f = act_frame(np.fromfile(af, ADT))
    f = f[~f.taker]
    if not len(f):
        return None
    mm = np.memmap(pf, dtype=d.PM_DT, mode="r")
    col_a = np.asarray(mm["a"])
    parts = []
    for ai, asset in enumerate(d.ASSETS):
        fa = f[f.a == ai]
        if not len(fa):
            continue
        m = np.array(mm[col_a == ai])
        for (tf, e), g in fa.groupby(["tf", "e"]):
            q = m[(m["tf"] == tf) & (m["e"] == e)]
            if len(q) < 10:
                continue
            q = q[np.argsort(q["x"], kind="stable")]
            xx = q["x"].astype(np.int64)
            b, k = q["b"].astype(float), q["k"].astype(float)
            mid = np.where((b > 0) & (k > 0), (b + k) / 2e4, np.nan)
            spr = np.where((b > 0) & (k > 0), (k - b) / 100.0, np.nan)
            ts = g.ts.values.astype(np.int64) * 1000
            dr = np.where((g.sd.values == 0) == (g.tok.values == 0), 1.0, -1.0)  # +1 = the fill makes the wallet long UP
            upx = np.where(g.tok.values == 0, g.p.values, 1 - g.p.values)
            o = dict(day=day, reg=g.reg.values, asset=asset, tf=tf, e=e, w=g.w.values, sz=g.sz.values, upx=upx, dr=dr, left=e + tf * 60 - g.ts.values,
                     pre=(mid_at(xx, mid, ts - 1000) - upx) * dr * 100, spr=mid_at(xx, spr, ts - 1000),
                     mom=(mid_at(xx, mid, ts - 1000) - mid_at(xx, mid, ts - 6000)) * dr * 100)  # fmt: skip
            end = (e + tf * 60) * 1000
            for h in HS:
                v = (mid_at(xx, mid, ts + 1000 + h * 1000) - upx) * dr * 100
                v[ts + 1000 + h * 1000 > min(end, int(xx[-1]))] = np.nan
                o[f"mo{h}"] = v
            w = W.get(f"{asset}-updown-{tf}m-{e}")
            o["set"] = (((w == "UP") * 1.0 - upx) * dr * 100) if w else np.nan
            parts.append(pd.DataFrame(o))
        del m
    return pd.concat(parts, ignore_index=True) if parts else None


METS = ("pre", "spr", "mom", "mo2", "mo5", "mo30", "set", "left")


def tiers():
    wal = pd.concat([pd.read_csv(f) for f in sorted(glob.glob("cache/takers/wal-*.csv"))])
    wal = wal[(wal.role == "maker") & (wal.reg != "pause") & (wal.reg != "legacy")]
    return wal.groupby("w").sh.sum().rank(ascending=False, method="first")


def run(a):
    W = load_winners("cache/winners.csv")
    rank = tiers()
    a.out.mkdir(parents=True, exist_ok=True)
    for day in days(a.days):
        if (a.out / f"mk-{day}.csv").exists():
            continue
        agg = []
        for h in range(24):
            x = hour(a.rec, day, f"{h:02d}", W)
            if x is None:
                continue
            x = x[x.reg != "pause"].copy()
            x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
            x["grp"] = np.where((x.asset == "btc") & (x.tf == 5), "btc 5m", np.where(x.asset == "btc", "btc 15m", "others"))
            r = x.w.map(rank)
            x["tier"] = np.where(r <= 10, "1 top 10", np.where(r <= 100, "2 rank 11-100", "3 rest"))
            x["zone"] = pd.cut(x.upx, [-0.01, 0.1, 0.3, 0.7, 0.9, 1.01], labels=["<10", "10-30", "30-70", "70-90", ">90"]).astype(str)
            x["lb"] = pd.cut(x.left, [-10**6, 30, 120, 10**6], labels=["<=30 s", "30-120", ">120"]).astype(str)
            cols = {"fills": np.ones(len(x)), "sz": x.sz.values}
            for m in METS:
                v = x[m].values.astype(float)
                ok = np.isfinite(v)
                cols[f"s_{m}"] = np.where(ok, v * x.sz.values, 0.0)
                cols[f"w_{m}"] = np.where(ok, x.sz.values, 0.0)
            y = pd.concat([x[["regime", "grp", "tier", "zone", "lb"]].reset_index(drop=True), pd.DataFrame(cols)], axis=1)
            agg.append(y.groupby(["regime", "grp", "tier", "zone", "lb"], as_index=False).sum())
        if agg:
            z = pd.concat(agg).groupby(["regime", "grp", "tier", "zone", "lb"], as_index=False).sum()
            z.insert(0, "day", day)
            z.to_csv(a.out / f"mk-{day}.csv", index=False)
            print(day, int(z.fills.sum()), flush=True)


def line(q):
    f = lambda m: q[f"s_{m}"].sum() / max(q[f"w_{m}"].sum(), 1e-9)  # noqa: E731
    return f


def report(p):
    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{p}/mk-*.csv"))], ignore_index=True)
    print("days:", {k: sorted(g.day.unique()) for k, g in x.groupby("regime")}, "| tiers by NEX maker shares (the same wallets in both regimes)")
    print("| regime | market | tier | fills | shares M | edge vs mid 1 s before c | spread c | mid move in the 5 s before, in the fill's favour c | markout 2 s | 5 s | 30 s | settlement c | mean s left | shares in last 30 s | shares at <10c or >90c |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (rg, g, t), q in x.groupby(["regime", "grp", "tier"]):
        f, w = line(q), q.sz.sum()
        print(f"| {rg} | {g} | {t[2:]} | {int(q.fills.sum()):,} | {w / 1e6:.2f} | {f('pre'):+.2f} | {f('spr'):.2f} | {f('mom'):+.2f} | {f('mo2'):+.2f} | {f('mo5'):+.2f} | {f('mo30'):+.2f} | "
              f"{f('set'):+.2f} | {f('left'):.0f} | {q[q.lb == '<=30 s'].sz.sum() / w:.1%} | {q[q.zone.isin(['<10', '>90'])].sz.sum() / w:.1%} |")  # fmt: skip
    print("\nNEX by price zone / time left: 5 s markout c / settlement c / shares k (cells with > 20k shares)")
    n = x[(x.regime == "nex") & (x.tier != "3 rest")]
    for (g, t), q in n.groupby(["grp", "tier"]):
        cells = []
        for (z, lb), c in q.groupby(["zone", "lb"]):
            if c.sz.sum() > 20000:
                cells.append(f"{z}/{lb}: {line(c)('mo5'):+.2f} / {line(c)('set'):+.2f} / {c.sz.sum() / 1e3:.0f}")
        print(f"{g} | {t[2:]} | " + "; ".join(cells))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", type=Path, default=Path("cache/makers"))
    ap.add_argument("--report")
    a = ap.parse_args()
    report(a.report) if a.report else run(a)

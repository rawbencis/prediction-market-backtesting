"""C23 (frozen/C23_plan.json): Binance-move taker on the next BTC 5m window before it starts.
Usage: python nex/c23_prestart_bn.py OUT.csv DAY [DAY ...] ; python nex/c23_prestart_bn.py --report FILE.csv [T0_MS T1_MS]"""

import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d  # noqa: E402
from nex.c1_report import boot  # noqa: E402
from nex.winners import load as load_winners  # noqa: E402

BPS, LS = (2, 4), (1, 3)


def run(out, days):
    W = load_winners(str(Path.home() / "dublin-retest/winners.csv"))
    W.update(load_winners("cache/winners.csv"))
    with open(out, "w", newline="") as fo:
        wr = csv.writer(fo)
        wr.writerow(["day", "e", "bp", "t", "lead_s", "r", "up", "seen", "am", "sz", "win", "m1", "m5", "m0"])
        for day in days:
            n = 0
            for hh in range(24):
                fp, fb = d.REC / day / f"pm-{hh:02d}.bin", d.REC / day / f"bn-{hh:02d}.bin"
                if not (fp.exists() and fb.exists()):
                    continue
                bn = np.fromfile(fb, d.BN_DT)
                bn = bn[(bn["src"] == 1) & (bn["a"] == 0)]
                bn = bn[np.argsort(bn["T"], kind="stable")]
                T, pr, lo = bn["T"].astype(np.int64), bn["p"], bn["l"].astype(np.int64)
                del bn
                j = np.searchsorted(T, T - 500, "right") - 1
                r = np.where(j >= 0, (pr / pr[np.maximum(j, 0)] - 1) * 1e4, 0.0)
                pm = np.fromfile(fp, d.PM_DT)
                pm = pm[(pm["a"] == 0) & (pm["tf"] == 5) & (pm["b"] > 0) & (pm["k"] > 0)]
                pm = pm[pm["l"] < pm["e"].astype(np.int64) * 1_000_000]  # rows received before the start
                books = {}
                for e in np.unique(pm["e"]):
                    p = pm[pm["e"] == e]
                    books[int(e)] = (p[np.argsort(p["l"], kind="stable")], p[np.argsort(p["x"], kind="stable")])
                for bp in BPS:
                    last = -(10**18)
                    for i in np.flatnonzero(np.abs(r) >= bp):
                        t = int(lo[i])  # local receipt, us
                        if t - last < 1_000_000:
                            continue
                        last = t
                        e = (t // 1_000_000 // 300 + 1) * 300
                        lead = e - t / 1e6
                        if not 3 <= lead <= 40 or e not in books:
                            continue
                        pl, px = books[e]
                        s = np.searchsorted(pl["l"], t, "right") - 1
                        if s < 0 or t - int(pl["l"][s]) > 2_000_000:
                            continue
                        b, k = int(pl["b"][s]), int(pl["k"][s])
                        if not 6000 <= b + k <= 14000:
                            continue
                        up = r[i] > 0
                        seen = k if up else 10000 - b
                        m = np.searchsorted(px["x"], t // 1000 + 153, "right") - 1
                        if m < 0:
                            continue
                        am = int(px["k"][m]) if up else 10000 - int(px["b"][m])
                        sz = float(px["ks"][m]) if up else float(px["bs"][m])
                        win = W.get(f"btc-updown-5m-{e}")
                        if win is None:
                            continue
                        mo = []
                        xm = t // 1000 + 153
                        for tt in (xm + 1000, xm + 5000, e * 1000 - 1):  # favoured token's mid later, 1e-4 $
                            q = np.searchsorted(px["x"], min(tt, e * 1000 - 1), "right") - 1
                            mu = (int(px["b"][q]) + int(px["k"][q])) / 2
                            mo.append(mu if up else 10000 - mu)
                        wr.writerow([day, e, bp, t // 1000, round(lead, 1), round(float(r[i]), 2), int(up), seen, am, sz, int((win == "UP") == up), *mo])
                        n += 1
            print(day, n, flush=True)


def report(f, t0=0, t1=10**18):
    x = pd.read_csv(f)
    x = x[(x.t >= t0) & (x.t < t1)]
    print(f"days: {x.day.nunique()} | windows with a signal: {x.e.nunique()}")
    print("| BP | L c | signals | ask still at or below the seen ask at match | windows filled | paid c | paid over the seen ask c | won | net c/share [90% CI] | SE c |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    ok, n = [], 0
    for bp in BPS:
        g = x[x.bp == bp]
        for L in LS:
            fl = g[(g.am <= g.seen + L * 100) & (g.sz >= 5)].sort_values("t").drop_duplicates("e")
            p = fl.am / 1e4
            v = ((fl.win - p - 0.05 * p * (1 - p)) * 100).values
            lo, hi = boot(v, fl.e.values) if len(fl) >= 20 else (np.nan, np.nan)
            n += 1
            if len(fl) >= 100 and v.mean() >= 1.0 and lo > 0:
                ok.append((bp, L))
            if "m1" in fl.columns and len(fl):
                print(f"|   | markout of these fills vs the mid, c: +1 s {((fl.m1 - fl.am) / 100).mean():+.2f}, +5 s {((fl.m5 - fl.am) / 100).mean():+.2f}, at the start {((fl.m0 - fl.am) / 100).mean():+.2f} (SE {((fl.m0 - fl.am) / 100).std() / np.sqrt(len(fl)):.2f}) | | | | | | | | |")
            print(f"| {bp} | {L} | {len(g)} | {(g.am <= g.seen).mean():.0%} | {len(fl)} | {fl.am.mean() / 100:.1f} | {((fl.am - fl.seen) / 100).mean():+.2f} | {fl.win.mean():.1%} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | {v.std() / np.sqrt(max(len(v), 1)):.2f} |")
    print(f"\ncells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.2")


if __name__ == "__main__":
    if sys.argv[1] == "--report":
        report(sys.argv[2], *[int(a) for a in sys.argv[3:5]])
    else:
        Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
        run(sys.argv[1], sys.argv[2:])

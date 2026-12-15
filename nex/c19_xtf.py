"""C19 (frozen/C19_plan.json): BTC 5m mid move as the trigger for a taker on BTC 15m.
Usage: python nex/c19_xtf.py DAY [DAY ...]   -> cache/c19/sig-DAY.csv ; python nex/c19_xtf.py --report"""

import csv
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d  # noqa: E402
from nex.c1_report import boot  # noqa: E402
from nex.winners import load as load_winners  # noqa: E402

THS, LS, NEX_MS = (2, 3), (1, 3), 1797235500000
OUT = Path("cache/c19")


def hour(day, hh, W, wr):
    f = d.REC / day / f"pm-{hh:02d}.bin"
    if not f.exists():
        return 0
    pm = np.fromfile(f, d.PM_DT)
    pm = pm[(pm["a"] == 0) & (pm["b"] > 0) & (pm["k"] > 0)]
    p5, p15 = pm[pm["tf"] == 5], pm[pm["tf"] == 15]
    p15l = p15[np.argsort(p15["l"], kind="stable")]
    p15x = p15[np.argsort(p15["x"], kind="stable")]
    n = 0
    for e in np.unique(p5["e"]):
        w = p5[p5["e"] == e]
        w = w[np.argsort(w["l"], kind="stable")]
        lt = w["l"].astype(np.int64)
        mid = (w["b"].astype(np.int64) + w["k"].astype(np.int64)) / 2
        j = np.searchsorted(lt, lt - 300_000, "right") - 1
        ok = (j >= 0) & (lt - lt[np.maximum(j, 0)] <= 2_300_000)
        mj = mid[np.maximum(j, 0)]
        ok &= (mid >= 1000) & (mid <= 9000) & (mj >= 1000) & (mj <= 9000)
        ok &= (lt >= (int(e) + 10) * 1_000_000) & (lt <= (int(e) + 270) * 1_000_000)
        dm = (mid - mj) / 100  # cents
        for th in THS:
            last = -(10**18)
            for i in np.flatnonzero(ok & (np.abs(dm) >= th)):
                t = int(lt[i])
                if t - last < 5_000_000:
                    continue
                last = t
                up = dm[i] > 0
                e15 = t // 1_000_000 // 900 * 900
                if (e15 + 900) * 1_000_000 - t < 60_000_000:
                    continue
                s = np.searchsorted(p15l["l"], t, "right") - 1
                if s < 0 or p15l["e"][s] != e15 or t - int(p15l["l"][s]) > 2_000_000:
                    continue
                seen = int(p15l["k"][s]) if up else 10000 - int(p15l["b"][s])
                if not 2000 <= seen <= 8000:
                    continue
                xm = t // 1000 + 153
                m = np.searchsorted(p15x["x"], xm, "right") - 1
                if m < 0 or p15x["e"][m] != e15:
                    continue
                am = int(p15x["k"][m]) if up else 10000 - int(p15x["b"][m])
                win = W.get(f"btc-updown-15m-{e15}")
                wr.writerow([day, e15, int(e), t // 1000, th, round(float(dm[i]), 2), int(up), seen, am, "" if win is None else int((win == "UP") == up)])
                n += 1
    return n


def report():
    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(OUT / "sig-*.csv")))], ignore_index=True)
    x["reg"] = np.where(x.t >= NEX_MS, "nex", np.where(x.day == "2026-12-14", "skip", "legacy"))
    x = x[(x.reg != "skip") & x.win.notna()]
    print("| regime | TH c | L c | signals | 15m windows | ask still at or below the seen ask at match | fills | fill share | fill price - seen ask c | net c/share [90% CI] |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    ok, n = [], 0
    for (reg, th), g in x.groupby(["reg", "th"]):
        for L in LS:
            f = g[g.am <= g.seen + L * 100]
            p = f.am / 1e4
            v = ((f.win - p - 0.05 * p * (1 - p)) * 100).values
            lo, hi = boot(v, f.e15.values) if len(f) >= 20 else (np.nan, np.nan)
            if reg == "nex":
                n += 1
                if len(f) >= 100 and v.mean() >= 1.0 and lo > 0:
                    ok.append((th, L))
            print(f"| {reg} | {th} | {L} | {len(g)} | {g.e15.nunique()} | {(g.am <= g.seen).mean():.0%} | {len(f)} | {len(f) / len(g):.0%} | {((f.am - f.seen) / 100).mean():+.2f} | {v.mean() if len(f) else float('nan'):+.2f} [{lo:+.2f}, {hi:+.2f}] |")
    print(f"\nNEX cells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.2")


if __name__ == "__main__":
    if sys.argv[1] == "--report":
        report()
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        W = load_winners("cache/winners.csv")
        for day in sys.argv[1:]:
            with open(OUT / f"sig-{day}.csv", "w", newline="") as fo:
                wr = csv.writer(fo)
                wr.writerow(["day", "e15", "e5", "t", "th", "dm", "up", "seen", "am", "win"])
                for hh in range(24):
                    print(day, hh, hour(day, hh, W, wr), flush=True)

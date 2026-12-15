"""C20 (frozen/C20_plan.json): buy the favourite on BTC 5m S seconds before the window starts.
Usage: python nex/c20_prestart.py OUT.csv DAY [DAY ...] ; python nex/c20_prestart.py --report FILE.csv [T0_MS T1_MS]"""

import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d  # noqa: E402
from nex.c1_report import boot  # noqa: E402
from nex.winners import load as load_winners  # noqa: E402

SS, RNGS = (10, 2), ((56, 65), (56, 75))


def run(out, days):
    W = load_winners(str(Path.home() / "dublin-retest/winners.csv"))
    W.update(load_winners("cache/winners.csv"))
    with open(out, "w", newline="") as fo:
        wr = csv.writer(fo)
        wr.writerow(["day", "e", "S", "favup", "seen", "am", "sz", "age_ms", "win"])
        for day in days:
            n = 0
            for hh in range(24):
                f = d.REC / day / f"pm-{hh:02d}.bin"
                if not f.exists():
                    continue
                pm = np.fromfile(f, d.PM_DT)
                pm = pm[(pm["a"] == 0) & (pm["tf"] == 5) & (pm["b"] > 0) & (pm["k"] > 0)]
                for e in np.unique(pm["e"]):
                    win = W.get(f"btc-updown-5m-{int(e)}")
                    p = pm[pm["e"] == e]
                    if win is None or p["l"].min() >= int(e) * 1_000_000:
                        continue
                    pl = p[np.argsort(p["l"], kind="stable")]
                    px = p[np.argsort(p["x"], kind="stable")]
                    for S in SS:
                        t = (int(e) - S) * 1_000_000
                        i = np.searchsorted(pl["l"], t, "right") - 1
                        if i < 0 or t - int(pl["l"][i]) > 2_000_000:
                            continue
                        b, k = int(pl["b"][i]), int(pl["k"][i])
                        if b + k == 10000:
                            continue
                        up = b + k > 10000
                        seen = k if up else 10000 - b
                        m = np.searchsorted(px["x"], t // 1000 + 153, "right") - 1
                        if m < 0:
                            continue
                        am = int(px["k"][m]) if up else 10000 - int(px["b"][m])
                        sz = float(px["ks"][m]) if up else float(px["bs"][m])
                        wr.writerow([day, int(e), S, int(up), seen, am, sz, (t - int(pl["l"][i])) // 1000, int((win == "UP") == up)])
                        n += 1
            print(day, n, flush=True)


def report(f, t0=0, t1=10**18):
    x = pd.read_csv(f)
    x = x[(x.e * 1000 >= t0) & (x.e * 1000 < t1)]
    print(f"windows with a pre-start book: {x.e.nunique()} | days: {x.day.nunique()}")
    print("| S s before start | favourite's seen ask c | signals | fills | fill share | paid c | favourite won | net c/share [90% CI] | SE c | days positive |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    ok, n = [], 0
    for S in SS:
        for lo, hi in RNGS:
            g = x[(x.S == S) & (x.seen > lo * 100) & (x.seen <= hi * 100)]
            fl = g[(g.am <= g.seen + 100) & (g.sz >= 5)]
            p = fl.am / 1e4
            v = ((fl.win - p - 0.05 * p * (1 - p)) * 100).values
            lo_, hi_ = boot(v, fl.e.values) if len(fl) >= 20 else (np.nan, np.nan)
            n += 1
            if len(fl) >= 100 and v.mean() >= 1.0 and lo_ > 0:
                ok.append((S, lo, hi))
            dp = pd.Series(v, index=fl.day.values).groupby(level=0).mean()
            print(f"| {S} | ({lo}, {hi}] | {len(g)} | {len(fl)} | {len(fl) / max(len(g), 1):.0%} | {fl.am.mean() / 100:.1f} | {fl.win.mean():.1%} | {v.mean():+.2f} [{lo_:+.2f}, {hi_:+.2f}] | {v.std() / np.sqrt(max(len(v), 1)):.2f} | {(dp > 0).sum()} of {len(dp)} |")
    print(f"\ncells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.2")


if __name__ == "__main__":
    if sys.argv[1] == "--report":
        report(sys.argv[2], *[int(a) for a in sys.argv[3:5]])
    else:
        Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
        run(sys.argv[1], sys.argv[2:])

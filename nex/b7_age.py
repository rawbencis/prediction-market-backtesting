"""B7: resting-side markout of 5m prints by age of the window (descriptive). Usage: python nex/b7_age.py DAY H0 H1 [DAY H0 H1 ...]"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d  # noqa: E402

rows = []
a = sys.argv[1:]
for day, h0, h1 in zip(a[0::3], a[1::3], a[2::3]):
    for hh in range(int(h0), int(h1) + 1):
        pm = np.fromfile(d.REC / day / f"pm-{hh:02d}.bin", d.PM_DT)
        tr = np.fromfile(d.REC / day / f"tr-{hh:02d}.bin", d.TR_DT)
        pm = pm[(pm["tf"] == 5) & (pm["b"] > 0) & (pm["k"] > 0)]
        tr = tr[tr["tf"] == 5]
        for ai in range(5):
            P, T = pm[pm["a"] == ai], tr[tr["a"] == ai]
            for e in np.unique(T["e"]):
                p = P[P["e"] == e]
                t = T[T["e"] == e]
                if len(p) < 50:
                    continue
                p = p[np.argsort(p["x"], kind="stable")]
                px, mid = p["x"].astype(np.int64), (p["b"].astype(float) + p["k"]) / 2
                up = np.where(t["tok"] == 0, t["p"].astype(float), 1e4 - t["p"])  # price in UP terms
                mk = np.where((t["tok"] == 0) == (t["sd"] == 0), 1.0, -1.0)  # +1: maker sold UP
                x = t["x"].astype(np.int64)
                out = {"day": day, "a": ai, "e": int(e), "age": (x - int(e) * 1000) / 1000, "sz": t["sz"].astype(float), "upc": up / 100}
                for h in (1000, 5000, 30000):
                    j = np.searchsorted(px, x + h, "right") - 1
                    ok = (j >= 0) & (x + h < (int(e) + 300) * 1000) & (px[np.maximum(j, 0)] > x + h - 5000)
                    out[f"m{h // 1000}"] = np.where(ok, mk * (up - mid[np.maximum(j, 0)]) / 100, np.nan)
                rows.append(pd.DataFrame(out))
x = pd.concat(rows, ignore_index=True)
x = x[(x.upc >= 10) & (x.upc <= 90)]
x["bk"] = pd.cut(x.age, [-1e9, 0, 5, 15, 30, 60, 120, 240, 270, 300], labels=["before start", "0-5", "5-15", "15-30", "30-60", "60-120", "120-240", "240-270", "270-300"])
x["grp"] = np.where(x.a == 0, "BTC", np.where(x.a == 1, "ETH", "SOL/XRP/DOGE"))
w = lambda g, c: (g[c] * g.sz).sum() / g.sz[g[c].notna()].sum() if g[c].notna().any() else np.nan  # noqa: E731
for day, gd in x.groupby("day"):
    print(day)
    print("| group | window age s | prints | shares | resting side 1 s markout c (share-weighted) | 5 s | 30 s |")
    print("|---|---|---|---|---|---|---|")
    for (grp, bk), g in gd.groupby(["grp", "bk"], observed=True):
        print(f"| {grp} | {bk} | {len(g)} | {g.sz.sum():.0f} | {w(g, 'm1'):+.2f} | {w(g, 'm5'):+.2f} | {w(g, 'm30'):+.2f} |")

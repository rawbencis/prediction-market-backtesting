"""C5 (frozen/C5_plan.json): BTC 5m, the last 30 seconds under the taker fill model.
At s seconds before the window end (this box's clock): latest Chainlink price received (feeds-rec) vs the Chainlink
price stamped at the window start; if |now/open - 1| >= D bp buy the leading token when its seen ask <= 97c.
Match at decision + 3 + 150 ms in the exchange-time book: ask <= seen + 1c with >= 5 shares; pays that ask; fee 0.05.
Usage: python nex/c5_final.py --days 2026-12-14..2026-12-15 [--legacy]
"""

import argparse
import gzip
import sys
from pathlib import Path

import numpy as np
import orjson
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.c1_report import boot
from nex.scan import days, regime
from nex.winners import load as load_winners

SS, DS = (20, 10, 5), (1, 2, 4)
FEEDS = Path.home() / "feeds-rec"


def chainlink(day, hh):
    f = FEEDS / day / f"chainlink-{hh}.jsonl.gz"
    if not f.exists():
        return None
    r, x, v = [], [], []
    with gzip.open(f) as g:
        for ln in g:
            if b'"s":"btc"' not in ln:
                continue
            j = orjson.loads(ln)
            r.append(j["r"] / 1e6), x.append(j["x"]), v.append(j["v"])
    return np.array(r), np.array(x, dtype=np.int64), np.array(v)


def hour(rec, day, hh, W):
    cl = chainlink(day, hh)
    pmf = rec / day / f"pm-{hh}.bin"
    if cl is None or not pmf.exists():
        return []
    cr, cx, cv = cl
    pm = np.fromfile(pmf, d.PM_DT)
    pm = pm[(pm["a"] == 0) & (pm["tf"] == 5)]
    out = []
    for e in np.unique(pm["e"]):
        e = int(e)
        io = np.flatnonzero(cx == e * 1000)
        w = W.get(f"btc-updown-5m-{e}")
        if not len(io) or w is None:
            continue
        op = cv[io[0]]
        m = pm[pm["e"] == e]
        ml = m["l"] / 1000.0
        mx = m[np.argsort(m["x"], kind="stable")]
        xx = mx["x"].astype(np.int64)
        for s in SS:
            td = (e + 300 - s) * 1000.0
            ic = int(np.searchsorted(cr, td, "right")) - 1
            i = int(np.searchsorted(ml, td, "right")) - 1
            if ic < 0 or i < 0 or td - cr[ic] > 5000:
                continue
            dbp = (cv[ic] / op - 1) * 1e4
            tok = 0 if dbp > 0 else 1
            b, k = int(m["b"][i]), int(m["k"][i])
            if b == 0 and k == 0:
                continue
            seen = k if tok == 0 else (10000 - b if b else 0)
            j = int(np.searchsorted(xx, td + 153, "right")) - 1
            a2, s2 = (0, 0.0)
            if j >= 0:
                a2, s2 = (int(mx["k"][j]), float(mx["ks"][j])) if tok == 0 else ((10000 - int(mx["b"][j]) if mx["b"][j] else 0), float(mx["bs"][j]))
            fill = int(0 < seen <= 9700 and 0 < a2 <= seen + 100 and s2 >= 5)
            win = int((w == "UP") == (tok == 0))
            p = a2 / 1e4
            out.append(dict(day=day, reg=str(regime(np.array([int(td)]))[0]), e=e, s=s, dbp=abs(dbp), seen=seen, fill=fill, px=a2 if fill else np.nan,
                            win=win, net=(win - p - 0.05 * p * (1 - p)) * 100 if fill else np.nan))  # fmt: skip
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", required=True)
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", default="cache/c5.csv")
    a = ap.parse_args()
    W = load_winners("cache/winners.csv")
    rows = []
    for day in days(a.days):
        for h in range(24):
            rows += hour(a.rec, day, f"{h:02d}", W)
    x = pd.DataFrame(rows)
    x = x[x.reg != "pause"]
    x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
    x.to_csv(a.out, index=False)
    print("| regime | s left | D bp | windows meeting D | leader wins | seen ask <= 97c | fills | mean paid c | NET c/share [90% CI] |")
    print("|---|---|---|---|---|---|---|---|---|")
    for (rg, s), g in x.groupby(["regime", "s"]):
        for D in DS:
            h = g[g.dbp >= D]
            f = h[h.fill == 1]
            if not len(h):
                continue
            lo, hi = boot(f.net.values, f.e.values) if len(f) >= 5 else (np.nan, np.nan)
            print(f"| {rg} | {s} | {D} | {len(h)} | {h.win.mean():.1%} | {((h.seen > 0) & (h.seen <= 9700)).mean():.0%} | {len(f)} | {f.px.mean() / 100:.1f} | {f.net.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")


if __name__ == "__main__":
    main()

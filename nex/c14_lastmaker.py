"""C14 (frozen/C14_plan.json): post-only bid one tick inside the spread for the TWAP-decided side, last 20 s.
Usage: python nex/c14_lastmaker.py --days 2026-12-09..2026-12-14 --out cache/c14.csv   |   --report cache/c14.csv
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.c10_twap import ticks
from nex.c1_report import boot
from nex.scan import days, regime
from nex.winners import load as load_winners

SS, RS = (20, 10), (5, 10)
ONESIDED = 0


def hour(rec, day, hh, W):
    pmf, trf = rec / day / f"pm-{hh}.bin", rec / day / f"tr-{hh}.bin"
    if not (pmf.exists() and trf.exists()):
        return []
    T = ticks(day, hh)
    mm = np.memmap(pmf, dtype=d.PM_DT, mode="r")
    col_a = np.asarray(mm["a"])
    tr = np.fromfile(trf, d.TR_DT)
    out = []
    for ai, asset in enumerate(d.ASSETS):
        if asset not in T or not len(T[asset][0]):
            continue
        cr, cx, cv = T[asset]
        ma = np.array(mm[col_a == ai])
        ta_ = tr[tr["a"] == ai]
        for tf in (5, 15):
            mt = ma[ma["tf"] == tf]
            tt = ta_[ta_["tf"] == tf]
            for e in np.unique(mt["e"]):
                e = int(e)
                end = (e + tf * 60) * 1000
                w = W.get(f"{asset}-updown-{tf}m-{e}")
                if w is None or e // 3600 != (e + tf * 60 - 1) // 3600:
                    continue
                km = (cx > e * 1000 - 60000) & (cx <= e * 1000)
                if km.sum() < 50:
                    continue
                K = cv[km].mean()
                m = mt[mt["e"] == e]
                m = m[np.argsort(m["l"], kind="stable")]
                ml = m["l"] / 1000.0
                t = tt[tt["e"] == e]
                tx = t["x"].astype(np.int64)
                for s in SS:
                    td = end - s * 1000.0
                    nk = int(np.searchsorted(cr, td, "right"))
                    i = int(np.searchsorted(ml, td, "right")) - 1
                    if nk < 1 or i < 0 or td - cr[nk - 1] > 5000 or td - ml[i] > 2000:
                        continue
                    fin = cx[:nk] > end - 60000
                    n = int(fin.sum())
                    if n < 10 or n >= 60:
                        continue
                    last = cv[nk - 1]
                    need = (60 * K - cv[:nk][fin].sum()) / (60 - n)
                    margin = abs(need / last - 1) * 1e4
                    tok = 0 if need <= last else 1
                    b, k = int(m["b"][i]), int(m["k"][i])
                    if (b == 0 or k == 0) and not (ONESIDED and (b if tok == 0 else k) > 0):
                        out.append(dict(day=day, reg=str(regime(np.array([int(td)]))[0]), asset=asset, tf=tf, e=e, s=s, margin=margin, st="one-sided"))
                        continue
                    fb, fa = (b, k if k else 10**6) if tok == 0 else (10000 - k, 10000 - b if b else 10**6)  # no ask: far away
                    win = int((w == "UP") == (tok == 0))
                    r = dict(day=day, reg=str(regime(np.array([int(td)]))[0]), asset=asset, tf=tf, e=e, s=s, margin=margin, fb=fb, fa=fa, win=win)
                    P = fb + 100
                    if fa - fb < 200:
                        r["st"] = "spread 1 tick"
                    elif P > 9800:
                        r["st"] = "bid > 98c"
                    else:
                        q = t[(tx > td + 50) & (tx <= end)]
                        hit = ((q["tok"] == tok) & (q["sd"] == 1) & (q["p"] <= P)) | ((q["tok"] == 1 - tok) & (q["sd"] == 0) & (10000 - q["p"].astype(np.int64) <= P))
                        px = np.where(q["tok"] == tok, q["p"].astype(np.int64), 10000 - q["p"].astype(np.int64))
                        near = hit & (px >= P - 100)
                        r.update(st="posted", P=P, vol=float(q["sz"][hit].sum()), vol_near=float(q["sz"][near].sum()))
                    out.append(r)
        del ma
    return out


def report(path):
    x = pd.read_csv(path)
    x = x[x.reg != "pause"].copy()
    x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
    x["group"] = np.where(x.asset == "btc", "btc ", "alts ") + x.tf.astype(str) + "m"
    print("days:", {k: sorted(g.day.unique()) for k, g in x.groupby("regime")})
    print("| regime | group | s left | R bp | decisions | one-sided book | spread 1 tick | bid would be > 98c | posted | mean bid c | filled | favoured side wins (filled) | NET c/share [90% CI] | filled, prints at our price or 1 tick through only | net |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    cells, ok = 0, []
    for (rg, g, s), q in x.groupby(["regime", "group", "s"]):
        for R in RS:
            h = q[q.margin >= R]
            if not len(h):
                continue
            p = h[h.st == "posted"]
            f = p[p.vol >= 5]
            v = (f.win - f.P / 1e4) * 100
            lo, hi = boot(v.values, f.e.values) if len(f) >= 20 else (np.nan, np.nan)
            f2 = p[p.vol_near >= 5]
            v2 = (f2.win - f2.P / 1e4) * 100
            if rg == "nex":
                cells += 1
                if len(f) >= 100 and v.mean() >= 0.5 and lo > 0:
                    ok.append((g, s, R))
            sh = lambda nm: f"{(h.st == nm).mean():.0%}"  # noqa: E731
            print(f"| {rg} | {g} | {s} | {R} | {len(h)} | {sh('one-sided')} | {sh('spread 1 tick')} | {sh('bid > 98c')} | {len(p)} | {p.P.mean() / 100:.1f} | {len(f)} | {f.win.mean():.1%} | "
                  f"{v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | {len(f2)} | {v2.mean():+.2f} |")  # fmt: skip
    print(f"\nNEX cells: {cells}; clearing the bar: {len(ok)} {ok}; expected by chance: {cells * 0.05:.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", default="cache/c14.csv")
    ap.add_argument("--report")
    ap.add_argument("--onesided", type=int, default=0)
    a = ap.parse_args()
    global ONESIDED
    ONESIDED = a.onesided
    if a.report:
        return report(a.report)
    W = load_winners("cache/winners.csv")
    rows = []
    for day in days(a.days):
        for h in range(24):
            rows += hour(a.rec, day, f"{h:02d}", W)
        print(day, len(rows), flush=True)
    pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()

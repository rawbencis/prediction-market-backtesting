"""B3 / A6 / C3 from trade prints, one recorded hour at a time. Read-only.

Every print is a taker order meeting a resting order. Taker token = the print's token on a BUY, the other token on a
SELL (price 1 - p); the resting side holds the opposite position at the same price and pays no fee.
Outputs (cache/prints/):
  pr-<day>.csv   per regime, asset, tf, window, taker price bucket (10c), seconds-left bucket: prints, shares and
                 share-weighted sums of: taker price, win (taker token won), taker fee, resting-side mid markout at
                 100 ms / 1 s / 5 s (price - mid of the taker token then; + = good for the resting side) with the shares
                 that have a two-sided mid at that horizon
  age-<day>.csv  A6: per regime, asset, tf: prints by age of the touch they hit (ms since the touch price on that side
                 was last worse than the print price, in exchange time; 'gone' = the book just before the print showed a
                 worse price than the print, with how long ago the print's price was last available)
  c3-<day>.csv   C3 proxy (frozen/C3_plan.json): per regime, asset, tf, window, BP, C: resting fills kept (10-90c,
                 >= 30 s left), shares, sums of 1 s / 5 s markout and settlement value of the resting side
Usage: python nex/prints.py --days 2026-12-09..2026-12-15 [--rec ~/shadow-rec] [--out cache/prints] [--winners cache/winners.csv]
"""

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.decay_all import signals
from nex.scan import LEFT, days, regime
from nex.winners import load as load_winners

AGE = (0, 5, 20, 50, 100, 150, 200, 300, 500, 1000, 5000)
C3_BP, C3_C = (2, 4), (150, 50, 10)
RATE = lambda a: 0.05 if a == "btc" else 0.01  # noqa: E731


def hour(day, hh, rec, W):
    pmf, trf, bnf = (rec / day / f"{k}-{hh}.bin" for k in ("pm", "tr", "bn"))
    if not (pmf.exists() and trf.exists()):
        return None, None, None
    pm, tr = np.fromfile(pmf, d.PM_DT), np.fromfile(trf, d.TR_DT)
    bn = np.fromfile(bnf, d.BN_DT) if bnf.exists() else np.zeros(0, d.BN_DT)
    P, A, C = [], [], []
    for ai, asset in enumerate(d.ASSETS):
        f = bn[(bn["src"] == 1) & (bn["a"] == ai)]
        f = f[np.argsort(f["T"], kind="stable")]
        sig = {}
        for bp in C3_BP:
            s = signals(f["T"].astype(np.int64), f["p"], f["l"] / 1000.0, bp) if len(f) else []
            L = np.array([x[1] for x in s])
            sg = np.array([x[2] for x in s])
            sig[bp] = {1: np.sort(L[sg > 0]) if len(s) else np.zeros(0), -1: np.sort(L[sg < 0]) if len(s) else np.zeros(0)}
        for tf in (5, 15):
            pt, tt = pm[(pm["a"] == ai) & (pm["tf"] == tf)], tr[(tr["a"] == ai) & (tr["tf"] == tf)]
            for e in np.unique(tt["e"]):
                t = tt[tt["e"] == e]
                t = t[np.argsort(t["x"], kind="stable")]
                m = pt[pt["e"] == e]
                m = m[np.argsort(m["x"], kind="stable")]
                if len(m) < 2:
                    continue
                xx, b, k = m["x"].astype(np.int64), m["b"].astype(np.int64), m["k"].astype(np.int64)
                x = t["x"].astype(np.int64)
                end = (int(e) + tf * 60) * 1000
                inw = (x >= int(e) * 1000) & (x <= end)
                t, x = t[inw], x[inw]
                if not len(t):
                    continue
                buy = t["sd"] == 0
                ttok = np.where(buy, t["tok"], 1 - t["tok"]).astype(int)
                tpx = np.where(buy, t["p"].astype(np.int64), 10000 - t["p"].astype(np.int64))
                up = np.where(ttok == 0, tpx, 10000 - tpx)  # level in UP terms
                lift = ttok == 0  # taker long UP: lifted the UP ask; else hit the UP bid
                sz = t["sz"].astype(float)
                w = W.get(f"{asset}-updown-{tf}m-{int(e)}")
                win = np.full(len(t), np.nan) if w is None else ((w == "UP") == (ttok == 0)).astype(float)

                def mid_at(tm):
                    j = np.searchsorted(xx, tm, "right") - 1
                    jj = np.maximum(j, 0)
                    ok = (j >= 0) & (b[jj] > 0) & (k[jj] > 0)
                    mu = (b[jj] + k[jj]) / 2.0
                    return np.where(ok, np.where(ttok == 0, mu, 10000 - mu), np.nan)

                mo = {h: tpx - mid_at(x + h) for h in (100, 1000, 5000)}
                left = (end - x) / 1000.0
                lb = np.array(LEFT)[np.clip(np.searchsorted(LEFT, left, "right") - 1, 0, len(LEFT) - 2)]
                pb = np.clip(tpx // 1000, 0, 9) * 10
                rg = regime(x)
                df = pd.DataFrame({"reg": rg, "pb": pb, "lb": lb, "prints": 1, "sh": sz, "sh_px": sz * tpx / 1e4, "sh_win": sz * win,
                                   "sh_fee": sz * RATE(asset) * (tpx / 1e4) * (1 - tpx / 1e4)})  # fmt: skip
                for h, v in mo.items():
                    df[f"sh_mo{h}"] = np.where(np.isnan(v), 0.0, sz * v / 1e4)
                    df[f"shv{h}"] = np.where(np.isnan(v), 0.0, sz)
                g = df.groupby(["reg", "pb", "lb"]).sum().reset_index()
                g.insert(0, "e", int(e)), g.insert(0, "tf", tf), g.insert(0, "asset", asset)
                g["haswin"] = int(w is not None)
                P.append(g)
                # ---- A6: age of the touch the print hit (book strictly before the print)
                j = np.searchsorted(xx, x, "left") - 1
                jj = np.maximum(j, 0)
                touch = np.where(lift, k[jj], b[jj])
                # rows where the touch on each side was worse than a given level: per print, last such row before it
                age = np.full(len(t), -1.0)
                gone = np.zeros(len(t), bool)
                for q in range(len(t)):
                    if j[q] < 0:
                        continue
                    lv = up[q]
                    col = k if lift[q] else b
                    lo = max(0, j[q] - 3000)
                    seg = col[lo : j[q] + 1]
                    worse = (seg > lv) | (seg == 0) if lift[q] else (seg < lv)
                    if worse[-1]:  # the price was not on offer just before the print
                        gone[q] = True
                        av = np.flatnonzero(~worse)
                        age[q] = x[q] - xx[lo + av[-1] + 1] if len(av) else 1e9  # time since it stopped being on offer
                    else:
                        wv = np.flatnonzero(worse)
                        age[q] = x[q] - xx[lo + wv[-1] + 1] if len(wv) else 1e9  # time since the touch got this good
                ok = j >= 0
                ab = np.searchsorted(AGE, age, "right") - 1
                a = pd.DataFrame({"reg": rg[ok], "gone": gone[ok].astype(int), "ab": np.array(AGE)[np.clip(ab[ok], 0, len(AGE) - 1)], "n": 1, "sh": sz[ok]})
                a = a.groupby(["reg", "gone", "ab"]).sum().reset_index()
                a.insert(0, "tf", tf), a.insert(0, "asset", asset)
                A.append(a)
                # ---- C3 proxy
                keep0 = (tpx >= 1000) & (tpx <= 9000) & (left >= 30)
                mv = tpx / 1e4 - win  # resting side settlement value per share
                base = pd.DataFrame({"reg": rg, "sh": sz, "s1": np.where(np.isnan(mo[1000]), 0, sz * mo[1000] / 1e4), "s5": np.where(np.isnan(mo[5000]), 0, sz * mo[5000] / 1e4),
                                     "sv": np.where(np.isnan(mo[1000]), 0, sz), "set": sz * mv, "n": 1})  # fmt: skip
                variants = [(0, -1, keep0)]
                for bp in C3_BP:
                    for c in C3_C:
                        av = np.zeros(len(t), bool)
                        for sgn, tok_f in ((1, 0), (-1, 1)):
                            Ls = sig[bp][sgn] + c
                            if len(Ls):
                                i = np.searchsorted(Ls, x, "right") - 1
                                av |= (ttok == tok_f) & (i >= 0) & (x - Ls[np.maximum(i, 0)] <= 2000)
                        variants.append((bp, c, keep0 & ~av))
                for bp, c, kp in variants:
                    if kp.any():
                        g = base[kp].groupby("reg").sum().reset_index()
                        g.insert(0, "C", c), g.insert(0, "bp", bp), g.insert(0, "e", int(e)), g.insert(0, "tf", tf), g.insert(0, "asset", asset)
                        g["haswin"] = int(w is not None)
                        C.append(g)
    cat = lambda v: pd.concat(v, ignore_index=True) if v else None  # noqa: E731
    return cat(P), cat(A), cat(C)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", required=True)
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", type=Path, default=Path("cache/prints"))
    ap.add_argument("--winners", default="cache/winners.csv")
    ap.add_argument("--hours", default="")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    W = load_winners(a.winners)
    now_h = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d/%H")
    for day in days(a.days):
        if (a.out / f"pr-{day}.csv").exists() or not (a.rec / day).is_dir():
            continue
        acc = ([], [], [])
        for hh in a.hours.split(",") if a.hours else [f"{h:02d}" for h in range(24)]:
            if f"{day}/{hh}" >= now_h:
                continue
            for lst, v in zip(acc, hour(day, hh, a.rec, W)):
                if v is not None:
                    v.insert(0, "hour", hh)
                    lst.append(v)
        for name, lst in zip(("pr", "age", "c3"), acc):
            if lst:
                x = pd.concat(lst, ignore_index=True)
                x.insert(0, "day", day)
                x.round(4).to_csv(a.out / f"{name}-{day}.csv", index=False)
        print(day, "done", flush=True)


if __name__ == "__main__":
    main()

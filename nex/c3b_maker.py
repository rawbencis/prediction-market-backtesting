"""C3b (frozen/C3b_plan.json): join-the-touch maker with a Binance-triggered pull, dsim strict ('pess') fills.
One recorded hour at a time. Output cache/c3b/fills-<day>.csv: one row per fill and (BP, C) variant.
Usage: python nex/c3b_maker.py --days 2026-12-14..2026-12-15 [--assets eth] [--tfs 5]
       python nex/c3b_maker.py --report cache/c3b
"""

import argparse
import csv
import datetime as dt
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.decay_all import signals
from nex.scan import days, regime
from nex.winners import load as load_winners

BPS, CS, SIZE, STAND_MS = (0, 2, 4), (10, 50, 150), 5.0, 2000
NEX_MS = 1797235500000  # 2026-12-14 08:05 UTC
COLS = ["day", "reg", "asset", "tf", "e", "bp", "C", "tok", "x", "px", "size", "ahead", "byprint", "left", "mo1", "mo5", "set"]


def window(m_rows, t_rows, e, tf, sig, W, asset, day, imp=0):
    """All variants for one window. m_rows in file (local) order."""
    if len(m_rows) < 5:
        return []
    # A3: on NEX a print carries the ms of its book change (legacy: ~21 ms later), so unmatched prints are not shifted
    d.PRINT_FALLBACK_MS = 0 if e * 1000 >= NEX_MS else 21
    m = d.mk_market(m_rows, t_rows)
    ml = m_rows["l"] / 1000.0
    b, k = m_rows["b"].astype(np.int64), m_rows["k"].astype(np.int64)
    end = (e + tf * 60) * 1000
    stop = end - 30_000
    w = W.get(f"{asset}-updown-{tf}m-{e}")
    out = []
    n = len(ml)
    P = m["pr"]
    for tok in (0, 1):
        q = b if tok == 0 else np.where(k > 0, 10000 - k, 0)  # our join price on this token, per local row
        two = (b > 0) & (k > 0)
        if imp:  # C3c: one tick better than the touch, only while the spread is >= 2 ticks
            two = two & (k - b >= 200)
            q = np.where(two, q + 100, 0)
        chg = np.flatnonzero(np.r_[True, (q[1:] != q[:-1]) | (two[1:] != two[:-1])])
        nxt_chg = np.r_[chg[1:], n]  # per run: index of the next row where the join price changes
        run_of = np.searchsorted(chg, np.arange(n), "right") - 1
        for bp in BPS:
            adv = sig[bp][-1 if tok == 0 else 1] if bp else np.zeros(0)  # adverse moves' receipt times (local ms)
            for C in CS:
                i = int(np.searchsorted(ml, e * 1000.0, "left"))
                while i < n:
                    t0 = ml[i]
                    if t0 >= stop:
                        break
                    j = nxt_chg[run_of[i]]
                    if not two[i] or not 1000 <= q[i] <= 9000:
                        i = j
                        continue
                    ia = int(np.searchsorted(adv, t0, "right"))
                    if ia > 0 and t0 - adv[ia - 1] < STAND_MS:  # standing down: decide again when it ends
                        i = max(int(np.searchsorted(ml, adv[ia - 1] + STAND_MS, "left")), i + 1)
                        continue
                    tc = ml[j] if j < n else stop
                    by_sig = ia < len(adv) and adv[ia] < tc
                    if by_sig:
                        tc = adv[ia]
                    tc = min(tc, stop)
                    r = d.maker(m, int(t0 + C), tok, int(q[i]), SIZE, int(tc + C), "pess")
                    last = None
                    for f in r["fills"]:
                        mo = {h: d.mid(m, f["x"] + h, tok) for h in (1000, 5000)}
                        p0, p1 = np.searchsorted(P["x"], f["x"], "left"), np.searchsorted(P["x"], f["x"], "right")
                        byp = int(np.any(P["hb"][p0:p1] == (tok == 0)))  # a taker print on our side at that ms; else a crossing book row
                        out.append(dict(day=day, reg=str(regime(np.array([f["x"]]))[0]), asset=asset, tf=tf, e=e, bp=bp, C=C, tok=tok, x=f["x"], px=f["px"],
                                        size=round(f["size"], 4), ahead=round(f["ahead"], 1), byprint=byp, left=round((end - f["x"]) / 1000, 1),
                                        mo1="" if mo[1000] is None else round((mo[1000] - f["px"]) / 100, 3),
                                        mo5="" if mo[5000] is None else round((mo[5000] - f["px"]) / 100, 3),
                                        set="" if w is None else round((float((w == "UP") == (tok == 0)) - f["px"] / 1e4) * 100, 2)))  # fmt: skip
                        last = f["x"]
                    nx = tc if not by_sig else tc + STAND_MS
                    if last is not None and sum(f["size"] for f in r["fills"]) >= SIZE - 1e-9:
                        nx = min(nx, last + 20.0)  # fully filled: free to quote again
                    i = max(int(np.searchsorted(ml, nx, "left")), i + 1)
    return out


def hour(day, hh, rec, W, assets, tfs, imp=0):
    pmf, trf, bnf = (rec / day / f"{x}-{hh}.bin" for x in ("pm", "tr", "bn"))
    if not (pmf.exists() and trf.exists() and bnf.exists()):
        return []
    pm, tr, bn = np.fromfile(pmf, d.PM_DT), np.fromfile(trf, d.TR_DT), np.fromfile(bnf, d.BN_DT)
    rows = []
    for asset in assets:
        ai = d.ASSETS.index(asset)
        f = bn[(bn["src"] == 1) & (bn["a"] == ai)]
        f = f[np.argsort(f["T"], kind="stable")]
        sig = {}
        for bp in BPS[1:]:
            s = signals(f["T"].astype(np.int64), f["p"], f["l"] / 1000.0, bp) if len(f) else []
            sig[bp] = {sg: np.sort(np.array([x[1] for x in s if x[2] == sg])) for sg in (1, -1)}
        for tf in tfs:
            pt, tt = pm[(pm["a"] == ai) & (pm["tf"] == tf)], tr[(tr["a"] == ai) & (tr["tf"] == tf)]
            for e in np.unique(pt["e"]):
                if int(e) * 1000 < int(pt["x"][pt["x"] > 0].min()) - 60_000 and False:
                    continue
                rows += window(pt[pt["e"] == e], tt[tt["e"] == e], int(e), tf, sig, W, asset, day, imp)
    return rows


def report(dirn):
    from nex.c1_report import boot

    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{dirn}/fills-*.csv"))], ignore_index=True)
    x = x[x.reg != "pause"]
    x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
    x["cl"] = x.asset + x.tf.astype(str) + "_" + x.e.astype(str)
    print("strict = every dsim fill (prints at or through our price after the queue ahead, plus book rows that cross our resting price);"
          " print fills = the subset with a taker print on our side at the fill ms")
    print("| regime | asset | tf | BP | C ms | strict fills | windows | 1 s markout | 5 s | settlement c/share [90% CI] | print fills | 1 s markout | settlement [90% CI] |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    ok, n = [], 0
    for (rg, a, tf, bp, C), g in x.groupby(["regime", "asset", "tf", "bp", "C"]):
        s = g.dropna(subset=["set"])
        lo, hi = boot(s["set"].values, s.cl.values) if len(s) >= 20 else (np.nan, np.nan)
        pr = g[g.byprint == 1]
        ps = pr.dropna(subset=["set"])
        plo, phi = boot(ps["set"].values, ps.cl.values) if len(ps) >= 20 else (np.nan, np.nan)
        print(f"| {rg} | {a} | {tf} | {bp or 'no pull'} | {C} | {len(g)} | {g.cl.nunique()} | {g.mo1.mean():+.2f} | {g.mo5.mean():+.2f} | {s['set'].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |"
              f" {len(pr)} | {pr.mo1.mean():+.2f} | {ps['set'].mean():+.2f} [{plo:+.2f}, {phi:+.2f}] |")  # fmt: skip
        if rg == "nex":
            n += 1
            if len(s) >= 100 and s["set"].mean() >= 0.5 and g.mo1.mean() > 0 and lo > 0:
                ok.append((a, tf, bp, C))
    print(f"\nNEX cells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance at 5%: {0.05 * n:.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", type=Path, default=Path("cache/c3b"))
    ap.add_argument("--assets", default=",".join(d.ASSETS))
    ap.add_argument("--tfs", default="5,15")
    ap.add_argument("--hours", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--imp", type=int, default=0)
    ap.add_argument("--report")
    a = ap.parse_args()
    if a.report:
        return report(a.report)
    if a.imp and a.out == Path("cache/c3b"):
        a.out = Path("cache/c3c")
    a.out.mkdir(parents=True, exist_ok=True)
    W = load_winners("cache/winners.csv")
    now_h = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d/%H")
    for day in days(a.days):
        fn = a.out / f"fills-{day}{a.tag}.csv"
        if fn.exists() or not (a.rec / day).is_dir():
            continue
        with open(str(fn) + ".tmp", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            for hh in a.hours.split(",") if a.hours else [f"{h:02d}" for h in range(24)]:
                if f"{day}/{hh}" < now_h:
                    w.writerows(hour(day, hh, a.rec, W, a.assets.split(","), [int(t) for t in a.tfs.split(",")], a.imp))
                    f.flush()
        Path(str(fn) + ".tmp").rename(fn)
        print(day, "done", flush=True)


if __name__ == "__main__":
    main()

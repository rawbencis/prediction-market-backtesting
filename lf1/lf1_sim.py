"""LF1 record builder (frozen/LF1_plan.json). One record per (asset, window, side, spec) that triggers.

python3 lf1/lf1_sim.py DAY [DAY ...]            -> lf1/out/records/DAY.parquet  (refuses >= 2026-11-28)
python3 lf1/lf1_sim.py --hold DAY [DAY ...]      holdout days (needs frozen/LF1_pick.json and --pf1-read-confirmed)
"""
import argparse, sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ROOT, OUT, ASSET, d0, guard, outcomes, hour, Book, Chainlink, ioc, p_up)  # noqa: E402
from lighter_eval import LC_DT  # noqa: E402

PS = (0.60, 0.80, 0.90)
XS = (2, 4, 6, 10)
WS = (5, 30)
CTRL_L = (120, 60, 30)
CTRL_A = (70, 80, 90)
DS = (160, 300)
QS = (5, 30)
LAST_S = 120
SIG_MODE = "1s"
SPECS = [f"FV_P{int(P*100)}_X{X}_W{W}" for P in PS for X in XS for W in WS] + [f"CTRL_L{L}_A{A}" for L in CTRL_L for A in CTRL_A]


def simulate(Bw, Tw, cl, a, e, up_won, win_s=900, p_true=None, ds=DS, qs=QS, sig_mode="1s"):
    """Bw: lb rows of this market; Tw: lt rows (deduped, may be empty); cl: Chainlink; -> (records, status)."""
    K = cl.close_at(a, e)
    if K is None:
        return [], "no_K"
    t0, t1 = (e + win_s - LAST_S) * 10**6, (e + win_s) * 10**6
    bk = Book(Bw[(Bw["l"] >= e * 10**6) & (Bw["l"] < t1)])
    if len(bk.l) == 0:
        return [], "no_book"
    s = cl.s[a]
    ev = np.unique(np.concatenate([bk.l[(bk.l >= t0) & (bk.l < t1)], s["l"][(s["l"] >= t0) & (s["l"] < t1)]]))
    if not len(ev):
        return [], "no_events"
    j = np.searchsorted(bk.l, ev, "right") - 1
    ok = j >= 0
    ev, j = ev[ok], j[ok]
    valid = bk.valid[j]
    sp = (bk.B["k1"][j].astype(np.int64) - bk.B["b1"][j].astype(np.int64))
    pu = {}
    for W in WS:
        sig, tsl, S = cl.sigma(a, ev, W * 60)
        if sig_mode == "h120":   # post-hoc diagnostic only: horizon-matched sigma fixed at e + win_s - 120 s
            sig = np.full(len(ev), cl.sigma_h(a, t0, W * 60, 120))
        tau = (e + win_s) - tsl
        pu[W] = p_up(S, K, sig, tau)          # nan where sigma undefined
    win = {"up": int(up_won), "down": int(not up_won)}
    recs, cache = [], {}
    sec_left = (t1 - ev) / 1e6
    for side in ("up", "down"):
        ask = bk.sides[side][0][j, 0].astype(np.int64)
        okask = valid & (ask > 0)
        trig = {}
        for P in PS:
            for X in XS:
                for W in WS:
                    p = pu[W] if side == "up" else 1 - pu[W]
                    c = okask & (p >= P) & (ask <= np.floor((p - X / 100) * 1e4 + 1e-6))
                    c &= ~np.isnan(p)
                    h = np.flatnonzero(c)
                    if len(h):
                        trig[f"FV_P{int(P*100)}_X{X}_W{W}"] = int(h[0])
        for L in CTRL_L:
            for A in CTRL_A:
                h = np.flatnonzero(okask & (sec_left <= L) & (ask >= A * 100))
                if len(h):
                    trig[f"CTRL_L{L}_A{A}"] = int(h[0])
        for spec, i in trig.items():
            t = int(ev[i])
            lim = int(ask[i])
            jj = int(j[i])
            r = dict(asset=ASSET.get(a, a), epoch=e, side=side, spec=spec, t=t, sec_left=sec_left[i], ask=lim / 1e4,
                     spread=sp[i] / 1e4, mid=bk.mid(side, jj), win=win[side],
                     p5=(pu[5][i] if side == "up" else 1 - pu[5][i]), p30=(pu[30][i] if side == "up" else 1 - pu[30][i]))
            if p_true is not None:
                pt = float(p_true(np.array([t]))[0])
                r["ptrue"] = pt if side == "up" else 1 - pt
            for D in ds:
                for Q in qs:
                    key = (side, i, D, Q)
                    if key not in cache:
                        f = ioc(bk, Tw, side, t, lim, D, Q, t1)
                        jm = bk.row(t + D * 1000)
                        f["mid_m"] = bk.mid(side, jm) if jm >= 0 and bk.valid[jm] else np.nan
                        if p_true is not None:
                            pt = float(p_true(np.array([t + D * 1000]))[0])
                            f["pt_m"] = pt if side == "up" else 1 - pt
                        cache[key] = f
                    f = cache[key]
                    k = f"D{D}_q{Q}"
                    r[f"{k}_qty"] = f["qty"]
                    r[f"{k}_px"] = f["cost"] / f["qty"] if f["qty"] else np.nan
                    r[f"{k}_fee"] = f["fee"]
                    r[f"{k}_pnl"] = f["qty"] * win[side] - f["cost"] - f["fee"]
                    r[f"{k}_pess"] = f["pess"]
                    r[f"{k}_hit"] = f["hit"]
                    r[f"{k}_hitacc"] = ",".join(map(str, f["hit_acc"]))
                    r[f"{k}_midm"] = f["mid_m"]
                    if p_true is not None:
                        r[f"{k}_epnl"] = f["qty"] * f["pt_m"] - f["cost"] - f["fee"]
            recs.append(r)
    return recs, "ok"


def prev_day(day):
    import datetime as dt
    return (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()


def day(d, res, allow_closed=False):
    guard(d, allow_closed)
    z = d0(d)
    C = [hour(prev_day(d), 23, "lc")] + [hour(d, h, "lc") for h in range(24)]
    cl = Chainlink(np.concatenate(C) if C else np.zeros(0, LC_DT))
    recs, st = [], {}
    for h in range(24):
        B, T = hour(d, h, "lb"), hour(d, h, "lt")
        B, T = B[B["tf"] == 15], T[T["tf"] == 15]
        if len(T):
            _, ui = np.unique(T["id"], return_index=True)
            T = T[np.sort(ui)]
        for q in range(4):
            e = z + h * 3600 + q * 900
            for a in (0, 1):
                ok = res.get((ASSET[a], e))
                if ok is None:
                    st["no_outcome"] = st.get("no_outcome", 0) + 1
                    continue
                rs, s = simulate(B[(B["a"] == a) & (B["e"] == e)], T[(T["a"] == a) & (T["e"] == e)], cl, a, e, ok, sig_mode=SIG_MODE)
                st[s] = st.get(s, 0) + 1
                recs += rs
        del B, T
    df = pd.DataFrame(recs)
    df["day"] = d
    return df, st


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("days", nargs="+")
    ap.add_argument("--hold", action="store_true")
    ap.add_argument("--pf1-read-confirmed", action="store_true")
    ap.add_argument("--out", default="records")
    ap.add_argument("--sig-h120", action="store_true", help="post-hoc diagnostic (dev only, never picked): horizon-matched sigma; writes out/diag_h120/")
    A = ap.parse_args()
    if A.sig_h120:
        if A.hold or any(x >= "2026-11-21" for x in A.days):
            raise SystemExit("diagnostic is dev-only")
        SIG_MODE, A.out = "h120", "diag_h120"
    if A.hold:
        if not (ROOT / "frozen" / "LF1_pick.json").exists() or not A.pf1_read_confirmed:
            raise SystemExit("holdout needs frozen/LF1_pick.json pushed and --pf1-read-confirmed (operator: PF1 holdout read)")
        if any(x < "2026-12-05" for x in A.days):
            raise SystemExit("holdout days start 2026-12-05")
    else:
        if any(x >= "2026-11-21" for x in A.days) and A.out == "records":
            raise SystemExit("dev is 11-11..11-20; second look 11-21..27 uses --out second_look after the pick")
        if A.out == "second_look" and not (ROOT / "frozen" / "LF1_pick.json").exists() and not (ROOT / "frozen" / "LF1_closed.json").exists():
            raise SystemExit("second look only after the pick/closed file")
    o = OUT / ("holdout" if A.hold else A.out)
    o.mkdir(parents=True, exist_ok=True)
    res = outcomes(allow_closed=A.hold)
    for d in A.days:
        df, st = day(d, res, allow_closed=A.hold)
        df.to_parquet(o / f"{d}.parquet")
        print(d, "records", len(df), st, flush=True)

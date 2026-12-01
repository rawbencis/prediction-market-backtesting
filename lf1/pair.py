"""HP1 hour-end pair replay (frozen/HP1_plan.json): 1h window [T, T+60m) against the 15m window [T+45m, T+60m).

lo = the market with the lower strike, hi = the other. Pair = Up(lo) + Down(hi): pays >= $1 always, $2 if lo <= S < hi.
python3 lf1/pair.py synth            synthetic checks (consistent books, 1h lags 3 s, payoff identity)
python3 lf1/pair.py run DAY [..]     forward days only (>= 2026-12-05) -> lf1/out/hp1_<dev|hold>/DAY.parquet
python3 lf1/pair.py fullday DAY      day rule for both recorders
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import ndtr
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, OUT, LB_DT, LT_DT, LC_DT, d0, hour, outcomes, Book, Chainlink, ioc, p_between, fee  # noqa: E402

DATA15 = Path.home() / "lighter-data"
DATA1H = Path.home() / "lighter-data-1h"
HARD_X = (0, 1, 2)
SOFT_X = (3, 5, 8)
DS = (160, 300)
QMIN, QCAP = 5, 30
COOL_US = 1_000_000
CELLS = [f"hard_X{x}" for x in HARD_X] + [f"soft_X{x}" for x in SOFT_X]


def legs(K1, K2):
    """-> (lo market, hi market) as '1h'/'15m'; equal strikes: 1h is lo (pays exactly $1 at any S)."""
    return ("1h", "15m") if K1 <= K2 else ("15m", "1h")


def simulate_hour(B1, B15, T1, T15, cl, a, T, K1, K2, up1, up15, sig_fn=None, ds=DS, p_true=None):
    """B1/B15: lb rows of the 1h market (epoch T) and the 15m market (epoch T+2700); T1/T15: lt rows; cl: Chainlink.
    sig_fn(t_us) -> sigma per sqrt(s) for P(between) (registered: horizon-matched, see plan). -> list of attempt records."""
    t0, t1 = (T + 2700) * 10**6, (T + 3600) * 10**6
    bk = {"1h": Book(B1[(B1["l"] >= T * 10**6) & (B1["l"] < t1)]), "15m": Book(B15[(B15["l"] >= t0) & (B15["l"] < t1)])}
    if not len(bk["1h"].l) or not len(bk["15m"].l):
        return []
    trades = {"1h": T1, "15m": T15}
    lo, hi = legs(K1, K2)
    Klo, Khi = min(K1, K2), max(K1, K2)
    win = {"1h": {"up": int(up1), "down": int(not up1)}, "15m": {"up": int(up15), "down": int(not up15)}}
    s = cl.s[a]
    ev = np.unique(np.concatenate([bk["1h"].l[bk["1h"].l >= t0], bk["15m"].l, s["l"][(s["l"] >= t0) & (s["l"] < t1)]]))
    ev = ev[(ev >= t0) & (ev < t1)]
    jl = np.searchsorted(bk[lo].l, ev, "right") - 1
    jh = np.searchsorted(bk[hi].l, ev, "right") - 1
    ok = (jl >= 0) & (jh >= 0)
    ev, jl, jh = ev[ok], jl[ok], jh[ok]
    a_lo = bk[lo].sides["up"][0][jl, 0].astype(np.int64)          # Up ask of lo
    z_lo = bk[lo].sides["up"][1][jl, 0]
    a_hi = bk[hi].sides["down"][0][jh, 0].astype(np.int64)        # Down ask of hi (1 - Up bid)
    z_hi = bk[hi].sides["down"][1][jh, 0]
    have = (a_lo > 0) & (a_hi > 0) & (z_lo >= QMIN) & (z_hi >= QMIN)
    pa, pb_ = a_lo / 1e4, a_hi / 1e4
    cost = pa + pb_ + fee(pa) + fee(pb_)
    if sig_fn is not None:
        sig = sig_fn(ev)
        _, tsl, S = cl.sigma(a, ev, 60)
        pbt = p_between(S, Klo, Khi, sig, (T + 3600) - tsl)
    else:
        pbt = np.full(len(ev), np.nan)
    recs = []
    for cell in CELLS:
        x = int(cell.split("X")[1]) / 100
        cond = have & ((cost <= 1 - x + 1e-9) if cell.startswith("hard") else (cost <= 1 + pbt - x + 1e-9))
        idx = np.flatnonzero(cond)
        last_t, last_q = -10**18, None
        for i in idx:
            t = int(ev[i])
            q = (int(a_lo[i]), float(z_lo[i]), int(a_hi[i]), float(z_hi[i]))
            if t < last_t + COOL_US or q == last_q:
                continue
            Q = float(min(z_lo[i], z_hi[i], QCAP))
            r = dict(asset=a, T=T, cell=cell, t=t, sec_left=(t1 - t) / 1e6, lo=lo, K1=K1, K2=K2, ask_lo=pa[i], ask_hi=pb_[i],
                     cost=cost[i], pbetween=pbt[i], Q=Q, between=int(win[lo]["up"] and win[hi]["down"]),
                     payoff=win[lo]["up"] + win[hi]["down"])
            if p_true is not None:
                r["pb_true"] = float(p_true(t))
            for D in ds:
                fl = ioc(bk[lo], trades[lo], "up", t, int(a_lo[i]), D, Q, t1)
                fh = ioc(bk[hi], trades[hi], "down", t, int(a_hi[i]), D, Q, t1)
                for mode in ("pess", "plain"):
                    ql = fl["qty"] if (mode == "plain" or fl["pess"]) else 0.0
                    qh = fh["qty"] if (mode == "plain" or fh["pess"]) else 0.0
                    cl_ = fl["cost"] + fl["fee"] if ql else 0.0
                    ch_ = fh["cost"] + fh["fee"] if qh else 0.0
                    pnl = ql * win[lo]["up"] + qh * win[hi]["down"] - cl_ - ch_
                    k = f"D{D}_{mode}"
                    r[f"{k}_qlo"], r[f"{k}_qhi"], r[f"{k}_pnl"] = ql, qh, pnl
                    r[f"{k}_pair"] = int(ql > 0 and qh > 0)
                    r[f"{k}_lone"] = int((ql > 0) != (qh > 0))
            recs.append(r)
            last_t, last_q = t, q
    return recs


# ---------------- synthetic checks ----------------
STEP_MS = 250


def synth_hour(rng, T, lag1h_s=0.0, sig0=1.0e-4, near=False):
    pre, n_s = 1800, 3600
    n = (pre + n_s) * 1000 // STEP_MS
    t = (T - pre) + np.arange(n + 1) * STEP_MS / 1000.0
    sig = np.full(n + 1, sig0)
    lp = np.concatenate([[np.log(60000.0)], np.log(60000.0) + np.cumsum(sig[:-1] * rng.standard_normal(n) * np.sqrt(STEP_MS / 1000))])
    P = np.exp(lp)
    sec = t == np.floor(t)
    ks = t[sec].astype(np.int64)
    C = np.zeros(len(ks), LC_DT)
    C["ts"], C["c"], C["a"] = ks, P[sec], 0
    C["l"] = ks * 10**6 + 250_000
    i1, i2 = pre * 1000 // STEP_MS, (pre + 2700) * 1000 // STEP_MS
    K1, K2 = float(P[i1]), float(P[i2])
    if near:                                       # put the strikes close: shift the 15m strike toward K1
        K2 = K1 * (1 + rng.uniform(-3e-4, 3e-4))
    S = float(P[-1])
    vrem = sig0 ** 2 * np.maximum((T + 3600) - t, 0)
    w = (t >= T + 2700 - 1) & (t < T + 3600)
    tw = t[w]

    def book(K, e, lag):
        p = ndtr(np.log(P[w] / K) / np.sqrt(np.maximum(vrem[w], 1e-18)))
        L = int(round(lag * 1000 / STEP_MS))
        p = np.concatenate([np.full(L, p[0]), p[: len(p) - L]]) if L else p
        m = np.rint(p * 1e4).astype(np.int64)
        bid, ask = m - 100, m + 100
        okb = (bid >= 1) & (ask <= 9999)
        B = np.zeros(len(tw), LB_DT)
        B["l"] = (tw * 1e6).astype(np.int64)
        B["e"] = e
        for k in (1, 2, 3):
            B[f"b{k}"] = np.where(okb, np.maximum(bid - 100 * (k - 1), 1), 0)
            B[f"k{k}"] = np.where(okb, np.minimum(ask + 100 * (k - 1), 9999), 0)
            B[f"b{k}s"] = B[f"k{k}s"] = 10.0
        return B
    B1 = book(K1, T, lag1h_s)
    B15 = book(K2, T + 2700, 0.0)
    lo_k, hi_k = min(K1, K2), max(K1, K2)
    l = B1["l"].astype(np.int64)
    pw = ndtr(np.log(P[w] / lo_k) / np.sqrt(np.maximum(vrem[w], 1e-18))) - ndtr(np.log(P[w] / hi_k) / np.sqrt(np.maximum(vrem[w], 1e-18)))
    p_true = lambda q: pw[np.clip(np.searchsorted(l, q + 2000, "right") - 1, 0, len(pw) - 1)]
    return B1, B15, C, K1, K2, S >= K1, S >= K2, p_true, sig0


def synth(N=1500):
    rng = np.random.default_rng(20261201)
    out = {}
    # payoff identity on simulated paths
    pays = []
    for _ in range(20000):
        x = np.cumsum(rng.standard_normal(3600)) * 1e-4
        K1, K2, S = 1.0, float(np.exp(x[2699])), float(np.exp(x[-1]))
        lo, hi = min(K1, K2), max(K1, K2)
        pays.append(int(S >= lo) + int(S < hi))
    pays = np.array(pays)
    out["identity_paths"] = dict(n=len(pays), pays_ge_1=int((pays >= 1).sum()), pays_2=int((pays == 2).sum()), pays_0=int((pays == 0).sum()))
    for name, lag, near in (("consistent", 0.0, False), ("consistent_near_strikes", 0.0, True), ("1h_lags_3s_near_strikes", 3.0, True),
                            ("1h_lags_3s", 3.0, False)):
        recs = []
        for h in range(N):
            T = 1_700_000_000 + h * 7200
            B1, B15, C, K1, K2, u1, u15, pt, sg = synth_hour(rng, T, lag, near=near)
            if near:
                # recompute the 15m outcome against the shifted strike
                u15 = bool(C["c"][C["ts"] == T + 3600][0] >= K2)
            recs += simulate_hour(B1, B15, np.zeros(0, LT_DT), np.zeros(0, LT_DT), Chainlink(C), 0, T, K1, K2, u1, u15,
                                  sig_fn=lambda ev, s=sg: np.full(len(ev), s), p_true=pt)
        df = pd.DataFrame(recs)
        res = {}
        for cell in CELLS:
            g = df[df.cell == cell] if len(df) else df
            k = "D160_pess"
            f = g[(g[f"{k}_qlo"] > 0) | (g[f"{k}_qhi"] > 0)] if len(g) else g
            sh = (f.Q).sum() if len(f) else 0
            # expected pnl at the true P(between) at the trigger, both legs filled: Q * (1 + pb_true - cost)
            res[cell] = dict(attempts=len(g), pairs=int(f[f"{k}_pair"].sum()) if len(f) else 0,
                             lone=int(f[f"{k}_lone"].sum()) if len(f) else 0,
                             net_c_per_pair_share=float(f[f"{k}_pnl"].sum() / sh * 100) if sh else None,
                             exp_c_true=float(((1 + f.pb_true - f.cost) * f.Q).sum() / sh * 100) if sh else None,
                             pays_ge_1_on_attempts=float((g.payoff >= 1).mean()) if len(g) else None,
                             plain_pairs=int(g["D160_plain_pair"].sum()) if len(g) else 0,
                             plain_net_c=float(g["D160_plain_pnl"].sum() / g.loc[(g["D160_plain_qlo"] > 0) | (g["D160_plain_qhi"] > 0), "Q"].sum() * 100)
                             if len(g) and ((g["D160_plain_qlo"] > 0) | (g["D160_plain_qhi"] > 0)).any() else None,
                             pairs_only_pess_net_c=float(g.loc[g[f"{k}_pair"] == 1, f"{k}_pnl"].sum() / g.loc[g[f"{k}_pair"] == 1, "Q"].sum() * 100)
                             if len(g) and g[f"{k}_pair"].sum() else None)
        out[name] = res
        print(name, json.dumps(res), flush=True)
    (OUT / "hp1").mkdir(parents=True, exist_ok=True)
    json.dump(out, open(OUT / "hp1" / "pair_synth.json", "w"), indent=1)
    print(json.dumps(out["identity_paths"]))


# ---------------- forward days ----------------
def fullday(day, data, tf):
    """day rule: 24 lb/lt/lc hour files, no gap > 300 s between consecutive lb rows of tf, or lc rows of either asset,
    across the UTC day (boundaries included)."""
    z = d0(day)
    for k in ("lb", "lt", "lc"):
        for h in range(24):
            if not (data / day / f"{k}-{h:02d}.bin").exists():
                return False, f"missing {k}-{h:02d}"
    lb = np.concatenate([hour(day, h, "lb", data)["l"][hour(day, h, "lb", data)["tf"] == tf] for h in range(24)])
    lb = np.sort(np.concatenate([[z * 10**6], lb, [(z + 86400) * 10**6]]))
    if np.diff(lb).max() > 300 * 10**6:
        return False, f"lb gap {np.diff(lb).max() / 1e6:.0f} s"
    C = np.concatenate([hour(day, h, "lc", data) for h in range(24)])
    for a in (0, 1):
        x = np.sort(np.concatenate([[z * 10**6], C["l"][C["a"] == a], [(z + 86400) * 10**6]]))
        if np.diff(x).max() > 300 * 10**6:
            return False, f"lc gap asset {a} {np.diff(x).max() / 1e6:.0f} s"
    return True, "full"


def strikes(cl, a, T):
    return cl.close_at(a, T), cl.close_at(a, T + 2700)


def hedge_view(B15w, T15w, B1w, cl, a, T, K1, K2, u15):
    """descriptive: LF1 positions (frozen LF1 rule FV_P80_X4_W30, D = 160, Q = 5) in the hour's last 15m window and the
    1h side that completes a pays->=$1 pair, its ask at the trigger and the combined cost."""
    from lf1_sim import simulate as lf1_simulate
    rs, _ = lf1_simulate(B15w, T15w, cl, a, T + 2700, u15, ds=(160,), qs=(5,))
    lo, _ = legs(K1, K2)
    b1 = Book(B1w) if len(B1w) else None
    out = []
    for r in rs:
        if r["spec"] != "FV_P80_X4_W30":
            continue
        side = r["side"]
        exists = (side == "up" and lo == "15m") or (side == "down" and lo == "1h")
        partner = "down" if side == "up" else "up"
        o = dict(asset=a, T=T, side15=side, t=r["t"], sec_left=r["sec_left"], ask15=r["ask"], filled=r["D160_q5_qty"] > 0,
                 px15=r["D160_q5_px"], pair_exists=exists, partner_1h=partner if exists else None)
        if exists and b1 is not None:
            j = b1.row(r["t"], lag=0)
            if j >= 0 and b1.ask(partner, j) > 0:
                pa = b1.ask(partner, j) / 1e4
                o.update(ask1h=pa, ask1h_sz=float(b1.sides[partner][1][j, 0]),
                         cost=r["ask"] + fee(r["ask"]) + pa + fee(pa))
        out.append(o)
    return out


def run_day(day, mode):
    import datetime as dt
    z = d0(day)
    prev = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    oc15 = outcomes(15, DATA15, allow_closed=True)
    oc1 = outcomes(60, DATA1H, allow_closed=True)
    C = [hour(prev, 23, "lc", DATA15)] + [hour(day, h, "lc", DATA15) for h in range(24)]
    cl = Chainlink(np.concatenate(C))
    recs, hv = [], []
    for h in range(24):
        T = z + h * 3600
        B1, T1 = hour(day, h, "lb", DATA1H), hour(day, h, "lt", DATA1H)
        B15, T15 = hour(day, h, "lb", DATA15), hour(day, h, "lt", DATA15)
        B1, T1, B15, T15 = B1[B1["tf"] == 60], T1[T1["tf"] == 60], B15[B15["tf"] == 15], T15[T15["tf"] == 15]
        for a, nm in ((0, "btc"), (1, "eth")):
            u1, u15 = oc1.get((nm, T)), oc15.get((nm, T + 2700))
            K1, K2 = strikes(cl, a, T)
            if None in (u1, u15, K1, K2):
                continue
            dd = lambda X: X[np.sort(np.unique(X["id"], return_index=True)[1])] if len(X) else X
            sg = cl.sigma_h(a, (T + 2700) * 10**6, 1800, 120)      # fixed per hour at T + 45 min (registered)
            sig_fn = lambda ev, sg=sg: np.full(len(ev), sg)
            b1w, b15w = B1[(B1["a"] == a) & (B1["e"] == T)], B15[(B15["a"] == a) & (B15["e"] == T + 2700)]
            t15w = dd(T15[(T15["a"] == a) & (T15["e"] == T + 2700)])
            recs += simulate_hour(b1w, b15w, dd(T1[(T1["a"] == a) & (T1["e"] == T)]), t15w, cl, a, T, K1, K2, u1, u15, sig_fn=sig_fn)
            hv += hedge_view(b15w, t15w, b1w, cl, a, T, K1, K2, u15)
    df = pd.DataFrame(recs)
    df["day"] = day
    o = OUT / f"hp1_{mode}"
    o.mkdir(parents=True, exist_ok=True)
    df.to_parquet(o / f"{day}.parquet")
    h = pd.DataFrame(hv)
    h["day"] = day
    h.to_parquet(o / f"{day}_hedge.parquet")
    print(day, mode, "attempts", len(df), "hedge-view positions", len(h), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["synth", "run", "fullday"])
    ap.add_argument("days", nargs="*")
    ap.add_argument("--mode", choices=["dev", "hold"], default="dev")
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--data15", type=Path, help="test only")
    ap.add_argument("--data1h", type=Path, help="test only")
    ap.add_argument("--out", type=Path, help="test only")
    A = ap.parse_args()
    if A.data15:
        DATA15, DATA1H = A.data15, A.data1h
    if A.out:
        OUT = A.out
    if A.cmd == "synth":
        synth(A.n)
    elif A.cmd == "fullday":
        for d in A.days:
            if d < "2026-12-05":
                raise SystemExit("forward days only (>= 2026-12-05)")
            print(d, "15m", fullday(d, DATA15, 15), "1h", fullday(d, DATA1H, 60))
    else:
        if any(d < "2026-12-05" for d in A.days):
            raise SystemExit("HP1 reads forward days only (>= 2026-12-05)")
        if A.mode == "hold" and not (ROOT / "frozen" / "HP1_pick.json").exists():
            raise SystemExit("holdout needs frozen/HP1_pick.json pushed")
        for d in A.days:
            run_day(d, A.mode)

"""LF1 validation before reading dev (frozen/LF1_plan.json).

python3 lf1/validate.py synth [N]   V1 (book = fair value, no lag) and V2 (book lags fair value by 2 s), same simulate()
python3 lf1/validate.py v3          recorded taker buys of the favourite in the last 2 min, dev 11-11..11-20
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import ndtr
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, days, outcomes, hour, Chainlink, boot_ratio, guard  # noqa: E402
from lighter_eval import LB_DT, LC_DT, LT_DT  # noqa: E402
from lf1_sim import simulate, SPECS  # noqa: E402

STEP_MS = 250
BASE_SIG = 6e-5          # per sqrt(s), ~2%/day
DS_V = (160, 300, 1000, 2500, 3000)


def synth_window(rng, e, lag_s=0.0, win_s=900, pre_s=1800):
    """-> LB rows (Up book), LC rows, up_won, p_true(local_us)."""
    n_pre, n = pre_s * 1000 // STEP_MS, (pre_s + win_s) * 1000 // STEP_MS
    t = (e - pre_s) + np.arange(n + 1) * STEP_MS / 1000.0                   # seconds, grid incl. e + win_s
    blk = np.floor((t - (e - pre_s)) / 300).astype(int)
    sig_blk = BASE_SIG * np.exp(rng.normal(0, 0.4, blk.max() + 2))
    sig = sig_blk[blk]
    dW = rng.standard_normal(n) * np.sqrt(STEP_MS / 1000.0)
    lp = np.concatenate([[np.log(60000.0)], np.log(60000.0) + np.cumsum(sig[:-1] * dW)])
    P = np.exp(lp)
    sec = (t == np.floor(t))
    # candles: ts = k (price at k), received at k + 0.25 s + jitter
    ks = t[sec].astype(np.int64)
    C = np.zeros(len(ks), LC_DT)
    C["ts"], C["c"], C["a"] = ks, P[sec], 0
    C["l"] = ks * 10**6 + 250_000 + rng.integers(0, 50_000, len(ks))
    K = float(P[n_pre])                                                     # candle ts = e
    up_won = bool(P[-1] >= K)
    # remaining variance from each grid time to e + win_s (book knows the schedule)
    v = sig ** 2 * STEP_MS / 1000.0
    vrem = np.concatenate([np.cumsum(v[::-1])[::-1][1:], [0.0]])
    w = t >= e
    tw, Pw, vw = t[w][:-1], P[w][:-1], vrem[w][:-1]
    with np.errstate(divide="ignore"):
        p = ndtr(np.log(Pw / K) / np.sqrt(np.maximum(vw, 1e-18)))
    lag = int(round(lag_s * 1000 / STEP_MS))
    pq = np.concatenate([np.full(lag, p[0]), p[: len(p) - lag]]) if lag else p
    m = np.rint(pq * 1e4).astype(np.int64)
    bid, ask = m - 100, m + 100
    okb = (bid >= 1) & (ask <= 9999)
    B = np.zeros(len(tw), LB_DT)
    B["l"] = (tw * 1e6).astype(np.int64)
    B["x"] = B["l"] // 1000
    B["e"], B["tf"], B["a"] = e, 15, 0
    for i in (1, 2, 3):
        B[f"b{i}"] = np.where(okb, np.maximum(bid - 100 * (i - 1), 1), 0)
        B[f"k{i}"] = np.where(okb, np.minimum(ask + 100 * (i - 1), 9999), 0)
        B[f"b{i}s"] = 10.0
        B[f"k{i}s"] = 10.0
    l = B["l"].astype(np.int64)
    ptrue = lambda q: p[np.clip(np.searchsorted(l, q + 2000, "right") - 1, 0, len(p) - 1)]
    return B, C, up_won, ptrue


def synth(N):
    for name, lag in (("V1 no lag", 0.0), ("V2 book lags 2 s", 2.0)):
        rng = np.random.default_rng(11 if lag else 10)
        recs = []
        for w in range(N):
            e = 1_700_000_000 + w * 3600
            B, C, up, pt = synth_window(rng, e, lag)
            rs, st = simulate(B, np.zeros(0, LT_DT), Chainlink(C), 0, e, up, p_true=pt, ds=DS_V, qs=(5,))
            recs += rs
        df = pd.DataFrame(recs)
        df.to_parquet(OUT / f"validate_{'v1' if not lag else 'v2'}.parquet")
        print(f"\n{name}: windows {N}, records {len(df)}")
        rows = []
        for spec in SPECS:
            g0 = df[df.spec == spec]
            for D in DS_V:
                k = f"D{D}_q5"
                g = g0[(g0[f"{k}_qty"] > 0) & (g0[f"{k}_pess"] == 1)]
                if len(g) < 20:
                    continue
                sh = g[f"{k}_qty"].sum()
                exp_ = g[f"{k}_epnl"].sum() / sh * 100
                real = g[f"{k}_pnl"].sum() / sh * 100
                cost = -(1.0 + g[f"{k}_fee"].sum() / sh * 100)    # half-spread 1c + fee
                lo, hi, _ = boot_ratio(g[f"{k}_pnl"], g[f"{k}_qty"], g.epoch, B=500)
                rows.append(dict(spec=spec, D=D, fills=len(g), net_true_p=exp_, minus_hs_fee=cost, diff=exp_ - cost,
                                 net_realised=real, lo=lo, hi=hi))
        o = pd.DataFrame(rows)
        o.to_csv(OUT / f"validate_{'v1' if not lag else 'v2'}.csv", index=False)
        pd.set_option("display.width", 200)
        if not lag:
            print("max |diff| over all spec x D cells with >= 20 fills:", round(o["diff"].abs().max(), 3), "c; cells", len(o))
            print(o[o.D == 160].round(3).to_string(index=False))
        else:
            fv = o[o.spec.str.startswith("FV")]
            print(fv.groupby("D")[["fills", "net_true_p", "diff"]].agg({"fills": "sum", "net_true_p": "mean", "diff": "mean"}).round(3).to_string())
            print(o[(o.D.isin([160, 3000]))].round(3).to_string(index=False))


def v3():
    res = outcomes()
    parts = []
    for d in days("2026-11-11", "2026-11-20"):
        guard(d)
        for h in range(24):
            T = hour(d, h, "lt")
            T = T[T["tf"] == 15]
            parts.append(pd.DataFrame(dict(asset=np.where(T["a"] == 0, "btc", "eth"), epoch=T["e"].astype(np.int64),
                                           ts=T["T"] / 1000, p=T["p"] / 1e4, s=T["s"].astype(float), up_buy=T["buy"] == 1,
                                           ask=T["aa"], bid=T["ba"], id=T["id"])))
    df = pd.concat(parts, ignore_index=True).drop_duplicates("id")
    df["won_up"] = [res.get((a, e)) for a, e in zip(df.asset, df.epoch)]
    df = df[df.won_up.notna()].copy()
    df["q"] = np.where(df.up_buy, df.p, 1 - df.p)
    df["win"] = np.where(df.up_buy, df.won_up.astype(bool), ~df.won_up.astype(bool)).astype(float)
    df["fee"] = 0.01 * df.q * (1 - df.q)
    df["pnl"] = (df.win - df.q - df.fee) * df.s
    df["taker"] = np.where(df.up_buy, df.bid, df.ask)
    df["sec_left"] = df.epoch + 900 - df.ts
    top = df.groupby("taker").s.sum().nlargest(3)
    out = []
    fav = df[(df.q >= 0.55)]
    for nm, lo, hi in (("<120 s", 0, 120), ("[120,60)", 60, 120), ("[60,30)", 30, 60), ("[30,10)", 10, 30), ("[10,0)", 0, 10), ("[900,120)", 120, 900)):
        for who, g0 in (("all", fav), ("no top-3", fav[~fav.taker.isin(top.index)]), ("top-3 only", fav[fav.taker.isin(top.index)])):
            g = g0[(g0.sec_left > lo) & (g0.sec_left <= hi)]
            if not len(g):
                continue
            l_, h_, _ = boot_ratio(g.pnl, g.s, g.epoch)
            out.append(dict(time=nm, takers=who, trades=len(g), windows=g.epoch.nunique(), shares=g.s.sum(),
                            mean_px_c=(g.q * g.s).sum() / g.s.sum() * 100, win=(g.win * g.s).sum() / g.s.sum(),
                            net_c=g.pnl.sum() / g.s.sum() * 100, lo=l_, hi=h_))
    o = pd.DataFrame(out)
    o.to_csv(OUT / "validate_v3.csv", index=False)
    print("top-3 15m taker accounts (dev shares):", {int(k): round(float(v)) for k, v in top.items()},
          f"share of all taker shares {top.sum() / df.s.sum():.3f}")
    print(o.round(2).to_string(index=False))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "synth":
        synth(int(sys.argv[2]) if len(sys.argv) > 2 else 1500)
    else:
        v3()

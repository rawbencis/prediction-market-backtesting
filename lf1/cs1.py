"""Part 0, CS1 cheap side (dev 2026-11-11..11-20 only).

python3 lf1/cs1.py calib  -> lf1/out/cs1/calib.csv   every 10 s, each side's ask, bands 5-50c x spread gate x time left
python3 lf1/cs1.py rule   -> lf1/out/cs1/rule_records.parquet, rule.csv
Rule: first valid row with >= 2 min left where a side's ask is in [20, 40]c and spread <= 2c; IOC buy at that ask,
D = 160 (300 beside), 5 sh (30 beside), pessimistic fill as frozen/LF1_plan.json; hold to settlement; one per (window, side).
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (DATA, OUT, ASSET, SEED, days, d0, guard, outcomes, hour, Book, ioc, boot_ratio)  # noqa: E402

DEV = ("2026-11-11", "2026-11-20")
O = OUT / "cs1"
BANDS = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50]
TBS = {"[15,10)": (10, 16), "[10,5)": (5, 10), "[5,2)": (2, 5), "all[15,2)": (2, 16), "<2 (report only)": (0, 2)}
SGS = {"<=2": 0.02, "<=4": 0.04, "any": 9.0}


def windows(day, res):
    z = d0(day)
    for h in range(24):
        B, T = hour(day, h, "lb"), hour(day, h, "lt")
        B, T = B[B["tf"] == 15], T[T["tf"] == 15]
        if len(T):
            _, ui = np.unique(T["id"], return_index=True)
            T = T[np.sort(ui)]
        for q in range(4):
            e = z + h * 3600 + q * 900
            for a in (0, 1):
                ok = res.get((ASSET[a], e))
                if ok is None:
                    continue
                w = B[(B["a"] == a) & (B["e"] == e) & (B["l"] >= e * 10**6) & (B["l"] < (e + 900) * 10**6)]
                if len(w):
                    yield a, e, ok, w, T[(T["a"] == a) & (T["e"] == e)]
        del B, T


def calib():
    res = outcomes()
    rows = []
    for d in days(*DEV):
        guard(d)
        for a, e, ok, w, _ in windows(d, res):
            w = w[(w["b1"] > 0) & (w["k1"] > 0)]
            if not len(w):
                continue
            w = w[np.argsort(w["l"])]
            ts = (e + np.arange(0, 900, 10)) * 10**6
            j = np.searchsorted(w["l"], ts, "right") - 1
            k = j >= 0
            j, tsk = j[k], ts[k]
            ua, ub = w["k1"][j] / 1e4, w["b1"][j] / 1e4
            ml = ((e + 900) * 10**6 - tsk) / 60e6
            for side, ask, win in (("up", ua, int(ok)), ("down", 1 - ub, int(not ok))):
                rows.append(pd.DataFrame(dict(day=d, asset=ASSET[a], epoch=e, side=side, ask=ask, spread=ua - ub, min_left=ml, win=win)))
        print(d, flush=True)
    df = pd.concat(rows, ignore_index=True)
    df["net"] = df.win - df.ask - 0.01 * df.ask * (1 - df.ask)
    df["band"] = pd.cut(df.ask, BANDS, right=False)
    ep = np.unique(df.epoch)
    rng = np.random.default_rng(SEED)
    W = rng.multinomial(len(ep), np.full(len(ep), 1 / len(ep)), size=2000).astype(np.float32)
    out = []
    for sg, sv in SGS.items():
        for tb, (lo_, hi_) in TBS.items():
            for sc in ("btc", "eth", "pooled"):
                g0 = df[(df.spread <= sv + 1e-9) & (df.min_left >= lo_) & (df.min_left < hi_) & ((df.asset == sc) | (sc == "pooled"))]
                for b, g in g0.groupby("band", observed=True):
                    ix = np.searchsorted(ep, g.epoch.values)
                    s = np.bincount(ix, g.net.values, len(ep)); n = np.bincount(ix, None, len(ep))
                    r = (W @ s) / (W @ n) * 100
                    out.append(dict(spread=sg, time=tb, scope=sc, ask_band=f"{b.left*100:.0f}-{b.right*100:.0f}", samples=len(g),
                                    windows=int((n > 0).sum()), mean_ask_c=g.ask.mean() * 100, win=g.win.mean(),
                                    net_c=g.net.mean() * 100, lo=np.nanpercentile(r, 5), hi=np.nanpercentile(r, 95)))
            # the brief's headline: pooled 20-40c band
            for sc in ("btc", "eth", "pooled"):
                g = df[(df.spread <= sv + 1e-9) & (df.min_left >= lo_) & (df.min_left < hi_) & ((df.asset == sc) | (sc == "pooled"))
                       & (df.ask >= 0.20) & (df.ask < 0.40)]
                if len(g):
                    ix = np.searchsorted(ep, g.epoch.values)
                    s = np.bincount(ix, g.net.values, len(ep)); n = np.bincount(ix, None, len(ep))
                    r = (W @ s) / (W @ n) * 100
                    out.append(dict(spread=sg, time=tb, scope=sc, ask_band="20-40", samples=len(g), windows=int((n > 0).sum()),
                                    mean_ask_c=g.ask.mean() * 100, win=g.win.mean(), net_c=g.net.mean() * 100,
                                    lo=np.nanpercentile(r, 5), hi=np.nanpercentile(r, 95)))
    o = pd.DataFrame(out)
    O.mkdir(parents=True, exist_ok=True)
    o.to_csv(O / "calib.csv", index=False)
    pd.set_option("display.width", 220)
    print(o[(o.time == "all[15,2)") & (o.scope == "pooled") & (o.spread == "<=2")].round(2).to_string(index=False))
    print(o[(o.ask_band == "20-40")].round(2).to_string(index=False))


def rule():
    res = outcomes()
    recs = []
    for d in days(*DEV):
        guard(d)
        for a, e, ok, w, T in windows(d, res):
            bk = Book(w)
            t1 = (e + 900) * 10**6
            sp = bk.B["k1"].astype(np.int64) - bk.B["b1"].astype(np.int64)
            early = bk.l < (e + 780) * 10**6
            for side in ("up", "down"):
                ask = bk.sides[side][0][:, 0]
                hit = np.flatnonzero(bk.valid & early & (sp <= 200) & (ask >= 2000) & (ask <= 4000))
                if not len(hit):
                    continue
                i = int(hit[0])
                t = int(bk.l[i])
                win = int(ok) if side == "up" else int(not ok)
                r = dict(day=d, asset=ASSET[a], epoch=e, side=side, t=t, min_left=(t1 - t) / 60e6, ask=ask[i] / 1e4,
                         spread=sp[i] / 1e4, win=win)
                for D in (160, 300):
                    for Q in (5, 30):
                        f = ioc(bk, T, side, t, int(ask[i]), D, Q, t1)
                        k = f"D{D}_q{Q}"
                        r[f"{k}_qty"], r[f"{k}_pess"], r[f"{k}_hit"] = f["qty"], f["pess"], f["hit"]
                        r[f"{k}_pnl"] = f["qty"] * win - f["cost"] - f["fee"]
                        r[f"{k}_px"] = f["cost"] / f["qty"] if f["qty"] else np.nan
                recs.append(r)
        print(d, len(recs), flush=True)
    df = pd.DataFrame(recs)
    O.mkdir(parents=True, exist_ok=True)
    df.to_parquet(O / "rule_records.parquet")
    out = []
    for D in (160, 300):
        for Q in (5, 30):
            k = f"D{D}_q{Q}"
            for fm in ("pess", "plain"):
                for sc in ("btc", "eth", "pooled"):
                    g = df[(df.asset == sc) | (sc == "pooled")]
                    filled = g[f"{k}_qty"] > 0
                    if fm == "pess":
                        filled &= g[f"{k}_pess"] == 1
                    f = g[filled]
                    sh = f[f"{k}_qty"].sum()
                    lo, hi, _ = boot_ratio(f[f"{k}_pnl"], f[f"{k}_qty"], f.epoch)
                    dd = f.groupby("day")[f"{k}_pnl"].sum()
                    out.append(dict(D=D, Q=Q, fill=fm, scope=sc, triggers=len(g), fills=len(f), fill_rate=len(f) / max(len(g), 1),
                                    mean_px_c=(f[f"{k}_px"] * f[f"{k}_qty"]).sum() / max(sh, 1e-9) * 100, win=f.win.mean(),
                                    net_c=f[f"{k}_pnl"].sum() / max(sh, 1e-9) * 100, lo=lo, hi=hi,
                                    usd_day=f[f"{k}_pnl"].sum() / 10, days_pos=f"{int((dd > 0).sum())}/{len(dd)}",
                                    taker_hit_first=g[f"{k}_hit"].mean()))
    o = pd.DataFrame(out)
    o.to_csv(O / "rule.csv", index=False)
    pd.set_option("display.width", 220)
    print(o.round(3).to_string(index=False))


if __name__ == "__main__":
    {"calib": calib, "rule": rule}[sys.argv[1]]()

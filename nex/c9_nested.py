"""C9 (frozen/C9_plan.json): nested strikes. The 15m window E and the 5m window E+600 of one asset end at the same
instant on the same Chainlink price. S5 > S15: UP15 + DOWN5 pays >= 1. S5 < S15: DOWN15 + UP5 pays >= 1.
Trigger (local books, both <= 2 s old, >= 5 shares each): basket ask + taker fees <= 100c - EDGE; first per window.
Each leg matches at receipt + 3 + 150 ms in the exchange-time book at <= its seen ask, or misses.
Usage: python nex/c9_nested.py --days 2026-12-14..2026-12-15 --out cache/c9     |     --report cache/c9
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
from nex.winners import ASSETS, load as load_winners

EDGES = (0, 1, 2)
FEEDS = Path.home() / "feeds-rec"
GROUP = {"btc": "btc", "eth": "eth", "sol": "sol/xrp/doge", "xrp": "sol/xrp/doge", "doge": "sol/xrp/doge"}


def strikes(day, hh, twap=False):
    """{asset: {x_ms: price}} on 5-minute boundaries: the tick stamped there (C9, void) or, with twap, the mean of
    the ticks stamped in the 60 s ending there (C9b; the contract settles on a 60 s TWAP). Reads this hour's file
    and the one before it."""
    prev = pd.Timestamp(f"{day} {hh}:00") - pd.Timedelta(hours=1)
    acc = {a: ([], []) for a in ASSETS}
    for dd, h2 in ((prev.strftime("%Y-%m-%d"), prev.strftime("%H")), (day, hh)):
        f = FEEDS / dd / f"chainlink-{h2}.jsonl.gz"
        if not f.exists():
            continue
        try:
            with gzip.open(f) as g:
                for ln in g:
                    j = orjson.loads(ln)
                    if j["s"] in acc:
                        acc[j["s"]][0].append(j["x"]), acc[j["s"]][1].append(j["v"])
        except EOFError:
            pass
    out = {a: {} for a in ASSETS}
    for a, (x, v) in acc.items():
        x, v = np.array(x, dtype=np.int64), np.array(v)
        x, iu = np.unique(x, return_index=True)
        v = v[iu]
        for T in x[x % 300000 == 0]:
            if not twap:
                out[a][int(T)] = float(v[x == T][0])
                continue
            m = (x > T - 60000) & (x <= T)
            if m.sum() >= 50:
                out[a][int(T)] = float(v[m].mean())
    return out


def legs(m, up):
    """ask and size (1e-4 $, shares) of UP (up=True) or DOWN from UP-token top-of-book rows."""
    if up:
        return m["k"].astype(np.int64), m["ks"].astype(float)
    b = m["b"].astype(np.int64)
    return np.where(b > 0, 10000 - b, 0), m["bs"].astype(float)


def window(m15, m5, E, a_up15, fee):
    """a_up15: True = basket UP15 + DOWN5. Returns (first-look dict, list of trigger dicts)."""
    t0, t1 = (E + 600) * 1_000_000, (E + 895) * 1_000_000
    res = []
    # ---- exchange-time first look
    x15, x5 = np.sort(m15["x"].astype(np.int64), kind="stable"), np.sort(m5["x"].astype(np.int64), kind="stable")
    e15, e5 = m15[np.argsort(m15["x"], kind="stable")], m5[np.argsort(m5["x"], kind="stable")]
    p15x, s15x = legs(e15, a_up15)
    p5x, s5x = legs(e5, not a_up15)
    tx = np.unique(np.concatenate([x15, x5]))
    tx = tx[(tx >= t0 // 1000) & (tx <= t1 // 1000)]
    look = dict(tw=0.0, raw=0.0, net=0.0, anyraw=0, anynet=0, mn=np.nan)
    if len(tx) > 1:
        i, j = np.searchsorted(x15, tx, "right") - 1, np.searchsorted(x5, tx, "right") - 1
        ok = (i >= 0) & (j >= 0)
        i, j = np.maximum(i, 0), np.maximum(j, 0)
        a, b = p15x[i], p5x[j]
        ok &= (a > 0) & (b > 0) & (s15x[i] >= 5) & (s5x[j] >= 5)
        cost = (a + b) / 100.0
        feec = 100 * fee * (a / 1e4 * (1 - a / 1e4) + b / 1e4 * (1 - b / 1e4))
        dur = np.append(np.diff(tx), 0).astype(float)
        dur = np.minimum(dur, 5000.0)
        look = dict(tw=dur[ok].sum(), raw=dur[ok & (cost < 100)].sum(), net=dur[ok & (cost + feec < 100)].sum(),
                    anyraw=int((ok & (cost < 100)).any()), anynet=int((ok & (cost + feec < 100)).any()),
                    mn=float((cost + feec)[ok].min()) if ok.any() else np.nan)  # fmt: skip
    # ---- local-time rule
    o15, o5 = np.argsort(m15["l"], kind="stable"), np.argsort(m5["l"], kind="stable")
    g15, g5 = m15[o15], m5[o5]
    l15, l5 = g15["l"].astype(np.int64), g5["l"].astype(np.int64)
    p15, s15 = legs(g15, a_up15)
    p5, s5 = legs(g5, not a_up15)
    ts = np.unique(np.concatenate([l15, l5]))
    ts = ts[(ts >= t0) & (ts <= t1)]
    if not len(ts):
        return look, res
    i, j = np.searchsorted(l15, ts, "right") - 1, np.searchsorted(l5, ts, "right") - 1
    ok = (i >= 0) & (j >= 0)
    i, j = np.maximum(i, 0), np.maximum(j, 0)
    a, b = p15[i], p5[j]
    ok &= (ts - l15[i] <= 2_000_000) & (ts - l5[j] <= 2_000_000) & (a > 0) & (b > 0) & (s15[i] >= 5) & (s5[j] >= 5)
    feec = 100 * fee * (a / 1e4 * (1 - a / 1e4) + b / 1e4 * (1 - b / 1e4))
    cost = (a + b) / 100.0 + feec
    for edge in EDGES:
        hit = np.flatnonzero(ok & (cost <= 100 - edge))
        if not len(hit):
            continue
        h = int(hit[0])
        tm = ts[h] / 1000.0 + 153
        r = dict(edge=edge, t=int(ts[h]), seen15=int(a[h]), seen5=int(b[h]), cost=float(cost[h]), left=(E + 900) - ts[h] / 1e6)
        for nm, xx, px, sx, seen in (("15", x15, p15x, s15x, a[h]), ("5", x5, p5x, s5x, b[h])):
            q = int(np.searchsorted(xx, tm, "right")) - 1
            f = int(q >= 0 and 0 < px[q] <= seen and sx[q] >= 5)
            r["f" + nm], r["px" + nm] = f, int(px[q]) if f else 0
        res.append(r)
    return look, res


def run(a):
    W = load_winners("cache/winners.csv")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for day in days(a.days):
        rows, looks, skip = [], [], dict(no_strike=0, no_winner=0, equal=0)
        for h in range(24):
            hh = f"{h:02d}"
            pmf = a.rec / day / f"pm-{hh}.bin"
            if not pmf.exists():
                continue
            S = strikes(day, hh, a.twap)
            mm = np.memmap(pmf, dtype=d.PM_DT, mode="r")
            col_a = np.asarray(mm["a"])
            for ai, asset in enumerate(d.ASSETS):
                if asset not in GROUP:
                    continue
                m = np.array(mm[col_a == ai])
                fee = 0.05 if asset == "btc" else 0.01
                m15all, m5all = m[m["tf"] == 15], m[m["tf"] == 5]
                for E in np.unique(m15all["e"]):
                    E = int(E)
                    if E % 900 or not (E // 3600 * 3600 == (E + 899) // 3600 * 3600):
                        continue
                    m15, m5 = m15all[m15all["e"] == E], m5all[m5all["e"] == E + 600]
                    if len(m15) < 2 or len(m5) < 2:
                        continue
                    s15, s5 = S[asset].get(E * 1000), S[asset].get((E + 600) * 1000)
                    if s15 is None or s5 is None:
                        skip["no_strike"] += 1
                        continue
                    if s15 == s5 or abs(s5 / s15 - 1) * 1e4 < a.mingap:
                        skip["equal"] += 1
                        continue
                    w15, w5 = W.get(f"{asset}-updown-15m-{E}"), W.get(f"{asset}-updown-5m-{E + 600}")
                    if w15 is None or w5 is None:
                        skip["no_winner"] += 1
                        continue
                    up15 = s5 > s15
                    win15 = int((w15 == "UP") == up15)
                    win5 = int((w5 == "DOWN") == up15)
                    look, res = window(m15, m5, E, up15, fee)
                    base = dict(day=day, asset=asset, E=E, reg=str(regime(np.array([E * 1000 + 600000]))[0]), up15=int(up15),
                                gap_bp=abs(s5 / s15 - 1) * 1e4, win15=win15, win5=win5)  # fmt: skip
                    looks.append({**base, **look})
                    for r in res:
                        n, pnl = r["f15"] + r["f5"], 0.0
                        for f, px, win in ((r["f15"], r["px15"], win15), (r["f5"], r["px5"], win5)):
                            if f:
                                p = px / 1e4
                                pnl += win - p - fee * p * (1 - p)
                        rows.append({**base, **r, "legs": n, "net": pnl * 100 / n if n else np.nan})
                del m
            del mm
        pd.DataFrame(rows).to_csv(out / f"trig-{day}.csv", index=False)
        pd.DataFrame(looks).to_csv(out / f"look-{day}.csv", index=False)
        print(day, len(looks), "windows", len(rows), "triggers", skip, flush=True)


def report(p):
    p = Path(p)
    L = pd.concat([pd.read_csv(f) for f in sorted(p.glob("look-*.csv"))], ignore_index=True)
    T = pd.concat([pd.read_csv(f) for f in sorted(p.glob("trig-*.csv")) if f.stat().st_size > 5], ignore_index=True)
    L, T = L[(L.reg != "pause") & (L.tw > 0)].copy(), T[T.reg != "pause"].copy()  # tw == 0: a window's rows spilling into the next hour file
    for x in (L, T):
        x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
        x["group"] = x.asset.map(GROUP)
    print("days:", sorted(L.day.unique()))
    print(f"payoff check: windows {len(L)}; basket pays 0 in {int(((L.win15 + L.win5) == 0).sum())}; pays 2 in {((L.win15 + L.win5) == 2).mean():.1%}; median strike gap {L.gap_bp.median():.1f} bp")
    print("\nFirst look (exchange-time books, both sides >= 5 shares)")
    print("| regime | group | windows | basket ask < 100c at any moment | after fees | share of time < 100c | after fees | median of the window's lowest basket ask + fees |")
    print("|---|---|---|---|---|---|---|---|")
    for (rg, g), x in L.groupby(["regime", "group"]):
        print(f"| {rg} | {g} | {len(x)} | {x.anyraw.mean():.1%} | {x.anynet.mean():.1%} | {x.raw.sum() / x.tw.sum():.2%} | {x.net.sum() / x.tw.sum():.2%} | {x.mn.median():.2f} |")
    print("\nRule (local books, two taker legs at +153 ms)")
    print("| regime | group | EDGE c | windows | triggers | both legs | one leg | none | seen cost c | NET c/share bought [90% CI] | both-leg baskets only | one-leg only |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    cells, clear = 0, []
    for (rg, g, e), x in T.groupby(["regime", "group", "edge"]):
        nw = int(((L.regime == rg) & (L.group == g)).sum())
        f = x[x.legs > 0]
        lo, hi = boot(f.net.values, f.E.values) if len(f) >= 20 else (np.nan, np.nan)
        b2, b1 = f[f.legs == 2], f[f.legs == 1]
        if rg == "nex":
            cells += 1
            if len(f) >= 100 and f.net.mean() >= 1.0 and lo > 0:
                clear.append((g, e))
        print(f"| {rg} | {g} | {e} | {nw} | {len(x)} | {len(b2)} | {len(b1)} | {int((x.legs == 0).sum())} | {x.cost.mean():.2f} | {f.net.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | {b2.net.mean():+.2f} | {b1.net.mean():+.2f} |")
    print(f"\nNEX cells with a trigger: {cells} of 9; clearing the bar: {len(clear)} {clear}; expected by chance: 0.45")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", default="cache/c9")
    ap.add_argument("--report")
    ap.add_argument("--twap", type=int, default=0)
    ap.add_argument("--mingap", type=float, default=0.0)
    a = ap.parse_args()
    report(a.report) if a.report else run(a)

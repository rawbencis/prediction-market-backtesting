"""X3 (frozen/X3_plan.json): fit the expected implied-z spread on old-engine days, describe the dislocation out of sample.
Usage: python corners/x3_describe.py cache/x3 > cache/x3_describe.txt
"""

import glob
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

N = NormalDist()
A = ("btc", "eth", "sol", "xrp", "doge")
PAIRS = ((0, 1), (0, 2), (1, 2))
FIT = [f"2026-11-{d}" for d in range(20, 30)] + [f"2026-12-0{d}" for d in range(1, 5)]
OOS = [f"2026-12-{d:02d}" for d in range(9, 14)]
NEX = ["2026-12-14", "2026-12-15"]
NEX_S = 1797235500
BUCK = ((10, 120), (120, 210), (210, 271))  # seconds since the start = time left 290-180, 180-90, 90-30
RATE = (0.05, 0.01, 0.01, 0.01, 0.01)
try:
    from scipy.special import ndtri as ppf
except ImportError:  # slower, same numbers
    ppf = np.vectorize(N.inv_cdf)


def load(root, day):
    f = Path(root) / f"panel-{day}.npz"
    if not f.exists():
        return None
    p = np.load(f)
    return {k: p[k] for k in p.files}


def pair_obs(p, a, b):
    """Per window and second: implied z of both mids, fair z of both, half-spreads, validity."""
    ba, ka, bb, kb = (p[k][:, i, :].astype(float) for k, i in (("bid", a), ("ask", a), ("bid", b), ("ask", b)))
    ma, mb = (ba + ka) / 2e4, (bb + kb) / 2e4
    ok = (ba > 0) & (ka > 0) & (bb > 0) & (kb > 0) & (ma >= 0.1) & (ma <= 0.9) & (mb >= 0.1) & (mb <= 0.9)
    da, db = p["d"][:, a, :].astype(float), p["d"][:, b, :].astype(float)
    ok &= np.isfinite(da) & np.isfinite(db)
    return ma, mb, da, db, (ka - ba) / 2e4, (kb - bb) / 2e4, ok


def fit(root):
    coef = {}
    for a, b in PAIRS:
        X = {i: [] for i in range(3)}
        for day in FIT:
            p = load(root, day)
            if p is None or not len(p["e"]):
                continue
            ma, mb, da, db, _, _, ok = pair_obs(p, a, b)
            for i, (lo, hi) in enumerate(BUCK):
                m = ok[:, lo:hi]
                y = ppf(np.clip(ma[:, lo:hi][m], 1e-4, 1 - 1e-4)) - ppf(np.clip(mb[:, lo:hi][m], 1e-4, 1 - 1e-4))
                X[i].append(np.column_stack([np.ones(m.sum()), da[:, lo:hi][m], db[:, lo:hi][m], y]))
        for i in range(3):
            M = np.vstack(X[i])
            beta, *_ = np.linalg.lstsq(M[:, :3], M[:, 3], rcond=None)
            res = M[:, 3] - M[:, :3] @ beta
            coef[(a, b, i)] = beta
            print(f"fit {A[a]}-{A[b]} seconds {BUCK[i]}: n {len(M):,}  const {beta[0]:+.3f}  d_{A[a]} {beta[1]:+.3f}  d_{A[b]} {beta[2]:+.3f}  residual sd {res.std():.3f} (R2 {1 - res.var() / M[:, 3].var():.2f})")
    return coef


def describe(root, coef, days, name, t0=0):
    for a, b in PAIRS:
        ex_all, nd, win = [], 0, 0
        ep = {th: 0 for th in (0, 1, 2, 3)}
        gone1 = {th: [0, 0] for th in (1, 2)}
        after = {h: [] for h in (1, 5, 30)}
        closer, costs, secs = [], [], 0
        for day in days:
            p = load(root, day)
            if p is None or not len(p["e"]):
                continue
            keep = p["e"] >= t0
            if not keep.any():
                continue
            nd += (p["e"][keep].max() - p["e"][keep].min() + 300) / 86400
            win += keep.sum()
            ma, mb, da, db, ha, hb, ok = pair_obs(p, a, b)
            dis = np.full(ma.shape, np.nan)
            for i, (lo, hi) in enumerate(BUCK):
                be = coef[(a, b, i)]
                za, zb = ppf(np.clip(ma[:, lo:hi], 1e-4, 1 - 1e-4)), ppf(np.clip(mb[:, lo:hi], 1e-4, 1 - 1e-4))
                r = (za - zb) - (be[0] + be[1] * da[:, lo:hi] + be[2] * db[:, lo:hi])
                dens = (np.exp(-za**2 / 2) + np.exp(-zb**2 / 2)) / 2 / np.sqrt(2 * np.pi)
                dis[:, lo:hi] = r * dens * 100  # cents, mean of the two legs
            dis[~ok] = np.nan
            dis[~keep] = np.nan
            # cost: buy the cheap leg and the opposite side of the rich leg; both pay half a spread and the fee
            cost = (ha + hb + RATE[a] * ma * (1 - ma) + RATE[b] * mb * (1 - mb)) * 100
            ex = np.abs(dis) - cost
            v = np.isfinite(ex)
            secs += v.sum()
            ex_all.append(ex[v])
            costs.append(cost[v])
            for th in ep:
                hit = v & (ex >= th)
                prev = np.zeros_like(hit)
                prev[:, 1:] = hit[:, :-1]
                start = hit & ~prev
                ep[th] += start.sum()
                if th in gone1:
                    nxt = np.zeros_like(hit)
                    nxt[:, :-1] = v[:, 1:] & (ex[:, 1:] >= 0)
                    hasn = np.zeros_like(hit)
                    hasn[:, :-1] = v[:, 1:]
                    gone1[th][0] += (start & hasn & ~nxt).sum()
                    gone1[th][1] += (start & hasn).sum()
                if th == 1:
                    w, s = np.nonzero(start)
                    sg = np.sign(dis[w, s])
                    for h in after:
                        m = s + h < 300
                        d2 = dis[w[m], s[m] + h] * sg[m]
                        after[h].append(d2[np.isfinite(d2)] )
                    m = s + 30 < 300
                    w2, s2, sg2 = w[m], s[m], sg[m]
                    dma = (ma[w2, s2 + 30] - ma[w2, s2]) * 100 * -sg2  # A is rich when dis > 0: closing = A falls
                    dmb = (mb[w2, s2 + 30] - mb[w2, s2]) * 100 * sg2
                    f = np.isfinite(dma) & np.isfinite(dmb)
                    closer.append(np.column_stack([dma[f], dmb[f], dis[w2, s2][f] * sg2[f]]))
        if not ex_all:
            continue
        ex, cost = np.concatenate(ex_all), np.concatenate(costs)
        print(f"\n{name} | {A[a]}-{A[b]} | {nd:.2f} days, {win} windows, {secs:,} valid seconds | pair cost c: mean {cost.mean():.2f}, p10 {np.percentile(cost, 10):.2f}, p90 {np.percentile(cost, 90):.2f}")
        print("| excess over cost >= c | share of seconds | episodes | episodes a day |")
        print("|---|---|---|---|")
        for th in ep:
            print(f"| {th} | {(ex >= th).mean():.2%} | {ep[th]:,} | {ep[th] / nd:,.0f} |")
        for th in gone1:
            g = gone1[th]
            print(f"episodes starting at excess >= {th}c: below cost one second later in {g[0] / max(g[1], 1):.0%} of {g[1]:,}")
        for h in after:
            v = np.concatenate(after[h]) if after[h] else np.zeros(0)
            if len(v):
                print(f"dislocation (signed, c) {h} s after an episode start at excess >= 1c: mean {v.mean():+.2f}, median {np.median(v):+.2f}, n {len(v):,}")
        c = np.vstack(closer) if closer else np.zeros((0, 3))
        if len(c):
            print(f"over 30 s after such a start: start dislocation {c[:, 2].mean():.2f}c; {A[a]} mid moved {c[:, 0].mean():+.2f}c and {A[b]} mid {c[:, 1].mean():+.2f}c in the closing direction (n {len(c):,})")


if __name__ == "__main__":
    root = sys.argv[1]
    coef = fit(root)
    describe(root, coef, FIT, "in-sample fit days")
    describe(root, coef, OOS, "old engine, out of sample 12-09..12-13")
    describe(root, coef, NEX, "NEX 12-14 08:05 onward", NEX_S)

"""P5R (frozen/P5R_plan.json): 'first at a new level' maker on BTC 5m, replayed on the 5-level depth stream with an honest queue.
Usage: python corners/p5_replay.py run --day 2026-12-14 --hours 9-23 --out cache/p5r     |     python corners/p5_replay.py report cache/p5r
"""

import argparse
import csv
import glob
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "corners"))
import dsim as d  # noqa: E402
from p5_fills import depth_hour  # noqa: E402

CS, TTLS, CANCELS = (10, 50, 150), (1, 5), ("ttl", "thin", "thin+bn")
COLS = ["day", "hh", "e", "cell", "C", "ttl", "cancel", "side", "px", "t", "q0", "rej", "fill", "tf", "mo1", "mo5", "mo30", "set"]
FRESH_MS = 1797325200000  # 2026-12-15 09:00 UTC: hours from here on were not seen when the rule was frozen


def size_at(px, sz, c, bid):
    """Per snapshot: size shown at price c (0 if absent from a visible range, inf if c is beyond the fifth level shown)."""
    here = px == c
    s = (sz * here).sum(1).astype(float)
    full = (px > 0).all(1)
    beyond = full & ((c < px[:, 4]) if bid else (c > px[:, 4])) & ~here.any(1)
    s[beyond] = np.inf
    return s


def sim(dep, pr, bn, bid, c, t, C, ttl, cancel):
    """One order. Returns (q0, rejected, fill time or None)."""
    X, bp, bs, ap, asz = dep
    t1 = t + C
    j1 = int(np.searchsorted(X, t1, "right")) - 1
    if j1 < 0:
        return 0.0, True, None
    opp = ap[j1, 0] if bid else bp[j1, 0]
    if opp > 0 and ((opp <= c) if bid else (opp >= c)):
        return 0.0, True, None
    px, sz = (bp, bs) if bid else (ap, asz)
    trig = t1 + ttl * 1000
    j2 = int(np.searchsorted(X, trig + C, "right"))
    s = size_at(px[j1:j2], sz[j1:j2], c, bid)
    q0 = float(s[0]) if np.isfinite(s[0]) else 0.0
    xs = X[j1:j2]
    if cancel != "ttl":
        known = np.where(np.isfinite(s), s, 0.0)
        peak = np.maximum.accumulate(known)
        thin = np.nonzero(np.isfinite(s) & (s < 0.5 * peak))[0]
        if len(thin):
            trig = min(trig, int(xs[thin[0]]))
    if cancel == "thin+bn" and bn is not None:
        L, lp = bn
        a = int(np.searchsorted(L, t1, "right")) - 1
        b = int(np.searchsorted(L, trig, "right"))
        if a >= 0 and b > a + 1:
            mv = (lp[a + 1 : b] - lp[a]) * (1.0 if bid else -1.0)
            hit = np.nonzero(mv <= -0.25e-4)[0]
            if len(hit):
                trig = min(trig, int(L[a + 1 + hit[0]]))
    end = trig + C
    px_, hb_, sz_, x_ = pr
    a = int(np.searchsorted(x_, t1, "right"))
    b = int(np.searchsorted(x_, end, "right"))
    q, last = q0, 0
    for k in range(a, b):
        if hb_[k] != bid:
            continue
        i = int(np.searchsorted(xs, x_[k], "left"))  # snapshots strictly before the print
        if i > last:
            q = min(q, float(s[last:i].min()))
            last = i
        pc = px_[k]
        if (pc < c) if bid else (pc > c):
            return q0, False, int(x_[k])
        if pc == c:
            if q <= 0:
                return q0, False, int(x_[k])
            q -= float(sz_[k])
            if q < 0:
                return q0, False, int(x_[k])
    return q0, False, None


def triggers(dep, e, control=False):
    X, bp, _, ap, _ = dep
    ok = (X - e * 1000 >= 5000) & ((e + 300) * 1000 - X >= 60000) & (bp[:, 0] > 0) & (ap[:, 0] > 0)
    mid = (bp[:, 0] + ap[:, 0]) / 2
    ok &= (mid >= 20) & (mid <= 80)
    out = []
    if control:
        for t in range(e * 1000 + 10000, (e + 240) * 1000 + 1, 10000):
            i = int(np.searchsorted(X, t, "right")) - 1
            if i >= 0 and ok[i]:
                out += [(t, True, bp[i, 0]), (t, False, ap[i, 0])]
        return out
    up = np.nonzero((bp[1:, 0] > bp[:-1, 0]) & (bp[:-1, 0] > 0) & ok[1:])[0] + 1
    dn = np.nonzero((ap[1:, 0] < ap[:-1, 0]) & (ap[:-1, 0] > 0) & ok[1:])[0] + 1
    out = [(int(X[i]), True, bp[i, 0]) for i in up] + [(int(X[i]), False, ap[i, 0]) for i in dn]
    return sorted(out)


def run_hour(rec, day, hh, W, wr):
    dep = depth_hour(day, hh)
    tf_ = rec / day / f"tr-{hh:02d}.bin"
    if not dep or not tf_.exists():
        return 0
    tr = np.fromfile(tf_, d.TR_DT)
    tr = tr[(tr["a"] == 0) & (tr["tf"] == 5)]
    bn = None
    bf = rec / day / f"bn-{hh:02d}.bin"
    if bf.exists():
        b = np.fromfile(bf, d.BN_DT)
        b = b[(b["a"] == 0) & (b["src"] == 1)]
        b = b[np.argsort(b["l"], kind="stable")]
        bn = (b["l"] // 1000, np.log(b["p"].astype(float)))
    n = 0
    for e, dp in sorted(dep.items()):
        X, bp, bs, ap, asz = dp
        q = tr[tr["e"] == e]
        q = q[np.argsort(q["x"], kind="stable")]
        upc = np.where(q["tok"] == 0, np.rint(q["p"] / 100.0), 100 - np.rint(q["p"] / 100.0))
        hit_bid = (q["tok"] == 0) == (q["sd"] == 1)  # taker SELL of UP or BUY of DOWN hits the UP bids
        pr = (upc, hit_bid, q["sz"].astype(float), q["x"].astype(np.int64))
        mid = np.where((bp[:, 0] > 0) & (ap[:, 0] > 0), (bp[:, 0] + ap[:, 0]) / 2, np.nan)
        w = W.get(f"btc-updown-5m-{e}")
        end = (e + 300) * 1000

        def mo(tf, c, sg, h):
            if tf + h * 1000 > min(end, int(X[-1])):
                return ""
            v = mid[int(np.searchsorted(X, tf + h * 1000, "right")) - 1]
            return "" if np.isnan(v) else round(float((v - c) * sg), 3)

        cells = [(f"C{C}/ttl{ttl}/{cn}", C, ttl, cn, False) for C in CS for ttl in TTLS for cn in CANCELS] + [("K", 150, 5, "ttl", True)]
        trg = {False: triggers(dp, e), True: triggers(dp, e, control=True)}
        for name, C, ttl, cn, ctl in cells:
            free = {True: 0, False: 0}
            for t, bid, c in trg[ctl]:
                if t < free[bid]:
                    continue
                q0, rej, tf = sim(dp, pr, bn, bid, c, t, C, ttl, cn)
                sg = 1.0 if bid else -1.0
                free[bid] = (tf if tf is not None else t + C + ttl * 1000 + C) if not rej else t
                row = [day, hh, e, name, C, ttl, cn, "bid" if bid else "ask", int(c), t, round(q0, 1), int(rej), int(tf is not None), tf or ""]
                if tf is not None:
                    row += [mo(tf, c, sg, 1), mo(tf, c, sg, 5), mo(tf, c, sg, 30), "" if not w else round(((w == "UP") * 100.0 - c) * sg, 2)]
                else:
                    row += ["", "", "", ""]
                wr.writerow(row)
                n += 1
    return n


def report(root):
    import pandas as pd

    from nex.c1_report import boot

    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{root}/p5r-*.csv.gz"))], ignore_index=True)
    x["fresh"] = x.t >= FRESH_MS

    def ci(v, c):
        v, c = np.asarray(v, float), np.asarray(c)
        k = np.isfinite(v)
        if k.sum() < 20:
            return "n/a"
        lo, hi = boot(v[k], c[k])
        return f"{v[k].mean():+.2f} [{lo:+.2f}, {hi:+.2f}]"

    for name, m in (("in-sample hours (12-14 09:00 -> 12-15 08:59)", ~x.fresh), ("fresh hours (12-15 09:00 onward)", x.fresh)):
        g0 = x[m]
        if not len(g0):
            continue
        print(f"\n{name}: {g0.groupby(['day', 'hh']).ngroups} hours, {g0.e.nunique()} windows")
        print("| cell | orders | rejected | fills | fills per order | queue ahead at go-live (median) | 1 s c [90%] | 5 s c [90%] | 30 s c | settlement c [90%] |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for cell, g in g0.groupby("cell", sort=False):
            f = g[g.fill == 1]
            live = g[g.rej == 0]
            print(f"| {cell} | {len(g):,} | {g.rej.mean():.0%} | {len(f):,} | {len(f) / max(len(live), 1):.1%} | {live.q0.median():.0f} | {ci(f.mo1, f.e)} | {ci(f.mo5, f.e)} | {f.mo30.mean():+.2f} | {ci(f.set, f.e)} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("run", "report"))
    ap.add_argument("root", nargs="?")
    ap.add_argument("--day")
    ap.add_argument("--hours", default="0-23")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", type=Path, default=Path("cache/p5r"))
    a = ap.parse_args()
    if a.cmd == "report":
        return report(a.root or a.out)
    import gzip

    from nex.winners import load as load_winners

    W = load_winners(ROOT / "cache" / "winners.csv")
    W.update(load_winners(Path.home() / "dublin-retest" / "winners.csv"))
    a.out.mkdir(parents=True, exist_ok=True)
    h0, h1 = (int(v) for v in a.hours.split("-"))
    for hh in range(h0, h1 + 1):
        dst = a.out / f"p5r-{a.day}-{hh:02d}.csv.gz"
        if dst.exists():
            continue
        tmp = a.out / f"p5r-{a.day}-{hh:02d}.tmp"
        with gzip.open(tmp, "wt", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(COLS)
            n = run_hour(a.rec, a.day, hh, W, wr)
        if n:
            tmp.rename(dst)
        else:
            tmp.unlink()
        print(a.day, hh, n, "orders", flush=True)


if __name__ == "__main__":
    main()

"""Part 4 item 4: does a BTC perp on OKX, Bybit or Hyperliquid move before Binance USD-M, as seen from this box?
From cache/rec/xex (corners/xex_rec.py). Signal on a series: move >= BP bp against the last price at least 500 ms earlier, 2 s debounce.
Two clocks: 'receipt' = this recorder's stamp (it runs under a 15% CPU quota and stamps bursts late); 'arrival' = the venue's own
timestamp plus that stream's quiet-time delay to this box (5th percentile of receipt - venue time), which removes the recorder's backlog
and each venue's clock offset but also any real publishing jitter. The truth for a well-run listener is between the two.
Usage: python corners/xex_report.py [BP]
"""

import glob
import sys
from pathlib import Path

import numpy as np

ROW = np.dtype([("venue", "u1"), ("kind", "u1"), ("l", "<i8"), ("x", "<i8"), ("a", "<f8"), ("b", "<f8")])
REC = Path("cache/rec/xex")
VEN = {0: "Binance", 1: "OKX", 2: "Bybit", 3: "Hyperliquid"}
KIND = {0: "best bid/ask mid", 1: "trades", 2: "raw trades"}


def load():
    return np.concatenate([np.fromfile(f, ROW) for f in sorted(glob.glob(str(REC / "xex-*.bin")))])


def series(r, venue, kind):
    s = r[(r["venue"] == venue) & (r["kind"] == kind) & (r["a"] > 0)]
    p = (s["a"] + s["b"]) / 2 if kind == 0 else s["a"]
    return s, p


def signals(t_us, p, bp, look=500_000, deb=2_000_000):
    o = np.argsort(t_us, kind="stable")
    t, p = t_us[o], p[o]
    i = np.searchsorted(t, t - look, "right") - 1
    r = np.where(i >= 0, np.log(p / p[np.maximum(i, 0)]) * 1e4, 0.0)
    ts, ds, last = [], [], -(10**18)
    for j in np.nonzero(np.abs(r) >= bp)[0]:
        if t[j] - last >= deb:
            ts.append(t[j])
            ds.append(1 if r[j] > 0 else -1)
        last = t[j]
    return np.array(ts, dtype=np.int64), np.array(ds, dtype=np.int64)


def match(ta, da, to, do):
    """For each reference signal the nearest same-direction signal of the other series within 2 s: lead ms (+ = other first)."""
    L, used = [], set()
    for i in range(len(ta)):
        c = np.nonzero((np.abs(to - ta[i]) <= 2_000_000) & (do == da[i]))[0]
        if len(c):
            j = c[np.argmin(np.abs(to[c] - ta[i]))]
            L.append((ta[i] - to[j]) / 1000.0)
            used.add(int(j))
    return np.array(L), used


def main(bp=4.0):
    r = load()
    hours = (r["l"].max() - r["l"].min()) / 3.6e9
    print(f"{hours:.2f} h, {len(r):,} rows; BP {bp:g}")
    print("\n| venue | stream | rows | receipt - venue time ms: p5 (used as the quiet-time delay) | p50 | p90 | p99 |")
    print("|---|---|---|---|---|---|---|")
    S = {}
    for v in VEN:
        for k in ((0, 1, 2) if v == 0 else (0, 1)):
            s, p = series(r, v, k)
            if len(s) < 100:
                continue
            d = s["l"] / 1000.0 - s["x"]
            q5 = float(np.percentile(d, 5))
            S[(v, k)] = (s, p, q5)
            print(f"| {VEN[v]} | {KIND[k]} | {len(s):,} | {q5:.0f} | {np.percentile(d, 50):.0f} | {np.percentile(d, 90):.0f} | {np.percentile(d, 99):.0f} |")
    ref = S[(0, 1)]
    for clock in ("receipt", "arrival"):
        tr = ref[0]["l"] if clock == "receipt" else (ref[0]["x"] + ref[2]) * 1000
        ta, da = signals(tr.astype(np.int64), ref[1], bp)
        print(f"\nClock: {clock}. Reference: Binance USD-M aggTrade signal ({len(ta)} signals, {len(ta) / hours:.0f} an hour). Lead = reference time minus the other series' time, ms; positive = the other fires first.")
        print("| other series | its signals | reference signals matched | lead p10 | p25 | p50 | p75 | p90 | other first by >= 20 ms | by >= 50 ms | of its signals, followed by a Binance signal within 2 s | of its signals that are >= 20 ms early or unmatched: followed by Binance | Binance signals it announces >= 20 ms early |")
        print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for (v, k), (s, p, q5) in S.items():
            if (v, k) == (0, 1):
                continue
            to_ = s["l"] if clock == "receipt" else (s["x"] + q5) * 1000
            to, do = signals(to_.astype(np.int64), p, bp)
            if not len(to):
                continue
            L, used = match(ta, da, to, do)
            # precision of the other series as an early warning: its signals with a Binance signal of the same direction in (t + 20 ms, t + 2 s]
            early = np.array([np.any((ta > t + 20_000) & (ta <= t + 2_000_000) & (da == d)) for t, d in zip(to, do)])
            late = np.array([np.any((ta >= t - 2_000_000) & (ta <= t + 20_000) & (da == d)) for t, d in zip(to, do)])
            foll = early | late
            cand = ~late  # it fired with no Binance signal yet (Binance came > 20 ms later, or never)
            pc = lambda q: f"{np.percentile(L, q):+.0f}" if len(L) else "-"  # noqa: E731
            print(f"| {VEN[v]} {KIND[k]} | {len(to)} | {len(L)} of {len(ta)} | {pc(10)} | {pc(25)} | {pc(50)} | {pc(75)} | {pc(90)} | {(L >= 20).mean() if len(L) else 0:.0%} | {(L >= 50).mean() if len(L) else 0:.0%} | "
                  f"{foll.mean():.0%} | {early[cand].mean() if cand.any() else float('nan'):.0%} ({cand.sum()}) | {(L >= 20).sum() / max(len(ta), 1):.0%} |")


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 4.0)

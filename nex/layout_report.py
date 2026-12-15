"""Report for nex/ws_layout_test.py runs: lag per connection, lean vs fat on the same events, REST book vs the stream.
Usage: python nex/layout_report.py cache/ws_layout/run1
"""

import sys

import numpy as np
import pandas as pd

DT = np.dtype([("c", "u1"), ("k", "u1"), ("l", "<i8"), ("x", "<i8"), ("seq", "<u4"), ("bb", "<u2"), ("ba", "<u2"), ("n", "<u2")])
NAME = {0: "A lean 1 token", 1: "B fat 40 tokens", 2: "C 2 tokens + best_bid_ask"}


def q(v, ps=(10, 50, 90, 99)):
    return " / ".join(f"{x:.0f}" for x in np.percentile(v, ps)) if len(v) else "nan"


def main(base):
    parts = {r: np.fromfile(f"{base}{r}.bin", DT) for r in "ABC"}
    d = {r: p[p["k"] == 0] for r, p in parts.items()}
    print("price_change frames carrying the BTC 5m UP token; lag = local receipt - exchange timestamp (ms)")
    print("| Connection | frames | lag p10 / p50 / p90 / p99 | share > 250 ms | share > 1 s | seq gaps | seq out of order | reconnects |")
    print("|---|---|---|---|---|---|---|---|")
    for r, p in d.items():
        lag = p["l"] / 1000 - p["x"]
        allk = parts[r][(parts[r]["seq"] > 0) & (parts[r]["k"] != 9)]  # every sequenced frame kind consumes seq
        if r == "B":  # the fat socket carries 39 other tokens: keep the frames of this market only (kind 0 rows are)
            allk = allk[np.isin(allk["k"], (0,))]
        ds = np.diff(allk["seq"].astype(np.int64))
        newc = np.diff(allk["l"]) > 20e6  # cycle change
        print(f"| {NAME['ABC'.index(r)]} | {len(p):,} | {q(lag)} | {np.mean(lag > 250):.1%} | {np.mean(lag > 1000):.1%} |"
              f" {int(np.sum((ds > 1) & ~newc))} | {int(np.sum((ds <= 0) & ~newc & (ds > -10**6)))} | {int(np.sum(parts[r]['k'] == 9))} |")  # fmt: skip
    # sequence numbers seen on one socket and not another, inside the span both cover (per 5-minute cycle = per market)
    for u, v in (("A", "C"), ("C", "A"), ("B", "A")):
        miss = tot = 0
        for cyc in np.unique(d[u]["x"] // 300_000):
            su = np.unique(d[u]["seq"][d[u]["x"] // 300_000 == cyc])
            sv = np.unique(d[v]["seq"][d[v]["x"] // 300_000 == cyc])
            if len(su) < 10 or len(sv) < 10:
                continue
            lo, hi = max(su[0], sv[0]), min(su[-1], sv[-1])
            sv = sv[(sv >= lo) & (sv <= hi)]
            tot += len(sv)
            miss += int((~np.isin(sv, su)).sum())
        print(f"seq seen on {v} and missing on {u} (overlapping span): {miss:,} of {tot:,} ({miss / max(tot, 1):.3%})")
    # same event on two connections: key (exchange ts, seq)
    def keyed(p):
        return pd.DataFrame({"x": p["x"], "seq": p["seq"], "l": p["l"]}).drop_duplicates(["x", "seq"]).set_index(["x", "seq"]).l
    a, b, c = keyed(d["A"]), keyed(d["B"]), keyed(d["C"])
    for nm, u, v in (("B fat - A lean", b, a), ("C twin - A lean", c, a)):
        j = pd.concat([u, v], axis=1, keys=["u", "v"]).dropna()
        df = (j.u - j.v) / 1000
        print(f"\nSame event, receipt time {nm} (ms): n {len(j):,}, p10 / p50 / p90 / p99 {q(df)}; |diff| > 50 ms {np.mean(df.abs() > 50):.2%};"
              f" first of two sockets vs A alone gains mean {np.mean(np.maximum(-df, 0)):.2f} ms")  # fmt: skip
    # lag vs frame rate (per exchange second), connection A
    p = d["A"]
    f = pd.DataFrame({"s": p["x"] // 1000, "lag": p["l"] / 1000 - p["x"]})
    g = f.groupby("s").lag.agg(["size", "median", "max"])
    g["rb"] = pd.cut(g["size"], [0, 50, 200, 500, 1000, 2000, 4000, 10**6])
    print("\nA: lag by frames in the same exchange second")
    print("| frames/s | seconds | median lag ms (median over seconds) | p90 over seconds | worst frame |")
    print("|---|---|---|---|---|")
    for rb, h in g.groupby("rb", observed=True):
        print(f"| {rb} | {len(h)} | {h['median'].median():.0f} | {h['median'].quantile(0.9):.0f} | {h['max'].max():.0f} |")
    print(f"frames per second: median {g['size'].median():.0f}, p90 {g['size'].quantile(0.9):.0f}, max {g['size'].max()}")
    # best_bid_ask events on C
    k3 = parts["C"][parts["C"]["k"] == 3]
    if len(k3):
        print(f"\nC best_bid_ask events: {len(k3):,}, lag p10/p50/p90/p99 {q(k3['l'] / 1000 - k3['x'])}")
    # REST vs stream A
    try:
        r = pd.read_csv(f"{base}R.rest.csv", header=None, names=["t0", "t1", "ts", "bb", "bbs", "ba", "bas"])
    except Exception:  # noqa: BLE001
        return
    r = r[r.ts > 0]
    A = d["A"]
    o = np.argsort(A["l"], kind="stable")
    Al, Ax, Abb, Aba = A["l"][o], A["x"][o], A["bb"][o], A["ba"][o]
    i = np.searchsorted(Al, r.t1.values, "right") - 1
    ok = (i >= 0) & (r.t1.values - Al[np.maximum(i, 0)] < 5e6)
    r, i = r[ok], i[ok]
    r["rtt"], r["age"] = (r.t1 - r.t0) / 1000, r.t1 / 1000 - r.ts
    r["stream_x_behind"] = r.ts - Ax[i]  # how far the stream's latest event is behind the REST snapshot time
    r["diff_top"] = (r.bb.values != Abb[i]) | (r.ba.values != Aba[i])
    r["mid_gap_c"] = ((r.bb + r.ba) / 2 - (Abb[i].astype(float) + Aba[i]) / 2) / 100
    two = (r.bb > 0) & (r.ba > 0) & (Abb[i] > 0) & (Aba[i] > 0)
    print(f"\nREST /book polls: {len(r)}; round trip ms p10/p50/p90/p99 {q(r.rtt)}; snapshot age at receipt (receipt - its timestamp) {q(r.age)}")
    print(f"At REST receipt, the stream's top of book differs from the REST top in {r.diff_top.mean():.1%} of polls"
          f" (two-sided books: {r.diff_top[two].mean():.1%}; |mid gap| >= 1c {np.mean(r.mid_gap_c[two].abs() >= 1):.1%}, >= 3c {np.mean(r.mid_gap_c[two].abs() >= 3):.1%})")  # fmt: skip
    lagA = pd.Series(Al / 1000 - Ax)
    r["lagA"] = lagA.values[i]
    for lo, hi in ((0, 50), (50, 250), (250, 1000), (1000, 10**7)):
        h = r[(r.lagA >= lo) & (r.lagA < hi) & two]
        if len(h):
            print(f"  stream lag {lo}-{hi} ms at the poll: {len(h)} polls, top differs {h.diff_top.mean():.1%}, mean |mid gap| {h.mid_gap_c.abs().mean():.2f}c")


if __name__ == "__main__":
    main(sys.argv[1])

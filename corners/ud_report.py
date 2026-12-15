"""Part 3.3: quote survival after a Binance move on the series recorded by corners/ud_rec.py (B1's measure).
Limits of the recording: the market socket's price_change rows carry the best bid and ask but no size, so 'alive' is by price only
(an ask at or below the seen ask + 1c); sizes come from book events and the 2/s REST polls and are reported separately.
Usage: python corners/ud_report.py [survival|taker] [--until-ms X]
"""

import glob
import sys
from pathlib import Path

import numpy as np

ROW = np.dtype([("ser", "u1"), ("kind", "u1"), ("l", "<i8"), ("x", "<i8"), ("e", "<u4"), ("b", "<u2"), ("a", "<u2"), ("s1", "<f4"), ("s2", "<f4")])
REC = Path("cache/rec/ud")
HOLD_MS = 153
BPS = (2, 4, 8)


def load():
    r = np.concatenate([np.fromfile(f, ROW) for f in sorted(glob.glob(str(REC / "ud-*.bin")))])
    names = [ln.split(":") for ln in open(REC / "series.txt").read().split()]
    return r, names


def signals(bn, bp):
    """Binance USD-M aggTrade rows of one symbol -> (T ms, local us, +1/-1): move >= bp over 500 ms, 2 s debounce."""
    bn = bn[np.argsort(bn["x"], kind="stable")]
    T, p = bn["x"], bn["s1"].astype(float)
    i = np.searchsorted(T, T - 500, "right") - 1
    r = np.where(i >= 0, np.log(p / p[np.maximum(i, 0)]) * 1e4, 0.0)
    out, last = [], -10**12
    for j in np.nonzero(np.abs(r) >= bp)[0]:
        if T[j] - last >= 2000:
            out.append((int(T[j]), int(bn["l"][j]), 1 if r[j] > 0 else -1))
        last = T[j]
    return out


class Bk:
    def __init__(self, rows):
        o = np.argsort(rows["x"], kind="stable")
        self.x, self.b, self.a = rows["x"][o], rows["b"][o].astype(int), rows["a"][o].astype(int)
        o = np.argsort(rows["l"], kind="stable")
        self.l, self.lb, self.la = rows["l"][o], rows["b"][o].astype(int), rows["a"][o].astype(int)

    def seen(self, us):
        i = np.searchsorted(self.l, us, "right") - 1
        return (0, 0, 1 << 60) if i < 0 else (self.lb[i], self.la[i], us - self.l[i])

    def at(self, ms):
        i = np.searchsorted(self.x, ms, "right") - 1
        return (0, 0) if i < 0 else (self.b[i], self.a[i])


def fav_ask(b, a, up):
    return a if up else (10000 - b if b else 0)


def window_of(tf, phase, t_s):
    if tf == "1d":
        e = int((t_s - phase) // 86400) * 86400 + phase  # the slug's epoch is the start of the daily window
        return e, e + 86400
    e = int(t_s // 300) * 300
    return e, e + 300


def events(r, names, until_ms=None):
    """One dict per signal with the seen quote and the exchange-time book at the offsets."""
    out = []
    for si, nm in enumerate(names):
        asset, tf = nm[0], nm[1]
        phase = int(nm[3]) if len(nm) > 3 else 0
        s = r[r["ser"] == si]
        bn = s[s["kind"] == 5]
        ws = s[(s["kind"] == 0) | (s["kind"] == 1)]
        pr = s[s["kind"] == 2]
        rs = s[s["kind"] == 6]
        books, prints, rest = {}, {}, {}
        for e in np.unique(ws["e"]):
            books[int(e)] = Bk(ws[ws["e"] == e])
            q = pr[pr["e"] == e]
            prints[int(e)] = q[np.argsort(q["x"], kind="stable")]
            q = rs[rs["e"] == e]
            rest[int(e)] = q[np.argsort(q["l"], kind="stable")]
        for bp in BPS:
            for T, l, sg in signals(bn, bp):
                if until_ms and T > until_ms:
                    continue
                e, end = window_of(tf, phase, T / 1000)
                bk = books.get(e)
                if bk is None or end - T / 1000 < 30 or (tf != "1d" and T / 1000 - e < 0):
                    continue
                up = sg > 0
                b0, a0, age = bk.seen(l)
                seen = fav_ask(b0, a0, up)
                if not (1000 <= seen <= 9000) or age > 60_000_000 or not b0 or not a0:
                    continue
                M = l // 1000 + 3 + (HOLD_MS - 3)
                ev = dict(ser=f"{asset} {tf}", si=si, bp=bp, T=T, l=l, e=e, up=up, seen=seen, M=M, lag=l / 1000 - T)
                for name, t in (("a0", T), ("a100", T + 100), ("a200", T + 200), ("a500", T + 500), ("a1000", T + 1000), ("own", M)):
                    b, a = bk.at(t)
                    fa = fav_ask(b, a, up)
                    ev[name] = bool(0 < fa <= seen + 100)
                    if name == "own":
                        ev["ask_m"] = fa
                # first time after T the favoured ask is above seen + 1c
                i0 = np.searchsorted(bk.x, T, "right")
                fa = np.where(up, bk.a[i0:], 10000 - bk.b[i0:])
                gone = np.nonzero((fa > seen + 100) | (fa <= 0))[0]
                ev["pull_ms"] = float(bk.x[i0 + gone[0]] - T) if len(gone) and bk.x[i0 + gone[0]] - T <= 5000 else np.nan
                q = prints[e]
                m = (q["x"] >= T) & (q["x"] <= M) & ((q["a"] == 1) == up)
                ev["taken"] = bool(m.any())
                mid = lambda t: (lambda ba: (ba[0] + ba[1]) / 2 if ba[0] and ba[1] else np.nan)(bk.at(t))  # noqa: E731
                m0 = mid(T)
                for h in (300, 1000, 5000):
                    ev[f"dm{h}"] = (mid(T + h) - m0) * sg / 100
                for h in (1000, 5000):
                    b, a = bk.at(M + h)
                    ev[f"mid_m{h}"] = ((b + a) / 2 if up else 10000 - (b + a) / 2) if b and a else np.nan
                rr = rest[e]
                k = np.searchsorted(rr["l"], l, "right") - 1
                ev["rest_sz"] = float(rr["s2"][k] if up else rr["s1"][k]) if k >= 0 and l - rr["l"][k] < 5_000_000 else np.nan
                out.append(ev)
    return out


def survival(until_ms=None):
    import pandas as pd

    r, names = load()
    x = pd.DataFrame(events(r, names, until_ms))
    span = (r["l"].max() - r["l"].min()) / 3.6e9
    print(f"recording {span:.2f} h, rows {len(r):,}; alive = favoured ask at or below the seen ask + 1c in the exchange-time book (price only)")
    print("| series | BP | n | Binance to this box ms (p50) | alive at T+0 | +100 ms | +200 ms | +500 ms | +1 s | at own match (receipt + 153 ms) | gone at own match: taken / pulled | pull p50 ms | mid move by T+300 ms as a share of the move by T+1 s | mid move 1 s / 5 s c | size at the favoured ask, REST (median) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (s, bp), g in x.groupby(["ser", "bp"]):
        n = len(g)
        se = lambda p: f"{p:.0%} ± {100 * np.sqrt(max(p * (1 - p), 1e-9) / n):.0f}"  # noqa: E731
        gone = g[~g.own]
        tk = f"{gone.taken.mean():.0%} / {1 - gone.taken.mean():.0%}" if len(gone) else "-"
        d = g.dropna(subset=["dm300", "dm1000"])
        sh = d.dm300.sum() / d.dm1000.sum() if len(d) and abs(d.dm1000.sum()) > 1e-9 else np.nan
        print(f"| {s} | {bp} | {n} | {g.lag.median():.0f} | {g.a0.mean():.0%} | {g.a100.mean():.0%} | {g.a200.mean():.0%} | {g.a500.mean():.0%} | {g.a1000.mean():.0%} | **{se(g.own.mean())}** | {tk} | "
              f"{g.pull_ms.median():.0f} | {sh:.0%} | {g.dm1000.mean():+.2f} / {g.dm5000.mean():+.2f} | {g.rest_sz.median():.0f} |")  # fmt: skip
    return x


if __name__ == "__main__":
    um = None
    if "--until-ms" in sys.argv:
        um = int(sys.argv[sys.argv.index("--until-ms") + 1])
    survival(um)

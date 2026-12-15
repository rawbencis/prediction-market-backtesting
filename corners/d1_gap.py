"""D1 (frozen/D1_plan.json): Deribit-implied probability against the live Polymarket book of the BTC / ETH daily strike and range markets.
  python corners/d1_gap.py build   -> cache/d1/gap.csv (one row per market-sample)
  python corners/d1_gap.py report  -> tables
"""

import datetime as dt
import glob
import gzip
import json
import math
import re
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

REC = Path("cache/rec/d1")
OUT = Path("cache/d1")
N = NormalDist()
MON = {m: i + 1 for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"])}
YEAR = 365.0 * 86400
COIN = {"btc-multi-strikes-weekly": ("BTC", "above"), "ethereum-multi-strikes-weekly": ("ETH", "above"),
        "bitcoin-neg-risk-weekly": ("BTC", "range"), "ethereum-neg-risk-weekly": ("ETH", "range")}  # fmt: skip


def parse_title(kind, title):
    """(K_low, K_high): above K -> (K, inf); '<K' -> (0, K); 'K1-K2' -> (K1, K2); '>K' -> (K, inf)."""
    t = title.replace(",", "").replace("$", "").strip()
    if kind == "above":
        return float(t), math.inf
    if t.startswith("<"):
        return 0.0, float(t[1:])
    if t.startswith(">"):
        return float(t[1:]), math.inf
    a, b = t.split("-")
    return float(a), float(b)


def expiry_ts(code):
    m = re.fullmatch(r"(\d{1,2})([A-Z]{3})(\d{2})", code)
    return dt.datetime(2000 + int(m.group(3)), MON[m.group(2)], int(m.group(1)), 8, tzinfo=dt.timezone.utc).timestamp()


def black_call(F, K, w):
    if w <= 0:
        return max(F - K, 0.0)
    s = math.sqrt(w)
    d1 = (math.log(F / K) + w / 2) / s
    return F * N.cdf(d1) - K * N.cdf(d1 - s)


class Surface:
    """Deribit smile per expiry as total variance against log-moneyness; see the plan for the interpolation rules."""

    def __init__(self, t, index, opts, shift_iv=0.0):
        self.t, self.index = t, index
        by = {}
        for o in opts:
            _, code, k, cp = o["instrument_name"].split("-")
            if o.get("mark_iv") is None or o.get("underlying_price") is None:
                continue
            by.setdefault(code, []).append((float(k), cp, float(o["mark_iv"]), float(o["underlying_price"])))
        self.exp = []
        for code, rows in by.items():
            T = expiry_ts(code)
            if T <= t + 60:
                continue
            F = float(np.median([r[3] for r in rows]))
            pts = {}
            for k, cp, iv, _ in rows:
                if (cp == "P") == (k < F) and iv > 0:  # the out-of-the-money option of each strike
                    pts[k] = iv
            if len(pts) < 3:
                continue
            ks = np.array(sorted(pts))
            iv = np.array([pts[k] for k in ks]) / 100.0 + shift_iv
            self.exp.append((T, F, np.log(ks / F), np.maximum(iv, 0.01) ** 2 * (T - t) / YEAR))
        self.exp.sort(key=lambda e: e[0])

    def forward(self, T):
        ts = [self.t] + [e[0] for e in self.exp]
        fs = [self.index] + [e[1] for e in self.exp]
        return float(np.interp(T, ts, fs))

    def w(self, T, k):
        """Total variance to T at log-moneyness k."""
        ex = self.exp
        wk = [float(np.interp(k, e[2], e[3])) for e in ex]
        Ts = [e[0] for e in ex]
        if T <= Ts[0]:
            return wk[0] * (T - self.t) / (Ts[0] - self.t)
        for i in range(1, len(ex)):
            if T <= Ts[i]:
                return wk[i - 1] + (wk[i] - wk[i - 1]) * (T - Ts[i - 1]) / (Ts[i] - Ts[i - 1])
        if len(ex) >= 2:
            fwd = max((wk[-1] - wk[-2]) / (Ts[-1] - Ts[-2]), 0.0)
        else:
            fwd = wk[-1] / (Ts[-1] - self.t)
        return wk[-1] + fwd * (T - Ts[-1])

    def p_above(self, T, K, adj=1.0, h=0.0025):
        F = self.forward(T) * adj
        c = lambda x: black_call(F, x, self.w(T, math.log(x / F)))  # noqa: E731
        return min(1.0, max(0.0, (c(K * (1 - h)) - c(K * (1 + h))) / (2 * h * K)))

    def p(self, T, lo, hi, adj=1.0):
        a = 1.0 if lo <= 0 else self.p_above(T, lo, adj)
        b = 0.0 if math.isinf(hi) else self.p_above(T, hi, adj)
        return a - b

    def beyond(self, T):
        return T > self.exp[-1][0]


def fee(rate, p):
    return rate * p * (1 - p)


def build():
    import csv

    OUT.mkdir(parents=True, exist_ok=True)
    mk = {}
    for ln in open(REC / "markets.jsonl"):
        for m in json.loads(ln)["markets"]:
            mk[m["yes"]] = m
    cols = ["t", "asset", "kind", "slug", "event", "lo", "hi", "T", "hours", "beyond", "spot", "index", "F", "p", "p_lo", "p_hi", "bid", "ask", "bid_sz", "ask_sz",
            "g_yes", "g_no", "usd_yes", "usd_no", "rate", "vol24"]  # fmt: skip
    n = skipped = 0
    with open(OUT / "gap.csv", "w", newline="") as fo:
        wr = csv.writer(fo)
        wr.writerow(cols)
        for f in sorted(glob.glob(str(REC / "samples-*.jsonl.gz"))):
            with gzip.open(f, "rt") as g:
                for ln in g:
                    try:
                        j = json.loads(ln)
                    except json.JSONDecodeError:
                        continue
                    t = j.get("t_deribit")
                    if t is None or "pm" not in j or "spot" not in j:
                        skipped += 1
                        continue
                    surf, adj, spot = {}, {}, {}
                    for coin, sym in (("BTC", "BTCUSDT"), ("ETH", "ETHUSDT")):
                        try:
                            dd = j["deribit"][coin]
                            idx = float(dd["index"]["index_price"])
                            sp = np.mean([(float(s[sym]["bidPrice"]) + float(s[sym]["askPrice"])) / 2 for s in (j["spot"], j.get("spot2") or j["spot"])])
                            surf[coin] = [Surface(t, idx, dd["opt"], sh) for sh in (0.0, -0.02, 0.02)]
                            adj[coin], spot[coin] = sp / idx, sp
                        except (KeyError, TypeError, ValueError):
                            continue
                    for tok, bk in j["pm"].items():
                        m = mk.get(tok)
                        if m is None or not bk.get("b") or not bk.get("a"):
                            continue
                        coin, kind = COIN[m["series"]]
                        if coin not in surf or not surf[coin][0].exp:
                            continue
                        T = dt.datetime.fromisoformat(m["end"].replace("Z", "+00:00")).timestamp()
                        if not 300 < T - t <= 9 * 86400:
                            continue
                        bid, bs = max(bk["b"], key=lambda q: q[0])
                        ask, asz = min(bk["a"], key=lambda q: q[0])
                        if ask - bid > 0.10 + 1e-9 or bid <= 0 or ask >= 1:
                            continue
                        lo, hi = parse_title(kind, m["title"])
                        S = surf[coin]
                        p, pl, ph = (s.p(T, lo, hi, adj[coin]) for s in S)
                        rate = float((m.get("fee") or {}).get("rate") or 0.0)
                        gy, gn = p - ask - fee(rate, ask), bid - p - fee(rate, 1 - bid)
                        uy = sum(q[0] * q[1] for q in bk["a"] if p - q[0] - fee(rate, q[0]) > 0)
                        un = sum((1 - q[0]) * q[1] for q in bk["b"] if q[0] - p - fee(rate, 1 - q[0]) > 0)
                        wr.writerow([round(t), coin, kind, m["slug"], m["event"], lo, hi, round(T), round((T - t) / 3600, 3), int(S[0].beyond(T)), round(spot[coin], 2),
                                     round(S[0].index, 2), round(S[0].forward(T) * adj[coin], 2), round(p, 5), round(min(pl, ph), 5), round(max(pl, ph), 5), bid, ask, bs, asz,
                                     round(gy, 5), round(gn, 5), round(uy, 1), round(un, 1), rate, m.get("vol24")])  # fmt: skip
                        n += 1
    print(n, "market-samples ->", OUT / "gap.csv", "| samples skipped (a source missing):", skipped)


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build()
    else:
        import d1_report

        d1_report.main()

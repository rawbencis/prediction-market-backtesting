"""Shared LF1/CS1/HP1 helpers: loaders (one hour file at a time), outcomes, Chainlink fair value, IOC fill model.
Rules: frozen/LF1_plan.json. Prices in the books are raw ints in 1e-4 $."""
import calendar, csv, sys
from datetime import date, timedelta
from pathlib import Path
import numpy as np
from scipy.special import ndtr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lp_arb" / "frozen_code"))
sys.path.insert(0, str(ROOT / "tl1"))
from lighter_eval import LB_DT, LT_DT, LC_DT  # noqa: E402
from sim import walk, fee, side_books  # noqa: E402,F401

DATA = Path.home() / "lighter-data"
OUT = Path(__file__).resolve().parent / "out"
CLOSED_FROM = calendar.timegm((2026, 11, 28, 0, 0, 0))
ASSET = {0: "btc", 1: "eth"}
VIEW_LAG_US = 2_000
PESS_US = 100_000
SEED = 20261201


def days(a, b):
    d, out = date.fromisoformat(a), []
    while d <= date.fromisoformat(b):
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def d0(day):
    return calendar.timegm(tuple(map(int, day.split("-"))) + (0, 0, 0))


def guard(day, allow_closed=False):
    if d0(day) >= CLOSED_FROM and not allow_closed:
        raise SystemExit(f"{day}: data from 2026-11-28 is closed")


def outcomes(tf=15, data=DATA, allow_closed=False):
    mk = {}
    with open(data / "lighter_markets.csv") as f:
        for r in csv.DictReader(f, ["asset", "tf", "epoch", "market_id", "a", "b"]):
            if r["tf"] == str(tf):
                mk[r["market_id"]] = (r["asset"], int(r["epoch"]))
    res = {}
    with open(data / "lighter_outcomes.csv") as f:
        for r in csv.DictReader(f, ["market_id", "status", "outcome", "local_s"]):
            if r["market_id"] in mk and r["outcome"] in ("1", "2"):
                a, e = mk[r["market_id"]]
                if e < CLOSED_FROM or allow_closed:
                    res[(a, e)] = r["outcome"] == "2"
    return res


def load(path, dt):
    return np.fromfile(path, dtype=dt, count=path.stat().st_size // dt.itemsize) if path.exists() else np.zeros(0, dt)


def hour(day, h, kind, data=DATA):
    dt = {"lb": LB_DT, "lt": LT_DT, "lc": LC_DT}[kind]
    return load(data / day / f"{kind}-{h:02d}.bin", dt)


class Chainlink:
    """Per-asset 1 s candles, deduped on ts (first receive kept), sorted by receive time."""

    def __init__(self, C):
        self.s = {}
        for a in (0, 1):
            x = C[C["a"] == a]
            x = x[np.argsort(x["l"], kind="stable")]
            _, ui = np.unique(x["ts"], return_index=True)
            x = x[np.sort(ui)]
            ts = x["ts"].astype(np.int64)
            lc = np.log(x["c"].astype(np.float64))
            d = dict(l=x["l"].astype(np.int64), ts=ts, c=x["c"].astype(np.float64), lc=lc,
                     by_ts={int(t): float(c) for t, c in zip(ts, x["c"])})
            o = np.argsort(ts, kind="stable")
            d["ts_s"], d["l_s"] = ts[o], d["l"][o]
            d["cr2"] = np.concatenate([[0.0], np.cumsum(np.diff(lc[o]) ** 2)])
            d["cdt"] = np.concatenate([[0.0], np.cumsum(np.diff(ts[o]).astype(np.float64))])
            self.s[a] = d

    def close_at(self, a, ts):
        return self.s[a]["by_ts"].get(int(ts))

    def sigma(self, a, t_us, W_s):
        """realised vol per sqrt(s) from candles received <= t_us (vector t_us). -> (sigma, ts_last, S)."""
        s = self.s[a]
        t_us = np.atleast_1d(t_us)
        j = np.searchsorted(s["l"], t_us, "right") - 1
        out_sig = np.full(len(t_us), np.nan)
        ts_last = np.full(len(t_us), -1, np.int64)
        S = np.full(len(t_us), np.nan)
        ts_sorted, l_sorted, cr2, cdt = s["ts_s"], s["l_s"], s["cr2"], s["cdt"]
        for i, jj in enumerate(j):
            if jj < 0:
                continue
            tl = int(s["ts"][jj])
            S[i] = s["c"][jj]
            ts_last[i] = tl
            # returns whose both ends are candles with ts in (tl - W, tl] and received <= t (receive order ~ ts order)
            k1 = int(np.searchsorted(ts_sorted, tl, "right")) - 1
            k0 = int(np.searchsorted(ts_sorted, tl - W_s, "right"))
            if k1 - k0 < 1:
                continue
            # guard: drop the tail candles not yet received at t
            while k1 > k0 and l_sorted[k1] > t_us[i]:
                k1 -= 1
            n = k1 - k0
            span = cdt[k1] - cdt[k0]
            if n < 0.5 * W_s or span <= 0:
                continue
            v = (cr2[k1] - cr2[k0]) / span
            if v > 0:
                out_sig[i] = np.sqrt(v)
        return out_sig, ts_last, S

    def sigma_h(self, a, t_us, W_s, h=120):
        """post-hoc diagnostic (not the frozen rule): sigma per sqrt(s) from overlapping h-second returns of the 1 s
        (forward-filled) candle grid over the trailing W_s seconds of candles received <= t_us; scalar t_us."""
        s = self.s[a]
        rec = s["l_s"] <= t_us
        ts, lc = s["ts_s"][rec], np.log(np.asarray([s["by_ts"][int(x)] for x in s["ts_s"][rec][-(W_s + 5):]]))
        ts = ts[-(W_s + 5):]
        if len(ts) < 0.5 * W_s:
            return np.nan
        tl = int(ts[-1])
        g = np.arange(tl - W_s, tl + 1)
        k = np.searchsorted(ts, g, "right") - 1
        if (k < 0).any():
            g, k = g[k >= 0], k[k >= 0]
        x = lc[k]
        if len(x) <= h + 10:
            return np.nan
        r = x[h:] - x[:-h]
        return float(np.sqrt(np.mean(r ** 2) / h))


def p_up(S, K, sig, tau):
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.log(S / K) / (sig * np.sqrt(np.maximum(tau, 1e-9)))
    return ndtr(z)


def p_between(S, lo, hi, sig, tau):
    """P(lo <= S_T < hi) under the same model (tie at lo -> Up(lo) wins, tie at hi -> Down(hi) loses)."""
    return p_up(S, lo, sig, tau) - p_up(S, hi, sig, tau)


class Book:
    """One market's rows (sorted by local time) + side views."""

    def __init__(self, B):
        B = B[np.argsort(B["l"], kind="stable")]
        self.B = B
        self.l = B["l"].astype(np.int64)
        self.valid = (B["b1"] > 0) & (B["k1"] > 0)
        self.sides = side_books(B)

    def row(self, t_us, lag=VIEW_LAG_US):
        return int(np.searchsorted(self.l, t_us + lag, "right")) - 1

    def ask(self, side, j):
        return int(self.sides[side][0][j, 0])

    def mid(self, side, j):
        m = (int(self.B["b1"][j]) + int(self.B["k1"][j])) / 2e4
        return m if side == "up" else 1 - m


def taker_hits(T, side, t_us, tm_us, limit):
    """recorded taker buys of `side` at price <= limit with exchange time in (t - 2 ms, tm]. -> array of rows."""
    if T is None or len(T) == 0:
        return T
    lo, hi = (t_us - VIEW_LAG_US) / 1000, tm_us / 1000
    x = T[(T["T"] > lo) & (T["T"] <= hi)]
    if side == "up":
        return x[(x["buy"] == 1) & (x["p"].astype(np.int64) <= limit)]
    return x[(x["buy"] == 0) & (x["p"].astype(np.int64) >= 10_000 - limit)]


def ioc(book, T, side, t_us, limit, D_ms, Q, t_end_us):
    """IOC buy at limit, sent at local t, matched at exchange t + D. -> dict(qty, cost, fee, pess, hit, hit_takers)."""
    tm = t_us + D_ms * 1000
    r = dict(qty=0.0, cost=0.0, fee=0.0, pess=0, hit=0, hit_acc=())
    hits = taker_hits(T, side, t_us, tm, limit)
    if hits is not None and len(hits):
        r["hit"] = 1
        r["hit_acc"] = tuple(int(a) for a in (hits["ba"] if side == "up" else hits["aa"]))
    if tm >= t_end_us:
        return r
    j = book.row(tm)
    if j < 0 or not book.valid[j]:
        return r
    kp, ks = book.sides[side][0], book.sides[side][1]
    qty, cost = walk(kp[j], ks[j], Q, limit)
    if qty <= 0:
        return r
    f = 0.0
    got = 0.0
    for p, s in zip(kp[j], ks[j]):
        if p <= 0 or s <= 0 or p > limit:
            continue
        take = min(s, qty - got)
        got += take
        f += take * fee(p / 1e4)
        if got >= qty - 1e-9:
            break
    r.update(qty=qty, cost=cost, fee=f)
    if tm + PESS_US < t_end_us and not r["hit"]:
        jp = book.row(tm + PESS_US)
        if jp >= 0 and book.valid[jp] and walk(kp[jp], ks[jp], qty, limit)[0] >= qty - 1e-9:
            r["pess"] = 1
    return r


def boot_ratio(pnl, sh, cl, B=2000, seed=SEED):
    """window-clustered bootstrap of sum(pnl)/sum(sh) * 100 -> (lo, hi) 90%, se."""
    import pandas as pd
    g = pd.DataFrame({"p": pnl, "s": sh, "c": cl}).groupby("c").sum()
    g = g[g.s > 0] if (g.s > 0).any() else g
    if len(g) < 5:
        return np.nan, np.nan, np.nan
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(g), np.full(len(g), 1 / len(g)), size=B).astype(np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = (w @ g["p"].values) / (w @ g["s"].values) * 100
    return float(np.nanpercentile(r, 5)), float(np.nanpercentile(r, 95)), float(np.nanstd(r))

"""LR3: the R-D3 rule (Binance USD-M move -> IOC taker buy of the favoured side) on Lighter BTC 15m up/down.

Every rule is in frozen/LR3_plan.json. Commands (one heavy job at a time, one day in memory at a time):
  bnprep DAY..        USD-M BTCUSDT aggTrades (T, p) -> ~/lr3-data/bn/DAY.npz (tar streamed to stdin, no scratch)
  v1 / v2             synthetic validation (no dev data)
  dev                 Part 1 persistence, V3, Part 2 primary + controls (and the grid only if K1 passes)
Times: exchange ms. Prices: raw 1e-4 $ of Up. Views: Lighter + 2 ms, Binance + 4 ms.
"""
import argparse
import calendar
import csv
import json
import math
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HOME = Path.home()
LDATA = HOME / "lighter-data"
SREC = HOME / "shadow-rec"
SARC = HOME / "archive" / "shadow-rec"
BNDIR = HOME / "lr3-data" / "bn"
REPO = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "out"

LB_DT = np.dtype([("l", "<i8"), ("x", "<i8"), ("a", "u1"), ("tf", "u1"), ("e", "<u4")]
                 + [(f"{s}{i}{f}", t) for s in "bk" for i in (1, 2, 3) for f, t in (("", "<u2"), ("s", "<f4"))])
LT_DT = np.dtype([("l", "<i8"), ("T", "<i8"), ("a", "u1"), ("tf", "u1"), ("e", "<u4"), ("p", "<u2"), ("s", "<f4"),
                  ("buy", "u1"), ("aa", "<i8"), ("ba", "<i8"), ("id", "<i8")])
BN_DT = np.dtype([("l", "<i8"), ("T", "<i8"), ("src", "u1"), ("a", "u1"), ("p", "<f8")])

LV_L, LV_B = 2, 4
SEND = 1
PESS = 100
DEB, REF_MAX = 2000, 1500
WIN_S = 900
DEV = [f"2026-11-{d:02d}" for d in range(11, 21)]
HOLD = [f"2026-11-{d:02d}" for d in range(21, 28)]
HOLD_FROM = calendar.timegm((2026, 11, 21, 0, 0, 0))
CLOSED_FROM = calendar.timegm((2026, 11, 28, 0, 0, 0))
PICK = REPO / "frozen" / "LR3_pick.json"
TL = {"900-300": (300, 900), "300-120": (120, 300), "120-30": (30, 120)}
MAKERS = {712772: "712772", 763239: "763239"}


def day_s(day):
    y, m, d = map(int, day.split("-"))
    return calendar.timegm((y, m, d, 0, 0, 0))


def gate(day):
    d0 = day_s(day)
    if d0 >= CLOSED_FROM:
        raise SystemExit(f"{day}: closed data (>= 2026-11-28)")
    if d0 >= HOLD_FROM:
        ok = PICK.exists() and subprocess.run(["git", "-C", str(REPO), "ls-files", "--error-unmatch", str(PICK)],
                                              capture_output=True).returncode == 0
        if not ok:
            raise SystemExit(f"{day}: holdout is closed until frozen/LR3_pick.json is committed")


def fee(p):
    return 0.01 * p * (1 - p)


# ------------------------------------------------------------------ Binance


def bnprep(day):
    gate(day)
    BNDIR.mkdir(parents=True, exist_ok=True)
    live = SREC / day
    if live.exists() and any(live.glob("bn-*.bin")):
        chunks = [np.fromfile(f, dtype=BN_DT) for f in sorted(live.glob("bn-*.bin"))]
        chunks = [c[(c["src"] == 1) & (c["a"] == 0)] for c in chunks]
    else:
        tar = SARC / f"{day}.tar.zst"
        p = subprocess.Popen(["tar", "--zstd", "-xOf", str(tar), "--wildcards", f"{day}/bn-*"], stdout=subprocess.PIPE)
        chunks, rest = [], b""
        while True:
            buf = p.stdout.read(BN_DT.itemsize * 400_000)
            if not buf:
                break
            buf = rest + buf
            n = len(buf) // BN_DT.itemsize
            r = np.frombuffer(buf[:n * BN_DT.itemsize], dtype=BN_DT)
            chunks.append(r[(r["src"] == 1) & (r["a"] == 0)].copy())
            rest = buf[n * BN_DT.itemsize:]
        if p.wait() != 0 or rest:
            raise SystemExit(f"{day}: tar failed or partial record ({len(rest)} bytes)")
    r = np.concatenate(chunks)
    o = np.argsort(r["T"], kind="stable")
    T, P = r["T"][o].astype(np.int64), r["p"][o].astype(np.float64)
    lag = r["l"][o] / 1000.0 - T
    np.savez_compressed(BNDIR / f"{day}.npz", T=T, p=P,
                        lag_q=np.percentile(lag, [10, 50, 90, 99]) if len(lag) else np.zeros(4))
    return len(T)


def load_bn(day):
    z = np.load(BNDIR / f"{day}.npz")
    return z["T"], z["p"]


def moves(T, P, M, W):
    """R-D3 Mover, vectorised: -> (idx of signalling trades, sign, ret)."""
    j = np.searchsorted(T, T - W, side="right") - 1
    ok = j >= 0
    jj = np.maximum(j, 0)
    age = T - T[jj]
    ok &= age <= REF_MAX
    ret = np.zeros(len(T))
    ret[ok] = 1e4 * np.log(P[ok] / P[jj][ok])
    cand = np.nonzero(ok & (np.abs(ret) >= M))[0]
    out, last = [], -10 ** 15
    for i in cand:
        if T[i] - last >= DEB:
            out.append(i)
            last = T[i]
    out = np.array(out, dtype=np.int64)
    return out, np.sign(ret[out]).astype(int), ret[out]


# ------------------------------------------------------------------ Lighter


class Win:
    """One BTC 15m window: book rows sorted by x, trades sorted by T, outcome (True = Up)."""

    def __init__(self, e, B, T, up):
        self.e, self.up = e, up
        o = np.argsort(B["x"], kind="stable")
        B = B[o]
        self.x = B["x"].astype(np.int64)
        self.bp = np.stack([B["b1"], B["b2"], B["b3"]], 1).astype(np.int64)
        self.bs = np.stack([B["b1s"], B["b2s"], B["b3s"]], 1).astype(np.float64)
        self.kp = np.stack([B["k1"], B["k2"], B["k3"]], 1).astype(np.int64)
        self.ks = np.stack([B["k1s"], B["k2s"], B["k3s"]], 1).astype(np.float64)
        T = T[np.argsort(T["T"], kind="stable")]
        self.tT, self.tp, self.tbuy = T["T"].astype(np.int64), T["p"].astype(np.int64), T["buy"].astype(int)
        self.taa, self.tba, self.ts = T["aa"].astype(np.int64), T["ba"].astype(np.int64), T["s"].astype(np.float64)
        self.fair = None  # synthetic only: callable t -> fair Up prob

    def row(self, t):
        return int(np.searchsorted(self.x, t, side="right") - 1)

    def asks(self, i, side):
        """favoured-side ask levels at row i -> (px[3], sz[3]); px 0 = empty."""
        if i < 0:
            return np.zeros(3, np.int64), np.zeros(3)
        if side > 0:
            return self.kp[i], self.ks[i]
        px = np.where(self.bp[i] > 0, 10000 - self.bp[i], 0)
        return px, self.bs[i]


def walk(px, sz, q, limit):
    got = cost = fsum = 0.0
    for p, s in zip(px, sz):
        if p <= 0 or s <= 0 or p > limit:
            continue
        take = min(s, q - got)
        got += take
        cost += take * p / 1e4
        fsum += take * fee(p / 1e4)
        if got >= q - 1e-9:
            break
    return got, cost, fsum


def lighter_outcomes():
    mk = {}
    with open(LDATA / "lighter_markets.csv") as f:
        for r in csv.reader(f):
            if len(r) >= 3 and r[0] == "btc" and r[1] == "15":
                mk[r[3]] = int(r[2])
    out = {}
    with open(LDATA / "lighter_outcomes.csv") as f:
        for r in csv.reader(f):
            if len(r) >= 3 and r[0] in mk and r[2] in ("1", "2"):
                out[mk[r[0]]] = r[2] == "2"
    return out


def _hour(day, h, dt, pre):
    f = LDATA / day / f"{pre}-{h:02d}.bin"
    if not f.exists():
        return np.zeros(0, dt)
    r = np.fromfile(f, dtype=dt, count=f.stat().st_size // dt.itemsize)
    return r[(r["tf"] == 15) & (r["a"] == 0)]


def load_windows(day, outs):
    """BTC 15m windows starting on DAY (one hour file at a time; previous day's last 2 hours for pre-start rows)."""
    gate(day)
    d0 = day_s(day)
    prev = calendar.timegm(__import__("time").gmtime(d0 - 86400)[:3] + (0, 0, 0))
    pday = __import__("time").strftime("%Y-%m-%d", __import__("time").gmtime(prev))
    Bs, Ts = [], []
    for dd, hs in ((pday, (22, 23)), (day, range(24))):
        if not (LDATA / dd).exists():
            continue
        for h in hs:
            B = _hour(dd, h, LB_DT, "lb")
            Bs.append(B[(B["e"] >= d0) & (B["e"] < d0 + 86400)])
            T = _hour(dd, h, LT_DT, "lt")
            Ts.append(T[(T["e"] >= d0) & (T["e"] < d0 + 86400)])
    B, T = np.concatenate(Bs), np.concatenate(Ts)
    wins, missing = {}, 0
    for e in np.unique(B["e"]):
        e = int(e)
        if e not in outs:
            missing += 1
            continue
        wins[e] = Win(e, B[B["e"] == e], T[T["e"] == e], outs[e])
    return wins, missing


# ------------------------------------------------------------------ signals -> eligible records


def signals(T, P, M, W, wins):
    """-> list of dicts: seen, side, ret, e, tl, seen_px, seen_sz, spread_c, row (only in a window with a book)."""
    idx, sg, ret = moves(T, P, M, W)
    out = []
    for i, s, r in zip(idx, sg, ret):
        seen = int(T[i]) + LV_B
        e = (seen // 1000) // WIN_S * WIN_S
        w = wins.get(e)
        if w is None:
            continue
        tl = e + WIN_S - seen / 1000.0
        j = w.row(seen - LV_L)
        if j < 0:
            continue
        px, sz = w.asks(j, s)
        k1, b1 = w.kp[j, 0], w.bp[j, 0]
        out.append(dict(seen=seen, side=int(s), ret=float(r), e=e, tl=tl, px=int(px[0]), sz=float(sz[0]),
                        spread=(k1 - b1) / 100.0 if (k1 > 0 and b1 > 0) else np.nan, row=j))
    return out


def eligible(s, tl=(30, 900), spread=None):
    if not (tl[0] <= s["tl"] < tl[1]):
        return False
    if not (1000 <= s["px"] <= 9000 and s["sz"] >= 5):
        return False
    if spread == "<=2c" and not (s["spread"] <= 2.0 + 1e-9):
        return False
    return True


def tl_bucket(tl):
    for k, (a, b) in TL.items():
        if a <= tl < b:
            return k
    return None


def spread_bucket(c):
    if c != c:
        return "none"
    return "<=2c" if c <= 2.0 + 1e-9 else ("3-4c" if c <= 4.0 + 1e-9 else ">4c")


# ------------------------------------------------------------------ Part 1


def offered(w, t, side, px_seen, q=5.0):
    px, sz = w.asks(w.row(t), side)
    return float(sz[(px > 0) & (px <= px_seen)].sum()) >= q


def persistence(w, s, delays):
    side, seen, px0 = s["side"], s["seen"], s["px"]
    res = {d: offered(w, seen + d, side, px0) for d in delays}
    j0 = s["row"]
    first = np.nan
    for j in range(j0 + 1, len(w.x)):
        px, _ = w.asks(j, side)
        if px[0] != px0:
            first = float(w.x[j] - seen)
            break
    return res, max(first, 0.0) if first == first else np.nan


def maker_on_top(w, s):
    m = (w.tT < s["seen"]) & ((w.tbuy == 1) if s["side"] > 0 else (w.tbuy == 0))
    k = np.nonzero(m)[0]
    if not len(k):
        return "none"
    acct = int(w.taa[k[-1]] if s["side"] > 0 else w.tba[k[-1]])
    return MAKERS.get(acct, "other")


# ------------------------------------------------------------------ Part 2 order model


def taker_first(w, side, send, match, limit):
    a, b = np.searchsorted(w.tT, send, side="right"), np.searchsorted(w.tT, match, side="right")
    if b <= a:
        return False
    p, buy = w.tp[a:b], w.tbuy[a:b]
    if side > 0:
        return bool(np.any((buy == 1) & (p <= limit)))
    return bool(np.any((buy == 0) & (10000 - p <= limit)))


def order(w, s, D, Q):
    """-> dict with plain and pessimistic fills (qty, cost, fee), taker_first flag, mark-to-fair (synthetic)."""
    side, seen = s["side"], s["seen"]
    limit = s["px"] + 100
    send = seen + SEND
    match = send + D
    px, sz = w.asks(w.row(match), side)
    q1, c1, f1 = walk(px, sz, Q, limit)
    px2, sz2 = w.asks(w.row(match + PESS), side)
    q2, _, _ = walk(px2, sz2, Q, limit)
    tf = taker_first(w, side, send, match, limit)
    qp = 0.0 if tf else min(q1, q2)
    cp, fp = 0.0, 0.0
    if qp > 0:
        _, cp, fp = walk(px, sz, qp, limit)
    win = (w.up if side > 0 else (not w.up))
    r = dict(plain=(q1, c1, f1), pess=(qp, cp, fp), tf=tf and q1 > 0, win=bool(win))
    if w.fair is not None:
        fu = w.fair(match)
        r["fair"] = fu if side > 0 else 1 - fu
    return r


def run_cell(days_data, M, W, tl, spread, D, Q, fill, cap=2, sel=None):
    """days_data: list of (day, wins, sigs_by_MW). -> list of fill records + counters."""
    recs, n_sig, n_plain, n_tf, n_try = [], 0, 0, 0, 0
    for day, wins, sigs in days_data:
        used = defaultdict(int)
        for s in sigs[(M, W)]:
            if not eligible(s, tl, spread):
                continue
            if sel is not None and not sel(s):
                continue
            n_sig += 1
            w = wins[s["e"]]
            if cap is not None and used[s["e"]] >= cap:
                continue
            o = order(w, s, D, Q)
            n_try += 1
            if o["plain"][0] > 0:
                n_plain += 1
                n_tf += int(o["tf"])
            q, c, f = o[fill]
            if q <= 0:
                continue
            used[s["e"]] += 1
            pay = q * (1.0 if o["win"] else 0.0)
            rec = dict(day=day, e=s["e"], q=q, cost=c, fee=f, pnl=pay - c - f, win=o["win"], side=s["side"])
            if "fair" in o:
                rec["mtf"] = q * o["fair"] - c - f
            recs.append(rec)
    return recs, dict(signals=n_sig, plain_fills=n_plain, taker_first=n_tf, attempts=n_try)


def summarize(recs, cnt, ndays, seed=7, nb=2000, field="pnl"):
    if not recs:
        return dict(fills=0, net_c=np.nan, lo=np.nan, hi=np.nan, signals_day=cnt["signals"] / ndays)
    q = np.array([r["q"] for r in recs])
    v = np.array([r[field] for r in recs])
    cost = np.array([r["cost"] + r["fee"] for r in recs])
    win = np.array([r["win"] for r in recs], float)
    wk = np.array([r["e"] for r in recs])
    ue, inv = np.unique(wk, return_inverse=True)
    sv, sq = np.bincount(inv, v), np.bincount(inv, q)
    rng = np.random.default_rng(seed)
    bs = []
    for _ in range(nb):
        k = rng.integers(0, len(ue), len(ue))
        bs.append(sv[k].sum() / sq[k].sum())
    days = defaultdict(float)
    for r in recs:
        days[r["day"]] += r[field]
    return dict(signals_day=cnt["signals"] / ndays, fills=len(recs), shares=float(q.sum()),
                attempts=cnt.get("attempts", 0),
                fill_rate=len(recs) / max(cnt.get("attempts", 0), 1), plain_rate=cnt["plain_fills"] / max(cnt.get("attempts", 0), 1),
                net_c=100 * v.sum() / q.sum(), lo=100 * np.quantile(bs, 0.05), hi=100 * np.quantile(bs, 0.95),
                win_rate=float((win * q).sum() / q.sum()), mean_paid_c=100 * cost.sum() / q.sum(),
                usd_day=v.sum() / ndays, days_pos=sum(1 for x in days.values() if x > 0), n_days=len(days),
                taker_first_share=cnt["taker_first"] / max(cnt["plain_fills"], 1))


# ------------------------------------------------------------------ synthetic (V1 / V2)


def synth_day(seed, n_win=300, lag_ms=0, rate=10.0, sig=1e-4, jl=0.05, jb=3e-4, h=100):
    from math import erf
    rng = np.random.default_rng(seed)
    se = math.sqrt(sig ** 2 + jl * jb ** 2)
    e0 = 1_800_000_000 // WIN_S * WIN_S
    Ts, Ps, wins = [], [], {}
    lp = math.log(60000.0)
    t0 = e0 * 1000
    for wi in range(n_win):
        e = e0 + wi * WIN_S
        n = rng.poisson(rate * WIN_S)
        t = np.sort(rng.integers(e * 1000, (e + WIN_S) * 1000, n))
        dt = np.diff(np.concatenate([[e * 1000], t])) / 1000.0
        inc = rng.normal(0, sig * np.sqrt(dt)) + (rng.random(n) < jl * dt) * rng.choice([-jb, jb], n)
        lpp = lp + np.cumsum(inc)
        p_open = math.exp(lp)
        lp = lpp[-1]
        up = lpp[-1] > math.log(p_open)
        tau = np.maximum((e + WIN_S) - t / 1000.0, 1e-3)
        fair = 0.5 * (1 + np.vectorize(erf)((lpp - math.log(p_open)) / (se * np.sqrt(tau)) / math.sqrt(2)))
        bx = t + lag_ms
        mid = np.round(fair * 1e4).astype(np.int64)
        B = np.zeros(n + 1, LB_DT)
        B["x"] = np.concatenate([[e * 1000], bx])
        midf = np.concatenate([[5000], mid])
        B["k1"] = np.clip(midf + h, 1, 9999)
        B["b1"] = np.clip(midf - h, 1, 9999)
        B["k1s"] = B["b1s"] = 100.0
        B["e"] = e
        w = Win(e, B, np.zeros(0, LT_DT), bool(up))
        tt, ff = t.copy(), fair.copy()
        w.fair = (lambda tq, tt=tt, ff=ff: float(ff[max(np.searchsorted(tt, tq, side="right") - 1, 0)]))
        wins[e] = w
        Ts.append(t)
        Ps.append(np.exp(lpp))
    return np.concatenate(Ts).astype(np.int64), np.concatenate(Ps), wins


def grid_cells():
    for M in (2, 4, 8):
        for W in (250, 500):
            for k, tl in TL.items():
                for sp in ("any", "<=2c"):
                    yield dict(M=M, W=W, tl=k, spread=sp)


def cell_name(c):
    return f"M{c['M']}|W{c['W']}|tl{c['tl']}|sp{c['spread']}"


def sigs_all(T, P, wins, MWs):
    return {(M, W): signals(T, P, M, W, wins) for M, W in MWs}


def cmd_synth(lag, Ds, seed, jb=3e-4):
    T, P, wins = synth_day(seed, lag_ms=lag, jb=jb)
    data = [("synth", wins, sigs_all(T, P, wins, [(M, W) for M in (2, 4, 8) for W in (250, 500)]))]
    rows = []
    for D in Ds:
        cells = list(grid_cells()) + [dict(M=2, W=500, tl="300-30", spread="any")]
        for c in cells:
            tl = (30, 300) if c["tl"] == "300-30" else TL[c["tl"]]
            sp = None if c["spread"] == "any" else c["spread"]
            recs, cnt = run_cell(data, c["M"], c["W"], tl, sp, D, 5, "plain")
            if not recs:
                rows.append(dict(cell=cell_name(c), D=D, fills=0))
                continue
            q = sum(r["q"] for r in recs)
            exp = -100 * sum(r["q"] * 0.01 + r["fee"] for r in recs) / q  # -(half-spread 1c + fee)
            mtf = 100 * sum(r["mtf"] for r in recs) / q
            st = summarize(recs, cnt, 1)
            rows.append(dict(cell=cell_name(c), D=D, fills=len(recs), mtf_c=round(mtf, 3), expected_c=round(exp, 3),
                             settle_c=round(st["net_c"], 2), settle_lo=round(st["lo"], 2), settle_hi=round(st["hi"], 2)))
    return rows


# ------------------------------------------------------------------ dev


def prepare_day(day, outs, MWs):
    T, P = load_bn(day)
    wins, missing = load_windows(day, outs)
    return (day, wins, sigs_all(T, P, wins, MWs)), missing, len(T)


DELAYS = (50, 100, 160, 300, 500, 1000)
PRIMARY = dict(M=2, W=500, tl=(30, 300), spread=None)


def no_signal_sel(T, P, wins, sigs, rng):
    """control: for each eligible primary signal a random-moment twin (same side, same time left, random other window)."""
    # every primary-rule trigger (no debounce) counts as a move for the 'no move in the last 2 s' test
    j = np.searchsorted(T, T - 500, side="right") - 1
    ok = (j >= 0)
    jj = np.maximum(j, 0)
    ok &= (T - T[jj]) <= REF_MAX
    r = np.zeros(len(T))
    r[ok] = 1e4 * np.log(P[ok] / P[jj][ok])
    allmove = T[ok & (np.abs(r) >= 2)]
    es = sorted(wins)
    out = []
    for s in sigs:
        if not eligible(s, PRIMARY["tl"]):
            continue
        for _ in range(50):
            e = es[rng.integers(len(es))]
            if e == s["e"]:
                continue
            seen = int(round((e + WIN_S - s["tl"]) * 1000))
            k = np.searchsorted(allmove, seen - LV_B, side="right")
            if k > 0 and allmove[k - 1] > seen - LV_B - 2000:
                continue
            w = wins[e]
            jrow = w.row(seen - LV_L)
            if jrow < 0:
                continue
            px, sz = w.asks(jrow, s["side"])
            k1, b1 = w.kp[jrow, 0], w.bp[jrow, 0]
            t = dict(seen=seen, side=s["side"], ret=0.0, e=e, tl=s["tl"], px=int(px[0]), sz=float(sz[0]),
                     spread=(k1 - b1) / 100.0 if (k1 > 0 and b1 > 0) else np.nan, row=jrow)
            if eligible(t, PRIMARY["tl"]):
                out.append(t)
                break
    return sorted(out, key=lambda x: x["seen"])


def cmd_dev(days, stage):
    import pandas as pd
    outs = lighter_outcomes()
    MWs = [(2, 500)] if stage == 1 else [(M, W) for M in (2, 4, 8) for W in (250, 500)]
    p1, v3, cells, missing, ndays = [], [], defaultdict(lambda: ([], defaultdict(int))), 0, 0
    bnlag = {}
    rng = np.random.default_rng(3)
    for day in days:
        (d, wins, sigs), miss, nbn = prepare_day(day, outs, MWs)
        missing += miss
        ndays += 1
        bnlag[day] = np.load(BNDIR / f"{day}.npz")["lag_q"].round(1).tolist()
        one = [(d, wins, sigs)]

        def add(name, *args, **kw):
            recs, cnt = run_cell(one, *args, **kw)
            R, C = cells[name]
            R.extend(recs)
            for k, v in cnt.items():
                C[k] += v

        if stage == 1:
            for s in sigs[(2, 500)]:
                if not eligible(s):
                    continue
                w = wins[s["e"]]
                res, first = persistence(w, s, DELAYS)
                p1.append(dict(day=day, e=s["e"], side=s["side"], tl=s["tl"], px=s["px"], spread=s["spread"],
                               tlb=tl_bucket(s["tl"]), spb=spread_bucket(s["spread"]), maker=maker_on_top(w, s),
                               first=first, **{f"o{k}": v for k, v in res.items()}))
                a, b = np.searchsorted(w.tT, s["seen"], side="right"), np.searchsorted(w.tT, s["seen"] + 500, side="right")
                for i in range(a, b):
                    fav = (w.tbuy[i] == 1) if s["side"] > 0 else (w.tbuy[i] == 0)
                    if not fav:
                        continue
                    px = w.tp[i] / 1e4 if s["side"] > 0 else 1 - w.tp[i] / 1e4
                    win = w.up if s["side"] > 0 else not w.up
                    v3.append(dict(day=day, e=s["e"], dt=int(w.tT[i] - s["seen"]), q=w.ts[i], px=px,
                                   pnl=w.ts[i] * ((1.0 if win else 0.0) - px - fee(px)),
                                   taker=int(w.tba[i] if s["side"] > 0 else w.taa[i]),
                                   maker=int(w.taa[i] if s["side"] > 0 else w.tba[i])))
            add("upper_bound|D0|plain|Q5", 2, 500, PRIMARY["tl"], None, 0, 5, "plain")
        else:
            for D in (160, 300):
                for fill in ("pess", "plain"):
                    for Q in (5, 30):
                        add(f"primary|D{D}|{fill}|Q{Q}", 2, 500, PRIMARY["tl"], None, D, Q, fill)
            add("primary|D160|pess|Q5|nocap", 2, 500, PRIMARY["tl"], None, 160, 5, "pess", cap=None)
            T, P = load_bn(day)
            ctl = no_signal_sel(T, P, wins, sigs[(2, 500)], rng)
            for fill in ("pess", "plain"):
                recs, cnt = run_cell([(d, wins, {(0, 0): ctl})], 0, 0, PRIMARY["tl"], None, 160, 5, fill)
                R, C = cells[f"no_signal|D160|{fill}|Q5"]
                R.extend(recs)
                for k, v in cnt.items():
                    C[k] += v
            for c in grid_cells():
                for Q in (5, 30):
                    add(f"grid|{cell_name(c)}|Q{Q}", c["M"], c["W"], TL[c["tl"]], None if c["spread"] == "any" else c["spread"],
                        160, Q, "pess")
        del wins, sigs
        print(day, "done", flush=True)
    summ = {k: summarize(R, C, ndays) for k, (R, C) in cells.items()}
    res = dict(stage=stage, days=days, ndays=ndays, missing_outcome_windows=missing, bn_lag_ms_q10_50_90_99=bnlag,
               cells=summ)
    if stage == 1:
        pd.DataFrame(p1).to_csv(OUT / "part1_signals.csv", index=False)
        pd.DataFrame(v3).to_csv(OUT / "v3_trades.csv", index=False)
    (OUT / f"dev_stage{stage}.json").write_text(json.dumps(res, indent=1, default=float))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("days", nargs="*")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jb", type=float, default=3.0, help="synthetic jump size, bp")
    a = ap.parse_args(argv)
    OUT.mkdir(exist_ok=True)
    if a.cmd == "bnprep":
        for d in a.days:
            print(d, bnprep(d), flush=True)
    elif a.cmd in ("v1", "v2"):
        rows = cmd_synth(0 if a.cmd == "v1" else 400, (0, 160) if a.cmd == "v1" else (160, 500), a.seed, a.jb * 1e-4)
        (OUT / f"{a.cmd}_jb{a.jb:g}.json").write_text(json.dumps(rows, indent=1))
        for r in rows:
            print(r)
    elif a.cmd in ("dev1", "dev2"):
        days = a.days or DEV
        res = cmd_dev(days, 1 if a.cmd == "dev1" else 2)
        for k, v in res["cells"].items():
            print(k, {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items()})
    else:
        raise SystemExit("unknown command")


if __name__ == "__main__":
    main()

"""TL1 record simulator: one window of one Lighter binary -> one record per (side, level).

Prices are raw ints in 1e-4 $ (as recorded). The Up book is the only book:
Up ask levels = (k1..k3, k1s..k3s); Down ask levels = (1e4 - b1..b3, b1s..b3s); and the reverse for bids.
Times are local receive microseconds; view lag 2 ms (book at exchange time t = last row with local <= t + 2 ms).
See frozen/TL1_plan.json for every rule implemented here.
"""
import numpy as np

LEVELS = (55, 60, 65, 70, 75, 80)
DS = (300, 160)          # ms from send to match
LIMS = (0, 100)          # limit = ask seen + 0 / + 1c (raw)
QS = (5, 30)
VIEW_LAG_US = 2_000
PESS_US = 100_000
STOP_RAW = 1500          # E2: bid <= fill - 15c
MAKER_REST_US = 10_000_000
MAKER_SEND_US = 25_000
WIN_US = 900_000_000
SIDES = ("up", "down")


def fee(p):
    """Lighter binary taker fee per share, p in $."""
    return 0.01 * p * (1 - p)


def side_books(B):
    """-> dict side -> (ask_px[n,3], ask_sz[n,3], bid_px[n,3], bid_sz[n,3]) raw ints / floats; 0 px = empty level."""
    bp = np.stack([B["b1"], B["b2"], B["b3"]], 1).astype(np.int64)
    bs = np.stack([B["b1s"], B["b2s"], B["b3s"]], 1).astype(np.float64)
    kp = np.stack([B["k1"], B["k2"], B["k3"]], 1).astype(np.int64)
    ks = np.stack([B["k1s"], B["k2s"], B["k3s"]], 1).astype(np.float64)
    dk = np.where(bp > 0, 10_000 - bp, 0)   # Down asks from Up bids
    db = np.where(kp > 0, 10_000 - kp, 0)   # Down bids from Up asks
    return {"up": (kp, ks, bp, bs), "down": (dk, bs, db, ks)}


def walk(px, sz, q, limit=None):
    """Take up to q shares from levels (best first). -> (qty, cost $)."""
    got = cost = 0.0
    for p, s in zip(px, sz):
        if p <= 0 or s <= 0 or (limit is not None and p > limit):
            continue
        take = min(s, q - got)
        got += take
        cost += take * p / 1e4
        if got >= q - 1e-9:
            break
    return got, cost


def fee_walk(px, sz, q, limit=None):
    got = f = 0.0
    for p, s in zip(px, sz):
        if p <= 0 or s <= 0 or (limit is not None and p > limit):
            continue
        take = min(s, q - got)
        got += take
        f += take * fee(p / 1e4)
        if got >= q - 1e-9:
            break
    return f


def simulate_window(B, T, e, up_won, asset=0, p_true=None, trig_spread_max=None, win_s=900):
    """B: LB_DT rows of this market (any order); T: LT_DT rows (may be empty); e: epoch s; up_won: bool.
    p_true (validation only): callable(local_us array) -> true Up probability, recorded beside the outcome.
    -> list of dict records."""
    t0, t1 = e * 1_000_000, e * 1_000_000 + win_s * 1_000_000
    B = B[(B["l"] >= t0) & (B["l"] < t1)]
    if len(B) == 0:
        return []
    B = B[np.argsort(B["l"], kind="stable")]
    l = B["l"].astype(np.int64)
    valid = (B["b1"] > 0) & (B["k1"] > 0)
    ssum = B["b1"].astype(np.int64) + B["k1"].astype(np.int64)        # 2 * Up mid (raw)
    books = side_books(B)
    if T is not None and len(T):
        T = T[(T["l"] >= t0) & (T["l"] < t1)]
        _, ui = np.unique(T["id"], return_index=True)
        T = T[np.sort(ui)]
        T = T[np.argsort(T["T"], kind="stable")]
    out = []

    def row_at(t_us):
        j = int(np.searchsorted(l, t_us + VIEW_LAG_US, "right")) - 1
        return j

    def side_mid(j, side):
        """mid of side at last valid row <= j."""
        if j < 0:
            return np.nan
        vj = np.flatnonzero(valid[: j + 1])
        if len(vj) == 0:
            return np.nan
        m = ssum[vj[-1]] / 2e4
        return m if side == "up" else 1 - m

    for side in SIDES:
        kp, ks, bp, bs = books[side]
        smid2 = ssum if side == "up" else 20_000 - ssum
        win = bool(up_won) if side == "up" else (not bool(up_won))
        for L in LEVELS:
            gate = True if trig_spread_max is None else ((B["k1"].astype(np.int64) - B["b1"].astype(np.int64)) <= trig_spread_max)
            hit = np.flatnonzero(valid & (smid2 >= 2 * L * 100) & gate)
            if len(hit) == 0:
                continue
            i = int(hit[0])
            t = int(l[i])
            ask = int(kp[i, 0])
            r = dict(asset=asset, epoch=e, side=side, level=L, t=t, min_left=(t1 - t) / 60e6,
                     ask=ask / 1e4, spread=(int(B["k1"][i]) - int(B["b1"][i])) / 1e4, win=int(win),
                     mid=smid2[i] / 2e4)
            if p_true is not None:
                r["ptrue_trig"] = float(p_true(np.array([t]))[0]) if side == "up" else 1 - float(p_true(np.array([t]))[0])
            for x in (5, 30, 120):
                r[f"mid{x}"] = side_mid(row_at(min(t + x * 1_000_000, t1 - 1) - VIEW_LAG_US), side)
            for D in DS:
                tm = t + D * 1000
                j = row_at(tm) if tm < t1 else -1
                jp = row_at(tm + PESS_US) if tm + PESS_US < t1 else -1
                for lim in LIMS:
                    limit = ask + lim
                    for Q in QS:
                        k = f"D{D}_l{lim // 100}_q{Q}"
                        qty = cost = fe = 0.0
                        pess = 0
                        if j >= 0:
                            qty, cost = walk(kp[j], ks[j], Q, limit)
                            fe = fee_walk(kp[j], ks[j], Q, limit)
                            if qty > 0 and jp >= 0:
                                pess = int(walk(kp[jp], ks[jp], Q, limit)[0] >= Q - 1e-9)
                        r[f"{k}_qty"] = qty
                        r[f"{k}_px"] = cost / qty if qty else np.nan
                        r[f"{k}_fee"] = fe
                        r[f"{k}_pnl"] = qty * win - cost - fe          # $ to settlement (E1)
                        r[f"{k}_pess"] = pess
                        if p_true is not None:
                            pt = float(p_true(np.array([tm]))[0])
                            pt = pt if side == "up" else 1 - pt
                            r[f"{k}_epnl"] = qty * pt - cost - fe   # expected $ given the true probability at match
                        if lim == 0:
                            r[f"{k}_e2"] = e2(r, k, kp, ks, bp, bs, l, valid, j, tm, D, t1, qty, cost, fe, win, row_at)
            # maker (descriptive)
            sp = int(B["k1"][i]) - int(B["b1"][i])
            for Q in QS:
                r[f"mk_q{Q}_qty"] = 0.0
                r[f"mk_q{Q}_px"] = np.nan
                r[f"mk_q{Q}_mo5"] = np.nan
                r[f"mk_q{Q}_mo30"] = np.nan
                r[f"mk_q{Q}_pnl"] = 0.0
            r["mk_posted"] = int(sp >= 200)
            if sp >= 200 and T is not None and len(T):
                our = int(bp[i, 0]) + 100
                lo_ms, hi_ms = (t + MAKER_SEND_US) / 1000, (t + MAKER_REST_US) / 1000
                Tm = T[(T["T"] > lo_ms) & (T["T"] <= hi_ms)]
                if side == "up":
                    hitm = Tm[(Tm["buy"] == 0) & (Tm["p"].astype(np.int64) <= our)]
                else:
                    hitm = Tm[(Tm["buy"] == 1) & (Tm["p"].astype(np.int64) >= 10_000 - our)]
                for Q in QS:
                    if len(hitm) == 0:
                        continue
                    cs = np.cumsum(hitm["s"].astype(np.float64))
                    qty = float(min(Q, cs[-1]))
                    tf_us = int(hitm["T"][0]) * 1000 + VIEW_LAG_US
                    px = our / 1e4
                    r[f"mk_q{Q}_qty"] = qty
                    r[f"mk_q{Q}_px"] = px
                    r[f"mk_q{Q}_pnl"] = qty * (win - px)
                    for x in (5, 30):
                        m = side_mid(row_at(min(tf_us + x * 1_000_000, t1 - 1) - VIEW_LAG_US), side)
                        r[f"mk_q{Q}_mo{x}"] = m - px
            out.append(r)
    return out


def e2(r, k, kp, ks, bp, bs, l, valid, j, tm, D, t1, qty, cost, fe, win, row_at):
    """E2 stop P&L ($). No fill -> 0. Stop row: first row after the match whose side best bid <= vwap - 15c."""
    if qty <= 0:
        return 0.0
    vwap_raw = cost / qty * 1e4
    start = int(np.searchsorted(l, tm + VIEW_LAG_US, "right"))
    cand = np.flatnonzero(valid[start:] & (bp[start:, 0] > 0) & (bp[start:, 0] <= vwap_raw - STOP_RAW))
    if len(cand) == 0:
        return qty * win - cost - fe
    s = start + int(cand[0])
    ts = int(l[s]) + D * 1000
    if ts >= t1:
        return qty * win - cost - fe
    m = row_at(ts)
    sold, proceeds = walk(bp[m], bs[m], qty)
    sfee = fee_walk(bp[m], bs[m], qty)
    return proceeds - sfee + (qty - sold) * win - cost - fe

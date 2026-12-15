"""X1 (frozen/X1_plan.json): early-window cross-asset catch-up, single leg and neutral pair, 5m windows.

One day at a time, one hour of pm rows in memory at a time. Output: one CSV row per entry attempt and cell.
Usage: python corners/x1_catchup.py --days 2026-11-14..2026-11-29 --out cache/x1/dev
"""

import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import dsim as d  # noqa: E402
from nex.winners import load as load_winners  # noqa: E402

THETAS = (0.5, 1.0, 1.5)
TWIN = ((10, 60), (60, 180))
BAND = (3500, 6500)
HOLD_MS, LIMIT, MIN_SHOW, STALE_US = 153, 100, 5.0, 2_000_000
REVERSE = False
COLS = ["day", "e", "asset", "theta", "tw", "t", "s", "z", "side", "seen", "fill", "px", "win", "mid30", "o_asset", "o_z", "o_seen", "o_fill", "o_px", "o_win", "o_mid30", "o_mid0"]


def grid(day, rec):
    """Per-second Binance USD-M price known on this box at each second boundary of the day (NaN before the first trade)."""
    t0 = int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp())
    G = np.full((5, 86401), np.nan)
    last = [np.nan] * 5
    for hh in range(24):
        f = rec / day / f"bn-{hh:02d}.bin"
        sec = np.arange(hh * 3600, hh * 3600 + 3601)
        if not f.exists():
            last = [np.nan] * 5
            continue
        bn = np.fromfile(f, d.BN_DT)
        bn = bn[bn["src"] == 1]
        for a in range(5):
            x = bn[bn["a"] == a]
            x = x[np.argsort(x["l"], kind="stable")]
            i = np.searchsorted(x["l"], (t0 + sec) * 1_000_000, "left") - 1
            p = np.where(i >= 0, x["p"][np.maximum(i, 0)] if len(x) else np.nan, last[a])
            G[a, sec] = p
            if len(x):
                last[a] = x["p"][-1]
    return t0, G


class Book:
    """UP top-of-book rows of one market, by local time (l, us) and by exchange time (x, ms)."""

    def __init__(self, r):
        o = np.argsort(r["l"], kind="stable")
        self.l, self.lb, self.lk = r["l"][o], r["b"][o], r["k"][o]
        o = np.argsort(r["x"], kind="stable")
        self.x, self.b, self.k, self.bs, self.ks = r["x"][o], r["b"][o].astype(int), r["k"][o].astype(int), r["bs"][o], r["ks"][o]

    def seen(self, us, up):
        i = np.searchsorted(self.l, us, "right") - 1
        if i < 0 or us - self.l[i] > 60_000_000:
            return 0
        return int(self.lk[i]) if up else (10000 - int(self.lb[i]) if self.lb[i] else 0)

    def at(self, ms, up):
        """(ask, size, mid) of the side's token in the exchange-time book strictly before ms."""
        i = np.searchsorted(self.x, ms, "left") - 1
        if i < 0:
            return 0, 0.0, np.nan
        b, k = self.b[i], self.k[i]
        mid = (b + k) / 2 if b and k else np.nan
        if up:
            return k, float(self.ks[i]), mid
        return (10000 - b if b else 0), float(self.bs[i]), (10000 - mid)


def run_day(day, rec, W, wr):
    t0, G = grid(day, rec)
    n = 0
    for hh in range(24):
        f = rec / day / f"pm-{hh:02d}.bin"
        if not f.exists():
            continue
        pm = np.fromfile(f, d.PM_DT)
        pm = pm[pm["tf"] == 5]
        if not len(pm):
            continue
        lastrow = {a: np.sort(pm["l"][pm["a"] == a]) for a in range(5)}
        for e in range(t0 + hh * 3600, t0 + hh * 3600 + 3600, 300):
            s0 = e - t0
            if s0 < 1860:
                continue
            m = pm[pm["e"] == e]
            books = {a: Book(m[m["a"] == a]) for a in range(5) if (m["a"] == a).any()}
            if len(books) < 5:
                continue
            K = np.nanmean(G[:, s0 - 59 : s0 + 1], axis=1)
            h = np.log(G[:, s0 - 1800 : s0 + 1 : 10])
            sd = np.nanstd(np.diff(h, axis=1), axis=1)
            if not (np.isfinite(K).all() and np.isfinite(sd).all() and (sd > 0).all()):
                continue
            ts = np.arange(10, 181)
            P = G[:, s0 + ts]
            if not np.isfinite(P).all():
                continue
            Z = np.log(P / K[:, None]) / (sd[:, None] * np.sqrt(ts / 10.0)[None, :])
            S = (Z.sum(0)[None, :] - Z) / 4.0 - Z
            for a in range(5):
                for th in THETAS:
                    for lo, hi in TWIN:
                        for j in np.nonzero((np.abs(S[a]) >= th) & (ts >= lo) & (ts < hi if hi < 180 else ts <= hi))[0]:
                            t = int(ts[j])
                            us = (e + t) * 1_000_000
                            i = np.searchsorted(lastrow[a], us, "right") - 1
                            if i < 0 or us - lastrow[a][i] > STALE_US:
                                continue
                            sup = S[a, j] > 0  # direction of the cross signal
                            up = sup != REVERSE  # X1: buy the lagging asset toward the others; X1r (--reverse): the other side
                            seen = books[a].seen(us, up)
                            if not (BAND[0] <= seen <= BAND[1]):
                                continue
                            M = (e + t) * 1000 + HOLD_MS
                            ask, sz, _ = books[a].at(M, up)
                            fill = int(0 < ask <= seen + LIMIT and sz >= MIN_SHOW)
                            w = W.get(f"{d.ASSETS[a]}-updown-5m-{e}")
                            win = "" if w is None else int((w == "UP") == up)
                            mid30 = books[a].at(M + 30000, up)[2] if t + 31 < 300 else np.nan
                            oth = [o for o in range(5) if o != a]
                            o = max(oth, key=lambda o: Z[o, j]) if sup else min(oth, key=lambda o: Z[o, j])
                            oseen = books[o].seen(us, not up)
                            oask, osz, omid0 = books[o].at(M, not up)
                            io = np.searchsorted(lastrow[o], us, "right") - 1
                            ofresh = io >= 0 and us - lastrow[o][io] <= STALE_US
                            ofill = int(ofresh and 0 < oseen and 0 < oask <= oseen + LIMIT and osz >= MIN_SHOW)
                            ow = W.get(f"{d.ASSETS[o]}-updown-5m-{e}")
                            owin = "" if ow is None else int((ow == "UP") == (not up))
                            omid30 = books[o].at(M + 30000, not up)[2] if t + 31 < 300 else np.nan
                            wr.writerow([day, e, d.ASSETS[a], th, f"{lo}-{hi}", t, round(float(S[a, j]), 3), round(float(Z[a, j]), 3), "UP" if up else "DOWN", seen, fill, ask, win,
                                         "" if np.isnan(mid30) else round(float(mid30), 1), d.ASSETS[o], round(float(Z[o, j]), 3), oseen, ofill, oask, owin,
                                         "" if np.isnan(omid30) else round(float(omid30), 1), "" if np.isnan(omid0) else round(float(omid0), 1)])  # fmt: skip
                            n += 1
                            break
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", required=True)
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reverse", action="store_true")
    a = ap.parse_args()
    global REVERSE
    REVERSE = a.reverse
    W = dict(load_winners(Path.home() / "dublin-retest" / "winners.csv"))
    W.update(load_winners(ROOT / "cache" / "winners.csv"))
    d0, d1 = (dt.date.fromisoformat(x) for x in a.days.split(".."))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    day = d0
    while day <= d1:
        ds = day.isoformat()
        if (a.rec / ds).exists() and not (out / f"x1-{ds}.csv").exists():
            with open(out / f"x1-{ds}.tmp", "w", newline="") as f:
                wr = csv.writer(f)
                wr.writerow(COLS)
                n = run_day(ds, a.rec, W, wr)
            (out / f"x1-{ds}.tmp").rename(out / f"x1-{ds}.csv")
            print(ds, n, "rows", flush=True)
        day += dt.timedelta(days=1)


if __name__ == "__main__":
    main()

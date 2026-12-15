"""X3t (frozen/X3t_plan.json): pair trade on the book-against-book dislocation, strict fills on both legs.
Usage: python corners/x3_test.py run --days 2026-12-09..2026-12-15 --out cache/x3t ; python corners/x3_test.py report cache/x3t
"""

import argparse
import contextlib
import csv
import datetime as dt
import glob
import io
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "corners"))
import dsim as d  # noqa: E402
import x3_describe as xd  # noqa: E402
from x1_catchup import HOLD_MS, LIMIT, MIN_SHOW, STALE_US, Book, grid  # noqa: E402

THETAS = (1, 2, 3)
SS = np.arange(10, 291)
COLS = ["day", "e", "pair", "theta", "s", "dis", "cost", "a_side", "a_seen", "a_fill", "a_px", "a_win", "b_seen", "b_fill", "b_px", "b_win",
        "a_m5", "b_m5", "a_m30", "b_m30", "x_s", "a_bid", "b_bid"]  # fmt: skip


def seen_arr(bk, us):
    """UP bid, ask (1e-4) and row age (us) as seen locally at each instant."""
    i = np.searchsorted(bk.l, us, "right") - 1
    v = i >= 0
    j = np.maximum(i, 0)
    return np.where(v, bk.lb[j], 0).astype(float), np.where(v, bk.lk[j], 0).astype(float), np.where(v, us - bk.l[j], 1 << 60)


def bid_at(bk, ms, up):
    i = np.searchsorted(bk.x, ms, "left") - 1
    if i < 0:
        return 0
    return int(bk.b[i]) if up else (10000 - int(bk.k[i]) if bk.k[i] else 0)


def run_day(day, rec, W, coef, wr):
    t0, G = grid(day, rec)
    n = 0
    for hh in range(24):
        f = rec / day / f"pm-{hh:02d}.bin"
        if not f.exists():
            continue
        pm = np.fromfile(f, d.PM_DT)
        pm = pm[pm["tf"] == 5]
        for e in range(t0 + hh * 3600, t0 + hh * 3600 + 3600, 300):
            s0 = e - t0
            if s0 < 1860:
                continue
            m = pm[pm["e"] == e]
            books = {a: Book(m[m["a"] == a]) for a in range(3) if (m["a"] == a).any()}
            if len(books) < 3:
                continue
            K = np.nanmean(G[:3, s0 - 59 : s0 + 1], axis=1)
            sd = np.nanstd(np.diff(np.log(G[:3, s0 - 1800 : s0 + 1 : 10]), axis=1), axis=1)
            with np.errstate(divide="ignore", invalid="ignore"):
                Dz = np.log(G[:3, s0 + SS] / K[:, None]) / (sd[:, None] * np.sqrt((300 - SS) / 10.0)[None, :])
            us = (e + SS) * 1_000_000
            S = {a: seen_arr(books[a], us) for a in range(3)}
            for a, b in xd.PAIRS:
                (ba, ka, ga), (bb, kb, gb) = S[a], S[b]
                ma, mb = (ba + ka) / 2e4, (bb + kb) / 2e4
                ok = (ba > 0) & (ka > 0) & (bb > 0) & (kb > 0) & (ma >= 0.1) & (ma <= 0.9) & (mb >= 0.1) & (mb <= 0.9) & np.isfinite(Dz[a]) & np.isfinite(Dz[b])
                za, zb = xd.ppf(np.clip(ma, 1e-4, 1 - 1e-4)), xd.ppf(np.clip(mb, 1e-4, 1 - 1e-4))
                exp = np.zeros(len(SS))
                inb = np.zeros(len(SS), bool)
                for i, (lo, hi) in enumerate(xd.BUCK):
                    q = (SS >= lo) & (SS < hi)
                    be = coef[(a, b, i)]
                    exp[q] = be[0] + be[1] * Dz[a][q] + be[2] * Dz[b][q]
                    inb |= q
                q = SS >= 271  # after the entry band: last bucket's fit, used for the closing exit only
                be = coef[(a, b, 2)]
                exp[q] = be[0] + be[1] * Dz[a][q] + be[2] * Dz[b][q]
                dens = (np.exp(-(za**2) / 2) + np.exp(-(zb**2) / 2)) / 2 / np.sqrt(2 * np.pi)
                dis = ((za - zb) - exp) * dens * 100
                cost = ((ka - ba) / 2e4 + (kb - bb) / 2e4 + xd.RATE[a] * ma * (1 - ma) + xd.RATE[b] * mb * (1 - mb)) * 100
                ex = np.where(ok & inb & (ga <= STALE_US) & (gb <= STALE_US), np.abs(dis) - cost, -np.inf)
                for th in THETAS:
                    hit = np.nonzero(ex >= th)[0]
                    if not len(hit):
                        continue
                    j = int(hit[0])
                    s = int(SS[j])
                    a_up = dis[j] < 0  # dis > 0: A rich, buy A DOWN and B UP
                    M = (e + s) * 1000 + HOLD_MS
                    row = [day, e, f"{xd.A[a]}-{xd.A[b]}", th, s, round(float(dis[j]), 2), round(float(cost[j]), 2), "UP" if a_up else "DOWN"]
                    extra = []
                    for x, up in ((a, a_up), (b, not a_up)):
                        seen = books[x].seen(int(us[j]), up)
                        ask, sz, _ = books[x].at(M, up)
                        fill = int(0 < seen and 0 < ask <= seen + LIMIT and sz >= MIN_SHOW)
                        w = W.get(f"{d.ASSETS[x]}-updown-5m-{e}")
                        row += [seen, fill, ask, "" if w is None else int((w == "UP") == up)]
                        extra.append([books[x].at(M + h * 1000, up)[2] if s + h + 1 < 300 else np.nan for h in (5, 30)])
                    row += [extra[0][0], extra[1][0], extra[0][1], extra[1][1]]
                    sg = np.sign(dis[j])
                    cl = np.nonzero(ok[j + 1 :] & (dis[j + 1 :] * sg <= 0))[0]
                    if len(cl):
                        j2 = j + 1 + int(cl[0])
                        M2 = (e + int(SS[j2])) * 1000 + HOLD_MS
                        row += [int(SS[j2]), bid_at(books[a], M2, a_up), bid_at(books[b], M2, not a_up)]
                    else:
                        row += ["", "", ""]
                    wr.writerow(row)
                    n += 1
    return n


def report(root):
    import pandas as pd

    from nex.c1_report import boot

    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{root}/x3t-*.csv"))], ignore_index=True)
    x = x[x.a_win.notna() & x.b_win.notna()]
    ia = x.pair.str.split("-").str[0].map({"btc": 0.05}).fillna(0.01)
    ib = x.pair.str.split("-").str[1].map({"btc": 0.05}).fillna(0.01)

    def leg(px, win, rate):
        p = px / 1e4
        return (win - p - rate * p * (1 - p)) * 100

    x["la"], x["lb"] = leg(x.a_px, x.a_win, ia) * x.a_fill, leg(x.b_px, x.b_win, ib) * x.b_fill
    x["net"] = x.la + x.lb
    for h in (5, 30):
        x[f"v{h}"] = ((x[f"a_m{h}"] - x.a_px) / 100 - ia * x.a_px / 1e4 * (1 - x.a_px / 1e4) * 100) + ((x[f"b_m{h}"] - x.b_px) / 100 - ib * x.b_px / 1e4 * (1 - x.b_px / 1e4) * 100)

    def sell(bid, win, rate):
        p = bid / 1e4
        return np.where(bid > 0, (p - rate * p * (1 - p)) * 100, win * 100.0)

    x["exit"] = np.where(x.x_s.notna(), sell(x.a_bid.fillna(0), x.a_win, ia) + sell(x.b_bid.fillna(0), x.b_win, ib), (x.a_win + x.b_win) * 100) - (x.a_px + x.b_px) / 100 - (
        ia * x.a_px / 1e4 * (1 - x.a_px / 1e4) + ib * x.b_px / 1e4 * (1 - x.b_px / 1e4)) * 100  # fmt: skip
    nex = x.e >= xd.NEX_S
    for name, m in (("dev, old engine 12-09..12-13", ~nex & (x.day >= "2026-12-09")), ("NEX 12-14 08:05 onward", nex)):
        g0 = x[m]
        if not len(g0):
            continue
        nd = (g0.e.max() - g0.e.min() + 300) / 86400
        print(f"\n{name} ({nd:.2f} days, {g0.e.nunique()} windows with an entry)")
        print("| pair | theta c | entries | both filled | one leg only (share of pairs with a fill) | pairs a day | net c per pair [90%], settlement | both-filled pairs only | one-leg pairs only | mids 5 s later, both filled | mids 30 s later | sold at the bid when closed, else settlement (both filled) | closed before the end |")
        print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for pair in ("btc-eth", "btc-sol", "eth-sol"):
            for th in THETAS:
                g = g0[(g0.pair == pair) & (g0.theta == th)]
                f = g[(g.a_fill + g.b_fill) > 0]
                if len(f) < 5:
                    continue
                bo, one = f[(f.a_fill + f.b_fill) == 2], f[(f.a_fill + f.b_fill) == 1]

                def ln(v, c):
                    v, c = np.asarray(v, float), np.asarray(c)
                    k = np.isfinite(v)
                    if k.sum() < 5:
                        return "n/a"
                    lo, hi = boot(v[k], c[k])
                    return f"{v[k].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] (n {k.sum()})"

                print(f"| {pair} | {th} | {len(g)} | {len(bo)} | {len(one)} ({len(one) / len(f):.0%}) | {len(f) / nd:.0f} | {ln(f.net, f.e)} | {ln(bo.net, bo.e)} | {ln(one.net, one.e)} | {ln(bo.v5, bo.e)} | {ln(bo.v30, bo.e)} | {ln(bo.exit, bo.e)} | {bo.x_s.notna().mean():.0%} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("run", "report"))
    ap.add_argument("root", nargs="?")
    ap.add_argument("--days")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--panel", default="cache/x3")
    ap.add_argument("--out", default="cache/x3t")
    a = ap.parse_args()
    if a.cmd == "report":
        return report(a.root or a.out)
    from nex.winners import load

    W = dict(load(Path.home() / "dublin-retest" / "winners.csv"))
    W.update(load(ROOT / "cache" / "winners.csv"))
    with contextlib.redirect_stdout(io.StringIO()):
        coef = xd.fit(a.panel)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    d0, d1 = (dt.date.fromisoformat(x) for x in a.days.split(".."))
    day = d0
    while day <= d1:
        ds = day.isoformat()
        if (a.rec / ds).exists() and not (out / f"x3t-{ds}.csv").exists():
            with open(out / f"x3t-{ds}.tmp", "w", newline="") as f:
                wr = csv.writer(f)
                wr.writerow(COLS)
                n = run_day(ds, a.rec, W, coef, wr)
            (out / f"x3t-{ds}.tmp").rename(out / f"x3t-{ds}.csv")
            print(ds, n, "rows", flush=True)
        day += dt.timedelta(days=1)


if __name__ == "__main__":
    main()

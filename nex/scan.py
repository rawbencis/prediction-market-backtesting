"""Legacy vs NEX, one streaming pass per recorded hour file (never a whole day in memory). Read-only.
Writes partial sums per day/hour to OUT (cache/scan/), which `nex/scan_report.py` aggregates by regime.

  lag.csv   per day, hour, minute, asset, tf: pm rows, feed lag (local receipt - exchange ms) p10/p50/p90/p99
  rate.csv  per day, hour, regime, asset, tf, rows-per-second bucket: seconds, mean of the per-second median lag, p90 of it
  book.csv  per day, hour, regime, asset, tf, seconds-left bucket: exchange-time weighted top-of-book statistics
            T_ms (time covered, row gaps capped at GAP_CAP_MS), rows, px_changes (rows where the best bid or ask price
            moved), two_ms / one_ms / none_ms (both sides / one side / no side shown), spread_ms (sum spread(1e-4) x ms on
            two-sided time), bs_ms / ks_ms (touch sizes x ms), life_<bin> (count of best-price runs by duration bin, both sides)
  tr.csv    per day, hour, regime, asset, tf: prints, shares, notional $, fee_rate_bps == 0 count, max fee field,
            empty tx hash count, print lag p50/p90 (local - exchange ms)
Usage: python nex/scan.py --days 2026-12-09..2026-12-15 [--rec ~/shadow-rec] [--out cache/scan]
"""

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d

GAP_CAP_MS = 10_000
LEFT = (0, 30, 60, 120, 300, 900)
LIFE = (10, 30, 100, 300, 1000, 3000, 10000)
RATE = (1, 2, 6, 21, 51, 201)
CUT = [(dt.datetime(2026, 12, 14, 6, 0), "pause"), (dt.datetime(2026, 12, 14, 8, 5), "nex150"),
       (dt.datetime(2026, 12, 18, 15, 0), "pause"), (dt.datetime(2026, 12, 18, 16, 0), "nex100")]  # fmt: skip
CUT_MS = [(int(c.replace(tzinfo=dt.UTC).timestamp() * 1000), n) for c, n in CUT]
REG = np.array(["legacy"] + [n for _, n in CUT_MS])


def regime(x):
    return REG[np.searchsorted(np.array([c for c, _ in CUT_MS]), x, "right")]


def pm_hour(a, day, hh):
    a = a[np.lexsort((a["x"], a["e"], a["tf"], a["a"]))]
    live = (a["x"] > 0) & ~((a["b"] == 0) & (a["k"] == 0))
    f = pd.DataFrame({"a": a["a"], "tf": a["tf"], "e": a["e"].astype(np.int64), "x": a["x"], "b": a["b"].astype(np.int64),
                      "k": a["k"].astype(np.int64), "bs": a["bs"].astype(float), "ks": a["ks"].astype(float),
                      "lag": a["l"] / 1000.0 - a["x"], "live": live})  # fmt: skip
    f["asset"] = np.array(d.ASSETS)[f.a.values]
    f["reg"] = regime(f.x.values)
    # ---- lag per minute
    g = f[f.live].copy()
    g["minute"] = (g.x // 60000) % 60
    q = g.groupby(["asset", "tf", "minute"]).lag
    lag = pd.DataFrame({"n": q.size(), "p10": q.quantile(0.1), "p50": q.median(), "p90": q.quantile(0.9), "p99": q.quantile(0.99)}).round(1).reset_index()
    # ---- lag by message rate (rows in the same exchange second, same market)
    g["sec"] = g.x // 1000
    s = g.groupby(["reg", "asset", "tf", "sec"]).lag.agg(["size", "median"])
    s["rb"] = np.array(RATE)[np.searchsorted(RATE, s["size"].values, "right") - 1]
    r = s.groupby(["reg", "asset", "tf", "rb"])["median"]
    rate = pd.DataFrame({"secs": r.size(), "lag50_mean": r.mean(), "lag50_p90": r.quantile(0.9)}).round(1).reset_index()
    # ---- book dynamics in exchange time
    key = f.a.values.astype(np.int64) * 10**12 + f.tf.values.astype(np.int64) * 10**10 + f.e.values
    same_next = np.r_[key[1:] == key[:-1], False]
    same_prev = np.r_[False, key[1:] == key[:-1]]
    end = (f.e.values + f.tf.values.astype(np.int64) * 60) * 1000
    nx = np.where(same_next, np.r_[f.x.values[1:], 0], end)
    x0 = np.maximum(f.x.values, f.e.values * 1000)
    dtm = np.clip(np.minimum(nx, end) - x0, 0, GAP_CAP_MS).astype(float)
    left = (end - x0) / 1000.0
    f["lb"] = np.array(LEFT)[np.clip(np.searchsorted(LEFT, left, "right") - 1, 0, len(LEFT) - 2)]
    b, k = f.b.values, f.k.values
    two, none = (b > 0) & (k > 0), (b == 0) & (k == 0)
    f["T_ms"] = dtm
    f["two_ms"], f["none_ms"], f["one_ms"] = dtm * two, dtm * none, dtm * (~two & ~none)
    f["spread_ms"] = dtm * two * (k - b)
    f["bs_ms"], f["ks_ms"] = dtm * two * f.bs.values, dtm * two * f.ks.values
    pb, pk = np.r_[0, b[:-1]], np.r_[0, k[:-1]]
    chb, chk = same_prev & (b != pb), same_prev & (k != pk)
    f["px_changes"] = (chb | chk).astype(int)
    f["rows"] = 1
    inwin = (f.x.values >= f.e.values * 1000) & (f.x.values <= end)
    cols = ["T_ms", "rows", "px_changes", "two_ms", "one_ms", "none_ms", "spread_ms", "bs_ms", "ks_ms"]
    book = f[inwin].groupby(["reg", "asset", "tf", "lb"])[cols].sum()
    # best-price run durations (both sides): a run starts at a price change (or the market's first row)
    for side, ch, px in (("b", chb, b), ("k", chk, k)):
        st = np.flatnonzero((ch | ~same_prev) & inwin)
        if not len(st):
            continue
        nxt = np.r_[st[1:], len(key)]
        ok = np.r_[key[st[1:]] == key[st[:-1]], False]  # run ended by a change inside the same market
        dur = (f.x.values[np.minimum(nxt, len(key) - 1)] - f.x.values[st])[ok & (px[st] > 0)]
        grp = f.iloc[st][ok & (px[st] > 0)][["reg", "asset", "tf", "lb"]].copy()
        grp["bin"] = np.searchsorted(LIFE, dur, "right")
        c = grp.groupby(["reg", "asset", "tf", "lb", "bin"]).size().unstack(fill_value=0)
        c.columns = [f"life_{i}" for i in c.columns]
        book = book.add(c.reindex(book.index, fill_value=0), fill_value=0) if any(x.startswith("life_") for x in book.columns) else book.join(c, how="left")
    book = book.fillna(0).round(1).reset_index()
    for t in (lag, rate, book):
        t.insert(0, "hour", hh)
        t.insert(0, "day", day)
    return lag, rate, book


def tr_hour(a, day, hh):
    if not len(a):
        return None
    f = pd.DataFrame({"asset": np.array(d.ASSETS)[a["a"]], "tf": a["tf"], "reg": regime(a["x"]), "sz": a["sz"].astype(float),
                      "usd": a["sz"].astype(float) * a["p"] / 1e4, "fee0": (a["fee"] == 0).astype(int), "fee": a["fee"].astype(int),
                      "tx0": (a["tx"] == b"").astype(int), "lag": a["l"] / 1000.0 - a["x"]})  # fmt: skip
    g = f.groupby(["reg", "asset", "tf"])
    t = pd.DataFrame({"prints": g.size(), "shares": g.sz.sum().round(0), "usd": g.usd.sum().round(0), "fee0": g.fee0.sum(), "fee_max": g.fee.max(),
                      "tx_empty": g.tx0.sum(), "lag50": g.lag.median().round(1), "lag90": g.lag.quantile(0.9).round(1)}).reset_index()  # fmt: skip
    t.insert(0, "hour", hh)
    t.insert(0, "day", day)
    return t


def days(spec):
    a, b = (dt.date.fromisoformat(x) for x in spec.split(".."))
    return [str(a + dt.timedelta(i)) for i in range((b - a).days + 1)]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--days", required=True)
    p.add_argument("--rec", type=Path, default=d.REC)
    p.add_argument("--out", type=Path, default=Path("cache/scan"))
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    now_h = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d/%H")
    for day in days(a.days):
        if (a.out / f"book-{day}.csv").exists() or not (a.rec / day).is_dir():
            continue
        acc = {"lag": [], "rate": [], "book": [], "tr": []}
        for f in sorted((a.rec / day).glob("pm-*.bin")):
            hh = f.stem[-2:]
            if f"{day}/{hh}" >= now_h:  # the hour being written
                continue
            raw = np.fromfile(f, dtype=d.PM_DT)
            for ai in np.unique(raw["a"]):  # one asset at a time: a busy NEX hour does not fit in 700 MB as one frame
                part = raw[raw["a"] == ai]
                if len(part) < 2:
                    continue
                lag, rate, book = pm_hour(part, day, hh)
                acc["lag"].append(lag), acc["rate"].append(rate), acc["book"].append(book)
            del raw
            tf_ = a.rec / day / f"tr-{hh}.bin"
            t = tr_hour(np.fromfile(tf_, dtype=d.TR_DT), day, hh) if tf_.exists() else None
            if t is not None:
                acc["tr"].append(t)
        for k, v in acc.items():
            if v:
                pd.concat(v).to_csv(a.out / f"{k}-{day}.csv", index=False)
        print(day, "done", flush=True)


if __name__ == "__main__":
    main()

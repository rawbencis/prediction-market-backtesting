"""X2 (frozen/X2_plan.json): the chase taker with a BTC hedge of the same window.

join    add the BTC leg to nex/decay_all.py signal files: for every non-BTC signal row, the opposite side on BTC of the
        same window at the entry's own match time (local receipt + 153 ms): ask seen locally at the decision, exchange
        ask / size / mid at the match, and whether that side won.     -> <out>/hx-<day>-<tag>.csv
fit     h* on old-engine rows                                         -> <out>/h.json
report  unhedged / control variate / tradable per cell
Usage: python corners/x2_hedge.py join --sig cache/decay13/sig-2026-12-14.csv --tag d13 --out cache/x2
       python corners/x2_hedge.py fit --out cache/x2 FILE...
       python corners/x2_hedge.py report --out cache/x2 FILE...
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import dsim as d  # noqa: E402
from nex.c1_report import boot  # noqa: E402
from nex.winners import load as load_winners  # noqa: E402

HOLD_MS = 153
NEX_MS = 1797235500000


def hedge_leg(l, lb, lk, x, b, k, bs, ks, lrx, up_entry):
    """BTC leg for one entry: buy DOWN if the entry bought UP, else UP. Arrays: local-time view (l ms, bid, ask) and
    exchange-time view (x ms, bid, ask, sizes). Returns seen ask, ask at match, size, mid at match (1e-4 $; 0 / nan if none)."""
    i = np.searchsorted(l, lrx, "right") - 1
    j = np.searchsorted(x, lrx + HOLD_MS, "left") - 1
    if i < 0 or j < 0 or lrx - l[i] > 2000:
        return 0, 0, 0.0, np.nan
    if up_entry:  # hedge = BTC DOWN: ask = 1 - UP bid
        seen = 10000 - int(lb[i]) if lb[i] else 0
        ask, sz = (10000 - int(b[j]) if b[j] else 0), float(bs[j])
    else:
        seen = int(lk[i])
        ask, sz = int(k[j]), float(ks[j])
    mid = (int(b[j]) + int(k[j])) / 2 if b[j] and k[j] else np.nan
    return seen, ask, sz, (10000 - mid if up_entry else mid)


def join(a):
    W = dict(load_winners(Path.home() / "dublin-retest" / "winners.csv"))
    W.update(load_winners(ROOT / "cache" / "winners.csv"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    s = pd.read_csv(a.sig)
    hx = a.hedge  # "btc" (the plan) or "eth" (added later: ETH as the control leg for BTC entries)
    s = s[((s.asset != "btc") if hx == "btc" else (s.asset == "btc")) & (s.stale == 0) & (s.left >= 30)].copy()
    day = str(s.day.iloc[0])
    s["hh"] = (s.lrx // 3600000) % 24
    res = {}
    for hh, g in s.groupby("hh"):
        f = d.REC / day / f"pm-{int(hh):02d}.bin"
        if not f.exists():
            continue
        pm = np.fromfile(f, d.PM_DT)
        pm = pm[pm["a"] == d.ASSETS.index(hx)]
        for (tf, e), q in g.groupby(["tf", "e"]):
            m = pm[(pm["tf"] == tf) & (pm["e"] == e)]
            if not len(m):
                continue
            o = np.argsort(m["l"], kind="stable")
            l, lb, lk = m["l"][o] // 1000, m["b"][o], m["k"][o]
            o = np.argsort(m["x"], kind="stable")
            x, b, k, bs, ks = m["x"][o], m["b"][o], m["k"][o], m["bs"][o], m["ks"][o]
            w = W.get(f"{hx}-updown-{int(tf)}m-{int(e)}")
            for idx, r in q.iterrows():
                up = int(r.tok) == 0
                seen, ask, sz, mid = hedge_leg(l, lb, lk, x, b, k, bs, ks, int(r.lrx), up)
                hw = np.nan if w is None else float((w == "DOWN") == up)
                j5 = np.searchsorted(x, int(r.lrx) + HOLD_MS + 5000, "left") - 1  # the same leg's mid 5 s after the match (added after the first read)
                m5 = (int(b[j5]) + int(k[j5])) / 2 if j5 >= 0 and b[j5] and k[j5] and int(r.lrx) + HOLD_MS + 5000 < (int(e) + int(tf) * 60) * 1000 else np.nan
                res[idx] = (seen, ask, sz, mid, hw, (10000 - m5 if up else m5))
    h = pd.DataFrame.from_dict(res, orient="index", columns=["h_seen", "h_ask", "h_sz", "h_mid", "h_win", "h_mid5"])
    s = s.join(h, how="inner")
    keep = ["day", "reg", "asset", "tf", "bp", "T", "lrx", "e", "tok", "left", "ex_ask0", "am150", "as150", "win", "at_1000", "at_5000", "at_30000", "h_seen", "h_ask", "h_sz", "h_mid", "h_win", "h_mid5"]
    s[[c for c in keep if c in s.columns]].to_csv(out / f"hx-{day}-{a.tag}.csv", index=False)
    print(day, a.tag, len(s), "rows")


def fills(files, nex):
    x = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    x = x[(x.reg != "pause")]
    x = x[x.lrx >= NEX_MS] if nex else x[x.reg == "legacy"]
    x = x.sort_values("lrx")
    x["k"] = x.groupby(["asset", "tf", "bp", "e"]).cumcount()
    x = x[(x.k < 2) & x.win.notna()].copy()
    a0, am, sz = (pd.to_numeric(x[c], errors="coerce") for c in ("ex_ask0", "am150", "as150"))
    x = x[(a0 >= 1000) & (a0 <= 9000) & (am > 0) & (am <= a0 + 1000) & (am <= 9500) & (sz >= 5)].copy()
    p = pd.to_numeric(x.am150) / 1e4
    x["pe"] = (x.win - p - np.where(x.asset == "btc", 0.05, 0.01) * p * (1 - p)) * 100
    x["hb"] = (x.h_win - x.h_mid / 1e4) * 100  # BTC leg at the mid, no fee
    x["hb5"] = (x.h_win - x.h_mid5 / 1e4) * 100 if "h_mid5" in x.columns else np.nan  # the same leg entered at its mid 5 s later
    q = x.h_ask / 1e4
    x["hfill"] = (x.h_ask > 0) & (x.h_seen > 0) & (x.h_ask <= x.h_seen + 100) & (x.h_sz >= 5)
    x["ht"] = np.where(x.hfill, (x.h_win - q - 0.05 * q * (1 - q)) * 100, 0.0)
    x["hcost"] = np.where(x.hfill, (q - x.h_mid / 1e4 + 0.05 * q * (1 - q)) * 100, np.nan)
    x["cl"] = x.tf.astype(str) + "_" + x.e.astype(str)
    x["grp"] = np.where(x.asset == "eth", "eth", np.where(x.asset == "btc", "btc", "alts"))
    return x[x.hb.notna()]


def fit(a):
    x = fills(a.files, nex=False)
    x = x[x.bp.isin([4, 8])]  # the plan: 4 and 8 bp fills pooled per group
    out = {}
    for g, h in x.groupby("grp"):
        c = np.cov(h.pe, h.hb)
        out[g] = dict(h=round(float(-c[0, 1] / c[1, 1]), 3), n=len(h), corr=round(float(np.corrcoef(h.pe, h.hb)[0, 1]), 3), days=sorted(h.day.unique().tolist()))
    Path(a.out).mkdir(parents=True, exist_ok=True)
    json.dump(out, open(Path(a.out) / "h.json", "w"), indent=1)
    print(json.dumps(out))


def line(v, cl, days):
    lo, hi = boot(v, cl) if len(v) >= 20 else (np.nan, np.nan)
    daily = pd.Series(v).groupby(np.asarray(days)).sum()
    return f"{v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | {v.std():.1f} | {v.mean() / v.std():+.3f}", daily


def report(a):
    H = json.load(open(Path(a.out) / "h.json"))
    x = fills(a.files, nex=not a.legacy)
    if a.from_ms:
        x = x[x.lrx >= a.from_ms]
    if a.to_ms:
        x = x[x.lrx < a.to_ms]
    hours = (x.lrx.max() - x.lrx.min()) / 3.6e6
    print(f"rows {len(x)}, {x.day.min()}..{x.day.max()}, {hours:.1f} hours; h* = { {g: v['h'] for g, v in H.items()} }")
    print("| cell | fills | fills a day | version | h | net c per entry share [90% CI] | sd c | mean / sd per fill | hedge not filled | hedge cost c per hedge share |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    cells = [("ETH 8 bp, 5m+15m", "eth", [8], [5, 15]), ("ETH 6 bp, 5m+15m", "eth", [6], [5, 15]), ("ETH 4 bp, 5m+15m", "eth", [4], [5, 15]),
             ("SOL/XRP/DOGE 8 bp, 5m+15m", "alts", [8], [5, 15]), ("SOL/XRP/DOGE 6 bp, 5m+15m", "alts", [6], [5, 15])]  # fmt: skip
    cells += [("BTC 4 bp, 5m (control leg: ETH)", "btc", [4], [5]), ("BTC 4 bp, 5m+15m (control leg: ETH)", "btc", [4], [5, 15]), ("BTC 8 bp, 5m+15m (control leg: ETH)", "btc", [8], [5, 15])]
    for name, g, bps, tfs in cells:
        if g not in H:
            continue
        f = x[(x.grp == g) & x.bp.isin(bps) & x.tf.isin(tfs)]
        if len(f) < 10:
            print(f"| {name} | {len(f)} | | too few | | | | | | |")
            continue
        hs = H[g]["h"]
        nd = len(f) / hours * 24
        s, _ = line(f.pe.values, f.cl.values, f.day.values)
        print(f"| {name} | {len(f)} | {nd:.0f} | unhedged | 0 | {s} | | |")
        for h in (hs, 1.0, 0.5):
            s, _ = line((f.pe + h * f.hb).values, f.cl.values, f.day.values)
            print(f"| {name} | {len(f)} | {nd:.0f} | control variate | {h} | {s} | | |")
        g5 = f[f.hb5.notna()]
        if len(g5) >= 20:
            c = np.cov(g5.pe, g5.hb5)
            for h, lab in ((hs, "h*"), (round(float(-c[0, 1] / c[1, 1]), 3), "in-sample h")):
                s, _ = line((g5.pe + h * g5.hb5).values, g5.cl.values, g5.day.values)
                print(f"| {name} | {len(g5)} | {nd:.0f} | control variate, BTC leg at its mid 5 s later ({lab}; BTC leg mean {g5.hb5.mean():+.2f}) | {h} | {s} | | |")
        for h in (hs, 1.0, 0.5):
            s, _ = line((f.pe + h * f.ht).values, f.cl.values, f.day.values)
            print(f"| {name} | {len(f)} | {nd:.0f} | tradable | {h} | {s} | {1 - f.hfill.mean():.0%} | {f.hcost.mean():.2f} |")


def c23(a):
    """Control-variate re-read of C23 (taker on the next BTC 5m window before it starts): the control leg is the opposite side of the
    ETH window with the same start, at its mid at the BTC match time, no fee. files: h-fit file first (legacy holdout), then the files to read."""
    from x1_catchup import Book

    W = dict(load_winners(Path.home() / "dublin-retest" / "winners.csv"))
    W.update(load_winners(ROOT / "cache" / "winners.csv"))

    def leg(x):
        x = x.copy()
        x["hh"] = (x.t // 3600000) % 24
        hb = {}
        for (day, hh), g in x.groupby(["day", "hh"]):
            f = d.REC / str(day) / f"pm-{int(hh):02d}.bin"
            if not f.exists():
                continue
            pm = np.fromfile(f, d.PM_DT)
            pm = pm[(pm["a"] == 1) & (pm["tf"] == 5)]
            for e, q in g.groupby("e"):
                m = pm[pm["e"] == e]
                w = W.get(f"eth-updown-5m-{int(e)}")
                if not len(m) or w is None:
                    continue
                bk = Book(m)
                for idx, r in q.iterrows():
                    mid = bk.at(int(r.t) + HOLD_MS, not bool(r.up))[2]
                    if np.isfinite(mid) and 500 <= mid <= 9500:
                        hb[idx] = (float((w == "UP") != bool(r.up)) - mid / 1e4) * 100
        x["hb"] = pd.Series(hb)
        p = x.am / 1e4
        x["pe"] = (x.win - p - 0.05 * p * (1 - p)) * 100
        return x[x.hb.notna() & x.win.notna() & (x.am > 0) & (x.am <= x.seen + 100) & (x.sz >= 5)]

    fit_x = leg(pd.read_csv(a.files[0]))
    hs = {}
    for bp, g in fit_x.groupby("bp"):
        c = np.cov(g.pe, g.hb)
        hs[bp] = round(float(-c[0, 1] / c[1, 1]), 3)
        print(f"fit {a.files[0]} {bp} bp: n {len(g)}, corr {np.corrcoef(g.pe, g.hb)[0, 1]:+.2f}, h {hs[bp]}, ETH leg mean {g.hb.mean():+.2f}")
    print("| file | bp | fills | unhedged c [90%] | sd | with the ETH control leg, h fitted on the first file [90%] | sd | ETH leg mean c |")
    print("|---|---|---|---|---|---|---|---|")
    sets = [(a.files[0], fit_x)] + [(f + " (NEX rows)", leg(pd.read_csv(f)).query("t >= @NEX_MS")) for f in a.files[1:]]
    if len(a.files) > 2:
        sets.append(("pooled " + " + ".join(a.files[1:]), pd.concat([s for _, s in sets[1:]])))
    for f, x in sets:
        for bp, g in x.groupby("bp"):
            if bp not in hs or len(g) < 20:
                continue
            v = (g.pe + hs[bp] * g.hb).values
            lo, hi = boot(g.pe.values, g.e.values)
            lo2, hi2 = boot(v, g.e.values)
            print(f"| {f} | {bp} | {len(g)} | {g.pe.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | {g.pe.std():.1f} | {v.mean():+.2f} [{lo2:+.2f}, {hi2:+.2f}] | {v.std():.1f} | {g.hb.mean():+.2f} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["join", "fit", "report", "c23"])
    ap.add_argument("--sig")
    ap.add_argument("--tag", default="x")
    ap.add_argument("--out", default="cache/x2")
    ap.add_argument("--legacy", action="store_true")
    ap.add_argument("--from-ms", type=float, default=0, help="report: only rows received at or after this ms (R1)")
    ap.add_argument("--to-ms", type=float, default=0, help="report: only rows received before this ms (R1)")
    ap.add_argument("--hedge", default="btc", choices=["btc", "eth"])
    ap.add_argument("files", nargs="*")
    a = ap.parse_args()
    {"join": join, "fit": fit, "report": report, "c23": c23}[a.cmd](a)


if __name__ == "__main__":
    main()

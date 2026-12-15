"""Part 5: per-fill features of BTC 5m maker fills by wallet tier (census act-*.bin joined by transaction to the prints, to the
top-of-book file, to the 5-level depth file ~/feeds-rec/DAY/pmbook-HH.jsonl.gz and to Binance USD-M moves).
One hour at a time; the depth file is streamed (zcat | grep). Read-only.
Usage: python corners/p5_fills.py --day 2026-12-14 --hours 9-23 --out cache/p5
"""

import argparse
import subprocess
from array import array
import sys
from pathlib import Path

import numpy as np
import orjson
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import dsim as d  # noqa: E402
from nex.makers import tiers  # noqa: E402
from nex.takers import ADT, act_frame  # noqa: E402
from nex.winners import load as load_winners  # noqa: E402

FEEDS = Path.home() / "feeds-rec"
HS = (1, 5, 30)


def depth_hour(day, hh):
    """{e: (x ms, bid px [n,5] cents, bid sz, ask px, ask sz)} of the UP token, BTC 5m, from the depth stream."""
    f = FEEDS / day / f"pmbook-{hh:02d}.jsonl.gz"
    if not f.exists():
        return {}
    p = subprocess.Popen(f"zcat {f} | grep -F 'btc-updown-5m-' | grep -F '\"tok\":\"up\"'", shell=True, stdout=subprocess.PIPE, bufsize=1 << 20)
    acc = {}
    for ln in p.stdout:
        try:
            r = orjson.loads(ln)
        except orjson.JSONDecodeError:
            continue
        if "ev" in r or "b" not in r:
            continue
        e = int(r["slug"].rsplit("-", 1)[1])
        xs, vs = acc.setdefault(e, (array("q"), array("f")))
        xs.append(r["x"])
        for side in ("b", "a"):
            lv = r[side][:5]
            vs.extend([q[0] * 100 for q in lv] + [0.0] * (5 - len(lv)))
            vs.extend([q[1] for q in lv] + [0.0] * (5 - len(lv)))
    p.wait()
    out = {}
    for e in list(acc):
        xs, vs = acc.pop(e)
        X = np.frombuffer(xs, dtype=np.int64).copy()
        a = np.frombuffer(vs, dtype=np.float32).reshape(-1, 20).copy()
        o = np.argsort(X, kind="stable")
        X, a = X[o], a[o]
        out[e] = (X, np.rint(a[:, 0:5]), a[:, 5:10], np.rint(a[:, 10:15]), a[:, 15:20])
    return out


def level(dep, x_ms, upx_c, dr):
    """(distance from the touch in cents, size shown at the fill's level, size shown at better levels) in the depth book strictly before x_ms."""
    X, bp, bs, ap, asz = dep
    i = np.searchsorted(X, x_ms, "left") - 1
    if i < 0:
        return np.nan, np.nan, np.nan
    px, sz = (bp[i], bs[i]) if dr > 0 else (ap[i], asz[i])
    if px[0] == 0:
        return np.nan, np.nan, np.nan
    dist = (px[0] - upx_c) if dr > 0 else (upx_c - px[0])
    at = sz[px == upx_c].sum()
    better = sz[(px > upx_c) if dr > 0 else ((px < upx_c) & (px > 0))].sum()
    return float(dist), float(at), float(better)


def level_life(dep, x, upc, dr, sz):
    """Per fill (one window): age of its price level (ms since the level was last absent from its side of the visible book), the size shown
    when it was born, and the maker shares filled at that level since its birth before this fill. nan when the birth was not seen."""
    X, bp, bs, ap, asz = dep
    n = len(x)
    age, born, traded, first = (np.full(n, np.nan) for _ in range(4))
    for c in np.unique(upc):
        for d_ in (1.0, -1.0):
            g = np.nonzero((upc == c) & (dr == d_))[0]
            if not len(g):
                continue
            px, szs = (bp, bs) if d_ > 0 else (ap, asz)
            here = px == c
            present = here.any(1)
            size_at = (szs * here).sum(1)
            full = (px > 0).all(1)  # five levels shown: a price beyond the fifth is not visible
            worst = px[:, 4]
            in_range = ~full | ((c > worst) if d_ > 0 else (c < worst))
            absent = np.nonzero(~present & in_range)[0]
            if not len(absent):
                continue
            i = np.searchsorted(X, x[g], "left") - 1
            j = np.searchsorted(absent, i, "right") - 1
            ok = (i >= 0) & (j >= 0)
            b_idx = np.minimum(absent[np.maximum(j, 0)] + 1, len(X) - 1)
            bx = X[b_idx]
            o = np.argsort(x[g], kind="stable")
            xs, cs = x[g][o], np.concatenate([[0.0], np.cumsum(sz[g][o])])
            before = cs[np.searchsorted(xs, x[g], "left")] - cs[np.searchsorted(xs, bx, "left")]
            age[g] = np.where(ok, x[g] - bx, np.nan)
            born[g] = np.where(ok, size_at[b_idx], np.nan)
            traded[g] = np.where(ok, before, np.nan)
            first[g] = np.where(ok, before <= 0, np.nan)
    return age, born, traded, first


def bn_moves(rec, day, hh):
    """Binance USD-M BTC: per 100 ms last price by exchange time over this hour (plus 10 s either side when on disk); move times at 2 and 4 bp
    over 500 ms (first crossing after at least 1 s without one), with the sign."""
    parts = []
    for dd, h in ((day, hh),):
        f = rec / dd / f"bn-{h:02d}.bin"
        if f.exists():
            b = np.fromfile(f, d.BN_DT)
            parts.append(b[(b["a"] == 0) & (b["src"] == 1)])
    if not parts or not len(parts[0]):
        return {}
    b = np.concatenate(parts)
    b = b[np.argsort(b["T"], kind="stable")]
    t0 = int(b["T"][0]) // 100 * 100
    g = np.arange(t0, int(b["T"][-1]), 100)
    i = np.searchsorted(b["T"], g, "right") - 1
    p = np.log(b["p"][np.maximum(i, 0)].astype(float))
    r = np.zeros(len(g))
    r[5:] = (p[5:] - p[:-5]) * 1e4
    out = {}
    for bp in (2, 4):
        hit = np.nonzero(np.abs(r) >= bp)[0]
        keep, last = [], -10**9
        for j in hit:
            if g[j] - last >= 1000:
                keep.append(j)
            last = g[j]
        keep = np.array(keep, dtype=int)
        out[bp] = (g[keep], np.sign(r[keep]))
    return out


def print_times(f, tr):
    """Millisecond time of each census row: the prints carry no transaction id, so a row is matched to the prints of the same window, UP-equivalent
    price and size whose exchange stamp lies in [census second - 4 s, census second + 1 s) (the census stamp is the settlement second, usually 1-2 s
    after the print). The latest such print is used; exact = all candidates within 100 ms. No print: census second - 1.5 s, exact False."""
    e0 = int(min(tr["e"].min() if len(tr) else f.e.min(), f.e.min()))
    t0 = (e0 - 600) * 1000
    key = lambda e, c, z: (((e.astype(np.int64) - e0) // 300 + 1) * 101 + c) * (1 << 24) + np.rint(z * 100).astype(np.int64) % (1 << 24)  # noqa: E731
    tc = np.where(tr["tok"] == 0, np.rint(tr["p"] / 100.0), 100 - np.rint(tr["p"] / 100.0)).astype(np.int64)
    tk = key(tr["e"], tc, tr["sz"].astype(float))
    o = np.lexsort((tr["x"], tk))
    tk, tx = tk[o], tr["x"][o].astype(np.int64)
    fk = key(f.e.values, np.rint(f.upx.values * 100).astype(np.int64), f.sz.values)
    ts = f.ts.values.astype(np.int64) * 1000
    comp = tk * (1 << 24) + np.clip(tx - t0, 0, (1 << 24) - 1)  # sortable (key, time)
    lo = np.searchsorted(comp, fk * (1 << 24) + np.clip(ts - 4000 - t0, 0, (1 << 24) - 1), "left")
    hi = np.searchsorted(comp, fk * (1 << 24) + np.clip(ts + 1000 - t0, 0, (1 << 24) - 1), "left")
    has = hi > lo
    x = np.where(has, tx[np.maximum(hi - 1, 0)], ts - 1500)
    exact = has & (tx[np.maximum(hi - 1, 0)] - tx[np.minimum(lo, len(tx) - 1)] <= 100)
    return x, exact


def hour(rec, day, hh, W, rank):
    af, pf, tf_ = rec / day / f"act-{hh:02d}.bin", rec / day / f"pm-{hh:02d}.bin", rec / day / f"tr-{hh:02d}.bin"
    if not (af.exists() and pf.exists() and tf_.exists()):
        return None
    raw = np.fromfile(af, ADT)
    raw = raw[(raw["a"] == 0) & (raw["tf"] == 5)]
    f = act_frame(raw)
    f["tx"] = raw["tx"]
    if not len(f):
        return None
    f["dr"] = np.where((f.sd.values == 0) == (f.tok.values == 0), 1.0, -1.0)
    f["upx"] = np.where(f.tok.values == 0, f.p.values, 1 - f.p.values)
    tr = np.fromfile(tf_, d.TR_DT)
    tr = tr[(tr["a"] == 0) & (tr["tf"] == 5)]
    f["x"], f["exact"] = print_times(f, tr)
    # the wallet's whole window (maker and taker rows): gross and net position, and whether the other side filled before this fill
    f = f.sort_values("x").reset_index(drop=True)
    g = f.groupby(["w", "e"])
    f["w_gross"], f["w_net"] = g.sz.transform("sum"), (f.dr * f.sz).groupby([f.w, f.e]).transform("sum")
    f["w_taker_sh"] = (f.sz * f.taker).groupby([f.w, f.e]).transform("sum")
    cum_same = (f.sz.where(f.dr > 0, 0)).groupby([f.w, f.e]).cumsum()
    cum_opp = (f.sz.where(f.dr < 0, 0)).groupby([f.w, f.e]).cumsum()
    f["opp_before"] = np.where(f.dr > 0, cum_opp, cum_same) > 0
    f["opp_any"] = ((f.sz.where(f.dr > 0, 0)).groupby([f.w, f.e]).transform("sum") > 0) & ((f.sz.where(f.dr < 0, 0)).groupby([f.w, f.e]).transform("sum") > 0)
    mk = f[~f.taker].copy()
    pm = np.fromfile(pf, d.PM_DT)
    pm = pm[(pm["a"] == 0) & (pm["tf"] == 5)]
    dep = depth_hour(day, hh)
    mv = bn_moves(rec, day, hh)
    parts = []
    for e, q in mk.groupby("e"):
        m = pm[pm["e"] == e]
        if len(m) < 10:
            continue
        m = m[np.argsort(m["x"], kind="stable")]
        xx, b, k = m["x"].astype(np.int64), m["b"].astype(float), m["k"].astype(float)
        mid = np.where((b > 0) & (k > 0), (b + k) / 2e4, np.nan)
        x = q.x.values
        j = np.searchsorted(xx, x, "left") - 1
        ok = j >= 0
        jj = np.maximum(j, 0)
        o = q[["w", "sz", "upx", "dr", "x", "exact", "w_gross", "w_net", "w_taker_sh", "opp_before", "opp_any", "reg"]].copy()
        o["e"] = e
        o["left"] = e + 300 - x / 1000
        o["mid0"] = np.where(ok, mid[jj], np.nan)
        o["spr"] = np.where(ok, (k[jj] - b[jj]) / 100, np.nan)
        o["d_mid"] = (o.mid0 - o.upx) * o.dr * 100  # cents the fill price is on the maker's side of the mid just before
        end = (e + 300) * 1000
        for h in HS:
            j2 = np.searchsorted(xx, x + h * 1000, "right") - 1
            v = (np.where(j2 >= 0, mid[np.maximum(j2, 0)], np.nan) - o.upx.values) * o.dr.values * 100
            v[x + h * 1000 > min(end, int(xx[-1]))] = np.nan
            o[f"mo{h}"] = v
        w = W.get(f"btc-updown-5m-{e}")
        o["set"] = (((w == "UP") * 1.0 - o.upx) * o.dr * 100) if w else np.nan
        if e in dep:
            lv = [level(dep[e], int(xi), int(round(u * 100)), dr) for xi, u, dr in zip(x, o.upx.values, o.dr.values)]
            lv5 = [level(dep[e], int(xi) - 500, int(round(u * 100)), dr) for xi, u, dr in zip(x, o.upx.values, o.dr.values)]
            o["dist"], o["at"], o["better"] = zip(*lv)
            o["at500"] = [v[1] for v in lv5]
            o["lvl_age"], o["lvl_born"], o["lvl_traded"], o["lvl_first"] = level_life(dep[e], x.astype(np.int64), np.rint(o.upx.values * 100), o.dr.values, o.sz.values)
        else:
            o["dist"] = o["at"] = o["better"] = o["at500"] = np.nan
            o["lvl_age"] = o["lvl_born"] = o["lvl_traded"] = o["lvl_first"] = np.nan
        for bp in (2, 4):
            if bp in mv and len(mv[bp][0]):
                T, sg = mv[bp]
                i0 = np.searchsorted(T, x, "right") - 1
                i1 = i0 + 1
                o[f"since{bp}"] = np.where(i0 >= 0, x - T[np.maximum(i0, 0)], np.nan)
                o[f"last{bp}_adv"] = np.where(i0 >= 0, sg[np.maximum(i0, 0)] * o.dr.values < 0, False)
                o[f"next{bp}"] = np.where(i1 < len(T), T[np.minimum(i1, len(T) - 1)] - x, np.nan)
                o[f"next{bp}_adv"] = np.where(i1 < len(T), sg[np.minimum(i1, len(T) - 1)] * o.dr.values < 0, False)
            else:
                o[f"since{bp}"] = o[f"next{bp}"] = np.nan
                o[f"last{bp}_adv"] = o[f"next{bp}_adv"] = False
        parts.append(o)
    if not parts:
        return None
    out = pd.concat(parts, ignore_index=True)
    r = out.w.map(rank)
    out["tier"] = np.where(r <= 10, "top10", np.where(r <= 100, "mid", "rest"))
    out["rank"] = r
    out.insert(0, "day", day)
    out.insert(1, "hh", hh)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", required=True)
    ap.add_argument("--hours", default="0-23")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", type=Path, default=Path("cache/p5"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    W = load_winners(ROOT / "cache" / "winners.csv")
    W.update(load_winners(Path.home() / "dublin-retest" / "winners.csv"))
    rank = tiers()
    h0, h1 = (int(v) for v in a.hours.split("-"))
    for hh in range(h0, h1 + 1):
        dst = a.out / f"fills-{a.day}-{hh:02d}.csv.gz"
        if dst.exists():
            continue
        x = hour(a.rec, a.day, hh, W, rank)
        if x is None:
            continue
        x.to_csv(dst, index=False, float_format="%.4g")
        print(a.day, hh, len(x), "maker fills", f"exact time {x.exact.mean():.1%}", f"depth joined {x.dist.notna().mean():.1%}", flush=True)


if __name__ == "__main__":
    main()

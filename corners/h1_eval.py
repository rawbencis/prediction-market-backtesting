"""H1 evaluator (frozen/H1_plan.json on research/dublin-1125): fair value and taker grid on the BTC / ETH 1h and 4h up/down series.
Written on 2026-12-15 from the plan and the recorder's code (research/hourly-rec:hourly_rec.py) WITHOUT opening any file under
~/hourly-rec; tested on synthetic data only (tests/test_corners.py). The dev read is one command, on or after 2026-12-16 00:15 UTC:

  ~/shadow-venv/bin/python corners/h1_eval.py --days 2026-11-25..2026-12-15 --out cache/h1 > cache/h1_dev.txt

Start date D = 2026-11-25 (first UTC day with >= 23 hour files from both recorders): dev = window starts in [11-25, 12-16),
holdout = [12-16, 12-30), read once after 2026-12-30 00:15 UTC with --cells frozen/H1_cells.json (no fitting).
Files: HOURLY/DAY/pm-HH.bin (shadow_rec PM layout), HOURLY/DAY/resolutions.jsonl, FEEDS/DAY/{chainlink,twap60}-HH.jsonl.gz.
"""

import argparse
import datetime as dt
import gzip
import json
import re
import sys
import zlib
from pathlib import Path
from statistics import NormalDist

import numpy as np
import orjson

PM_DT = np.dtype([("l", "<i8"), ("x", "<i8"), ("a", "u1"), ("tf", "u1"), ("e", "<u4"), ("b", "<u2"), ("k", "<u2"), ("bs", "<f4"), ("ks", "<f4")])
ASSETS = ("btc", "eth")
HS = (5, 15, 60)  # sigma half-lives, minutes
KS = np.round(np.arange(0.5, 2.0001, 0.05), 2)
THETAS = (2, 3, 5, 8)
TAUS = ((60, 600), (600, 1800), (1800, 3600), (3600, 14400))
DELAY_MS, SIZE, FEE = 190, 5.0, 0.01
STALE_S = 10  # a reference price older than this is not used (the plan's tolerance for a reference gap)
_Z = np.linspace(-9, 9, 36001)
_PHI = np.array([NormalDist().cdf(z) for z in _Z])


def _cdf(z):
    """Normal cdf by linear interpolation on a 0.0005 grid (error below 4e-8)."""
    return np.interp(np.clip(z, -9, 9), _Z, _PHI)


def day_list(spec):
    a, b = (dt.date.fromisoformat(x) for x in spec.split(".."))
    return [(a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def gz_lines(f, bad):
    """Lines of an hourly recorder file. feeds_rec opens it in append mode, so every restart starts a new gzip member; after an unclean stop the
    member before it has no end marker and gzip.open fails there (zlib.error: invalid block type), losing the rest of the hour. Each member starts
    with the same header, which holds the file name, so the file is cut at those and each member is read for what it has."""
    raw = f.read_bytes()
    at = [m.start() for m in re.finditer(rb"\x1f\x8b\x08\x08.{6}" + re.escape(f.name[:-3].encode()) + rb"\x00", raw, re.S)]
    if not at or at[0]:
        at = [0] + at
    for a, b in zip(at, at[1:] + [len(raw)]):
        d = zlib.decompressobj(31)
        try:
            out = d.decompress(raw[a:b])
        except zlib.error:
            bad["broken"] = bad.get("broken", 0) + 1
            continue
        if not d.eof and b < len(raw):
            bad["cut"] = bad.get("cut", 0) + 1
        yield from out.split(b"\n")


def feed_seconds(feeds, kind, day0, n_days, bad=None):
    """Per asset: value of the stream by stamp second (nan = no row) and its receive time (s), over n_days from day0 00:00 UTC, plus 5 h after."""
    t0 = int(dt.datetime.fromisoformat(day0).replace(tzinfo=dt.timezone.utc).timestamp())
    n = n_days * 86400 + 5 * 3600
    v = {a: np.full(n, np.nan) for a in ASSETS}
    r = {a: np.full(n, np.nan) for a in ASSETS}
    bad = {} if bad is None else bad
    for i in range(n_days + 1):
        dd = (dt.date.fromisoformat(day0) + dt.timedelta(days=i)).isoformat()
        for hh in range(24):
            f = feeds / dd / f"{kind}-{hh:02d}.jsonl.gz"
            if not f.exists():
                continue
            for ln in gz_lines(f, bad):
                try:
                    j = orjson.loads(ln)
                    a = j.get("s")
                    if a not in v:
                        continue
                    s = j["x"] // 1000 - t0
                    if 0 <= s < n and np.isnan(v[a][s]):
                        v[a][s], r[a][s] = j["v"], j["r"] / 1e9
                except (ValueError, KeyError, TypeError, AttributeError):  # the last line of a cut member, or a row without a stamp or value
                    if ln:
                        bad["lines"] = bad.get("lines", 0) + 1
    return t0, v, r


def known(v, r, t0):
    """What the box knows at each whole second t: the last stream value received by t (forward filled by receive time; stamps are 1 s apart and
    arrive about 1.5 s late, so this is the value stamped about 2 s earlier)."""
    n = len(v)
    out = np.full(n, np.nan)
    ok = np.isfinite(v)
    arr = np.ceil(r[ok] - t0).astype(int)  # first whole second at which the row is known
    idx = np.nonzero(ok)[0]
    m = (arr >= 0) & (arr < n)
    last = np.full(n, -1)
    np.maximum.at(last, arr[m], idx[m])
    last = np.maximum.accumulate(last)
    g = last >= 0
    out[g] = v[last[g]]
    return out, last


def ewma_sigma2(p, half_min):
    """EWMA of squared 1 s log returns of the known price path. A second without a fresh price (nan) contributes nothing, and so does the first
    return after it (it spans the gap); the value is nan there, so that an outage neither decays sigma to zero nor counts in the 5% floor."""
    lr = np.diff(np.log(p), prepend=np.nan)
    lam = 0.5 ** (1.0 / (half_min * 60.0))
    out = np.full(len(p), np.nan)
    s = np.nan
    for i, x in enumerate(lr):
        if np.isfinite(x):
            s = x * x if not np.isfinite(s) else lam * s + (1 - lam) * x * x
            out[i] = s
    return out


def fv_up(P, S0, sig2, tau, k, known_mean=None):
    """P(TWAP60(end) >= S0) under the plan's model. tau >= 60: v = k sig2 (tau - 40). tau < 60: the elapsed part of the average is known."""
    P, sig2, tau = np.asarray(P, float), np.asarray(sig2, float), np.asarray(tau, float)
    out = np.full(P.shape, np.nan)
    hi = tau >= 60
    v = np.maximum(k * sig2 * (tau - 40.0), 1e-18)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[hi] = _cdf(((np.log(P / S0) - v / 2) / np.sqrt(v))[hi]) if hi.any() else out[hi]
        lo = ~hi & (tau > 0)
        if lo.any() and known_mean is not None:
            F = (60.0 * S0 - (60.0 - tau) * np.asarray(known_mean, float)) / tau
            v2 = np.maximum(k * sig2 * tau / 3.0, 1e-18)
            z = np.where(F > 0, (np.log(P / np.where(F > 0, F, 1.0)) - v2 / 2) / np.sqrt(v2), np.inf)
            out[lo] = _cdf(np.clip(z, -40, 40)[lo])
    return out


def load_windows(hourly, days):
    wins = {}
    for dd in days + [(dt.date.fromisoformat(days[-1]) + dt.timedelta(days=1)).isoformat()]:
        f = hourly / dd / "resolutions.jsonl"
        if not f.exists():
            continue
        for ln in open(f):
            try:
                j = json.loads(ln)
                op = j["outcomePrices"]
                op = json.loads(op) if isinstance(op, str) else op
                up = float(op[0]) > 0.5
                wins[(j["asset"], int(j["tf"]), int(j["epoch"]))] = dict(up=up, ptb=float(j["priceToBeat"]), fin=float(j["finalPrice"]))
            except (KeyError, ValueError, TypeError, IndexError):
                continue
    return wins


_PM_CACHE = {}


def pm_window(hourly, ai, tf, e):
    """Rows of one window from the hour files that can hold them (written by local time, from 10 min before the start to 5 min after the end)."""
    parts = []
    for h in range((e - 600) // 3600, (e + tf * 60 + 300) // 3600 + 1):
        t = dt.datetime.fromtimestamp(h * 3600, dt.timezone.utc)
        f = hourly / t.strftime("%Y-%m-%d") / f"pm-{t.hour:02d}.bin"
        if f not in _PM_CACHE:
            if len(_PM_CACHE) >= 8:
                _PM_CACHE.pop(next(iter(_PM_CACHE)))
            _PM_CACHE[f] = np.fromfile(f, PM_DT) if f.exists() and f.stat().st_size else np.zeros(0, PM_DT)
        m = _PM_CACHE[f]
        parts.append(m[(m["a"] == ai) & (m["tf"] == tf) & (m["e"] == e)])
    return np.concatenate(parts) if parts else np.zeros(0, PM_DT)


def evaluate(hourly, feeds, days, cells=None, log=print):
    """Returns (samples for the log-loss fit, entries per (H, k) lazily computed by entries()). Everything per window, 1 s grid."""
    bad = {}
    t0, cv, cr = feed_seconds(feeds, "chainlink", days[0], len(days), bad)
    _, tv, tr_ = feed_seconds(feeds, "twap60", days[0], len(days), bad)
    wins = load_windows(hourly, days)
    d0 = t0
    d1 = t0 + len(days) * 86400
    P, sig2 = {}, {}
    for a in ASSETS:
        P[a], last = known(cv[a], cr[a], t0)
        P[a][np.arange(len(last)) - last > STALE_S] = np.nan  # no fair value, and no return for sigma, from a price that has stopped updating
        for H in HS:
            sig2[(a, H)] = ewma_sigma2(P[a], H)
    floor = {(a, H): np.nanpercentile(sig2[(a, H)], 5) if np.isfinite(sig2[(a, H)]).any() else np.nan for a in ASSETS for H in HS}
    out, excl = [], dict(no_strike=0, strike_mismatch=0, final_mismatch=0, ref_gap=0, no_book=0, outside=0)
    for (asset, tf, e), w in sorted(wins.items()):
        if not d0 <= e < d1:
            excl["outside"] += 1
            continue
        ai, s0, s1 = ASSETS.index(asset), e - t0, e - t0 + tf * 60
        if s1 + 5 >= len(tv[asset]) or s0 < 3600:
            excl["outside"] += 1
            continue
        S0, fin = tv[asset][s0], tv[asset][s1]
        if not np.isfinite(S0):
            excl["no_strike"] += 1
            continue
        if abs(S0 / w["ptb"] - 1) > 1e-9:
            excl["strike_mismatch"] += 1
        if np.isfinite(fin) and abs(fin / w["fin"] - 1) > 1e-9:
            excl["final_mismatch"] += 1
        gap = lambda lo, hi: (np.diff(np.nonzero(np.isfinite(tv[asset][lo:hi]))[0], prepend=0, append=hi - lo).max() if hi > lo else 0)  # noqa: E731
        if gap(s1 - 120, s1 + 1) > 10 or gap(s0 - 10, s0 + 11) > 10:
            excl["ref_gap"] += 1
            continue
        out.append(dict(asset=asset, tf=tf, e=e, ai=ai, up=w["up"], S0=S0, s0=s0, s1=s1, strike_known=np.ceil(tr_[asset][s0] - t0)))
    fresh = {a: round(float(np.isfinite(P[a][: len(days) * 86400]).mean()), 3) for a in ASSETS}
    log(f"feed files: members cut short by a recorder stop {bad.get('cut', 0)}, unreadable members {bad.get('broken', 0)}, unreadable lines {bad.get('lines', 0)}")
    log(f"share of seconds with a chainlink price at most {STALE_S} s old: {fresh}")
    log(f"windows resolved {len(wins)}, usable {len(out)}, excluded {excl}")
    return dict(t0=t0, P=P, sig2=sig2, floor=floor, wins=out, cv=cv, excl=excl, hourly=hourly)


def window_fv(ev, w, H, k):
    a, s0, s1 = w["asset"], w["s0"], w["s1"]
    s = np.arange(s0, s1)
    tau = (s1 - s).astype(float)
    sg = np.maximum(ev["sig2"][(a, H)][s], ev["floor"][(a, H)])
    fv = fv_up(ev["P"][a][s], w["S0"], sg, tau, k)
    fv[s < w["strike_known"]] = np.nan
    return s, tau, fv


def fit(ev, log=print):
    """H and k by minimum log-loss of FV_up against the outcome, one sample a minute per window (tau >= 60)."""
    best = None
    for H in HS:
        lps, base, ys = [], [], []
        for w in ev["wins"]:
            a, s0, s1 = w["asset"], w["s0"], w["s1"]
            s = np.arange(max(s0, int(w["strike_known"])) // 60 * 60 + 60, s1 - 59, 60)
            s = s[(s - s0) % 60 == 0] if (s0 % 60 == 0) else s
            P = ev["P"][a][s]
            sg = np.maximum(ev["sig2"][(a, H)][s], ev["floor"][(a, H)])
            ok = np.isfinite(P) & np.isfinite(sg)
            lps.append(np.log(P[ok] / w["S0"])), base.append(sg[ok] * (s1 - s[ok] - 40.0)), ys.append(np.full(ok.sum(), float(w["up"])))
        if not ys or not sum(len(y) for y in ys):
            continue
        lp, bs, y = np.concatenate(lps), np.concatenate(base), np.concatenate(ys)
        for k in KS:
            v = np.maximum(k * bs, 1e-18)
            f = np.clip(_cdf((lp - v / 2) / np.sqrt(v)), 1e-4, 1 - 1e-4)
            ll = float(-(y * np.log(f) + (1 - y) * np.log(1 - f)).mean())
            if best is None or ll < best[0]:
                best = (ll, H, float(k), len(y))
    if best:
        log(f"fit: half-life {best[1]} min, k {best[2]}, log-loss {best[0]:.4f} on {best[3]} minute samples (0.6931 = coin)")
    return best


def entries(ev, H, k):
    rows = []
    for w in ev["wins"]:
        s, tau, fv = window_fv(ev, w, H, k)
        m = pm_window(ev["hourly"], w["ai"], w["tf"], w["e"])
        if len(m) < 10:
            ev["excl"]["no_book"] += 1
            continue
        m = m[np.argsort(m["l"], kind="stable")]
        l_us = (ev["t0"] + s).astype(np.int64) * 1_000_000
        i = np.searchsorted(m["l"], l_us, "right") - 1
        j = np.searchsorted(m["l"], l_us + DELAY_MS * 1000, "right") - 1
        ok = i >= 0
        b, kk = np.where(ok, m["b"][np.maximum(i, 0)], 0) / 1e4, np.where(ok, m["k"][np.maximum(i, 0)], 0) / 1e4
        drop = ok & (b == 0) & (kk == 0)
        if drop[(tau >= 60)].any():  # the plan: a recorder drop in the decision interval excludes the window (counted)
            ev["excl"]["book_drop"] = ev["excl"].get("book_drop", 0) + 1
            continue
        b2, k2 = m["b"][np.maximum(j, 0)] / 1e4, m["k"][np.maximum(j, 0)] / 1e4
        bs2, ks2 = m["bs"][np.maximum(j, 0)], m["ks"][np.maximum(j, 0)]
        for tok, edge, px, sz in (("up", fv - kk, k2, ks2), ("down", (1 - fv) - (1 - b), 1 - b2, bs2)):
            live = ok & ~drop & np.isfinite(edge) & (kk > 0) & (b > 0)
            for th in THETAS:
                for lo, hi in TAUS:
                    if lo >= w["tf"] * 60:
                        continue
                    hit = np.nonzero(live & (edge * 100 >= th) & (tau >= lo) & (tau < hi))[0]
                    if not len(hit):
                        continue
                    q = hit[0]
                    p = float(px[q])
                    filled = 0 < p < 1 and sz[q] >= SIZE
                    win = float(w["up"] == (tok == "up"))
                    rows.append(dict(asset=w["asset"], tf=w["tf"], e=w["e"], tok=tok, theta=th, tau_lo=lo, tau_hi=hi, tau=float(tau[q]), fv=float(fv[q]), px=p,
                                     filled=int(filled), win=win, edge=100 * (win - p) - 100 * FEE * p * (1 - p) if filled else np.nan))  # fmt: skip
    return rows


def table(rows, log=print, draws=2000, seed=7):
    import pandas as pd

    x = pd.DataFrame(rows)
    if not len(x):
        log("no entries")
        return []
    rng = np.random.default_rng(seed)
    log("| asset | series | theta c | tau s | entries | fills | windows | edge_net c | SE | edge/SE | 90% interval | selected (edge >= +1c and edge/SE >= 2) |")
    log("|---|---|---|---|---|---|---|---|---|---|---|---|")
    sel = []
    for (a, tf, th, lo, hi), g in x.groupby(["asset", "tf", "theta", "tau_lo", "tau_hi"]):
        f = g[g.filled == 1]
        if len(f) < 2:
            log(f"| {a} | {tf // 60}h | {th} | {lo}-{hi} | {len(g)} | {len(f)} | | | | | | |")
            continue
        s = f.groupby("e").edge.agg(["sum", "size"])
        idx = rng.integers(0, len(s), (draws, len(s)))
        bm = s["sum"].values[idx].sum(1) / s["size"].values[idx].sum(1)
        mean, se = f.edge.mean(), bm.std()
        ok = mean >= 1.0 and se > 0 and mean / se >= 2
        if ok:
            sel.append(dict(asset=a, tf=int(tf), theta=int(th), tau=[int(lo), int(hi)], edge=round(float(mean), 3), se=round(float(se), 3), fills=int(len(f))))
        log(f"| {a} | {tf // 60}h | {th} | {lo}-{hi} | {len(g)} | {len(f)} | {len(s)} | {mean:+.2f} | {se:.2f} | {mean / se if se > 0 else float('nan'):+.2f} | [{np.percentile(bm, 5):+.2f}, {np.percentile(bm, 95):+.2f}] | {'YES' if ok else ''} |")
    sel = sorted(sel, key=lambda c: -c["edge"] / c["se"])[:3]
    return sel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", required=True)
    ap.add_argument("--hourly", type=Path, default=Path.home() / "hourly-rec")
    ap.add_argument("--feeds", type=Path, default=Path.home() / "feeds-rec")
    ap.add_argument("--out", type=Path, default=Path("cache/h1"))
    ap.add_argument("--cells", help="holdout mode: frozen/H1_cells.json (uses its half-life and k; no fitting, no selection)")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    days = day_list(a.days)
    ev = evaluate(a.hourly, a.feeds, days)
    if a.cells:
        c = json.load(open(a.cells))
        H, k = c["half_life_min"], c["k"]
        print(f"holdout read with frozen half-life {H} min, k {k}; bar: edge_net >= +1.0c, 90% low > 0, >= 100 fills, frozen cells only: {c['cells']}")
    else:
        best = fit(ev)
        if best is None:
            sys.exit("no usable window")
        _, H, k, _ = best
    rows = entries(ev, H, k)
    sel = table(rows)
    print(f"exclusions after the book read: {ev['excl']}")
    if not a.cells:
        json.dump(dict(half_life_min=H, k=k, cells=sel, note="candidate cells from the dev read; the operator commits this as frozen/H1_cells.json before 2026-12-16 holdout data is read"),
                  open(a.out / "H1_cells_candidate.json", "w"), indent=1)  # fmt: skip
        print(f"cells selected: {len(sel)} (64 cells in the grid; about {64 * 0.023:.1f} expected by chance at edge/SE >= 2). Written to {a.out}/H1_cells_candidate.json")
        if not sel:
            print("H1 closes on dev: no cell with edge/SE >= 2 and edge >= +1c.")


if __name__ == "__main__":
    main()

"""B1 (and the inputs of C1): quote survival after a Binance USD-M move, all assets x 5m/15m x 2/4/8 bp, hour by hour.
Extends nex/quote_decay.py (copied logic, that file is not edited). One hour of pm / tr / bn rows in memory at a time.

Signal: asset's Binance USD-M aggTrade completes a >= BP bp move vs the last price at or before T - 500 ms, 2 s debounce
per threshold. Favoured token: UP after an up-move, DOWN after a down-move. Kept: seen ask (book received on this box
at signal receipt) 10-90c, >= 5 s left.
Per signal -> cache/decay/sig-<day>.csv:
  al_<d>     favoured ask <= seen ask in the EXCHANGE-time book at Binance trade time T + d ms (d = 0 .. 500)
  own150/own100  the same at the earliest match time of an order from this box: local receipt + 3 ms + 150 / 100 ms,
             with limit seen ask + 1c and >= 5 shares shown (the brief's taker fill model); px150/px100 = ask paid
  pull_ms    exchange ms from T until the favoured ask first rises above the seen ask (blank: not within 5 s)
  take_dt    first print by a taker at <= seen ask on that token with print time >= T - 50: print time - pull time
  askF / ownF150 / pxF150  (C4) the same fill test when the decision book is the exchange-time book 20 ms before the
             decision (a fresh REST snapshot) instead of the stream as received
  ex_ask0    exchange-time ask at T (blank if none); stale = 1 if this box got no pm row of that asset in the 2 s before
  feedlag    local receipt - exchange ms of the last book row this box had for that market at the decision (the age of
             the stream; >= 2000 = the brief's "local book older than 2 s")
  win        1 if the favoured token won (from cache/winners.csv), blank if unknown
Lead-lag -> cache/decay/ll-<day>.csv: mean favoured-token mid (exchange time) at T + off, off = -1000..1000 step 10 ms,
  as sums per regime/asset/tf/bp, signals with a two-sided book over the whole span only.
Usage: python nex/decay_all.py --days 2026-12-09..2026-12-15 [--rec ~/shadow-rec] [--out cache/decay] [--winners cache/winners.csv]
"""

import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.scan import days, regime
from nex.winners import load as load_winners

BPS = (2, 4, 8)
XD = (0, 25, 50, 75, 100, 150, 200, 250, 300, 400, 500)
OFFS = np.arange(-1000, 1001, 10)
SEND_MS, MIN_SHOW = 3, 5.0
SIG_ASSET = ""
SIG_SRC = "1"  # C24: "both" = whichever Binance feed is received first
TL = (110, 160, 210, 260, 310, 360, 460, 560, 1000, 2000, 5000, 10000, 30000)  # C8L, C13: exchange ask at Binance trade time + X
COLS = (["day", "reg", "asset", "tf", "bp", "T", "lrx", "e", "tok", "left", "ask", "ex_ask0", "stale", "feedlag", "bn_lag"]
        + [f"al_{x}" for x in XD] + ["own150", "px150", "own100", "px100", "am150", "as150", "am100", "as100", "askF", "ownF150", "pxF150", "pull_ms", "take_dt", "win"]
        + [f"at_{x}" for x in TL] + [f"st_{x}" for x in TL])  # fmt: skip


def signals(T, p, L, bp):
    j = np.searchsorted(T, T - 500, "right") - 1
    r = np.where(j >= 0, (p / p[np.maximum(j, 0)] - 1) * 1e4, 0.0)
    out, last = [], -(10**15)
    for i in np.flatnonzero(np.abs(r) >= bp):
        if T[i] - last >= 2000:
            out.append((int(T[i]), float(L[i]), 1 if r[i] > 0 else -1))
            last = T[i]
    return out


def tok_ask(b, k, ks, bs, tok):
    """(ask 1e-4, size) of token tok from UP bid/ask rows; 0 if none."""
    if tok == 0:
        return int(k), float(ks)
    return (10000 - int(b) if b else 0), float(bs)


def hour(day, hh, rec, W, ll):
    pmf, trf, bnf = (rec / day / f"{k}-{hh}.bin" for k in ("pm", "tr", "bn"))
    if not (pmf.exists() and bnf.exists()):
        return []
    pm, bn = np.fromfile(pmf, d.PM_DT), np.fromfile(bnf, d.BN_DT)
    tr = np.fromfile(trf, d.TR_DT) if trf.exists() else np.zeros(0, d.TR_DT)
    rows = []
    for ai, asset in enumerate(d.ASSETS):
        if SIG_ASSET and asset == SIG_ASSET:
            continue
        f = bn[(bn["src"] == 1) & (bn["a"] == (d.ASSETS.index(SIG_ASSET) if SIG_ASSET else ai))]  # C12: another asset's Binance trades as the trigger
        f = f[np.argsort(f["T"], kind="stable")]
        if not len(f):
            continue
        T, p, L = f["T"].astype(np.int64), f["p"], f["l"] / 1000.0
        sig = {bp: signals(T, p, L, bp) for bp in BPS}
        if SIG_SRC == "both":
            f0 = bn[(bn["src"] == 0) & (bn["a"] == (d.ASSETS.index(SIG_ASSET) if SIG_ASSET else ai))]
            f0 = f0[np.argsort(f0["T"], kind="stable")]
            if len(f0):
                for bp in BPS:
                    mg, last = [], -(10**15)
                    for sg_ in sorted(sig[bp] + signals(f0["T"].astype(np.int64), f0["p"], f0["l"] / 1000.0, bp), key=lambda z: z[1]):
                        if sg_[1] - last >= 2000:
                            mg.append(sg_)
                            last = sg_[1]
                    sig[bp] = mg
        pa = pm[pm["a"] == ai]
        al_all = np.sort(pa["l"]) / 1000.0  # any pm row of the asset, local ms: stall detector
        for tf in (5, 15):
            pt = pa[pa["tf"] == tf]
            tt = tr[(tr["a"] == ai) & (tr["tf"] == tf)]
            mk = {}
            for e in np.unique(pt["e"]):
                m = pt[pt["e"] == e]  # file order = local receipt order
                ox = np.argsort(m["x"], kind="stable")
                t = tt[tt["e"] == e]
                mk[int(e)] = (m, m["l"] / 1000.0, m[ox], m["x"][ox].astype(np.int64), t[np.argsort(t["x"], kind="stable")])
            for bp in BPS:
                for Ts, lrx, sgn in sig[bp]:
                    e = int(lrx // 1000) // (tf * 60) * (tf * 60)
                    left = e + tf * 60 - lrx / 1000
                    if e not in mk or left < 5:
                        continue
                    m, ml, mx, xx, t = mk[e]
                    tok = 0 if sgn > 0 else 1
                    i = int(np.searchsorted(ml, lrx, "right")) - 1
                    if i < 0 or (m["b"][i] == 0 and m["k"][i] == 0):
                        continue
                    a0, _ = tok_ask(m["b"][i], m["k"][i], m["ks"][i], m["bs"][i], tok)
                    if not 1000 <= a0 <= 9000:
                        continue
                    ia = int(np.searchsorted(al_all, lrx, "right")) - 1
                    stale = int(ia < 0 or lrx - al_all[ia] > 2000)

                    def xa(tm, mx=mx, xx=xx, tok=tok):
                        j = int(np.searchsorted(xx, tm, "right")) - 1
                        if j < 0 or (mx["b"][j] == 0 and mx["k"][j] == 0):
                            return 0, 0.0
                        return tok_ask(mx["b"][j], mx["k"][j], mx["ks"][j], mx["bs"][j], tok)

                    r = dict(day=day, reg=str(regime(np.array([Ts]))[0]), asset=asset, tf=tf, bp=bp, T=Ts, lrx=round(lrx, 1), e=e, tok=tok,
                             left=round(left, 1), ask=a0, stale=stale, feedlag=round(float(ml[i]) - float(m["x"][i]), 0), bn_lag=round(lrx - Ts, 1))  # fmt: skip
                    r["ex_ask0"] = xa(Ts)[0] or ""
                    for x in XD:
                        a, _ = xa(Ts + x)
                        r[f"al_{x}"] = int(0 < a <= a0)
                    for hold in (150, 100):
                        a, s = xa(lrx + SEND_MS + hold)
                        ok = 0 < a <= a0 + 100 and s >= MIN_SHOW
                        r[f"own{hold}"], r[f"px{hold}"] = int(ok), (a if ok else "")
                    for hold in (150, 100):  # C8: the exchange's top ask at our match time whatever it is, and its size
                        a, sz_ = xa(lrx + SEND_MS + hold)
                        r[f"am{hold}"], r[f"as{hold}"] = (a or ""), round(sz_, 2)
                    for x in TL:  # C8L
                        a, sz_ = xa(Ts + x)
                        r[f"at_{x}"], r[f"st_{x}"] = (a or ""), round(sz_, 2)
                    aF, _ = xa(lrx - 20)  # C4: decision book = a snapshot 20 ms old instead of the stream as received
                    r["askF"] = aF or ""
                    a, s = xa(lrx + SEND_MS + 150)
                    ok = 1000 <= aF <= 9000 and 0 < a <= aF + 100 and s >= MIN_SHOW
                    r["ownF150"], r["pxF150"] = int(ok), (a if ok else "")
                    j0 = int(np.searchsorted(xx, Ts, "left"))
                    j1 = int(np.searchsorted(xx, Ts + 5000, "right"))
                    seg = mx[j0:j1]
                    if tok == 0:
                        up = (seg["k"].astype(np.int64) > a0) | ((seg["k"] == 0) & (seg["b"] > 0))
                    else:
                        up = ((seg["b"] > 0) & (10000 - seg["b"].astype(np.int64) > a0)) | ((seg["b"] == 0) & (seg["k"] > 0))
                    kk = np.flatnonzero(up)
                    pull = int(xx[j0 + kk[0]] - Ts) if len(kk) else None
                    r["pull_ms"] = "" if pull is None else pull
                    r["take_dt"] = ""
                    if len(t) and pull is not None:
                        tx = t["x"].astype(np.int64)
                        q0 = int(np.searchsorted(tx, Ts - 50, "left"))
                        s = t[q0:]
                        hit = (s["tok"] == tok) & (s["sd"] == 0) & (s["p"] <= a0)  # taker BUY of the favoured token
                        hit |= (s["tok"] == 1 - tok) & (s["sd"] == 1) & (10000 - s["p"].astype(np.int64) <= a0)  # or SELL of the other
                        h = np.flatnonzero(hit)
                        if len(h):
                            dts = tx[q0 + h] - (Ts + pull)
                            r["take_dt"] = int(dts[np.argmin(np.abs(dts))])
                    w = W.get(f"{asset}-updown-{tf}m-{e}")
                    r["win"] = "" if w is None else int((w == "UP") == (tok == 0))
                    rows.append(r)
                    # lead-lag path of the favoured mid
                    jj = np.searchsorted(xx, Ts + OFFS, "right") - 1
                    if jj[0] >= 0:
                        b_, k_ = mx["b"][jj].astype(float), mx["k"][jj].astype(float)
                        if (b_ > 0).all() and (k_ > 0).all():
                            mid = (b_ + k_) / 2
                            mid = mid if tok == 0 else 10000 - mid
                            key = (r["reg"], asset, tf, bp)
                            acc = ll.setdefault(key, [np.zeros(len(OFFS)), 0])
                            acc[0] += mid - mid[0]
                            acc[1] += 1
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", required=True)
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", type=Path, default=Path("cache/decay"))
    ap.add_argument("--winners", default="cache/winners.csv")
    ap.add_argument("--hours", default="")
    ap.add_argument("--sigasset", default="")
    ap.add_argument("--sigsrc", default="1")
    a = ap.parse_args()
    global SIG_ASSET, SIG_SRC
    SIG_ASSET, SIG_SRC = a.sigasset, a.sigsrc
    a.out.mkdir(parents=True, exist_ok=True)
    W = load_winners(a.winners)
    now_h = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d/%H")
    for day in days(a.days):
        if (a.out / f"sig-{day}.csv").exists() or not (a.rec / day).is_dir():
            continue
        ll, n = {}, 0
        with open(a.out / f"sig-{day}.csv.tmp", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            for hh in a.hours.split(",") if a.hours else [f"{h:02d}" for h in range(24)]:
                if f"{day}/{hh}" >= now_h:
                    continue
                rs = hour(day, hh, a.rec, W, ll)
                w.writerows(rs)
                n += len(rs)
        with open(a.out / f"ll-{day}.csv", "w") as f:
            f.write("reg,asset,tf,bp,n," + ",".join(str(o) for o in OFFS) + "\n")
            for (rg, asset, tf, bp), (s, k) in sorted(ll.items()):
                f.write(f"{rg},{asset},{tf},{bp},{k}," + ",".join(f"{v:.1f}" for v in s) + "\n")
        (a.out / f"sig-{day}.csv.tmp").rename(a.out / f"sig-{day}.csv")
        print(day, n, "signals", flush=True)


if __name__ == "__main__":
    main()

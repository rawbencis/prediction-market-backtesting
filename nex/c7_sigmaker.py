"""C7 (frozen/C7_plan.json): post-only bid on the favoured token right after a Binance move; dsim strict fills.
Output cache/c7/ord-<day>.csv: one row per order variant (filled or not).
Usage: python nex/c7_sigmaker.py --days 2026-12-14..2026-12-15 ; python nex/c7_sigmaker.py --report cache/c7
"""

import argparse
import csv
import datetime as dt
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.decay_all import signals
from nex.scan import days, regime
from nex.winners import load as load_winners

BPS, IMPS, CS, HOLD_MS, SIZE = (2, 4, 8), (0, 1), (10, 50), 1000, 5.0
NEX_MS = 1797235500000  # 2026-12-14 08:05 UTC
COLS = ["day", "reg", "asset", "tf", "e", "bp", "imp", "C", "tok", "T", "px", "status", "filled", "ahead", "left", "mo1", "mo5", "set"]


def hour(day, hh, rec, W):
    pmf, trf, bnf = (rec / day / f"{x}-{hh}.bin" for x in ("pm", "tr", "bn"))
    if not (pmf.exists() and trf.exists() and bnf.exists()):
        return []
    pm, tr, bn = np.fromfile(pmf, d.PM_DT), np.fromfile(trf, d.TR_DT), np.fromfile(bnf, d.BN_DT)
    rows = []
    for ai, asset in enumerate(d.ASSETS):
        f = bn[(bn["src"] == 1) & (bn["a"] == ai)]
        f = f[np.argsort(f["T"], kind="stable")]
        if not len(f):
            continue
        sig = {bp: signals(f["T"].astype(np.int64), f["p"], f["l"] / 1000.0, bp) for bp in BPS}
        for tf in (5, 15):
            pt, tt = pm[(pm["a"] == ai) & (pm["tf"] == tf)], tr[(tr["a"] == ai) & (tr["tf"] == tf)]
            mk = {}
            for bp in BPS:
                for T, lrx, sg in sig[bp]:
                    e = int(lrx // 1000) // (tf * 60) * (tf * 60)
                    end = (e + tf * 60) * 1000
                    left = (end - lrx) / 1000
                    if left < 30:
                        continue
                    if e not in mk:
                        mr = pt[pt["e"] == e]
                        if len(mr) < 5:
                            mk[e] = None
                        else:
                            d.PRINT_FALLBACK_MS = 0 if e * 1000 >= NEX_MS else 21
                            mk[e] = (d.mk_market(mr, tt[tt["e"] == e]), mr["l"] / 1000.0, mr["x"].astype(np.int64), mr["b"].astype(np.int64), mr["k"].astype(np.int64))
                    if mk[e] is None:
                        continue
                    m, ml, mx, b, k = mk[e]
                    i = int(np.searchsorted(ml, lrx, "right")) - 1  # last row received by the decision (file = receipt order)
                    if i < 0 or b[i] == 0 or k[i] == 0 or ml[i] - mx[i] >= 2000:
                        continue
                    tok = 0 if sg > 0 else 1
                    bid, ask = (b[i], k[i]) if tok == 0 else (10000 - k[i], 10000 - b[i])
                    w = W.get(f"{asset}-updown-{tf}m-{e}")
                    for imp in IMPS:
                        px = int(bid + 100 * imp)
                        if px >= ask:
                            px = int(ask - 100)
                        if not 1000 <= px <= 9000 or (imp == 1 and px == bid):
                            continue
                        for C in CS:
                            r = d.maker(m, int(lrx + C), tok, px, SIZE, int(lrx + HOLD_MS + C), "pess")
                            fl = r["fills"]
                            n = sum(x["size"] for x in fl)
                            row = dict(day=day, reg=str(regime(np.array([T]))[0]), asset=asset, tf=tf, e=e, bp=bp, imp=imp, C=C, tok=tok, T=T, px=px,
                                       status=r.get("status", ""), filled=round(n, 4), left=round(left, 1))  # fmt: skip
                            if n > 0:
                                x0 = fl[0]["x"]
                                mo = {h: d.mid(m, x0 + h, tok) for h in (1000, 5000)}
                                row.update(ahead=round(fl[0]["ahead"], 1), mo1="" if mo[1000] is None else round((mo[1000] - px) / 100, 3),
                                           mo5="" if mo[5000] is None else round((mo[5000] - px) / 100, 3),
                                           set="" if w is None else round((float((w == "UP") == (tok == 0)) - px / 1e4) * 100, 2))  # fmt: skip
                            rows.append(row)
    return rows


def report(dirn):
    from nex.c1_report import boot

    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{dirn}/ord-*.csv"))], ignore_index=True)
    x = x[x.reg != "pause"]
    x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
    x["grp"] = np.where(x.asset == "btc", "btc " + x.tf.astype(str) + "m", np.where(x.asset == "eth", "eth", "sol/xrp/doge"))
    x["cl"] = x.asset + x.tf.astype(str) + "_" + x.e.astype(str)
    print("| regime | group | BP | IMP | C ms | orders | rejected (would cross) | orders filled | shares | 1 s markout | 5 s | settlement c/share [90% CI] |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    ok, n = [], 0
    for (rg, g, bp, imp, C), h in x.groupby(["regime", "grp", "bp", "imp", "C"]):
        f = h[h.filled > 0]
        s = f.dropna(subset=["set"])
        wm = lambda v, w: float(np.average(v, weights=w)) if len(v) else np.nan  # noqa: E731
        lo, hi = boot(s["set"].values, s.cl.values) if len(s) >= 20 else (np.nan, np.nan)
        m1, m5 = f.dropna(subset=["mo1"]), f.dropna(subset=["mo5"])
        print(f"| {rg} | {g} | {bp} | {imp} | {C} | {len(h)} | {(h.status == 'rejected').mean():.0%} | {len(f)} ({len(f) / max(len(h), 1):.0%}) | {f.filled.sum():.0f} |"
              f" {wm(m1.mo1, m1.filled):+.2f} | {wm(m5.mo5, m5.filled):+.2f} | {wm(s['set'], s.filled):+.2f} [{lo:+.2f}, {hi:+.2f}] |")  # fmt: skip
        if rg == "nex":
            n += 1
            if len(s) >= 100 and wm(s["set"], s.filled) >= 0.5 and wm(m1.mo1, m1.filled) > 0 and lo > 0:
                ok.append((g, bp, imp, C))
    print(f"\nNEX cells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance at 5%: {0.05 * n:.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", type=Path, default=Path("cache/c7"))
    ap.add_argument("--hours", default="")
    ap.add_argument("--report")
    a = ap.parse_args()
    if a.report:
        return report(a.report)
    a.out.mkdir(parents=True, exist_ok=True)
    W = load_winners("cache/winners.csv")
    now_h = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d/%H")
    for day in days(a.days):
        fn = a.out / f"ord-{day}.csv"
        if fn.exists() or not (a.rec / day).is_dir():
            continue
        with open(str(fn) + ".tmp", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            for hh in a.hours.split(",") if a.hours else [f"{h:02d}" for h in range(24)]:
                if f"{day}/{hh}" < now_h:
                    w.writerows(hour(day, hh, a.rec, W))
                    f.flush()
        Path(str(fn) + ".tmp").rename(fn)
        print(day, "done", flush=True)


if __name__ == "__main__":
    main()

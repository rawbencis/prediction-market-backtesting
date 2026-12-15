"""C10 (frozen/C10_plan.json): last seconds, using the contract's 60 s TWAP arithmetic.
Usage: python nex/c10_twap.py --days 2026-12-09..2026-12-15 --out cache/c10.csv   |   --report cache/c10.csv
"""

import argparse
import gzip
import sys
from pathlib import Path

import numpy as np
import orjson
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from nex.c1_report import boot
from nex.scan import days, regime
from nex.winners import ASSETS, load as load_winners

SS, RS = (20, 10, 5), (2, 5, 10)
FEEDS = Path.home() / "feeds-rec"


def ticks(day, hh):
    """{asset: (receive ms, stamp ms, value)} sorted by receive time; this hour's file and the one before."""
    prev = pd.Timestamp(f"{day} {hh}:00") - pd.Timedelta(hours=1)
    acc = {a: ([], [], []) for a in ASSETS}
    for dd, h2 in ((prev.strftime("%Y-%m-%d"), prev.strftime("%H")), (day, hh)):
        f = FEEDS / dd / f"chainlink-{h2}.jsonl.gz"
        if not f.exists():
            continue
        try:
            with gzip.open(f) as g:
                for ln in g:
                    j = orjson.loads(ln)
                    if j["s"] in acc:
                        t = acc[j["s"]]
                        t[0].append(j["r"] / 1e6), t[1].append(j["x"]), t[2].append(j["v"])
        except EOFError:
            pass
    out = {}
    for a, (r, x, v) in acc.items():
        r, x, v = np.array(r), np.array(x, dtype=np.int64), np.array(v)
        _, iu = np.unique(x, return_index=True)
        r, x, v = r[iu], x[iu], v[iu]
        o = np.argsort(r, kind="stable")
        out[a] = (r[o], x[o], v[o])
    return out


def hour(rec, day, hh, W):
    pmf = rec / day / f"pm-{hh}.bin"
    if not pmf.exists():
        return []
    T = ticks(day, hh)
    mm = np.memmap(pmf, dtype=d.PM_DT, mode="r")
    col_a = np.asarray(mm["a"])
    out = []
    for ai, asset in enumerate(d.ASSETS):
        if asset not in T or not len(T[asset][0]):
            continue
        cr, cx, cv = T[asset]
        ma = np.array(mm[col_a == ai])
        fee = 0.05 if asset == "btc" else 0.01
        for tf in (5, 15):
            mt = ma[ma["tf"] == tf]
            for e in np.unique(mt["e"]):
                e = int(e)
                end = (e + tf * 60) * 1000
                w = W.get(f"{asset}-updown-{tf}m-{e}")
                if w is None or e // 3600 != (e + tf * 60 - 1) // 3600:
                    continue
                km = (cx > e * 1000 - 60000) & (cx <= e * 1000)
                if km.sum() < 50:
                    continue
                K = cv[km].mean()
                m = mt[mt["e"] == e]
                m = m[np.argsort(m["l"], kind="stable")]
                ml = m["l"] / 1000.0
                mx = m[np.argsort(m["x"], kind="stable")]
                xx = mx["x"].astype(np.int64)
                for s in SS:
                    td = end - s * 1000.0
                    nk = int(np.searchsorted(cr, td, "right"))
                    i = int(np.searchsorted(ml, td, "right")) - 1
                    if nk < 1 or i < 0 or td - cr[nk - 1] > 5000 or td - ml[i] > 2000:
                        continue
                    fin = cx[:nk] > end - 60000
                    n = int(fin.sum())
                    if n < 10 or n >= 60:
                        continue
                    last = cv[nk - 1]
                    need = (60 * K - cv[:nk][fin].sum()) / (60 - n)
                    margin = abs(need / last - 1) * 1e4
                    tok = 0 if need <= last else 1
                    spot_tok = 0 if last >= K else 1
                    b, k = int(m["b"][i]), int(m["k"][i])
                    seen = k if tok == 0 else (10000 - b if b else 0)
                    j = int(np.searchsorted(xx, td + 153, "right")) - 1
                    a2, s2 = 0, 0.0
                    if j >= 0:
                        a2, s2 = (int(mx["k"][j]), float(mx["ks"][j])) if tok == 0 else ((10000 - int(mx["b"][j]) if mx["b"][j] else 0), float(mx["bs"][j]))
                    fill = int(0 < seen <= 9700 and 0 < a2 <= seen + 100 and s2 >= 5)
                    win = int((w == "UP") == (tok == 0))
                    p = a2 / 1e4
                    out.append(dict(day=day, reg=str(regime(np.array([int(td)]))[0]), asset=asset, tf=tf, e=e, s=s, n=n, margin=margin, dis=int(tok != spot_tok),
                                    seen=seen, fill=fill, px=a2 if fill else np.nan, win=win, net=(win - p - fee * p * (1 - p)) * 100 if fill else np.nan))  # fmt: skip
        del ma
    return out


def report(path):
    x = pd.read_csv(path)
    x = x[x.reg != "pause"].copy()
    x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
    x["group"] = np.where(x.asset == "btc", "btc ", "alts ") + x.tf.astype(str) + "m"
    print("days:", sorted(x.day.unique()), "| decisions", len(x), "| ticks known at decision (median) by s:", x.groupby("s").n.median().to_dict())
    print("| regime | group | s left | R bp | decisions | favoured side wins | seen ask <= 97c | fills | mean paid c | NET c/share [90% CI] | spot disagrees: n / wins / ask <= 97c |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    cells, clear = 0, []
    for (rg, g, s), q in x.groupby(["regime", "group", "s"]):
        for R in RS:
            h = q[q.margin >= R]
            if not len(h):
                continue
            f = h[h.fill == 1]
            lo, hi = boot(f.net.values, f.e.values) if len(f) >= 20 else (np.nan, np.nan)
            dd = h[h.dis == 1]
            if rg == "nex":
                cells += 1
                if len(f) >= 100 and f.net.mean() >= 1.0 and lo > 0:
                    clear.append((g, s, R))
            ok = (h.seen > 0) & (h.seen <= 9700)
            print(f"| {rg} | {g} | {s} | {R} | {len(h)} | {h.win.mean():.1%} | {ok.mean():.1%} | {len(f)} | {f.px.mean() / 100:.1f} | {f.net.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | "
                  f"{len(dd)} / {dd.win.mean():.0%} / {((dd.seen > 0) & (dd.seen <= 9700)).mean():.0%} |")  # fmt: skip
    print(f"\nNEX cells: {cells}; clearing the bar: {len(clear)} {clear}; expected by chance: {cells * 0.05:.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days")
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", default="cache/c10.csv")
    ap.add_argument("--report")
    a = ap.parse_args()
    if a.report:
        return report(a.report)
    W = load_winners("cache/winners.csv")
    rows = []
    for day in days(a.days):
        for h in range(24):
            rows += hour(a.rec, day, f"{h:02d}", W)
        print(day, len(rows), flush=True)
    pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()

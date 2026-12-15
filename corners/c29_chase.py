"""C29 (frozen/C29_plan.json): the 4 bp chase on BTC 5m / ETH 5m with signals from the bookTicker mid, the trade stream, or the first of all three.
Usage: python corners/c29_chase.py run [--hours 09-15] > cache/c29.txt
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "corners"))
import c29_signal as cs  # noqa: E402
import dsim as d  # noqa: E402
from nex.c1_report import boot  # noqa: E402
from nex.winners import load as load_winners  # noqa: E402
from x1_catchup import Book  # noqa: E402

BP, HOLD_MS, LIMIT = 4.0, 153, 1000
RATE = {0: 0.05, 1: 0.01}
DAY = "2026-12-15"


def all_signals(r, sym):
    """{source: [(local us, sign)]} for A, B, T and F."""
    out = {}
    for name, k in (("A", 1), ("B", 0), ("T", 2)):
        s = cs.stream(r, k, sym)
        out[name] = [(int(s["l"][j]), sg) for j, sg in cs.signals(s["l"], cs.price(s), BP)]
    merged = sorted(x for v in out.values() for x in v)
    f, last = [], -(10**18)
    for l, sg in merged:
        if l - last >= 2_000_000:
            f.append((l, sg))
        last = l
    out["F"] = f
    return out


def chase(sigs, sym, books, W, shift_ms=0):
    rows, per = [], {}
    for l, sg in sigs:
        l = l - shift_ms * 1000
        e = int(l // 1_000_000 // 300 * 300)
        bk = books.get((sym, e))
        if bk is None or e + 300 - l / 1e6 < 30:
            continue
        up = sg > 0
        i = np.searchsorted(bk.l, l, "right") - 1
        if i < 0 or l - bk.l[i] > 60_000_000:
            continue
        seen = bk.seen(l, up)
        if not (1000 <= seen <= 9000) or per.get(e, 0) >= 2:
            continue
        M = l // 1000 + HOLD_MS
        ask, sz, _ = bk.at(M, up)
        if not (0 < ask <= seen + LIMIT and sz >= 5):
            rows.append(dict(e=e, fill=0))
            continue
        per[e] = per.get(e, 0) + 1
        p = ask / 1e4
        fee = RATE[sym] * p * (1 - p)
        w = W.get(f"{d.ASSETS[sym]}-updown-5m-{e}")
        m1, m5 = bk.at(M + 1000, up)[2], bk.at(M + 5000, up)[2]
        end = (e + 300) * 1000
        rows.append(dict(e=e, fill=1, px=ask, v1=(m1 / 1e4 - p - fee) * 100 if M + 1000 < end else np.nan, v5=(m5 / 1e4 - p - fee) * 100 if M + 5000 < end else np.nan,
                         vs=((float((w == "UP") == up) - p - fee) * 100) if w else np.nan))  # fmt: skip
    return pd.DataFrame(rows)


def ci(v, c):
    v, c = np.asarray(v, float), np.asarray(c)
    k = np.isfinite(v)
    if k.sum() < 5:
        return "n/a"
    lo, hi = boot(v[k], c[k])
    return f"{v[k].mean():+.2f} [{lo:+.2f}, {hi:+.2f}]"


def main():
    hours = None
    if "--hours" in sys.argv:
        a, b = sys.argv[sys.argv.index("--hours") + 1].split("-")
        hours = [f"{h:02d}" for h in range(int(a), int(b) + 1)]
    r = cs.load(hours)
    W = load_winners(ROOT / "cache" / "winners.csv")
    books = {}
    for hh in sorted({int(x) for x in np.unique(r["l"] // 3_600_000_000 % 24)}):
        f = d.REC / DAY / f"pm-{hh:02d}.bin"
        if not f.exists():
            continue
        pm = np.fromfile(f, d.PM_DT)
        pm = pm[(pm["tf"] == 5) & (pm["a"] <= 1)]
        for a in (0, 1):
            q = pm[pm["a"] == a]
            for e in np.unique(q["e"]):
                m = q[q["e"] == e]
                k = (a, int(e))
                books[k] = m if k not in books else np.concatenate([books[k], m])
    books = {k: Book(v) for k, v in books.items()}
    span = (r["l"].max() - r["l"].min()) / 3.6e9
    print(f"Binance recording {span:.2f} h; Polymarket windows with a book: BTC {sum(1 for k in books if k[0] == 0)}, ETH {sum(1 for k in books if k[0] == 1)}; winners known for {sum(1 for k in books if W.get(f'{d.ASSETS[k[0]]}-updown-5m-{k[1]}'))} of {len(books)}")
    print("| market | signal | shift ms | signals | fills | fill rate | price paid c | 1 s c [90%] | 5 s c [90%] | settlement c [90%] |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for sym in (0, 1):
        S = all_signals(r, sym)
        # reference, no bar: the same aggTrade signal on updown-rec's receipt stamps (a recorder without my 15% CPU quota)
        ub = []
        for hh in sorted({int(x) for x in np.unique(r["l"] // 3_600_000_000 % 24)}):
            f = d.REC / DAY / f"bn-{hh:02d}.bin"
            if f.exists():
                q = np.fromfile(f, d.BN_DT)
                ub.append(q[(q["src"] == 1) & (q["a"] == sym) & (q["p"] > 0)])
        if ub:
            ub = np.concatenate(ub)
            ub = ub[(ub["l"] >= r["l"].min()) & (ub["l"] <= r["l"].max())]
            ub = ub[np.argsort(ub["l"], kind="stable")]
            S["U"] = [(int(ub["l"][j]), sg) for j, sg in cs.signals(ub["l"], ub["p"].astype(float), BP)]
        for name in ("A", "B", "T", "F", "U"):
            if name not in S:
                continue
            for sh in (0, 25, 50, 100):
                if sh and name not in ("A", "F"):
                    continue
                x = chase(S[name], sym, books, W, sh)
                if not len(x) or x.fill.sum() < 1:
                    print(f"| {cs.SYM[sym]} 5m | {name} | {sh} | {len(S[name])} | 0 | | | | | |")
                    continue
                f = x[x.fill == 1]
                print(f"| {cs.SYM[sym]} 5m | {name} | {sh} | {len(S[name])} | {len(f)} | {len(f) / len(x):.0%} | {f.px.mean() / 100:.1f} | {ci(f.v1, f.e)} | {ci(f.v5, f.e)} | {ci(f.vs, f.e)} |")


if __name__ == "__main__":
    main()

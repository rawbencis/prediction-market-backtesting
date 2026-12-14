"""NEX before/after: how fast the favoured BTC 5m ask disappears after a Binance USD-M move, per recorded day.
Regimes: legacy < 2026-12-14 06:00, nex150 (12-14 08:05 .. 12-18 15:00, 150 ms taker delay), nex100 (>= 12-18 16:00).
Per signal (BTC fut >= BP bp in 500 ms, 2 s debounce, 30-300 s left, seen ask 10-90c):
  shown_<d>: ask <= seen ask still in the book received on this box at signal receipt + d ms
  pull_ms:   exchange ms from the Binance trade until the favoured ask first rises above the seen ask
  take_ms:   exchange ms from the Binance trade until the first print by someone else at <= seen ask on that token
Usage: python nex/quote_decay.py --days 2026-12-01..2026-12-20 [--bp 8] [--rec ~/shadow-rec] [--out nex-decay.csv]
"""

import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d

DELAYS = (100, 250, 500, 1000)
CUT = [(dt.datetime(2026, 12, 14, 6, 0), "pause"), (dt.datetime(2026, 12, 14, 8, 5), "nex150"),
       (dt.datetime(2026, 12, 18, 15, 0), "pause"), (dt.datetime(2026, 12, 18, 16, 0), "nex100")]  # fmt: skip


def regime(ms):
    t, r = dt.datetime.fromtimestamp(ms / 1000, dt.UTC).replace(tzinfo=None), "legacy"
    for c, name in CUT:
        if t >= c:
            r = name
    return r


def signals(bn, bp):
    b = bn[(bn["src"] == 1) & (bn["a"] == 0)]
    b = b[np.argsort(b["T"], kind="stable")]
    T, p, L = b["T"].astype(np.int64), b["p"], b["l"] / 1000.0
    j = np.searchsorted(T, T - 500, "right") - 1
    r = np.where(j >= 0, (p / p[np.maximum(j, 0)] - 1) * 1e4, 0.0)
    out, last = [], -(10**15)
    for i in np.flatnonzero(np.abs(r) >= bp):
        if T[i] - last >= 2000:
            out.append((int(T[i]), float(L[i]), 1 if r[i] > 0 else -1))
            last = T[i]
    return out


def ask(B, i, tok):
    if i < 0 or (B["b"][i] == 0 and B["k"][i] == 0):
        return None
    a = int(B["k"][i]) if tok == 0 else (10000 - int(B["b"][i]) if B["b"][i] else 0)
    return a or None


def day_rows(day, rec, bp):
    mk, _, bn = d.load_day(day, rec, asset="btc", tf=5)
    rows = []
    for T, lrx, sgn in signals(bn, bp):
        tok, e = (0 if sgn > 0 else 1), int(lrx // 1000) // 300 * 300
        left = e + 300 - lrx / 1000
        m = mk.get(("btc", 5, e))
        if m is None or not 30 <= left <= 300 or "l" not in m["book"]:
            continue
        B, P = m["book"], m["pr"]
        lo = np.argsort(B["l"], kind="stable")
        ls, best = B["l"][lo] / 1000.0, np.maximum.accumulate(lo)
        seen = lambda t: (
            int(best[k]) if (k := int(np.searchsorted(ls, t, "right")) - 1) >= 0 else -1
        )
        a0 = ask(B, seen(lrx), tok)
        if a0 is None or not 1000 <= a0 <= 9000:
            continue
        row = dict(day=day, regime=regime(T), T=T, tok=tok, left=round(left, 1), ask=a0)
        for dl in DELAYS:
            a = ask(B, seen(lrx + dl), tok)
            row[f"shown_{dl}"] = int(a is not None and a <= a0)
        i0 = int(np.searchsorted(B["x"], T, "left"))
        asks = np.array([ask(B, i, tok) or 99999 for i in range(i0, min(i0 + 400, len(B["x"])))])
        k = np.flatnonzero(asks > a0)
        row["pull_ms"] = int(B["x"][i0 + k[0]] - T) if len(k) else ""
        j0 = int(np.searchsorted(P["x"], T, "left"))
        hit = (
            (~P["hb"][j0:] & (P["up"][j0:] <= a0))
            if tok == 0
            else (P["hb"][j0:] & (P["up"][j0:] >= 10000 - a0))
        )
        k = np.flatnonzero(hit)
        row["take_ms"] = (
            int(P["x"][j0 + k[0]] - T) if len(k) and P["x"][j0 + k[0]] - T < 5000 else ""
        )
        rows.append(row)
    return rows


def days(spec):
    a, b = (dt.date.fromisoformat(x) for x in spec.split(".."))
    return [str(a + dt.timedelta(i)) for i in range((b - a).days + 1)]


def summary(rows):
    by = {}
    for r in rows:
        by.setdefault((r["regime"], r["day"]), []).append(r)
    print(
        "regime  day         n    "
        + "  ".join(f"sh{x:>4}" for x in DELAYS)
        + "  pull_p50  take_p50"
    )
    for (rg, dy), rs in sorted(by.items(), key=lambda kv: kv[0][1]):
        sh = [np.mean([r[f"shown_{x}"] for r in rs]) for x in DELAYS]
        med = lambda c: (
            np.median([r[c] for r in rs if r[c] != ""]) if any(r[c] != "" for r in rs) else np.nan
        )
        print(
            f"{rg:7} {dy} {len(rs):4}  "
            + "  ".join(f"{v:6.0%}" for v in sh)
            + f"  {med('pull_ms'):8.0f}  {med('take_ms'):8.0f}"
        )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--days", required=True)
    p.add_argument("--bp", type=float, default=8.0)
    p.add_argument("--rec", type=Path, default=d.REC)
    p.add_argument("--out", type=Path, default=Path("nex-decay.csv"))
    a = p.parse_args()
    rows = []
    for dy in days(a.days):
        if (a.rec / dy).is_dir():
            rows += [r for r in day_rows(dy, a.rec, a.bp) if r["regime"] != "pause"]
    if not rows:
        sys.exit("no signals")
    with a.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary(rows)


if __name__ == "__main__":
    main()

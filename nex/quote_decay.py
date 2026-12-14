"""NEX before/after: how fast the favoured BTC 5m ask disappears after a Binance USD-M move, per recorded day.
Regimes: legacy < 2026-12-14 06:00, nex150 (12-14 08:05 .. 12-18 15:00, 150 ms taker delay), nex100 (>= 12-18 16:00).
Per signal (BTC fut >= BP bp in 500 ms, 2 s debounce, 30-300 s left, seen ask 10-90c):
  shown_<d>: ask <= seen ask still in the book received on this box at signal receipt + d ms
  pull_ms:   exchange ms from the Binance trade until the favoured ask first rises above the seen ask
  take_ms:   exchange ms from the Binance trade until the first print by someone else at <= seen ask on that token
             (print time = dsim's estimated match time); take_print_ms: same with the raw print timestamp
  pull_local_ms: ms on this box's clock from signal receipt until our feed first shows the ask above the seen ask
Second table, per day: raw signals, Binance fut rows and hours covered, median Polymarket feed lag (local - exchange ms).
If the lag shifts at the cut-over, exchange timestamps changed meaning and pull_ms / take_ms are not comparable across it.
Third table, in exchange time (needs sound exchange timestamps: check that the best-case feed lag is unchanged):
  al<d>:   ask <= seen ask + SLIP c in the exchange's book at Binance trade time + d ms (a quote that was taken and
           refilled counts as alive)
  own:     the same at the earliest time an order from this box could match = bn_lag + 3 ms send + taker delay
           (150 ms; 100 ms in nex100). own_ms is that time. Legacy orders also queued ~800 ms at signal time: ignored here
  bn_lag:  ms from the Binance trade to its receipt on this box
  taken / pulled / stays: ask rose above the seen ask with another taker's print within 25 ms of it / with no print /
           did not rise within the next 400 book rows
Usage: python nex/quote_decay.py --days 2026-12-01..2026-12-20 [--bp 8] [--slip 0] [--rec ~/shadow-rec] [--out nex-decay.csv]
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
XD = (100, 150, 200, 250, 300, 500)
SEND_MS = 3
HOLD = {"legacy": 150, "pause": 150, "nex150": 150, "nex100": 100}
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


def day_rows(day, rec, bp, slip=0.0):
    mk, pm, bn = d.load_day(day, rec, asset="btc", tf=5)
    rows, sigs = [], signals(bn, bp)
    fut = bn[(bn["src"] == 1) & (bn["a"] == 0)]
    lag = (pm["l"] / 1000.0 - pm["x"])[pm["x"] > 0]
    diag = {
        "day": day,
        "raw_sig": len(sigs),
        "bn_rows": len(fut),
        "bn_hours": len(np.unique(fut["T"] // 3600000)),
        "pm_rows": len(pm),
        "lag_p50": float(np.median(lag)) if len(lag) else np.nan,
        "lag_p90": float(np.percentile(lag, 90)) if len(lag) else np.nan,
    }
    for T, lrx, sgn in sigs:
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
        k0 = int(np.searchsorted(ls, lrx, "right"))
        la = np.array(
            [ask(B, int(best[i]), tok) or 99999 for i in range(k0, min(k0 + 400, len(ls)))]
        )
        k = np.flatnonzero(la > a0)
        row["pull_local_ms"] = round(float(ls[k0 + k[0]] - lrx), 1) if len(k) else ""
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
        row["take_print_ms"] = (
            int(P["x_print"][j0 + k[0]] - T) if len(k) and P["x"][j0 + k[0]] - T < 5000 else ""
        )
        lim = a0 + int(round(slip * 100))
        xa = lambda t: ask(B, int(np.searchsorted(B["x"], t, "right")) - 1, tok)
        for dl in XD:
            a = xa(T + dl)
            row[f"al_{dl}"] = int(a is not None and a <= lim)
        row["bn_lag"] = round(lrx - T, 1)
        row["own_ms"] = round(lrx - T + SEND_MS + HOLD[row["regime"]], 1)
        a = xa(T + row["own_ms"])
        row["al_own"] = int(a is not None and a <= lim)
        pl, tk = row["pull_ms"], row["take_ms"]
        row["end"] = (
            "stays" if pl == "" else ("taken" if tk != "" and abs(tk - pl) <= 25 else "pulled")
        )
        rows.append(row)
    return rows, diag


def days(spec):
    a, b = (dt.date.fromisoformat(x) for x in spec.split(".."))
    return [str(a + dt.timedelta(i)) for i in range((b - a).days + 1)]


COLS = ("pull_ms", "pull_local_ms", "take_ms", "take_print_ms")


def line(label, rs):
    out = f"{label:19} {len(rs):5}  "
    for x in DELAYS:
        v = np.mean([r[f"shown_{x}"] for r in rs])
        out += f"{v:4.0%}±{(v * (1 - v) / len(rs)) ** 0.5:3.0%}  "
    for c in COLS:
        v = [r[c] for r in rs if r[c] != ""]
        out += f"{np.median(v):9.0f}" if v else f"{'nan':>9}"
    return out


def xline(label, rs):
    n = len(rs)
    out = f"{label:19} {n:5}  "
    for c in [f"al_{x}" for x in XD] + ["al_own"]:
        v = np.mean([r[c] for r in rs])
        out += f"{v:4.0%}±{(v * (1 - v) / n) ** 0.5:3.0%}  "
    out += f"{np.median([r['own_ms'] for r in rs]):6.0f}  {np.median([r['bn_lag'] for r in rs]):6.0f}  "
    return out + "  ".join(
        f"{np.mean([r['end'] == e for r in rs]):5.0%}" for e in ("taken", "pulled", "stays")
    )


def summary(rows, diags):
    by, reg = {}, {}
    for r in rows:
        by.setdefault((r["day"], r["regime"]), []).append(r)
        reg.setdefault(r["regime"], []).append(r)
    hdr = "regime  day             n  " + "".join(f"sh{x:<8}" for x in DELAYS)
    print(hdr + "  pull_x  pull_loc   take_x  take_prt   (medians, ms)")
    for (dy, rg), rs in sorted(by.items()):
        print(line(f"{rg:7} {dy}", rs))
    for rg, rs in reg.items():
        print(line(f"{rg:7} ALL", rs))
    print(
        "\nexchange time         n  "
        + "".join(f"al{x:<8}" for x in XD)
        + "own       own_ms  bn_lag  taken  pulled  stays"
    )
    for (dy, rg), rs in sorted(by.items()):
        if rg != "legacy":
            print(xline(f"{rg:7} {dy}", rs))
    for rg, rs in reg.items():
        print(xline(f"{rg:7} ALL", rs))
    print("\nday         raw_sig  bn_rows  bn_hours   pm_rows  pm_lag_p50  pm_lag_p90 (ms)")
    for g in diags:
        print(
            f"{g['day']}  {g['raw_sig']:7}  {g['bn_rows']:7}  {g['bn_hours']:8}  {g['pm_rows']:8}"
            f"  {g['lag_p50']:10.1f}  {g['lag_p90']:10.1f}"
        )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--days", required=True)
    p.add_argument("--bp", type=float, default=8.0)
    p.add_argument(
        "--slip",
        type=float,
        default=0.0,
        help="cents above the seen ask our order would pay (live R-D3: 1)",
    )
    p.add_argument("--rec", type=Path, default=d.REC)
    p.add_argument("--out", type=Path, default=Path("nex-decay.csv"))
    a = p.parse_args()
    rows, diags = [], []
    for dy in days(a.days):
        if (a.rec / dy).is_dir():
            rs, g = day_rows(dy, a.rec, a.bp, a.slip)
            rows += [r for r in rs if r["regime"] != "pause"]
            diags.append(g)
    if not rows:
        sys.exit("no signals")
    with a.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary(rows, diags)


if __name__ == "__main__":
    main()

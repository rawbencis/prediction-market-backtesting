"""Part 4 / C29: delay of each Binance USD-M stream at this box, and how much earlier a signal on the bookTicker mid (or the raw trade stream)
fires than the aggTrade signal. From cache/rec/bn (corners/bn_rec.py). No Polymarket data is read here.
Signal on a stream, as a live trigger would compute it: at each received message, price now against the last price received at least 500 ms
earlier (local receipt clock); fire when the log move is >= BP bp; 2 s debounce.
Usage: python corners/c29_signal.py delays     |     python corners/c29_signal.py lead [BP]
"""

import glob
import sys
from pathlib import Path

import numpy as np

ROW = np.dtype([("kind", "u1"), ("sym", "u1"), ("l", "<i8"), ("E", "<i8"), ("T", "<i8"), ("a", "<i4"), ("b", "<i4"), ("sa", "<f4"), ("sb", "<f4")])
REC = Path("cache/rec/bn")
KIND = {0: "bookTicker", 1: "aggTrade", 2: "trade"}
SYM = {0: "BTC", 1: "ETH"}
T_START_US = 1797324600 * 1_000_000  # 2026-12-15 08:50 UTC: the recorder's last restart (fast path) was 08:49


def load(hours=None):
    fs = sorted(glob.glob(str(REC / "bn-*.bin")))
    if hours:
        fs = [f for f in fs if f[-6:-4] in hours]
    r = np.concatenate([np.fromfile(f, ROW) for f in fs])
    return r[r["l"] >= T_START_US]


def price(r):
    return np.where(r["kind"] == 0, (r["a"].astype(float) + r["b"]) / 200.0, r["a"] / 100.0)


def signals(l_us, p, bp, look_us=500_000, debounce_us=2_000_000):
    """(index, sign) of the messages at which the signal fires. l_us must be sorted."""
    i = np.searchsorted(l_us, l_us - look_us, "right") - 1
    r = np.where(i >= 0, np.log(p / p[np.maximum(i, 0)]) * 1e4, 0.0)
    out, last = [], -(10**18)
    for j in np.nonzero(np.abs(r) >= bp)[0]:
        if l_us[j] - last >= debounce_us:
            out.append((j, 1 if r[j] > 0 else -1))
        last = l_us[j]
    return out


def stream(r, kind, sym):
    s = r[(r["kind"] == kind) & (r["sym"] == sym) & (r["a"] > 0) & ((r["kind"] != 0) | (r["b"] > 0))]  # the trade stream carries rows with price 0
    s = s[np.argsort(s["l"], kind="stable")]
    return s


def delays():
    r = load()
    print(f"rows {len(r):,}, {(r['l'].max() - r['l'].min()) / 3.6e9:.2f} h")
    print("| stream | symbol | rows | receipt - event time E, ms: p10 | p50 | p90 | p99 | receipt - trade time T, ms: p10 | p50 | p90 | p99 | E - T, ms: p50 | p90 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k in (0, 1, 2):
        for s in (0, 1):
            q = stream(r, k, s)
            if not len(q):
                continue
            dE, dT, et = q["l"] / 1000 - q["E"], q["l"] / 1000 - q["T"], (q["E"] - q["T"]).astype(float)
            f = lambda v: " | ".join(f"{np.percentile(v, x):.0f}" for x in (10, 50, 90, 99))  # noqa: E731
            print(f"| {KIND[k]} | {SYM[s]} | {len(q):,} | {f(dE)} | {f(dT)} | {np.percentile(et, 50):.0f} | {np.percentile(et, 90):.0f} |")


def lead(bp=4.0):
    r = load()
    hours = (r["l"].max() - r["l"].min()) / 3.6e9
    print(f"\nBP {bp:g}, {hours:.2f} h. Lead = aggTrade signal receipt minus the other stream's signal receipt (ms; positive = the other stream fires first). Match: same direction within 2 s.")
    print("| symbol | other stream | aggTrade signals | matched | lead ms p10 | p25 | p50 | p75 | p90 | other fires first | lead in exchange event time E, p50 | other-stream signals | extra (no aggTrade signal within 2 s) | extra that are false (trade price 1 s later moved < half of BP from the reference) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for s in (0, 1):
        ag = stream(r, 1, s)
        pa = price(ag)
        sa = signals(ag["l"], pa, bp)
        la = np.array([ag["l"][j] for j, _ in sa])
        da = np.array([d for _, d in sa])
        ea = np.array([ag["E"][j] for j, _ in sa])
        for k in (0, 2):
            o = stream(r, k, s)
            if not len(o):
                continue
            po = price(o)
            so = signals(o["l"], po, bp)
            lo = np.array([o["l"][j] for j, _ in so])
            do = np.array([d for _, d in so])
            eo = np.array([o["E"][j] for j, _ in so])
            leads, leadsE, used = [], [], set()
            for i in range(len(la)):
                c = np.nonzero((np.abs(lo - la[i]) <= 2_000_000) & (do == da[i]))[0]
                if len(c):
                    j = c[np.argmin(np.abs(lo[c] - la[i]))]
                    leads.append((la[i] - lo[j]) / 1000.0)
                    leadsE.append(float(ea[i] - eo[j]))
                    used.add(int(j))
            extra = [j for j in range(len(lo)) if j not in used]
            false = 0
            for j in extra:
                jj, dirn = so[j]
                ref_i = np.searchsorted(o["l"], o["l"][jj] - 500_000, "right") - 1
                t1 = np.searchsorted(ag["l"], o["l"][jj] + 1_000_000, "right") - 1
                if ref_i < 0 or t1 < 0 or np.log(pa[t1] / po[ref_i]) * 1e4 * dirn < bp / 2:
                    false += 1
            L = np.array(leads)
            pc = lambda q: f"{np.percentile(L, q):+.0f}" if len(L) else "-"  # noqa: E731
            print(f"| {SYM[s]} | {KIND[k]} | {len(la)} | {len(L)} | {pc(10)} | {pc(25)} | {pc(50)} | {pc(75)} | {pc(90)} | {(L > 0).mean() if len(L) else float('nan'):.0%} | "
                  f"{np.median(leadsE) if leadsE else float('nan'):+.0f} | {len(lo)} | {len(extra)} | {false} |")  # fmt: skip


def lead_exchange(bp=4.0):
    """The same lead with the signal computed on Binance's own event clock E: free of this recorder's CPU throttling and of the path to Dublin."""
    r = load()
    print(f"\nBP {bp:g}, signals computed on Binance's event clock E. Lead = aggTrade signal E minus the other stream's signal E (ms; positive = the other stream fires first at the source).")
    print("| symbol | other stream | aggTrade signals | matched | lead ms p10 | p25 | p50 | p75 | p90 | other first by >= 5 ms | by >= 20 ms |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for s in (0, 1):
        sg = {}
        for k in (1, 0, 2):
            o = stream(r, k, s)
            o = o[np.argsort(o["E"], kind="stable")]
            e = o["E"] * 1000
            so = signals(e, price(o), bp)
            sg[k] = (np.array([e[j] for j, _ in so]), np.array([d for _, d in so]))
        la, da = sg[1]
        for k in (0, 2):
            lo, do = sg[k]
            L = []
            for i in range(len(la)):
                c = np.nonzero((np.abs(lo - la[i]) <= 2_000_000) & (do == da[i]))[0]
                if len(c):
                    L.append((la[i] - lo[c[np.argmin(np.abs(lo[c] - la[i]))]]) / 1000.0)
            L = np.array(L)
            if not len(L):
                continue
            print(f"| {SYM[s]} | {KIND[k]} | {len(la)} | {len(L)} | " + " | ".join(f"{np.percentile(L, q):+.0f}" for q in (10, 25, 50, 75, 90)) + f" | {(L >= 5).mean():.0%} | {(L >= 20).mean():.0%} |")


if __name__ == "__main__":
    if sys.argv[1] == "exchange":
        lead_exchange(float(sys.argv[2]) if len(sys.argv) > 2 else 4.0)
    elif sys.argv[1] == "delays":
        delays()
    else:
        for b in ([float(sys.argv[2])] if len(sys.argv) > 2 else [4.0, 2.0]):
            lead(b)

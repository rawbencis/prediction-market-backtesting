"""Binance spot 1m klines (public REST, <= 1 req/s) -> tl1/cache/{SYM}_1m.npy (open_s, high, low, close)."""
import json, sys, time, urllib.request
from pathlib import Path
import numpy as np

CACHE = Path(__file__).parent / "cache"
START, END = 1794182400, 1795824000  # 2026-11-09 00:00 .. 2026-11-28 00:00 UTC (holdout B not fetched)


def fetch(sym, start=START, end=END):
    rows, t = [], start * 1000
    while t < end * 1000:
        url = f"https://api.binance.com/api/v3/klines?symbol={sym}&interval=1m&startTime={t}&limit=1000"
        k = json.load(urllib.request.urlopen(url, timeout=20))
        if not k:
            break
        rows += [(r[0] // 1000, float(r[2]), float(r[3]), float(r[4])) for r in k if r[0] < end * 1000]
        t = k[-1][0] + 60_000
        time.sleep(1.05)
    a = np.array(rows, dtype=[("t", "<i8"), ("h", "<f8"), ("l", "<f8"), ("c", "<f8")])
    _, i = np.unique(a["t"], return_index=True)
    return a[i]


if __name__ == "__main__":
    import argparse, calendar
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="YYYY-MM-DD (default 2026-11-09)")
    ap.add_argument("--end", help="YYYY-MM-DD exclusive (default 2026-11-28)")
    ap.add_argument("--out", type=Path, default=CACHE)
    ap.add_argument("syms", nargs="*", default=["BTCUSDT", "ETHUSDT"])
    a = ap.parse_args()
    ts = lambda d: calendar.timegm(tuple(map(int, d.split("-"))) + (0, 0, 0))
    if a.start:
        START = ts(a.start)
    if a.end:
        END = ts(a.end)
    a.out.mkdir(parents=True, exist_ok=True)
    for s in a.syms:
        a_ = fetch(s, START, END)
        np.save(a.out / f"{s}_1m.npy", a_)
        gaps = np.diff(a_["t"]) != 60
        print(s, len(a_), "expected", (END - START) // 60, "gaps", int(gaps.sum()))

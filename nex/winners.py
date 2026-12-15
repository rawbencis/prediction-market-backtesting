"""Settlement winners from Gamma (public, read-only) into our own cache (never ~/dublin-retest/winners.csv).
Same source and parsing as dsim.fetch_winners. <= 2 requests/s, 20 slugs per request, cached slugs are never refetched.
Usage: python nex/winners.py --days 2026-12-04..2026-12-14 [--assets btc] [--tfs 5] [--out cache/winners.csv]
"""

import argparse
import csv
import datetime as dt
import json
import time
import urllib.request
from pathlib import Path

ASSETS = ("btc", "eth", "sol", "xrp", "doge")


def load(path):
    p = Path(path)
    return {r["slug"]: r["winner"] for r in csv.DictReader(p.open())} if p.exists() else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", required=True)
    ap.add_argument("--assets", default=",".join(ASSETS))
    ap.add_argument("--tfs", default="5,15")
    ap.add_argument("--out", default="cache/winners.csv")
    a = ap.parse_args()
    d0, d1 = (dt.date.fromisoformat(x) for x in a.days.split(".."))
    t0 = int(dt.datetime(d0.year, d0.month, d0.day, tzinfo=dt.UTC).timestamp())
    t1 = min(int(dt.datetime(d1.year, d1.month, d1.day, tzinfo=dt.UTC).timestamp()) + 86400, int(time.time()) - 1200)
    have = load(a.out)
    todo = [f"{s}-updown-{tf}m-{e}" for tf in map(int, a.tfs.split(",")) for s in a.assets.split(",")
            for e in range(t0, t1 - tf * 60 + 1, tf * 60)]  # fmt: skip
    todo = [s for s in todo if s not in have]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    new = not Path(a.out).exists()
    got = 0
    with open(a.out, "a") as f:
        if new:
            f.write("slug,winner\n")
        for i in range(0, len(todo), 20):
            q = "&".join(f"slug={s}" for s in todo[i : i + 20])
            req = urllib.request.Request(f"https://gamma-api.polymarket.com/markets?closed=true&{q}", headers={"User-Agent": "winners-ro"})
            try:
                ms = json.load(urllib.request.urlopen(req, timeout=20))
            except Exception as e:  # noqa: BLE001
                print("error", repr(e)[:100], flush=True)
                time.sleep(3)
                continue
            for mk in ms:
                try:
                    pr, names = json.loads(mk["outcomePrices"]), json.loads(mk["outcomes"])
                except (KeyError, TypeError, ValueError):
                    continue
                if mk.get("closed") and "1" in pr:
                    f.write(f"{mk['slug']},{names[pr.index('1')].upper()}\n")
                    got += 1
            f.flush()
            time.sleep(0.55)
    print(f"asked {len(todo)}, got {got}, cache now {len(load(a.out))}")


if __name__ == "__main__":
    main()

"""Part 3.1: spread and touch size of the current window of every up/down series: three POST /books snapshots, 40 s apart.
Usage: python corners/updown_touch.py > cache/updown_touch.txt   (after corners/updown_census.py)
"""

import gzip
import json
import sys
import time
import urllib.request

sys.path.insert(0, "corners")
from net import getj

TF = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


def books(toks):
    req = urllib.request.Request("https://clob.polymarket.com/books", data=json.dumps([{"token_id": t} for t in toks]).encode(),
                                 headers={"User-Agent": "research-client", "Content-Type": "application/json", "Accept-Encoding": "gzip"}, method="POST")  # fmt: skip
    with urllib.request.urlopen(req, timeout=20) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            b = gzip.decompress(b)
    return {x["asset_id"]: x for x in json.loads(b)}


def main():
    x = json.load(open("cache/rewards_all.json"))
    cen = {(r["asset"], r["tf"]): r for r in json.load(open("cache/updown_census.json"))}
    now = time.time()
    cur = {}
    for m in x:
        s = m["market_slug"].split("-")
        if len(s) == 4 and s[1] == "updown" and s[2] in TF and s[3].isdigit():
            e, k = int(s[3]), (s[0], s[2])
            live = (e - TF[s[2]] <= now < e) if s[2] == "1d" else (e <= now < e + TF[s[2]])
            if live:
                up = next(t["token_id"] for t in m["tokens"] if t["outcome"].upper() == "UP")
                cur[k] = (m["market_slug"], up)
    snaps = []
    for i in range(3):
        b = {}
        toks = [v[1] for v in cur.values()]
        for j in range(0, len(toks), 60):
            b.update(books(toks[j : j + 60]))
            time.sleep(0.6)
        snaps.append(b)
        if i < 2:
            time.sleep(40)
    json.dump(dict(t=now, cur=cur and {f"{k[0]} {k[1]}": v for k, v in cur.items()}, snaps=snaps), open("cache/updown_touch.json", "w"))
    print("| series | $ per day | fee rate | live window | UP bid / ask c (3 snapshots) | spread c (mean) | bid size / ask size at the touch (mean) |")
    print("|---|---|---|---|---|---|---|")
    for k, (slug, up) in sorted(cur.items(), key=lambda kv: -cen.get(kv[0], {}).get("vol_day", 0)):
        q = []
        for b in snaps:
            bk = b.get(up)
            if not bk:
                continue
            bids = sorted(((float(v["price"]), float(v["size"])) for v in bk["bids"]), reverse=True)
            asks = sorted((float(v["price"]), float(v["size"])) for v in bk["asks"])
            if bids and asks:
                q.append((bids[0][0], asks[0][0], bids[0][1], asks[0][1]))
        if not q:
            print(f"| {k[0]} {k[1]} | {cen.get(k, {}).get('vol_day', 0):,.0f} | {cen.get(k, {}).get('fee')} | {slug.split('-')[-1]} | no two-sided book | | |")
            continue
        sp = sum(a - b for b, a, _, _ in q) / len(q) * 100
        print(f"| {k[0]} {k[1]} | {cen.get(k, {}).get('vol_day', 0):,.0f} | {cen.get(k, {}).get('fee')} | {slug.split('-')[-1]} | " + ", ".join(f"{b * 100:.1f}/{a * 100:.1f}" for b, a, _, _ in q)
              + f" | {sp:.1f} | {sum(v[2] for v in q) / len(q):,.0f} / {sum(v[3] for v in q) / len(q):,.0f} |")  # fmt: skip


if __name__ == "__main__":
    main()

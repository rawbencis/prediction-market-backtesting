"""Part 3.1: census of every up/down series from the public reward listing (slugs) and Gamma (closed windows).
Per series (asset, timeframe): windows found in the look-back, $ volume per window and per day, fee schedule,
rewards fields, settlement text. Cached requests. Usage: python corners/updown_census.py > cache/updown_census.txt
"""

import collections
import json
import re
import sys
import time

sys.path.insert(0, "corners")
from net import getj

TF = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
LOOK = {"5m": 6 * 3600, "15m": 24 * 3600, "1h": 24 * 3600, "4h": 48 * 3600, "1d": 5 * 86400}
NOW = 1797325200  # 2026-12-15 09:00 UTC, fixed so the cache is reused


def main():
    x = json.load(open("cache/rewards_all.json"))
    pre = collections.defaultdict(list)
    for m in x:
        g = re.match(r"^([a-z0-9]+)-updown-(5m|15m|1h|4h|1d)-(\d+)$", m["market_slug"])
        if g:
            pre[(g.group(1), g.group(2))].append(int(g.group(3)))
    rows = []
    for (a, tf), eps in sorted(pre.items()):
        step = TF[tf]
        phase = min(eps) % step
        e0 = (NOW - LOOK[tf]) // step * step + phase
        want = [f"{a}-updown-{tf}-{e}" for e in range(e0, NOW - step, step)]
        got = []
        for i in range(0, len(want), 20):
            got += getj("https://gamma-api.polymarket.com/markets?closed=true&limit=50&" + "&".join(f"slug={s}" for s in want[i : i + 20]))
        vol = [float(m.get("volumeNum") or m.get("volume") or 0) for m in got]
        m0 = got[-1] if got else {}
        fs = m0.get("feeSchedule") or {}
        per_day = sum(vol) * 86400 / LOOK[tf] if got else 0
        rows.append(dict(asset=a, tf=tf, listed=len(eps), wanted=len(want), found=len(got), vol_window=(sum(vol) / len(vol) if vol else 0), vol_day=per_day,
                         fee=fs.get("rate"), rebate=fs.get("rebateRate"), tick=m0.get("orderPriceMinTickSize"), rmin=m0.get("rewardsMinSize"), rspread=m0.get("rewardsMaxSpread"),
                         src=m0.get("resolutionSource"), desc=(m0.get("description") or "")[:600], slug=m0.get("slug")))  # fmt: skip
        print(a, tf, len(got), round(per_day), file=sys.stderr, flush=True)
    json.dump(rows, open("cache/updown_census.json", "w"))
    print("| series | windows listed ahead | windows found in look-back | $ per window | $ per day (scaled) | fee rate | tick | resolution source |")
    print("|---|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: -r["vol_day"]):
        print(f"| {r['asset']} {r['tf']} | {r['listed']} | {r['found']} of {r['wanted']} | {r['vol_window']:,.0f} | {r['vol_day']:,.0f} | {r['fee']} | {r['tick']} | {r['src']} |")


if __name__ == "__main__":
    main()

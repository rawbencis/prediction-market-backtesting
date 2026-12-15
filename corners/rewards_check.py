"""Part 1: does the liquidity rewards programme pay on up/down or crypto strike markets today? Public listing only.
Usage: python corners/rewards_check.py          (one fresh request per 500 markets, <= 2 requests/s; no cache)
"""

import re
import sys
import urllib.parse

sys.path.insert(0, "corners")
from net import getj

B = "https://clob.polymarket.com/rewards/markets/multi?"


def rate(m):
    return sum(float(c.get("rate_per_day") or 0) for c in (m.get("rewards_config") or []))


def listing(fresh=True):
    out, cur = [], None
    for _ in range(60):
        q = {"order_by": "rate_per_day", "position": "DESC", "page_size": 500}
        if cur:
            q["next_cursor"] = cur
        r = getj(B + urllib.parse.urlencode(q), fresh=fresh)
        out += r["data"]
        cur = r.get("next_cursor")
        if not cur or cur == "LTE=" or not r["data"] or rate(r["data"][-1]) == 0:
            break
    return out


if __name__ == "__main__":
    x = [m for m in listing() if rate(m) > 0]
    print(len(x), "markets with a rate above zero,", round(sum(map(rate, x))), "$ a day")
    hit = [m for m in x if re.search(r"updown|up-or-down|above-.*-on-|price-on-", m["market_slug"] + " " + m["event_slug"])]
    for m in sorted(hit, key=rate, reverse=True):
        print(rate(m), m["rewards_min_size"], m["rewards_max_spread"], m["market_slug"])
    print(len(hit), "up/down or strike markets with a rate above zero")

"""Gamma event census (cached): all active, open events of a tag. Usage: python corners/gamma_census.py crypto"""

import collections
import re
import sys
import urllib.error

sys.path.insert(0, "corners")
from net import getj


def events(tag, extra="&active=true&closed=false"):
    ev = []
    for off in range(0, 20000, 100):
        try:
            x = getj(f"https://gamma-api.polymarket.com/events?tag_slug={tag}{extra}&limit=100&offset={off}")
        except urllib.error.HTTPError as e:
            print("stop at offset", off, e.code, file=sys.stderr)
            break
        ev += x
        if len(x) < 100:
            break
    return ev


if __name__ == "__main__":
    ev = events(sys.argv[1])
    print(len(ev), "events")
    c, ex, vol = collections.Counter(), {}, collections.Counter()
    for e in ev:
        k = re.sub(r"\d+", "#", e.get("slug", ""))
        c[k] += 1
        ex.setdefault(k, e)
        vol[k] += float(e.get("volume24hr") or 0)
    for k, v in vol.most_common(int(sys.argv[2]) if len(sys.argv) > 2 else 80):
        e = ex[k]
        ser = (e.get("series") or [{}])[0].get("slug", "")
        print(c[k], k[:62], "|", (e.get("title") or "")[:50], "| vol24", round(v), "|", ser, "| mk", len(e.get("markets") or []))

"""Public GETs with a disk cache and a per-host rate limit (<= 2 requests/s). No keys, no authenticated endpoints.

get(url) returns bytes; the response is cached under cache/http/<sha1>.bin and never refetched unless fresh=True
(live samples such as /book, which are stored by the caller instead).
"""

import gzip
import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "cache" / "http"
_last = {}
GAP = 0.55


def get(url, fresh=False, timeout=15):
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".bin")
    if f.exists() and not fresh:
        return f.read_bytes()
    host = urllib.parse.urlsplit(url).netloc
    wait = _last.get(host, 0) + GAP - time.time()
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": "research-client", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            b = gzip.decompress(b)
    if not fresh:
        f.write_bytes(b)
        with open(CACHE / "index.tsv", "a") as ix:
            ix.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{f.name}\t{url}\n")
    return b


def getj(url, **kw):
    return json.loads(get(url, **kw))

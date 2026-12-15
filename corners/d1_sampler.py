"""Part 2b sampler (brief-1215-corners): every 5 minutes, the Polymarket books of the BTC / ETH daily strike and range
markets and the Deribit option surface. Public endpoints only, no keys.

  Gamma   events of SERIES (refreshed hourly)                -> cache/rec/d1/markets.jsonl (one line per refresh)
  CLOB    POST /books, YES tokens, 60 a request              -> top 5 levels a side
  Deribit public/get_book_summary_by_currency (option, future), public/get_index_price
  Binance spot bookTicker BTCUSDT / ETHUSDT (the settlement source of these markets is the Binance 1 m close)
One gzip JSON line per cycle in cache/rec/d1/samples-YYYYMMDD.jsonl.gz.
Usage: python corners/d1_sampler.py --until 2026-12-15T20:00 --min-free-gb 12
"""

import argparse
import datetime as dt
import gzip
import json
import shutil
import time
import urllib.request
from pathlib import Path

OUT = Path("cache/rec/d1")
SERIES = ("btc-multi-strikes-weekly", "ethereum-multi-strikes-weekly", "bitcoin-neg-risk-weekly", "ethereum-neg-risk-weekly")
UA = {"User-Agent": "research-client", "Accept-Encoding": "gzip"}
_last = {}


def http(url, data=None):
    host = url.split("/")[2]
    wait = _last.get(host, 0) + 0.6 - time.time()
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.time()
    h = dict(UA)
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=20) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            b = gzip.decompress(b)
    return json.loads(b)


def markets():
    out = []
    for s in SERIES:
        for e in http(f"https://gamma-api.polymarket.com/events?series_slug={s}&active=true&closed=false&limit=50"):
            for m in e.get("markets") or []:
                if m.get("closed") or not m.get("clobTokenIds"):
                    continue
                out.append(
                    dict(
                        series=s, event=e["slug"], slug=m["slug"], q=m.get("question"), title=m.get("groupItemTitle"), end=m.get("endDate"),
                        yes=json.loads(m["clobTokenIds"])[0], no=json.loads(m["clobTokenIds"])[1], fee=m.get("feeSchedule"), tick=m.get("orderPriceMinTickSize"),
                        vol24=m.get("volume24hr"), liq=m.get("liquidityNum"), rmin=m.get("rewardsMinSize"), rspread=m.get("rewardsMaxSpread"),
                        rewards=m.get("clobRewards"), negrisk=m.get("negRisk"), bb=m.get("bestBid"), ba=m.get("bestAsk"),
                    )
                )  # fmt: skip
    return out


def top(levels, rev):
    lv = sorted(((float(x["price"]), float(x["size"])) for x in levels), reverse=rev)
    return lv[:5]


def books(toks):
    out = {}
    for i in range(0, len(toks), 60):
        for b in http("https://clob.polymarket.com/books", json.dumps([{"token_id": t} for t in toks[i : i + 60]]).encode()):
            out[b["asset_id"]] = dict(ts=int(b["timestamp"]), b=top(b["bids"], True), a=top(b["asks"], False))
    return out


def deribit(cur, horizon_ms):
    D = "https://www.deribit.com/api/v2/public/"
    opt = http(f"{D}get_book_summary_by_currency?currency={cur}&kind=option")["result"]
    fut = http(f"{D}get_book_summary_by_currency?currency={cur}&kind=future")["result"]
    idx = http(f"{D}get_index_price?index_name={cur.lower()}_usd")["result"]
    keep = ("instrument_name", "bid_price", "ask_price", "mark_price", "mark_iv", "underlying_price", "underlying_index", "open_interest", "volume", "creation_timestamp")
    now = time.time() * 1000
    o = []
    for x in opt:
        try:
            exp = dt.datetime.strptime(x["instrument_name"].split("-")[1], "%d%b%y").replace(hour=8, tzinfo=dt.timezone.utc).timestamp() * 1000
        except ValueError:
            continue
        if exp - now <= horizon_ms:
            o.append({k: x.get(k) for k in keep})
    f = [{k: x.get(k) for k in ("instrument_name", "bid_price", "ask_price", "mark_price", "creation_timestamp")} for x in fut]
    return dict(opt=o, fut=f, index=idx)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", required=True)
    ap.add_argument("--min-free-gb", type=float, default=12)
    ap.add_argument("--every", type=int, default=300)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    stop = dt.datetime.fromisoformat(a.until).replace(tzinfo=dt.timezone.utc).timestamp()
    OUT.mkdir(parents=True, exist_ok=True)
    mk, mk_t = [], 0
    while time.time() < stop:
        if shutil.disk_usage(Path.home()).free / 2**30 < a.min_free_gb:
            raise SystemExit("low disk")
        t0 = time.time()
        rec = dict(t=round(t0, 3))
        try:
            if t0 - mk_t > 3600 or not mk:
                mk, mk_t = markets(), t0
                with open(OUT / "markets.jsonl", "a") as f:
                    f.write(json.dumps(dict(t=round(t0), markets=mk)) + "\n")
            rec["spot"] = {s: http(f"https://api.binance.com/api/v3/ticker/bookTicker?symbol={s}") for s in ("BTCUSDT", "ETHUSDT")}
            rec["t_spot"] = round(time.time(), 3)
            rec["pm"] = books([m["yes"] for m in mk])
            rec["t_pm"] = round(time.time(), 3)
            rec["deribit"] = {c: deribit(c, 9 * 86400e3) for c in ("BTC", "ETH")}
            rec["t_deribit"] = round(time.time(), 3)
            rec["spot2"] = {s: http(f"https://api.binance.com/api/v3/ticker/bookTicker?symbol={s}") for s in ("BTCUSDT", "ETHUSDT")}
        except Exception as e:  # noqa: BLE001
            rec["error"] = f"{type(e).__name__} {str(e)[:200]}"
        with gzip.open(OUT / f"samples-{time.strftime('%Y%m%d', time.gmtime())}.jsonl.gz", "at") as f:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        if a.once:
            print({k: (len(v) if hasattr(v, "__len__") else v) for k, v in rec.items()}, rec.get("error"))
            return
        time.sleep(max(1, a.every - (time.time() - t0) % a.every))


if __name__ == "__main__":
    main()

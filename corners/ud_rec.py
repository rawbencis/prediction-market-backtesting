"""Part 3 recorder (brief-1215-corners): up/down series this box does not record, beside their Binance lead.

Public data only. One process:
  - one Polymarket market socket per series (the current window's UP token and the next window's), re-opened at
    every window change (5m) or every 30 minutes (1d);
  - GET /book round-robin over the series' current UP tokens, 2 requests/s in total;
  - Binance USD-M aggTrade for the lead symbols (one socket).
Binary rows (ROW) in cache/rec/ud/ud-YYYYMMDD-HH.bin:
  ser u8 (index in --series), kind u8 (0 price_change, 1 book, 2 trade print, 5 Binance aggTrade, 6 REST book, 9 reconnect),
  l i64 local us, x i64 exchange ms (Binance: trade time T), e u32 window epoch from the slug,
  b u16, a u16: best bid / ask of UP in 1e-4 $ (trade print: b = price, a = 1 if taker BUY of UP else 0),
  s1 f32, s2 f32: sizes (REST: bid size, ask size; print: size, 0; Binance: price, quantity)
Prints on the DOWN token are converted to the UP token (price 1 - p, side flipped).
Usage: python corners/ud_rec.py --series bnb:5m:BNBUSDT hype:5m:HYPEUSDT btc:1d:BTCUSDT --until 2026-12-15T20:00
"""

import argparse
import asyncio
import datetime as dt
import gzip
import json
import shutil
import struct
import time
import urllib.request
from pathlib import Path

import orjson
import websockets

ROW = struct.Struct("<BBqqIHHff")
PM_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
BN_WS = "wss://fstream.binance.com/market/stream?streams="
OUT = Path("cache/rec/ud")
TF = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
_gate = {"t": 0.0}
cur = {}  # series index -> (epoch, up token, down token)


def c4(v):
    try:
        return max(0, min(65535, int(round(float(v) * 10000))))
    except (TypeError, ValueError):
        return 0


def http(url):
    req = urllib.request.Request(url, headers={"User-Agent": "research-client", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=8) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            b = gzip.decompress(b)
    return b


class Sink:
    def __init__(self):
        OUT.mkdir(parents=True, exist_ok=True)
        self.hour, self.f, self.rows = None, None, 0

    def write(self, *v):
        h = time.strftime("%Y%m%d-%H", time.gmtime())
        if h != self.hour:
            if self.f:
                self.f.close()
            self.f, self.hour = open(OUT / f"ud-{h}.bin", "ab"), h
        self.f.write(ROW.pack(*v))
        self.rows += 1


def log(msg):
    with open(OUT / "log.txt", "a") as f:
        f.write(f"{time.strftime('%H:%M:%S', time.gmtime())} {msg}\n")


async def gamma(slug):
    wait = _gate["t"] + 0.6 - time.time()
    _gate["t"] = max(time.time(), _gate["t"] + 0.6)
    if wait > 0:
        await asyncio.sleep(wait)
    for m in json.loads(await asyncio.to_thread(http, f"https://gamma-api.polymarket.com/markets?slug={slug}")):
        names = [n.upper() for n in json.loads(m["outcomes"])]
        toks = json.loads(m["clobTokenIds"])
        return toks[names.index("UP")], toks[names.index("DOWN")]
    return None


def epochs(tf, phase):
    step, now = TF[tf], time.time()
    if tf == "1d":  # the slug carries the START of the daily window (17:00 UTC); corrected 2026-12-15 10:30, before that the next window was recorded
        e = int((now - phase) // step) * step + phase
        return e, e + step, e + step
    e = int(now // step) * step
    return e, e + step, e + step


async def series(i, asset, tf, phase, sink, stop):
    while time.time() < stop:
        try:
            e, nxt, end = epochs(tf, phase)
            end = min(end, time.time() + 1800, stop)
            t = await gamma(f"{asset}-updown-{tf}-{e}")
            t2 = await gamma(f"{asset}-updown-{tf}-{nxt}")
            if not t:
                log(f"{asset} {tf} {e}: no market")
                await asyncio.sleep(5)
                continue
            cur[i] = (e, t[0], t[1])
            tok = {t[0]: (e, 1), t[1]: (e, 0)}
            if t2:
                tok.update({t2[0]: (nxt, 1), t2[1]: (nxt, 0)})
            ups = [k for k, v in tok.items() if v[1]]
            async with websockets.connect(PM_WS, open_timeout=10, ping_interval=None, max_size=None) as ws:
                await ws.send(json.dumps({"assets_ids": list(tok), "type": "market"}))
                sink.write(i, 9, time.time_ns() // 1000, 0, e, 0, 0, 0.0, 0.0)
                ping = time.time() + 10
                while time.time() < end + 1:
                    try:
                        m = await asyncio.wait_for(ws.recv(), 2)
                    except asyncio.TimeoutError:
                        m = None
                    l = time.time_ns() // 1000
                    if l / 1e6 >= ping:
                        await ws.send("PING")
                        ping = l / 1e6 + 10
                    if not m or m in ("PONG", b"PONG"):
                        continue
                    ev = orjson.loads(m)
                    for x in ev if isinstance(ev, list) else (ev,):
                        et = x.get("event_type")
                        ts = int(x.get("timestamp") or 0)
                        if et == "price_change":
                            for c in x.get("price_changes") or ():
                                k = tok.get(c.get("asset_id"))
                                if k and k[1]:
                                    sink.write(i, 0, l, ts, k[0], c4(c.get("best_bid")), c4(c.get("best_ask")), 0.0, 0.0)
                                    break
                        elif et == "book" and x.get("asset_id") in ups:
                            b, a = x.get("bids") or (), x.get("asks") or ()
                            bb = max(b, key=lambda v: float(v["price"]), default=None)
                            ba = min(a, key=lambda v: float(v["price"]), default=None)
                            sink.write(i, 1, l, ts, tok[x["asset_id"]][0], c4(bb["price"]) if bb else 0, c4(ba["price"]) if ba else 0,
                                       float(bb["size"]) if bb else 0.0, float(ba["size"]) if ba else 0.0)  # fmt: skip
                        elif et == "last_trade_price":
                            k = tok.get(x.get("asset_id"))
                            if k:
                                p, buy = float(x.get("price") or 0), x.get("side") == "BUY"
                                if not k[1]:
                                    p, buy = 1 - p, not buy
                                sink.write(i, 2, l, ts, k[0], c4(p), 1 if buy else 0, float(x.get("size") or 0), 0.0)
        except Exception as ex:  # noqa: BLE001
            log(f"{asset} {tf} {type(ex).__name__} {str(ex)[:100]}")
            await asyncio.sleep(1)


async def rest(n, sink, stop):
    i = 0
    while time.time() < stop:
        t0 = time.time()
        k = i % n
        i += 1
        c = cur.get(k)
        if c:
            try:
                j = orjson.loads(await asyncio.to_thread(http, "https://clob.polymarket.com/book?token_id=" + c[1]))
                b, a = j.get("bids") or (), j.get("asks") or ()
                bb = max(b, key=lambda v: float(v["price"]), default=None)
                ba = min(a, key=lambda v: float(v["price"]), default=None)
                sink.write(k, 6, time.time_ns() // 1000, int(j.get("timestamp") or 0), c[0], c4(bb["price"]) if bb else 0, c4(ba["price"]) if ba else 0,
                           float(bb["size"]) if bb else 0.0, float(ba["size"]) if ba else 0.0)  # fmt: skip
            except Exception as ex:  # noqa: BLE001
                log(f"rest {type(ex).__name__} {str(ex)[:80]}")
        await asyncio.sleep(max(0.5 - (time.time() - t0), 0.05))


async def binance(syms, sink, stop):
    url = BN_WS + "/".join(f"{s.lower()}@aggTrade" for s in dict.fromkeys(syms))
    while time.time() < stop:
        try:
            async with websockets.connect(url, ping_interval=None, max_queue=4096) as ws:
                while time.time() < stop:
                    raw = await asyncio.wait_for(ws.recv(), 60)
                    l = time.time_ns() // 1000
                    d = orjson.loads(raw)["data"]
                    for i, s in enumerate(syms):
                        if s == d["s"]:
                            sink.write(i, 5, l, d["T"], 0, 0, 1 if d["m"] else 0, float(d["p"]), float(d["q"]))
        except Exception as ex:  # noqa: BLE001
            log(f"binance {type(ex).__name__} {str(ex)[:80]}")
            await asyncio.sleep(1)


async def house(sink, stop, min_free):
    while time.time() < stop:
        await asyncio.sleep(60)
        if sink.f:
            sink.f.flush()
        if shutil.disk_usage(Path.home()).free / 2**30 < min_free:
            raise SystemExit("low disk")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", nargs="+", required=True, help="asset:tf:BINANCESYMBOL[:phase seconds]")
    ap.add_argument("--until", required=True)
    ap.add_argument("--min-free-gb", type=float, default=12)
    a = ap.parse_args()
    stop = dt.datetime.fromisoformat(a.until).replace(tzinfo=dt.timezone.utc).timestamp()
    sink = Sink()
    sp = [s.split(":") for s in a.series]
    (OUT / "series.txt").write_text("\n".join(a.series) + "\n")
    jobs = [series(i, s[0], s[1], int(s[3]) if len(s) > 3 else 0, sink, stop) for i, s in enumerate(sp)]
    await asyncio.gather(*jobs, rest(len(sp), sink, stop), binance([s[2] for s in sp], sink, stop), house(sink, stop, a.min_free_gb))


if __name__ == "__main__":
    asyncio.run(main())
